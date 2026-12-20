"""Hilo de fondo dueño del joystick y de la salida al juego.

La interfaz le manda órdenes (pausar, calibrar, probar, recargar) y lee un
Status inmutable que se publica en cada ciclo. Así la ventana nunca se traba
y la entrada al juego nunca depende de que la ventana responda.
"""
from __future__ import annotations

import logging
import queue
import sys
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
    layer: str = "game"                  # capa abierta: "game", "menu" o "augments"
    seq: int = 0


class _AcceptedInput:
    """Envuelve el backend y cuenta las entradas simuladas que Windows aceptó.

    Solo cuentan las que pasan por SendInput (teclas, clics y movimiento relativo o
    absoluto): son las mismas que fallan cuando Windows bloquea la entrada, así que una
    aceptada prueba que se recuperó. SetCursorPos no cuenta. Todo lo demás pasa directo.
    """

    def __init__(self, backend):
        self._backend = backend
        self.accepted = 0

    def __getattr__(self, name):
        return getattr(self._backend, name)

    def key(self, name: str, down: bool) -> None:
        self._backend.key(name, down)
        self.accepted += 1

    def mouse(self, button: str, down: bool) -> None:
        self._backend.mouse(button, down)
        self.accepted += 1

    def move_by(self, dx: int, dy: int) -> None:
        self._backend.move_by(dx, dy)
        self.accepted += 1

    def move_to(self, x: int, y: int) -> None:
        self._backend.move_to(x, y)
        self.accepted += 1


def _show_layer_hint(layer: str, layout: Layout, rect, text: str, still_open):
    """Cartel que deja pasar los clics: qué capa está abierta y sus botones.

    Se cierra solo cuando la capa se cierra o el juego deja de estar al frente.
    """
    from .overlay import Overlay, render_hint

    def render():
        if not still_open():
            return None
        return layer, lambda: render_hint(rect.width, rect.height, text)

    ov = Overlay(layout, rect, text, render_fn=render)
    ov.start()
    return ov


class Service:
    def __init__(self, files: UserFiles, pad_factory=None, backend_factory=None, hint_factory=None):
        self.files = files
        self._pad_factory = pad_factory
        self._backend_factory = backend_factory
        # Pista en pantalla al abrir una capa. Solo en Windows, salvo que los tests pasen otra.
        self._hint_factory = hint_factory or (_show_layer_hint if sys.platform == "win32" else None)
        self._hint = None
        self._layer_now = "game"
        self.cfg, self.layout = self.load()
        self._cmds: queue.Queue = queue.Queue()
        self._status = Status()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def _layer_changed(self, layer: str, rect, pad_name) -> None:
        self._layer_now = layer
        if self._hint is not None:
            self._hint.close()
            self._hint = None
        nav = self.layout.layer(layer)
        if layer == "game" or nav is None or self._hint_factory is None or rect is None:
            return
        from .app import FAMILY_LABELS, controller_family
        labels = FAMILY_LABELS[controller_family(pad_name)]
        text = t(f"layer.{layer}", a=labels["A"], b=labels["B"], x=labels["X"], y=labels["Y"])
        try:
            self._hint = self._hint_factory(layer, nav, rect, text, lambda: self._layer_now == layer)
        except Exception:  # noqa: BLE001 — la pista es opcional, la capa funciona igual
            log.exception("No pude mostrar la pista de la capa")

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

    @staticmethod
    def _release(engine) -> bool:
        """Suelta todo sin dejar que un rechazo de Windows tire abajo el servicio."""
        try:
            engine.release()
            return True
        except OSError as e:
            log.warning("No pude soltar las teclas: %s", e)
            return False

    def _save_mouse_mode(self, mode: str) -> None:
        """Guarda el modo de mouse que funcionó para no volver a probar los bloqueados."""
        try:
            config_mod.update_file(self.files.config, "cursor", "mode", mode)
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
        return (_AcceptedInput(self._backend_factory()),
                self._pad_factory(self.cfg.trigger_press, self.cfg.trigger_release))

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
                ticked = False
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
                        try:
                            engine.toggle_pause()
                        except OSError as e:      # pausar suelta todo: un rechazo no tira el servicio
                            log.warning("No pude soltar las teclas: %s", e)
                            blocked, err = True, t("err.input_blocked")
                    elif cmd == "calibrate":
                        if not self._release(engine):
                            blocked, err = True, t("err.input_blocked")
                        with open(self.files.layout, "rb") as f:
                            cal = Calibration(self.cfg, backend, tomllib.load(f))
                        mode, cal_last = CALIBRATE, None
                    elif cmd == "padtest":
                        if not self._release(engine):
                            blocked, err = True, t("err.input_blocked")
                        mode = PADTEST
                    elif cmd == "play":
                        mode, cal = PLAY, None
                    elif cmd == "reload":
                        paused = engine.paused
                        if not self._release(engine):
                            blocked, err = True, t("err.input_blocked")
                        self.cfg, self.layout = self.load()
                        engine, old = Engine(self.cfg, self.layout, pad, backend), engine
                        engine.adopt_pending(old)
                        engine.paused = paused
                        if hasattr(pad, "set_thresholds"):
                            pad.set_thresholds(self.cfg.trigger_press, self.cfg.trigger_release)
                        log.info("Configuración recargada")

                st = pad.poll()
                ev_mouse, pending_ev = pending_ev, None
                accepted = backend.accepted
                try:
                    if mode == PLAY:
                        if st is None:
                            engine.on_disconnect()
                        else:
                            engine.tick(now, dt, st)
                            ticked = True
                    elif mode == CALIBRATE and cal is not None:
                        ev = ev_mouse or (cal.feed(st, now, dt) if st is not None else None)
                        if ev:
                            cal_last = ev
                        if ev in ("captured", "skipped") and self.cfg.rumble:
                            pad.rumble(0.0, 0.4, 50)
                        if ev == "done":
                            cal.save(self.files.layout)
                            self.layout = Layout.load(self.files.layout)
                            engine, old = Engine(self.cfg, self.layout, pad, backend), engine
                            engine.adopt_pending(old)
                            mode, cal = PLAY, None
                            log.info("Calibración guardada")
                        elif ev == "cancelled":
                            mode, cal = PLAY, None
                    shown = engine.layer if engine.game_focused else "game"   # sin juego al frente, sin cartel
                    if shown != self._layer_now:
                        self._layer_changed(shown, rect or backend.screen_rect(), pad.name)
                    if engine.mode_changed:
                        self._save_mouse_mode(engine.mode_changed)
                        engine.mode_changed = None
                    err = None
                    # Recuperado solo si en este ciclo, completo y sin errores, Windows
                    # aceptó al menos una entrada. Sin entradas no hay prueba: sigue bloqueado.
                    if blocked and backend.accepted > accepted:
                        blocked = False
                        log.info("Windows volvió a aceptar la entrada simulada")
                except OSError as e:          # Windows bloqueó la entrada simulada
                    self._release(engine)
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
                # Si el motor ya preguntó el foco en este ciclo, se reusa (una consulta a Windows menos).
                focused_now = rect is not None and (engine.game_focused if ticked
                                                    else backend.game_focused(self.cfg.window))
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
                    error=err, input_blocked=blocked or engine.cursor.move_blocked, layer=engine.layer, seq=seq,
                )
                period = 1 / self.cfg.tick_rate if pad.name else 0.1
                time.sleep(max(0.0, period - (time.perf_counter() - now)))   # descontar lo que tardó el ciclo
        except Exception as e:  # noqa: BLE001 — la interfaz lo muestra
            log.exception("Fallo en el servicio")
            self._status = Status(running=False, error=t("err.crash", err=e), seq=seq + 1)
        finally:
            if self._hint is not None:
                self._hint.close()
                self._hint = None
            self._layer_now = "game"
            # Cada cierre por separado: si uno falla, los otros igual se hacen.
            if engine is not None:
                self._release(engine)
            for closer in (getattr(pad, "close", None), getattr(backend, "close", None)):
                if closer is not None:
                    try:
                        closer()
                    except Exception:  # noqa: BLE001
                        log.exception("Error al cerrar")
