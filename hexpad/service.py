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
from dataclasses import dataclass

from . import config as config_mod
from . import onehand
from .calibrate import Calibration
from .cursor import Rect
from .engine import Engine
from .gamepad_state import PadState
from .i18n import t
from .layout import Layout, LayoutError, aspect_key, read_toml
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
    cal_set: str = "game"                # qué se calibra: "game", "menu" o "augments"
    aspect: str | None = None            # proporción de la ventana del juego ("16x9", "16x10"...)
    pads: tuple[str, ...] = ()           # todos los joysticks conectados
    pad_current: str | None = None       # el que se usa, como figura en pads
    latched: str | None = None           # modificador tocado que espera el próximo botón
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
        self._aspect: str | None = None      # proporción de la ventana del juego; None = todavía no se vio
        # Leer los archivos y asignar cfg/layout es un solo paso: la interfaz y el servicio lo hacen desde
        # hilos distintos, y una lectura vieja que termina tarde no puede pisar a una más nueva.
        self._load_lock = threading.Lock()
        self.reload()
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
        mode = self.cfg.one_hand
        if mode == "off":
            text = t(f"layer.{layer}", a=labels["A"], b=labels["B"], x=labels["X"], y=labels["Y"])
        else:
            s = onehand.SIDES[mode]
            text = t(f"layer.{layer}.onehand", a=labels[s.trigger], y=labels[s.stick], b=labels[s.small])
        try:
            self._hint = self._hint_factory(layer, nav, rect, text, lambda: self._layer_now == layer)
        except Exception:  # noqa: BLE001 — la pista es opcional, la capa funciona igual
            log.exception("No pude mostrar la pista de la capa")

    # ---------- API para la interfaz ----------
    def load(self):
        return config_mod.load(self.files.config), Layout.load(self.layout_file)

    def reload(self) -> None:
        """Vuelve a leer la configuración y las casillas. Si algo no carga, lanza y queda todo como estaba."""
        with self._load_lock:
            self.cfg, self.layout = self.load()

    @property
    def layout_file(self):
        """La calibración que corresponde ahora: la de esta proporción de pantalla o, si no hay, la general."""
        if self._aspect is not None:
            own = self.files.layout_for(self._aspect)
            if own.exists():
                return own
        return self.files.layout

    @property
    def status(self) -> Status:
        return self._status

    def send(self, cmd) -> None:
        if self._thread is not None and not self._thread.is_alive():
            return      # detenido: una orden de ahora no tiene que ejecutarse después, al reiniciar
        self._cmds.put(cmd)

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="hexpad-service", daemon=True)
        self._thread.start()

    def restart(self) -> bool:
        """Vuelve a arrancar el servicio si se detuvo (botón «Reiniciar» de la ventana)."""
        if self._thread is not None and self._thread.is_alive():
            return False
        log.info("Reiniciando el servicio a pedido")
        self._cmds = queue.Queue()           # nada de lo que quedó pendiente antes de la caída
        self.start()
        return True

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

    def _new_engine(self, old, pad, backend) -> Engine:
        """Motor nuevo con la configuración actual, que hereda la pausa y lo que quedó sin soltar."""
        engine = Engine(self.cfg, self.layout, pad, backend)
        engine.adopt_pending(old)
        engine.paused = old.paused
        return engine

    def _follow_aspect(self, rect, engine, pad, backend):
        """Si la ventana cambió de proporción y esa tiene su propia calibración, pasa a usarla."""
        key = aspect_key(rect.width, rect.height)
        if key == self._aspect:
            return engine
        with self._load_lock:
            before, self._aspect = self.layout_file, key
            if self.layout_file == before:
                return engine
            try:
                self.layout = Layout.load(self.layout_file)
            except (OSError, ValueError) as e:         # archivo roto: seguimos con las casillas de antes
                log.error("No pude cargar %s: %s", self.layout_file.name, e)
                return engine
        self._release(engine)
        log.info("Casillas para %s: %s", key, self.layout_file.name)
        return self._new_engine(engine, pad, backend)

    def _save_mouse_mode(self, mode: str) -> None:
        """Guarda el modo de mouse que funcionó para no volver a probar los bloqueados."""
        try:
            config_mod.update_file(self.files.config, "cursor", "mode", mode)
            log.info("Modo de mouse guardado: %s", mode)
        except (OSError, ValueError):      # ValueError: config.toml quedó roto a mano; el modo sigue en memoria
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
        backend = _AcceptedInput(self._backend_factory())
        pad = self._pad_factory(self.cfg.trigger_press, self.cfg.trigger_release)
        self._apply_to_pad(pad)
        return backend, pad

    def _apply_to_pad(self, pad) -> None:
        if hasattr(pad, "set_thresholds"):
            pad.set_thresholds(self.cfg.trigger_press, self.cfg.trigger_release)
        if hasattr(pad, "prefer"):
            pad.prefer(self.cfg.controller)

    MAX_CRASHES, CRASH_WINDOW = 3, 60.0      # más caídas que esto en ese tiempo: queda detenido
    RESTART_DELAY = 1.5

    def _run(self) -> None:
        """Supervisor: si el ciclo se cae por un error inesperado, lo vuelve a arrancar (con límite)."""
        crashes: list[float] = []
        while not self._stop.is_set():
            if not self._run_once():
                return
            now = time.monotonic()
            crashes = [c for c in crashes if now - c < self.CRASH_WINDOW] + [now]
            if len(crashes) >= self.MAX_CRASHES:
                log.error("El servicio se cayó %d veces en un minuto: queda detenido", len(crashes))
                return
            log.warning("Reiniciando el servicio (%d/%d)", len(crashes), self.MAX_CRASHES)
            self._stop.wait(self.RESTART_DELAY)

    def _run_once(self) -> bool:
        """Un ciclo completo del servicio. Devuelve True si terminó por un error inesperado."""
        backend = pad = engine = None
        crashed = False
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
                        # Si ya terminó (doble clic en el último punto), lo que sigue no pisa ese evento.
                        if cal is not None and mode == CALIBRATE and pending_ev not in ("done", "cancelled"):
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
                    elif cmd.startswith("calibrate"):       # "calibrate", "calibrate:menu", "calibrate:augments"
                        if not self._release(engine):
                            blocked, err = True, t("err.input_blocked")
                        area = backend.game_rect(self.cfg.window) or backend.screen_rect()
                        engine = self._follow_aspect(area, engine, pad, backend)
                        cal = Calibration(self.cfg, backend, read_toml(self.layout_file),
                                          cmd.partition(":")[2] or "game")
                        mode, cal_last = CALIBRATE, None
                    elif cmd == "padtest":
                        if not self._release(engine):
                            blocked, err = True, t("err.input_blocked")
                        mode = PADTEST
                    elif cmd == "play":
                        if mode != PLAY:      # lo que se apretó en la prueba o la calibración no llega al juego
                            held = self._status.pad.buttons if self._status.pad is not None else ()
                            engine.ignore_held(held)
                        mode, cal = PLAY, None
                    elif cmd == "reload":
                        if not self._release(engine):
                            blocked, err = True, t("err.input_blocked")
                        self.reload()
                        engine = self._new_engine(engine, pad, backend)
                        self._apply_to_pad(pad)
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
                        if ev == "outside" and self.cfg.rumble:
                            pad.rumble(0.5, 0.0, 120)
                        if ev == "done":
                            try:
                                own = self.files.layout_for(self._aspect or "16x9")
                                cal.save(own)
                                with self._load_lock:
                                    self.layout = Layout.load(own)
                                engine = self._new_engine(engine, pad, backend)
                                log.info("Calibración guardada en %s", own.name)
                            except (LayoutError, OSError, ValueError) as e:
                                # Se queda el layout anterior; la app sigue andando.
                                log.error("No pude guardar la calibración: %s", e)
                                cal_last = "failed"
                            mode, cal = PLAY, None
                            engine.ignore_held(st.buttons if st is not None else ())
                        elif ev == "cancelled":
                            mode, cal = PLAY, None
                            engine.ignore_held(st.buttons if st is not None else ())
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
                        if mode == PLAY:
                            engine = self._follow_aspect(rect, engine, pad, backend)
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
                    cal_set=cal.which if cal else "game", aspect=self._aspect,
                    pads=tuple(getattr(pad, "names", ())),
                    pad_current=getattr(pad, "current", None), latched=engine.bindings.latched,
                    error=err, input_blocked=blocked or engine.cursor.move_blocked, layer=engine.layer, seq=seq,
                )
                period = 1 / self.cfg.tick_rate if pad.name else 0.1
                time.sleep(max(0.0, period - (time.perf_counter() - now)))   # descontar lo que tardó el ciclo
        except Exception as e:  # noqa: BLE001 — la interfaz lo muestra
            log.exception("Fallo en el servicio")
            crashed = True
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
        return crashed
