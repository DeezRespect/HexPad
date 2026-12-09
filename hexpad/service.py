"""Hilo de fondo dueño del joystick y de la salida al juego.

La interfaz le manda órdenes (pausar, calibrar, probar, recargar) y lee un
Status inmutable que se publica en cada ciclo. Así la ventana nunca se traba
y la entrada al juego nunca depende de que la ventana responda.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
import tomllib
from dataclasses import dataclass

from . import config as config_mod
from .calibrate import Calibration
from .cursor import Rect
from .engine import Engine
from .gamepad_state import PadState
from .i18n import t
from .layout import Layout
from .paths import UserFiles

log = logging.getLogger(__name__)

PLAY, CALIBRATE, PADTEST = "play", "calibrate", "padtest"


@dataclass(frozen=True)
class Status:
    mode: str = PLAY
    running: bool = False
    pad_name: str | None = None
    pad: PadState | None = None
    game_rect: Rect | None = None
    game_focused: bool = False
    paused: bool = False
    cal_prompt: str = ""
    cal_optional: bool = False
    cal_progress: tuple[int, int] = (0, 0)
    cal_last: str | None = None          # último evento de calibración
    cal_key: str = ""                    # paso actual (p. ej. "board0_first")
    cal_points: tuple = ()               # puntos ya marcados: ((clave, x, y), ...)
    error: str | None = None
    input_blocked: bool = False
    seq: int = 0


class Service:
    def __init__(self, files: UserFiles, pad_factory=None, backend_factory=None):
        self.files = files
        self._pad_factory = pad_factory
        self._backend_factory = backend_factory
        self.cfg, self.layout = self.load()
        self._cmds: queue.Queue = queue.Queue()
        self._status = Status()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    # ---------- API para la interfaz ----------
    def load(self):
        cfg = config_mod.load(self.files.config)
        layout = Layout.load(self.files.layout)
        return cfg, layout

    @property
    def status(self) -> Status:
        return self._status

    def send(self, cmd) -> None:
        self._cmds.put(cmd)

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="hexpad-service", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 2.0) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout)

    def _save_mouse_mode(self, mode: str) -> None:
        """Guarda el modo de mouse que funcionó para no volver a probar los bloqueados."""
        try:
            text = self.files.config.read_text(encoding="utf-8")
            self.files.config.write_text(config_mod.set_value(text, "cursor", "mode", mode), encoding="utf-8")
            log.info("Modo de mouse guardado: %s", mode)
        except OSError:
            log.exception("No pude guardar el modo de mouse")

    @staticmethod
    def _log_windows(backend) -> None:
        """Si no encontramos el juego, deja en el log qué ventanas hay (para diagnosticar)."""
        try:
            wins = backend.list_windows()
        except (AttributeError, OSError):
            return
        log.info("No encontré la ventana del juego. Ventanas visibles:")
        for w in wins:
            if w.title or w.process:
                log.info("  %-28s %5dx%-5d %s", w.process or "?", w.width, w.height, w.title)

    # ---------- hilo ----------
    def _make(self):
        if self._backend_factory is None:
            from .winapi import make_backend
            self._backend_factory = make_backend
        if self._pad_factory is None:
            from .gamepad import Gamepad
            self._pad_factory = Gamepad
        return self._backend_factory(), self._pad_factory(self.cfg.trigger_press, self.cfg.trigger_release)

    def _run(self) -> None:
        backend = pad = engine = None
        seq = 0
        try:
            backend, pad = self._make()
            engine = Engine(self.cfg, self.layout, pad, backend)
            mode, cal, cal_last, err, blocked = PLAY, None, None, None, False
            rect, rect_at = None, -1.0
            missing_since, windows_logged = time.perf_counter(), False
            pending_ev = None
            last_seen = None
            last = time.perf_counter()
            while not self._stop.is_set():
                now = time.perf_counter()
                dt, last = min(now - last, 0.05), now

                while True:
                    try:
                        cmd = self._cmds.get_nowait()
                    except queue.Empty:
                        break
                    if isinstance(cmd, tuple):            # acciones del mouse en la calibración
                        if cal is not None and mode == CALIBRATE:
                            kind = cmd[0]
                            ev = (cal.capture_screen(cmd[1], cmd[2]) if kind == "cal_click"
                                  else cal.skip_or_back() if kind == "cal_skip" else "cancelled")
                            pending_ev = ev
                        continue
                    if cmd == "pause":
                        engine.toggle_pause()
                    elif cmd == "calibrate":
                        engine.release()
                        with open(self.files.layout, "rb") as f:
                            cal = Calibration(self.cfg, backend, tomllib.load(f))
                        mode, cal_last = CALIBRATE, None
                    elif cmd == "padtest":
                        engine.release()
                        mode = PADTEST
                    elif cmd == "play":
                        mode, cal = PLAY, None
                    elif cmd == "reload":
                        paused = engine.paused
                        engine.release()
                        self.cfg, self.layout = self.load()
                        engine = Engine(self.cfg, self.layout, pad, backend)
                        engine.paused = paused
                        if hasattr(pad, "set_thresholds"):
                            pad.set_thresholds(self.cfg.trigger_press, self.cfg.trigger_release)
                        log.info("Configuración recargada")

                st = pad.poll()
                ev_mouse, pending_ev = pending_ev, None
                try:
                    if mode == PLAY:
                        if st is None:
                            engine.on_disconnect()
                        else:
                            engine.tick(now, dt, st)
                    elif mode == CALIBRATE and cal is not None:
                        ev = ev_mouse or (cal.feed(st, now, dt) if st is not None else None)
                        if ev:
                            cal_last = ev
                        if ev in ("captured", "skipped") and self.cfg.rumble:
                            pad.rumble(0.0, 0.4, 50)
                        if ev == "done":
                            cal.save(self.files.layout)
                            self.layout = Layout.load(self.files.layout)
                            engine = Engine(self.cfg, self.layout, pad, backend)
                            mode, cal = PLAY, None
                            log.info("Calibración guardada")
                        elif ev == "cancelled":
                            mode, cal = PLAY, None
                    if engine.mode_changed:
                        self._save_mouse_mode(engine.mode_changed)
                        engine.mode_changed = None
                    err = None
                except OSError as e:          # Windows bloqueó la entrada simulada
                    try:
                        engine.release()
                    except OSError:
                        pass
                    err = t("err.input_blocked")
                    if not blocked:
                        log.warning("%s", e)
                    blocked = True

                if now - rect_at > 0.5:
                    rect, rect_at = backend.game_rect(self.cfg.window), now
                    if rect is not None:
                        missing_since, windows_logged = now, False
                    elif not windows_logged and now - missing_since > 5:
                        windows_logged = True
                        self._log_windows(backend)
                focused_now = rect is not None and backend.game_focused(self.cfg.window)
                if (rect, focused_now) != last_seen:     # para diagnosticar cortes
                    log.info("Juego: %s · %s", f"{rect.width}x{rect.height} en ({rect.left},{rect.top})"
                             if rect else "no encontrado", "al frente" if focused_now else "en segundo plano")
                    last_seen = (rect, focused_now)
                step = cal.step if cal else None
                seq += 1
                self._status = Status(
                    mode=mode, running=True, pad_name=pad.name, pad=st, game_rect=rect,
                    game_focused=focused_now,
                    paused=engine.paused,
                    cal_prompt=step.prompt if step else "", cal_optional=bool(step and step.optional),
                    cal_progress=cal.progress if cal else (0, 0), cal_last=cal_last,
                    cal_key=step.key if step else "",
                    cal_points=tuple((k, x, y) for k, (x, y) in cal.points.items()) if cal else (),
                    error=err, input_blocked=blocked, seq=seq,
                )
                time.sleep(1 / self.cfg.tick_rate if pad.name else 0.1)
        except Exception as e:  # noqa: BLE001 — la interfaz lo muestra
            log.exception("Fallo en el servicio")
            self._status = Status(running=False, error=t("err.crash", err=e), seq=seq + 1)
        finally:
            if engine is not None:
                engine.release()
            if pad is not None and hasattr(pad, "close"):
                pad.close()
            if backend is not None:
                backend.close()
