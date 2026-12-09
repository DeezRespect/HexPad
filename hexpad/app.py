"""Ventana principal: interfaz HTML/CSS en WebView2 (pywebview) + puente a Python.

La interfaz está en hexpad/ui/. Todo lo que muestra sale de dos llamadas:
config() (lo que cambia poco) y status() (lo que cambia en cada instante).
Las acciones (calibrar, ajustes, etc.) son métodos de Api.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
import time
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import DONATE_URL, REPO_URL, __version__
from . import config as config_mod
from .bindings import BUTTONS, Action
from .i18n import LANGUAGES, STRINGS, current, set_language, t
from .layout import LayoutError
from .paths import UserFiles
from .service import CALIBRATE, PADTEST, Service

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


def category(a: Action | None, special: bool) -> str:
    """Grupo de color en el dibujo: navegación, juego o sistema."""
    if special or a is None:
        return "system"
    if a.kind in ("snap", "jump"):
        return "nav"
    if a.kind == "key" and a.name in ("menu", "center_camera", "next_board", "prev_board"):
        return "system"
    return "game"


def open_path(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(path)  # noqa: S606
    else:
        subprocess.Popen(["xdg-open", str(path)])


class Api:
    """Métodos que la interfaz llama con window.pywebview.api.<nombre>()."""

    def __init__(self, files: UserFiles, service: Service):
        self._files = files
        self._service = service
        self._overlay = None
        self._window = None
        self._tray = None
        self._quitting = False
        self._notified = False

    # ---------- lectura ----------
    def config(self) -> dict:
        cfg = self._service.cfg
        mod = cfg.modifiers[0] if cfg.modifiers else None

        def describe(layer: str | None) -> dict:
            out = {}
            for b in BUTTONS:
                if b in cfg.modifiers:
                    out[b] = {"text": t("short.modifier"), "cat": "layer"}
                    continue
                own = cfg.bindings.get(f"{layer}+{b}") if layer else None
                a = own or cfg.bindings.get(b)
                compact = t(f"zone.{a.arg}") if a and a.kind == "jump" else short_label(a)
                out[b] = {"text": short_label(a), "compact": compact, "cat": category(a, False) if a else "none",
                          "inherited": bool(layer) and own is None}
            out["LSTICK"] = {"text": t("short.stick.left"), "cat": "nav", "inherited": bool(layer)}
            out["RSTICK"] = {"text": t("short.stick.right"), "cat": "nav", "inherited": bool(layer)}
            return out

        c = cfg.cursor
        return {
            "version": __version__, "repo_url": REPO_URL, "donate_url": DONATE_URL,
            "lang": current(), "languages": LANGUAGES, "strings": STRINGS[current()],
            "settings": {
                "speed": c.max_speed, "curve": c.curve, "deadzone": c.deadzone,
                "rumble": cfg.rumble, "focus": cfg.only_when_focused, "mouse_mode": c.mode, "theme": cfg.theme,
                "tray": cfg.close_to_tray,
            },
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
        if st.mode == CALIBRATE:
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
            state = "active"
        return {
            "running": st.running, "mode": st.mode, "state": state,
            "pad_name": st.pad_name, "family": controller_family(st.pad_name),
            "game": "none" if st.game_rect is None else ("focused" if st.game_focused else "background"),
            "need_admin": st.input_blocked and not is_admin(),
            "error": st.error if not st.input_blocked else None,
            "cal": {"prompt": st.cal_prompt, "optional": st.cal_optional, "n": st.cal_progress[0],
                    "total": st.cal_progress[1], "last": st.cal_last},
            "pad": None if p is None else {
                "buttons": sorted(p.buttons), "left": list(p.left), "right": list(p.right), "lt": p.lt, "rt": p.rt},
            "overlay": self._overlay is not None and self._overlay.is_alive(),
        }

    # ---------- acciones ----------
    def calibrate(self) -> None:
        """Empieza la calibración y abre la guía visual encima del juego (mouse o joystick)."""
        self.close_overlay()
        self._service.send("calibrate")
        from .overlay import Overlay
        from .winapi import make_backend
        rect = self._service.status.game_rect or make_backend().screen_rect()
        self._cal_seen = False
        self._cal_started = time.monotonic()
        self._overlay = Overlay(self._service.layout, rect, "", render_fn=lambda: self._cal_render(rect),
                                on_input=self._cal_input)
        self._overlay.start()

    def _cal_render(self, rect):
        """Para la superposición: (versión, imagen) del paso actual, o None para cerrarla."""
        from .calibrate import target_slot
        from .overlay import render_calibration
        st = self._service.status
        if st.mode != CALIBRATE:
            if self._cal_seen or time.monotonic() - self._cal_started > 3:
                return None                       # terminó o se canceló: cerrar
            return "waiting", _blank(rect)        # el servicio todavía está cambiando de modo
        self._cal_seen = True
        L = FAMILY_LABELS[controller_family(st.pad_name)]
        texts = {"title": t("cal.title"), "optional": t("cal.optional"), "here": t("cal.here"),
                 "help": t("cal.help_overlay", a=L["A"], b=L["B"], start=L["START"])}
        step = {"key": st.cal_key, "target": target_slot(st.cal_key, self._service.layout),
                "points": list(st.cal_points), "n": st.cal_progress[0], "total": st.cal_progress[1],
                "prompt": st.cal_prompt, "optional": st.cal_optional}
        version = (st.cal_key, st.cal_points, current())
        return version, render_calibration(self._service.layout, rect.width, rect.height, step, texts)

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
        from .winapi import make_backend
        rect = self._service.status.game_rect or make_backend().screen_rect()
        self._overlay = Overlay(self._service.layout, rect, t("overlay.hint"))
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
                            "theme": ("general", "theme"), "tray": ("general", "close_to_tray")}[name]
        text = self._files.config.read_text(encoding="utf-8")
        self._files.config.write_text(config_mod.set_value(text, section, key, value), encoding="utf-8")
        if name == "language":
            set_language(value)
        self._reload_now()

    def _reload_now(self) -> None:
        """Recarga ya en este hilo (para que config() devuelva lo nuevo) y avisa al servicio."""
        self._service.cfg, self._service.layout = self._service.load()
        set_language(self._service.cfg.language)
        self._service.send("reload")

    def restore_defaults(self) -> None:
        self._files.restore_defaults()
        self._reload_now()

    def detect_window(self) -> dict:
        """Lo llama la interfaz después de la cuenta regresiva: toma la ventana que está al frente."""
        from .winapi import foreground_window
        info = foreground_window()
        if info is None or not info.process:
            return {"ok": False}
        procs = list(dict.fromkeys([*self._service.cfg.window_processes, info.process]))
        text = self._files.config.read_text(encoding="utf-8")
        self._files.config.write_text(config_mod.set_value(text, "general", "window_processes", procs),
                                      encoding="utf-8")
        log.info("Ventana del juego elegida: %s (%s)", info.process, info.title)
        self._reload_now()
        return {"ok": True, "process": info.process}

    def restart_admin(self) -> bool:
        from .winapi import relaunch_as_admin
        _release_single_instance()
        if relaunch_as_admin():
            self.quit()
            return True
        _single_instance()
        return False

    def open_folder(self) -> None:
        open_path(self._files.root)

    def open_url(self, which: str) -> None:
        url = {"repo": REPO_URL, "donate": DONATE_URL}.get(which)
        if url:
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
    kernel32 = ctypes.windll.kernel32
    _mutex = kernel32.CreateMutexW(None, False, "Local\\HexPad.SingleInstance")
    return kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def _release_single_instance() -> None:
    global _mutex
    if sys.platform == "win32" and _mutex:
        import ctypes
        ctypes.windll.kernel32.CloseHandle(_mutex)
        _mutex = None


def _message(text: str, ask: bool = False) -> bool:
    """Cuadro de diálogo nativo (antes de que exista la ventana principal)."""
    if sys.platform == "win32":
        import ctypes
        flags = 0x04 | 0x30 if ask else 0x40       # MB_YESNO|MB_ICONWARNING  /  MB_ICONINFORMATION
        return ctypes.windll.user32.MessageBoxW(None, text, "HexPad", flags) == 6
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


def run_app(files: UserFiles | None = None, service_factory=Service) -> int:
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
    window = webview.create_window(
        "HexPad", url=str(UI_DIR / "index.html"), js_api=api, width=520, height=860, min_size=(480, 720),
        background_color="#0B1220", text_select=False)
    api._window = window
    api._start_tray()
    window.events.closing += api._on_closing
    # WinForms (Windows) solo acepta .ico como ícono de ventana; GTK/Qt usan .png.
    icon = Path(__file__).resolve().parent / "assets" / ("icon.ico" if sys.platform == "win32" else "icon.png")
    try:
        webview.start(http_server=True, private_mode=True, icon=str(icon))
    finally:
        api.close_overlay()
        if api._tray is not None:
            api._tray.stop()
        service.stop()
    return 0
