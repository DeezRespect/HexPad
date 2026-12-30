"""Ventana principal: interfaz HTML/CSS en WebView2 (pywebview) + puente a Python.

La interfaz está en hexpad/ui/. Todo lo que muestra sale de dos llamadas:
config() (lo que cambia poco) y status() (lo que cambia en cada instante).
Las acciones (calibrar, ajustes, etc.) son métodos de Api.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import threading
import time
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import DONATE_URL, REPO_URL, __version__, onehand
from . import config as config_mod
from .bindings import BUTTONS, Action
from .i18n import LANGUAGES, STRINGS, current, set_language, t
from .layout import LayoutError
from .paths import DEFAULTS, UserFiles
from .profile_api import ProfileApi
from .service import CALIBRATE, PADTEST, PLAY, Service

UI_DIR = Path(__file__).resolve().parent / "ui"
log = logging.getLogger(__name__)

# Cómo se llama cada botón según la marca del control.
FAMILY_LABELS = {
    "xbox": {"A": "A", "B": "B", "X": "X", "Y": "Y", "LB": "LB", "RB": "RB", "LT": "LT", "RT": "RT",
             "BACK": "View", "START": "Menu", "GUIDE": "Xbox", "L3": "L3", "R3": "R3"},
    "ps": {"A": "✕", "B": "○", "X": "□", "Y": "△", "LB": "L1", "RB": "R1", "LT": "L2", "RT": "R2",
           "BACK": "Create", "START": "Options", "GUIDE": "PS", "L3": "L3", "R3": "R3"},
    "nintendo": {"A": "B", "B": "A", "X": "Y", "Y": "X", "LB": "L", "RB": "R", "LT": "ZL", "RT": "ZR",
                 "BACK": "−", "START": "+", "GUIDE": "Home", "L3": "LS", "R3": "RS"},
}
SLIDERS = {  # (sección, clave, mínimo, máximo, paso)
    "speed": ("cursor", "max_speed", 500, 5000, 100),
    "curve": ("cursor", "curve", 1.0, 3.5, 0.1),
    "deadzone": ("cursor", "deadzone", 0.02, 0.35, 0.01),
}


def _blank(rect):
    from PIL import Image
    return Image.new("RGBA", (rect.width, rect.height), (4, 8, 16, 96))


def controller_family(name: str | None) -> str:
    n = (name or "").lower()
    if any(k in n for k in ("ps4", "ps5", "dualsense", "dualshock", "sony", "playstation")):
        return "ps"
    if any(k in n for k in ("nintendo", "switch", "joy-con")):
        return "nintendo"
    return "xbox"


def short_label(a: Action | None) -> str:
    """Texto corto de una acción para el dibujo del joystick."""
    if a is None:
        return "—"
    table = STRINGS[current()]
    if a.kind == "key":
        k = f"short.key.{a.name}"
        return t(k) if k in table else t("act.key", key=a.arg.upper())
    k = f"short.{a.kind}.{a.arg}" if a.arg and a.kind != "snap" else f"short.{a.kind}"
    return t(k) if k in table else a.kind


# Acciones que ofrece el editor de botones, en orden y por grupo.
ACTION_CHOICES = {
    "game": ("mouse:left", "grab", "mouse:right", "key:reroll", "key:buy_xp", "key:sell", "key:place"),
    "nav": ("snap:up", "snap:down", "snap:left", "snap:right", "jump:board", "jump:bench", "jump:shop",
            "jump:items", "jump:players", "layer:menu", "layer:augments"),
    "system": ("key:prev_board", "key:next_board", "key:center_camera", "key:menu", "pause", "none"),
}


def action_choices(extra) -> list[dict]:
    """[{group, items: [[valor, texto]]}] para el editor. extra: acciones propias del usuario (p. ej. key:1)."""
    groups = [{"group": t(f"legend.{g}"), "items": [[v, t("act." + v.replace(":", "."))] for v in values]}
              for g, values in ACTION_CHOICES.items()]
    known = {v for values in ACTION_CHOICES.values() for v in values}
    for a in extra:
        if a.text not in known:
            known.add(a.text)
            k = "act." + a.text.replace(":", ".")
            groups[0]["items"].append([a.text, t(k) if k in STRINGS[current()] else t("act.key", key=a.arg.upper())])
    return groups


def category(a: Action | None, special: bool) -> str:
    """Grupo de color en el dibujo: navegación, juego o sistema."""
    if special or a is None:
        return "system"
    if a.kind == "none":
        return "none"
    if a.kind in ("snap", "jump", "layer"):
        return "nav"
    if a.kind == "key" and a.name in ("menu", "center_camera", "next_board", "prev_board"):
        return "system"
    return "game"


def open_path(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(path)  # noqa: S606
    else:
        subprocess.Popen(["xdg-open", str(path)])


class Api(ProfileApi):
    """Métodos que la interfaz llama con window.pywebview.api.<nombre>()."""

    def __init__(self, files: UserFiles, service: Service):
        self._files = files
        self._service = service
        self._overlay = None
        self._window = None
        self._tray = None
        self._quitting = False
        self._notified = False
        self.updates = None          # UpdateChecker, lo arma run_app

    # ---------- lectura ----------
    def config(self) -> dict:
        cfg = self._service.cfg
        mod = cfg.modifiers[0] if cfg.modifiers else None

        def describe(layer: str | None) -> dict:
            out = {}
            for b in BUTTONS:
                if b in cfg.modifiers:
                    out[b] = {"text": t("short.modifier_tap" if cfg.sticky else "short.modifier"), "cat": "layer",
                              "fixed": True}
                    continue
                own = cfg.bindings.get(f"{layer}+{b}") if layer else None
                a = own or cfg.bindings.get(b)
                compact = t(f"zone.{a.arg}") if a and a.kind == "jump" else short_label(a)
                # Fuera del D-pad (mano derecha) hay que decir hacia dónde salta cada botón.
                turned = a is not None and a.kind == "snap" and not b.startswith("DPAD")
                out[b] = {"text": t(f"act.snap.{a.arg}") if turned else short_label(a), "compact": compact,
                          "cat": category(a, False) if a else "none",
                          "value": a.text if a else "none", "inherited": bool(layer) and own is None}
            move = {"text": t("short.stick.left"), "cat": "nav", "inherited": bool(layer), "fixed": True}
            fine = {"text": t("short.stick.right"), "cat": "nav", "inherited": bool(layer), "fixed": True}
            if cfg.one_hand == "off":
                out["LSTICK"], out["RSTICK"] = move, fine
            else:                                  # un solo stick: con el modificador mantenido va lento
                off = {"text": "—", "cat": "none", "inherited": bool(layer), "fixed": True}
                main = {**fine, "inherited": False} if layer else move
                out["LSTICK"], out["RSTICK"] = (main, off) if cfg.one_hand == "left" else (off, main)
            return out

        c = cfg.cursor
        return {
            "version": __version__, "repo_url": REPO_URL, "donate_url": DONATE_URL,
            "lang": current(), "languages": LANGUAGES, "strings": STRINGS[current()],
            "settings": {
                "speed": c.max_speed, "curve": c.curve, "deadzone": c.deadzone,
                "rumble": cfg.rumble, "focus": cfg.only_when_focused, "mouse_mode": c.mode, "theme": cfg.theme,
                "tray": cfg.close_to_tray, "drag": cfg.drag_toggle, "updates": cfg.check_updates,
                "one_hand": cfg.one_hand, "sticky": cfg.sticky_layer, "controller": cfg.controller,
            },
            "notice": not cfg.notice_seen,
            "sticky": cfg.sticky,
            "cal_buttons": onehand.calibration_buttons(cfg.one_hand),
            "layer_buttons": {"exit": onehand.layer_exit(cfg.one_hand),
                              **{name: b for b, name in onehand.layer_shortcuts(cfg.one_hand)["menu"].items()}},
            "actions": action_choices(cfg.bindings.values()),
            "has_click": any(a.kind == "mouse" and a.arg == "left" for a in cfg.bindings.values()),
            "themes": list(config_mod.THEMES),
            "sliders": {k: {"min": v[2], "max": v[3], "step": v[4]} for k, v in SLIDERS.items()},
            "families": FAMILY_LABELS,
            "modifier": mod,
            "diagram": {"base": describe(None), "layer": describe(mod) if mod else None},
        }

    def status(self) -> dict:
        from .winapi import is_admin
        st = self._service.status
        p = st.pad
        if not st.running and st.error:
            state = "stopped"
        elif st.mode == CALIBRATE:
            state = "calibrating"
        elif st.mode == PADTEST:
            state = "testing"
        elif st.input_blocked:
            state = "anticheat" if is_admin() else "blocked"
        elif st.paused:
            state = "paused"
        elif self._service.cfg.only_when_focused and not st.game_focused:
            state = "waiting"
        else:
            state = "active" if st.layer == "game" else f"layer_{st.layer}"
        return {
            "running": st.running, "mode": st.mode, "state": state,
            "pad_name": st.pad_name, "family": controller_family(st.pad_name),
            "game": "none" if st.game_rect is None else ("focused" if st.game_focused else "background"),
            "need_admin": st.input_blocked and not is_admin(),
            "error": st.error if not st.input_blocked else None,
            "cal": {"prompt": st.cal_prompt, "optional": st.cal_optional, "n": st.cal_progress[0],
                    "total": st.cal_progress[1], "last": st.cal_last, "set": st.cal_set},
            "aspect": st.aspect,
            "pads": list(st.pads), "pad_current": st.pad_current, "latched": st.latched,
            "pad": None if p is None else {
                "buttons": sorted(p.buttons), "left": list(p.left), "right": list(p.right), "lt": p.lt, "rt": p.rt},
            "overlay": self._overlay is not None and self._overlay.is_alive(),
            "update": (self.updates.result if self.updates is not None and self._service.cfg.check_updates
                       else None),
        }

    # ---------- acciones ----------
    def calibrate(self, which: str = "game") -> None:
        """Empieza la calibración ("game", "menu" o "augments") con la guía visual encima del juego."""
        self.close_overlay()
        self._service.send("calibrate" if which not in ("menu", "augments") else f"calibrate:{which}")
        from .overlay import Overlay
        from .winapi import screen_rect
        rect = self._service.status.game_rect or screen_rect()
        self._cal_seen = False
        self._cal_started = time.monotonic()
        self._overlay = Overlay(self._service.layout, rect, "", render_fn=lambda: self._cal_render(rect),
                                on_input=self._cal_input)
        self._overlay.start()

    def _cal_render(self, rect):
        """Para la superposición: (versión, dibujar) del paso actual, o None para cerrarla.

        La versión resume todo lo que se ve; la imagen solo se arma si la superposición
        llama a dibujar(), o sea, cuando la versión cambió.
        """
        from .calibrate import target_slot
        from .overlay import render_calibration
        st = self._service.status
        if st.mode != CALIBRATE:
            if self._cal_seen or time.monotonic() - self._cal_started > 3:
                return None                       # terminó o se canceló: cerrar
            return "waiting", lambda: _blank(rect)   # el servicio todavía está cambiando de modo
        self._cal_seen = True
        family = controller_family(st.pad_name)
        version = (st.cal_set, st.cal_key, st.cal_points, current(), family)
        L = FAMILY_LABELS[family]
        ok, skip, cancel = (L[b] for b in onehand.calibration_buttons(self._service.cfg.one_hand))
        texts = {"title": t(f"cal.title.{st.cal_set}"), "optional": t("cal.optional", b=skip), "here": t("cal.here"),
                 "help": t("cal.help_overlay", a=ok, b=skip, start=cancel)}
        step = {"key": st.cal_key, "target": target_slot(st.cal_key, self._service.layout),
                "points": list(st.cal_points), "n": st.cal_progress[0], "total": st.cal_progress[1],
                "prompt": st.cal_prompt, "optional": st.cal_optional}
        layout = self._service.layout.layer(st.cal_set) or self._service.layout
        return version, lambda: render_calibration(layout, rect.width, rect.height, step, texts)

    def _cal_input(self, kind: str, x: int, y: int) -> None:
        self._service.send({"click": ("cal_click", x, y), "skip": ("cal_skip", 0, 0)}.get(kind, ("cal_cancel", 0, 0)))

    def padtest(self) -> None:
        self._service.send("padtest")

    def play(self) -> None:
        self._service.send("play")

    def toggle_overlay(self) -> bool:
        if self._overlay is not None and self._overlay.is_alive():
            self.close_overlay()
            return False
        from .overlay import Overlay
        from .winapi import screen_rect
        rect = self._service.status.game_rect or screen_rect()
        layout = self._service.layout
        self._overlay = Overlay(layout.layer("game") or layout, rect, t("overlay.hint"))
        self._overlay.start()
        return True

    def close_overlay(self) -> None:
        if self._overlay is not None:
            self._overlay.close()
            self._overlay = None

    def set_setting(self, name: str, value) -> None:
        if name in SLIDERS:
            section, key = SLIDERS[name][:2]
            value = float(value)
        else:
            section, key = {"rumble": ("general", "rumble"), "focus": ("general", "only_when_focused"),
                            "mouse_mode": ("cursor", "mode"), "language": ("general", "language"),
                            "theme": ("general", "theme"), "tray": ("general", "close_to_tray"),
                            "drag": ("general", "drag_toggle"), "updates": ("general", "check_updates"),
                            "one_hand": ("general", "one_hand"), "sticky": ("general", "sticky_layer"),
                            "controller": ("general", "controller"), "notice_seen": ("general", "notice_seen")}[name]
        config_mod.update_file(self._files.config, section, key, value)
        if name == "language":
            set_language(value)
        self._reload_now()
        if name == "updates" and value and self.updates is not None:
            self.updates.start()           # recién activado: buscar ahora (si ya buscó, no repite)

    def _reload_now(self) -> None:
        """Recarga ya en este hilo (para que config() devuelva lo nuevo) y avisa al servicio."""
        self._service.reload()
        set_language(self._service.cfg.language)
        self._service.send("reload")

    def set_binding(self, combo: str, action: str) -> None:
        """Cambia un botón ("A", "LB+X"...) en el modo actual (dos manos, izquierda o derecha)."""
        config_mod.update_file(self._files.config, self._service.cfg.bindings_section, combo, action)
        self._reload_now()
        log.info("Botón %s = %s", combo, action)

    def reset_bindings(self) -> None:
        """Vuelve a los botones de fábrica del modo actual, sin tocar los demás ajustes."""
        config_mod.reset_section(self._files.config, self._service.cfg.bindings_section, DEFAULTS / "config.toml")
        self._reload_now()

    def restore_defaults(self) -> None:
        self._files.restore_defaults()
        config_mod.update_file(self._files.config, "general", "notice_seen", True)    # no repetir el aviso
        self._reload_now()

    def detect_window(self) -> dict:
        """Lo llama la interfaz después de la cuenta regresiva: toma la ventana que está al frente."""
        from .winapi import foreground_window
        from .window_match import IGNORED_PROCESSES
        info = foreground_window()
        if info is None or not info.process:
            return {"ok": False}
        if info.process.lower() in IGNORED_PROCESSES:     # un navegador, Discord...: nunca es el juego
            return {"ok": False, "ignored": info.process}
        procs = list(dict.fromkeys([*self._service.cfg.window_processes, info.process]))
        config_mod.update_file(self._files.config, "general", "window_processes", procs)
        log.info("Ventana del juego elegida: %s (%s)", info.process, info.title)
        self._reload_now()
        return {"ok": True, "process": info.process}

    def restart_service(self) -> bool:
        return self._service.restart()

    def restart_admin(self) -> bool:
        from .winapi import relaunch_as_admin
        _release_single_instance()
        if relaunch_as_admin():
            self.quit()
            return True
        _single_instance()
        return False

    def diagnostics(self) -> str:
        """Texto para pegar en un issue: versión, sistema, control, ventana, ajustes y casillas.

        No incluye el log ni los títulos de otras ventanas, que pueden tener datos personales.
        """
        import platform

        from .winapi import is_admin
        st, cfg = self._service.status, self._service.cfg
        c = cfg.cursor
        r = st.game_rect
        game = ("not found" if r is None else
                f"{r.width}x{r.height} at ({r.left}, {r.top}), {'focused' if st.game_focused else 'background'}")
        layout_file = self._service.layout_file
        try:
            layout = layout_file.read_text(encoding="utf-8-sig")
        except OSError as e:
            layout = f"(couldn't read it: {e})"
        lines = [
            "HexPad diagnostics",
            f"HexPad: {__version__}{' (exe)' if getattr(sys, 'frozen', False) else ' (python)'}",
            f"Windows: {platform.platform()}",
            f"Python: {platform.python_version()}",
            f"Admin: {'yes' if is_admin() else 'no'}",
            f"Controller: {st.pad_name or 'none'} ({controller_family(st.pad_name)})",
            f"Controllers: {', '.join(st.pads) or '-'} (setting: {cfg.controller})",
            f"Game window: {game}, aspect {st.aspect or '-'}",
            f"Window processes: {', '.join(cfg.window_processes) or '-'}",
            f"State: mode={st.mode} paused={st.paused} input_blocked={st.input_blocked} error={st.error or '-'}",
            f"Mouse mode: {c.mode}",
            f"Settings: speed={c.max_speed:g} curve={c.curve:g} deadzone={c.deadzone:g} rumble={cfg.rumble} "
            f"focus_only={cfg.only_when_focused} drag_toggle={cfg.drag_toggle} one_hand={cfg.one_hand} "
            f"sticky_layer={cfg.sticky_layer} language={current()}",
            "",
            f"{layout_file.name}:",
            "```toml",
            layout.strip(),
            "```",
        ]
        return "\n".join(lines)

    def open_folder(self) -> None:
        open_path(self._files.root)

    def open_url(self, which: str) -> None:
        from .updates import DOWNLOAD_URL
        url = {"repo": REPO_URL, "donate": DONATE_URL, "update": DOWNLOAD_URL, "faq": REPO_URL}.get(which)
        if not url:
            return
        if sys.platform == "win32":
            # HexPad corre como administrador: abrir el link a través del shell del usuario
            # evita que el navegador herede esos permisos.
            try:
                windows = os.environ.get("SystemRoot", r"C:\Windows")      # ruta completa: que no abra otro explorer.exe
                subprocess.Popen([os.path.join(windows, "explorer.exe"), url])
                return
            except OSError:
                log.exception("No pude abrir el link con explorer.exe")
        webbrowser.open(url)

    def quit(self) -> None:
        self._quitting = True
        self.close_overlay()
        if self._tray is not None:
            self._tray.stop()
        if self._window is not None:
            threading.Timer(0.1, self._window.destroy).start()

    # ---------- bandeja del sistema ----------
    def _on_closing(self):
        """La X de la ventana: si está activado, se esconde en vez de cerrar."""
        if self._quitting or self._tray is None or not self._service.cfg.close_to_tray:
            self._quitting = True
            if self._tray is not None:
                self._tray.stop()
            return True
        self.close_overlay()
        if self._service.status.mode != PLAY:      # prueba o calibración a medias: el joystick vuelve al juego
            self._service.send(PLAY)
        self._window.hide()
        if not self._notified:
            self._notified = True
            try:
                self._tray.notify(t("tray.notice"), "HexPad")
            except Exception:  # noqa: BLE001 — la notificación es un extra
                pass
        return False            # cancela el cierre

    def _show_window(self) -> None:
        if self._window is not None:
            self._window.show()
            self._window.restore()

    def _start_tray(self) -> None:
        """Ícono junto al reloj con "Abrir" y "Salir". Si pystray no está, la X cierra normal."""
        try:
            import pystray
            from PIL import Image
        except ImportError:
            log.info("pystray no está instalado: sin ícono en la bandeja")
            return
        image = Image.open(Path(__file__).resolve().parent / "assets" / "icon.png")
        menu = pystray.Menu(
            pystray.MenuItem(lambda _i: t("tray.open"), lambda _i, _m: self._show_window(), default=True),
            pystray.MenuItem(lambda _i: t("tray.quit"), lambda _i, _m: self.quit()),
        )
        self._tray = pystray.Icon("HexPad", image, "HexPad", menu)
        self._tray.run_detached()


# ---------------------------------------------------------------- arranque
_mutex = None


def _single_instance() -> bool:
    global _mutex
    if sys.platform != "win32":
        return True
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CreateMutexW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    _mutex = kernel32.CreateMutexW(None, False, "Local\\HexPad.SingleInstance")
    err = ctypes.get_last_error()
    if not _mutex:                         # falló por otro motivo: no hay forma de saberlo, seguimos
        log.warning("No pude crear el mutex de instancia única (error %s)", err)
        return True
    return err != 183  # ERROR_ALREADY_EXISTS


def window_size(work_height: int | None) -> tuple[tuple[int, int], tuple[int, int]]:
    """Tamaño inicial y mínimo de la ventana, para que entre en pantallas chicas.

    En una portátil 1080p al 150 % el escritorio útil mide unos 690 px lógicos de alto: con el
    tamaño de siempre (860, mínimo 720) la ventana no entraba. La interfaz tiene scroll interno.
    """
    if not work_height:
        return (520, 860), (480, 720)
    height = max(420, min(860, work_height - 24))
    return (520, height), (480, min(720, height))


def _work_area_height() -> int | None:
    """Alto del escritorio útil (sin la barra de tareas) en píxeles lógicos, o None si no se sabe."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32")
        user32.SystemParametersInfoW.argtypes = (wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT)
        rc = wintypes.RECT()
        if not user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rc), 0):   # SPI_GETWORKAREA
            return None
        dpi = user32.GetDpiForSystem() if hasattr(user32, "GetDpiForSystem") else 96
        return round((rc.bottom - rc.top) * 96 / (dpi or 96))
    except (AttributeError, OSError):
        return None


def _release_single_instance() -> None:
    global _mutex
    if sys.platform == "win32" and _mutex:
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
        kernel32.CloseHandle(_mutex)
        _mutex = None


def _message(text: str, ask: bool = False) -> bool:
    """Cuadro de diálogo nativo (antes de que exista la ventana principal)."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32")
        user32.MessageBoxW.argtypes = (wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT)
        flags = 0x04 | 0x30 if ask else 0x40       # MB_YESNO|MB_ICONWARNING  /  MB_ICONINFORMATION
        return user32.MessageBoxW(None, text, "HexPad", flags) == 6
    print(text)
    return False


def _setup_logging(files: UserFiles) -> None:
    handlers: list[logging.Handler] = [RotatingFileHandler(files.log, maxBytes=512_000, backupCount=2, encoding="utf-8")]
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=handlers, force=True)


APP_ID = "DeezRespect.HexPad"   # el mismo que pone el instalador en el acceso directo


def _set_app_id() -> None:
    """Con el .exe instalado, Windows muestra "HexPad" (no "Python") en avisos y barra de tareas."""
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        import ctypes
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except (AttributeError, OSError):
            pass


def _self_test(api: Api, out: Path) -> None:
    """Lo corre la prueba automática del instalador (tools/smoke_test.py) dentro de un Windows real.

    Comprueba lo que los tests no pueden: que el .exe abra su ventana con WebView2, que la interfaz
    hable con Python, que el servicio ande con el joystick y el backend de verdad, y que la
    superposición se pueda crear. Escribe el resultado en `out` y cierra la app.
    """
    result: dict = {"version": __version__, "ok": False}

    def wait(cond, seconds: float) -> bool:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if cond():
                return True
            time.sleep(0.25)
        return False

    def js(code: str):
        try:
            return api._window.evaluate_js(code)
        except Exception as e:  # noqa: BLE001 — la ventana todavía está cargando: se vuelve a preguntar
            log.info("La interfaz todavía no contesta: %s", e)
            return None
    try:
        result["interfaz"] = wait(lambda: js("window.hexpadReady === true") is True, 90)
        result["estado"] = js("document.querySelector('#v-state').textContent")
        result["servicio"] = wait(lambda: api._service.status.running, 15)
        seq = api._service.status.seq
        result["ciclo"] = wait(lambda: api._service.status.seq > seq + 5, 10)
        api.toggle_overlay()
        time.sleep(2)
        result["superposición"] = api._overlay is not None and api._overlay.is_alive()
        api.close_overlay()
        result["guía"] = js("openGuide(); turnGuide(1); document.querySelectorAll('#guide-scene .gb path').length") == 28
        result["error"] = api._service.status.error
        result["ok"] = (all(result[k] for k in ("interfaz", "estado", "servicio", "ciclo", "superposición", "guía"))
                        and not result["error"])
    except Exception as e:  # noqa: BLE001 — cualquier falla tiene que quedar escrita en el resultado
        log.exception("Falló la autocomprobación")
        result["excepción"] = repr(e)
    finally:
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        api.quit()


def run_app(files: UserFiles | None = None, service_factory=Service, self_test: Path | None = None) -> int:
    from .winapi import enable_dpi_awareness
    enable_dpi_awareness()
    _set_app_id()
    files = (files or UserFiles()).ensure()
    _setup_logging(files)
    if not _single_instance():
        _message(t("err.running"))
        return 1

    while True:
        try:
            service = service_factory(files)
            break
        except (config_mod.ConfigError, LayoutError, OSError, ValueError) as e:
            log.error("Configuración inválida: %s", e)
            set_language("auto")
            if _message(t("err.config", err=e), ask=True):
                files.restore_defaults()
                continue
            return 2

    set_language(service.cfg.language)
    log.info("HexPad %s iniciado (datos en %s)", __version__, files.root)
    service.start()

    import webview
    api = Api(files, service)
    from .updates import UpdateChecker
    api.updates = UpdateChecker()
    if service.cfg.check_updates:
        api.updates.start()
    (width, height), min_size = window_size(_work_area_height())
    window = webview.create_window(
        "HexPad", url=str(UI_DIR / "index.html"), js_api=api, width=width, height=height, min_size=min_size,
        background_color="#0B1220", text_select=False)
    api._window = window
    if self_test is None:              # en el servidor de pruebas puede no haber barra de tareas
        api._start_tray()
    window.events.closing += api._on_closing
    # WinForms (Windows) solo acepta .ico como ícono de ventana; GTK/Qt usan .png.
    icon = Path(__file__).resolve().parent / "assets" / ("icon.ico" if sys.platform == "win32" else "icon.png")
    if self_test is not None:
        threading.Thread(target=_self_test, args=(api, self_test), name="hexpad-self-test", daemon=True).start()
    try:
        webview.start(http_server=True, private_mode=True, icon=str(icon))
    finally:
        api.close_overlay()
        if api._tray is not None:
            api._tray.stop()
        service.stop()
    return 0
