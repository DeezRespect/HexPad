import time
import tomllib

import pytest

from hexpad.calibrate import STEPS, Calibration
from hexpad.config import from_dict, load, set_value
from hexpad.gamepad_fake import FakePad
from hexpad.gamepad_state import PadState
from hexpad.layout import Layout
from hexpad.paths import UserFiles
from hexpad.service import CALIBRATE, PADTEST, PLAY, Service
from hexpad.winapi import FakeBackend


@pytest.fixture
def files(tmp_path):
    return UserFiles(tmp_path).ensure()


def st(*buttons):
    return PadState(frozenset(buttons), (0.0, 0.0), (0.0, 0.0), 0.0, 0.0)


# ---------- archivos del usuario ----------
def test_user_files_created_and_restored(files):
    assert files.config.exists() and files.layout.exists()
    files.config.write_text("roto = [", encoding="utf-8")
    files.restore_defaults("config")
    assert load(files.config).bindings
    assert files.config.with_suffix(".toml.bak").read_text(encoding="utf-8") == "roto = ["


# ---------- edición de config sin perder comentarios ----------
def test_set_value_keeps_comments(files):
    text = files.config.read_text(encoding="utf-8")
    out = set_value(text, "cursor", "max_speed", 3100.0)
    assert "max_speed = 3100                # px/s" in out
    assert out.count("\n") == text.count("\n")
    cfg = from_dict(tomllib.loads(set_value(out, "general", "rumble", False)))
    assert cfg.cursor.max_speed == 3100 and cfg.rumble is False


def test_set_value_adds_missing_key():
    out = set_value('[general]\nrumble = true\n\n[cursor]\ncurve = 2\n', "general", "language", "en")
    assert tomllib.loads(out)["general"] == {"rumble": True, "language": "en"}


# ---------- calibración ----------
def test_calibration_full_run(files, cfg_default=None):
    cfg = load(files.config)
    be = FakeBackend()
    with open(files.layout, "rb") as f:
        cal = Calibration(cfg, be, tomllib.load(f))
    t, events = 0.0, []
    for i, step in enumerate(STEPS):
        be.cursor = (100 + i * 40, 200 + i * 20)
        cal.cursor._pos = None                  # el "usuario" movió el cursor
        button = "B" if step.optional and i % 2 else "A"
        for b in (button, None):
            t += 0.01
            ev = cal.feed(st(b) if b else st(), t, 0.01)
            if ev:
                events.append(ev)
    assert events[-1] == "done"
    cal.save(files.layout)
    new = Layout.load(files.layout)
    assert len(new.zone("board")) == 28 and len(new.zone("items")) == 10
    first = new.zone("board")[0]
    assert first.x == pytest.approx(100 / 1920 * 100, abs=0.06)


def test_calibration_back_and_cancel(files):
    cfg = load(files.config)
    with open(files.layout, "rb") as f:
        cal = Calibration(cfg, FakeBackend(), tomllib.load(f))
    assert cal.feed(st("A"), 0.01, 0.01) == "captured"
    cal.feed(st(), 0.02, 0.01)
    assert cal.feed(st("B"), 0.03, 0.01) == "back" and cal.index == 0
    cal.feed(st(), 0.04, 0.01)
    assert cal.feed(st("START"), 0.05, 0.01) == "cancelled"


# ---------- servicio en segundo plano ----------
def wait(pred, timeout=20.0):
    """Vuelve apenas se cumple. El límite es alto porque una máquina de CI cargada puede frenarse varios segundos."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.01)
    return False


def test_service_lifecycle(files):
    pad, be = FakePad(), FakeBackend()
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=lambda: be)
    svc.start()
    try:
        assert wait(lambda: svc.status.running and svc.status.pad_name == "Fake")
        assert svc.status.game_focused and svc.status.mode == PLAY

        pad.set({"X"})
        assert wait(lambda: ("key", "d", True) in be.log)
        pad.set(set())
        assert wait(lambda: ("key", "d", False) in be.log)

        svc.send("pause")
        assert wait(lambda: svc.status.paused)
        svc.send("pause")
        assert wait(lambda: not svc.status.paused)

        svc.send("padtest")
        assert wait(lambda: svc.status.mode == PADTEST)
        n = len(be.log)
        pad.set({"Y"})
        time.sleep(0.05)
        assert ("key", "f", True) not in be.log[n:]
        pad.set(set())

        svc.send("calibrate")
        assert wait(lambda: svc.status.mode == CALIBRATE and svc.status.cal_progress[0] == 1)
        pad.set({"START"})
        assert wait(lambda: svc.status.mode == PLAY and svc.status.cal_last == "cancelled")
        pad.set(set())

        files.config.write_text(set_value(files.config.read_text(encoding="utf-8"), "keys", "reroll", "t"),
                                encoding="utf-8")
        svc.send("reload")
        time.sleep(0.05)
        pad.set({"X"})
        assert wait(lambda: ("key", "t", True) in be.log)
    finally:
        svc.stop()
    assert not svc._thread.is_alive()
    assert be.log[-1] == ("key", "t", False)      # al salir suelta todo


# ---------- detección de la ventana del juego ----------
def test_window_match_prefers_process_and_ignores_browsers():
    from hexpad.window_match import WindowInfo, WindowMatch
    m = WindowMatch(("Teamfight Tactics",), ("TFT-Win64-Shipping.exe",))
    browser = WindowInfo(1, "Teamfight Tactics - Wikipedia", "chrome.exe", 1900, 1000)
    by_title = WindowInfo(2, "Teamfight Tactics", "Unknown.exe", 1280, 720)
    by_proc = WindowInfo(3, "", "tft-win64-shipping.exe", 1920, 1080)
    assert m.score(browser) == 0
    assert m.pick([browser, by_title]) is by_title
    assert m.pick([browser, by_title, by_proc]) is by_proc
    assert m.pick([browser]) is None
    assert WindowMatch().pick([WindowInfo(4, "Teamfight Tactics", "x.exe", 800, 600)]).hwnd == 4


def test_set_value_lists():
    out = set_value('[general]\nwindow_processes = []           # comentario\n', "general",
                    "window_processes", ["A.exe", 'B "c".exe'])
    assert tomllib.loads(out)["general"]["window_processes"] == ["A.exe", 'B "c".exe']
    assert "# comentario" in out
    cfg = from_dict(tomllib.loads(out))
    assert cfg.window.processes == ("A.exe", 'B "c".exe')


# ---------- puente con la interfaz ----------
def test_api_config_and_status_are_json(files):
    import json

    from hexpad.app import Api
    pad, be = FakePad(), FakeBackend()
    pad.name = "DualSense Wireless Controller"
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=lambda: be)
    svc.start()
    try:
        assert wait(lambda: svc.status.running)
        api = Api(files, svc)
        cfg = json.loads(json.dumps(api.config()))
        assert cfg["diagram"]["base"]["A"]["text"] and cfg["modifier"] == "LB"
        assert cfg["diagram"]["base"]["LB"]["cat"] == "layer"
        assert cfg["diagram"]["layer"]["DPAD_UP"]["cat"] == "nav"
        pad.set({"A"})
        assert wait(lambda: api.status()["pad"] and "A" in api.status()["pad"]["buttons"])
        st = json.loads(json.dumps(api.status()))
        assert st["family"] == "ps" and st["game"] == "focused" and st["state"] == "active"
        api.set_setting("speed", 3000)
        api.set_setting("language", "en")
        assert api.config()["settings"]["speed"] == 3000 and api.config()["lang"] == "en"
        api.set_setting("language", "es")
        api.set_setting("theme", "arcane")
        assert api.config()["settings"]["theme"] == "arcane"

        from hexpad.updates import UpdateChecker
        assert st["update"] is None                                  # sin chequeo armado, sin cartel
        api.updates = UpdateChecker(fetch=lambda u: {"tag_name": "v99.0.0", "assets": [{"name": "x.exe"}]})
        api.set_setting("updates", False)
        api.set_setting("updates", True)                             # activarlo busca en el momento
        assert api.updates.done.wait(2) and api.status()["update"]["version"] == "99.0.0"
        api.set_setting("updates", False)
        assert api.status()["update"] is None and api.config()["settings"]["updates"] is False
    finally:
        svc.stop()


def test_overlay_render():
    from hexpad.layout import Layout
    from hexpad.overlay import premultiplied_bgra, render_overlay
    layout = Layout.load(files_defaults() / "layout.toml")
    img = render_overlay(layout, 1280, 720, "hint")
    assert img.size == (1280, 720) and img.getbbox() is not None
    data = premultiplied_bgra(img)
    assert len(data) == 1280 * 720 * 4


def files_defaults():
    from pathlib import Path
    return Path(__file__).resolve().parent.parent / "hexpad" / "defaults"


# ---------- calibración con el mouse ----------
def test_mouse_calibration_through_service(files):
    from hexpad.calibrate import STEPS, target_slot
    pad, be = FakePad(), FakeBackend()
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=lambda: be)
    svc.start()
    try:
        assert wait(lambda: svc.status.running)
        assert target_slot("board0_first", svc.layout) is not None
        assert target_slot("items_last", svc.layout) is not None
        svc.send("calibrate")
        assert wait(lambda: svc.status.mode == CALIBRATE)
        svc.send(("cal_click", 100, 200))
        assert wait(lambda: svc.status.cal_progress[0] == 2 and len(svc.status.cal_points) == 1)
        svc.send(("cal_skip", 0, 0))                     # paso obligatorio: vuelve atrás
        assert wait(lambda: svc.status.cal_progress[0] == 1 and not svc.status.cal_points)
        for i in range(len(STEPS)):
            svc.send(("cal_click", 50 + i * 30, 100 + i * 20))
        assert wait(lambda: svc.status.mode == PLAY and svc.status.cal_last == "done")
        assert len(svc.layout.zone("items")) == 10 and len(svc.layout.zone("players")) == 8
    finally:
        svc.stop()


def test_calibration_overlay_render(files):
    from hexpad.overlay import render_calibration
    layout = Layout.load(files.layout)
    step = {"key": "bench_first", "target": (22.0, 73.0), "points": [("board0_first", 30.0, 42.0)],
            "n": 9, "total": 16, "prompt": "Banco: casilla de más a la izquierda", "optional": True}
    img = render_calibration(layout, 1280, 720, step, {"title": "Calibración", "help": "ayuda", "optional": "opc", "here": "acá"})
    assert img.size == (1280, 720)
    assert img.getchannel("A").getextrema()[0] > 0      # todo el velo recibe clics


# ---------- entrada bloqueada por Windows ----------
class BlockingBackend(FakeBackend):
    """Como Windows con la pantalla bloqueada, un aviso de UAC o el juego como admin."""

    def __init__(self):
        super().__init__()
        self.blocked = False

    def _check(self):
        from hexpad.winapi import InputBlocked
        if self.blocked:
            raise InputBlocked("bloqueado")

    def key(self, name, down):
        self._check()
        super().key(name, down)

    def mouse(self, button, down):
        self._check()
        super().mouse(button, down)


def ticks_pass(svc, n=20):
    start = svc.status.seq
    return wait(lambda: svc.status.seq >= start + n)


def test_input_blocked_activates_persists_and_recovers(files):
    from hexpad.app import Api
    pad, be = FakePad(), BlockingBackend()
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=lambda: be)
    svc.start()
    try:
        api = Api(files, svc)
        assert wait(lambda: svc.status.running)
        assert not svc.status.input_blocked and api.status()["state"] == "active"

        # se activa ante un error
        be.blocked = True
        pad.set({"X"})
        assert wait(lambda: svc.status.input_blocked)
        assert api.status()["state"] in ("blocked", "anticheat")
        pad.set(set())

        # sigue mientras el problema continúa, aunque se vuelva a intentar
        pad.set({"Y"})
        assert ticks_pass(svc)
        pad.set(set())
        assert ticks_pass(svc)
        assert svc.status.input_blocked

        # Windows vuelve a aceptar, pero sin ninguna entrada no hay prueba: no se limpia por tiempo
        be.blocked = False
        assert ticks_pass(svc, 40)
        assert svc.status.input_blocked

        # la primera entrada aceptada lo recupera y la interfaz vuelve a "activo"
        pad.set({"X"})
        assert wait(lambda: not svc.status.input_blocked)
        assert ("key", "d", True) in be.log
        assert api.status()["state"] == "active"
        pad.set(set())

        # y puede volver a bloquearse
        be.blocked = True
        pad.set({"Y"})
        assert wait(lambda: svc.status.input_blocked)
        pad.set(set())
    finally:
        be.blocked = False
        svc.stop()


def test_input_blocked_recovers_when_lock_screen_ends(files):
    """Botón apretado, se bloquea la pantalla (se pierde el foco y soltar falla) y después se desbloquea."""
    pad, be = FakePad(), BlockingBackend()
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=lambda: be)
    svc.start()
    try:
        assert wait(lambda: svc.status.running)
        pad.set({"X"})
        assert wait(lambda: ("key", "d", True) in be.log)

        be.blocked, be.focused = True, False        # pantalla bloqueada: no se puede soltar la tecla
        assert wait(lambda: svc.status.input_blocked)
        assert ("key", "d", False) not in be.log
        assert ticks_pass(svc)
        assert svc.status.input_blocked

        be.blocked = False                          # se desbloquea: la tecla se suelta y se recupera
        assert wait(lambda: ("key", "d", False) in be.log)
        assert wait(lambda: not svc.status.input_blocked)
        pad.set(set())
    finally:
        be.blocked = False
        svc.stop()


# ---------- superposición de calibración: solo dibuja si cambió ----------
def test_overlay_draws_only_when_version_changes():
    from hexpad.cursor import Rect
    from hexpad.overlay import _CLOSE, Overlay
    draws, state = [], {"version": 1, "close": False}

    def render_fn():
        if state["close"]:
            return None
        v = state["version"]
        return v, lambda: draws.append(v) or f"imagen {v}"

    ov = Overlay(None, Rect(0, 0, 100, 100), "", render_fn=render_fn, on_input=lambda *a: None)
    assert ov._next_frame() == "imagen 1"
    for _ in range(20):                          # 20 ciclos sin cambios: ninguna imagen nueva
        assert ov._next_frame() is None
    assert draws == [1]
    state["version"] = 2
    assert ov._next_frame() == "imagen 2" and draws == [1, 2]
    assert ov._next_frame() is None
    state["close"] = True
    assert ov._next_frame() is _CLOSE


def test_calibration_render_is_lazy_and_versioned(files, monkeypatch):
    import hexpad.overlay as overlay_mod
    from hexpad.app import Api
    from hexpad.cursor import Rect
    calls = []
    real = overlay_mod.render_calibration
    monkeypatch.setattr(overlay_mod, "render_calibration", lambda *a, **k: calls.append(1) or real(*a, **k))

    pad, be = FakePad(), FakeBackend()
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=lambda: be)
    svc.start()
    try:
        assert wait(lambda: svc.status.running)
        api = Api(files, svc)
        api._cal_seen, api._cal_started = False, time.monotonic()
        rect = Rect(0, 0, 640, 360)
        svc.send("calibrate")
        assert wait(lambda: svc.status.mode == CALIBRATE)

        v1, draw1 = api._cal_render(rect)
        v1b, _ = api._cal_render(rect)
        assert v1 == v1b and calls == []          # pedir la versión no dibuja nada
        img = draw1()
        assert img.size == (640, 360) and len(calls) == 1

        svc.send(("cal_click", 100, 200))         # marcar una casilla cambia la versión
        assert wait(lambda: svc.status.cal_progress[0] == 2)
        v2, _ = api._cal_render(rect)
        assert v2 != v1

        pad.name = "DualSense Wireless Controller"   # otro control: cambian las etiquetas de la ayuda
        assert wait(lambda: svc.status.pad_name == pad.name)
        v3, _ = api._cal_render(rect)
        assert v3 != v2

        svc.send(("cal_cancel", 0, 0))
        assert wait(lambda: svc.status.mode == PLAY)
        assert api._cal_render(rect) is None      # terminó: la superposición se cierra
    finally:
        svc.stop()


# ---------- ajuste de arrastre y diagnóstico ----------
def test_drag_setting_saved_and_reloaded(files):
    from hexpad.app import Api
    pad, be = FakePad(), FakeBackend()
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=lambda: be)
    svc.start()
    try:
        api = Api(files, svc)
        assert api.config()["settings"]["drag"] is False
        api.set_setting("drag", True)
        assert "drag_toggle = true" in files.config.read_text(encoding="utf-8")
        assert svc.cfg.drag_toggle is True and api.config()["settings"]["drag"] is True
    finally:
        svc.stop()


def test_drag_setting_added_to_old_config_without_the_key(files):
    from hexpad.app import Api
    text = files.config.read_text(encoding="utf-8")
    files.config.write_text("\n".join(l for l in text.splitlines() if not l.startswith("drag_toggle")),
                            encoding="utf-8")                     # config de la 1.0.0
    pad, be = FakePad(), FakeBackend()
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=lambda: be)
    svc.start()
    try:
        api = Api(files, svc)
        assert svc.cfg.drag_toggle is False
        api.set_setting("drag", True)
        assert svc.cfg.drag_toggle is True
    finally:
        svc.stop()


def test_diagnostics_has_what_a_bug_report_needs(files):
    from hexpad import __version__
    from hexpad.app import Api
    pad, be = FakePad(), FakeBackend()
    pad.name = "DualSense Wireless Controller"
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=lambda: be)
    svc.start()
    try:
        api = Api(files, svc)
        assert wait(lambda: svc.status.pad_name == pad.name and svc.status.game_rect is not None)
        text = api.diagnostics()
        for expected in (__version__, "DualSense Wireless Controller (ps)", "Game window: 1920x1080",
                         "Mouse mode:", "drag_toggle=False", "[players]"):
            assert expected in text, expected
    finally:
        svc.stop()


# ---------- capas: pista en pantalla y estado ----------
class FakeHint:
    def __init__(self, layer, layout, rect, text, still_open):
        self.layer, self.layout, self.text, self.still_open = layer, layout, text, still_open
        self.closed = False

    def close(self):
        self.closed = True


def test_layer_hint_and_status(files):
    from hexpad.app import Api
    hints = []
    pad, be = FakePad(), FakeBackend()
    pad.name = "DualSense Wireless Controller"
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=lambda: be,
                  hint_factory=lambda *a: hints.append(FakeHint(*a)) or hints[-1])
    svc.start()
    try:
        api = Api(files, svc)
        assert wait(lambda: svc.status.running and svc.status.pad_name == pad.name)
        pad.set({"LB", "A"})
        assert wait(lambda: svc.status.layer == "augments")
        pad.set(set())
        assert api.status()["state"] == "layer_augments"
        assert len(hints) == 1 and hints[0].layer == "augments"
        assert hints[0].text.startswith("Mejoras · ✕") or hints[0].text.startswith("Augments · ✕")
        assert {s.name for s in hints[0].layout.slots} >= {"card1", "reroll1", "hide"}
        assert hints[0].still_open()

        pad.set({"B"})                                              # salir: la pista se cierra
        assert wait(lambda: svc.status.layer == "game")
        pad.set(set())
        assert wait(lambda: hints[0].closed) and not hints[0].still_open()
        assert api.status()["state"] == "active"
    finally:
        svc.stop()


def test_calibration_closes_an_open_layer(files):
    hints = []
    pad, be = FakePad(), FakeBackend()
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=lambda: be,
                  hint_factory=lambda *a: hints.append(FakeHint(*a)) or hints[-1])
    svc.start()
    try:
        assert wait(lambda: svc.status.running)
        pad.set({"LB", "START"})
        assert wait(lambda: svc.status.layer == "menu")
        pad.set(set())
        svc.send("calibrate")
        assert wait(lambda: svc.status.mode == CALIBRATE and svc.status.layer == "game")
        assert wait(lambda: hints[0].closed)
    finally:
        svc.stop()


def test_layer_hint_hides_while_the_game_is_not_focused(files):
    hints = []
    pad, be = FakePad(), FakeBackend()
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=lambda: be,
                  hint_factory=lambda *a: hints.append(FakeHint(*a)) or hints[-1])
    svc.start()
    try:
        assert wait(lambda: svc.status.running)
        pad.set({"LB", "START"})
        assert wait(lambda: len(hints) == 1)
        pad.set(set())
        assert " Y " in hints[0].text and " X " in hints[0].text      # muestra los atajos de aceptar y cancelar
        be.focused = False                                          # otra ventana al frente: sin cartel
        assert wait(lambda: hints[0].closed)
        assert svc.status.layer == "menu"
        be.focused = True                                           # vuelve: el cartel también
        assert wait(lambda: len(hints) == 2 and not hints[1].closed)
    finally:
        svc.stop()


# ---------- arreglos de la revisión: servicio ----------
class CursorBlockedBackend(FakeBackend):
    """Todos los modos de mover el cursor fallan (los clics sí andan)."""

    def __init__(self):
        super().__init__()
        self.blocked = True

    def _check(self):
        if self.blocked:
            raise OSError("bloqueado")

    def set_cursor(self, x, y):
        self._check()
        super().set_cursor(x, y)

    def move_to(self, x, y):
        self._check()
        super().move_to(x, y)

    def move_by(self, dx, dy):
        self._check()
        super().move_by(dx, dy)


def test_ui_shows_blocked_when_only_the_cursor_is_blocked(files):
    from hexpad.app import Api
    pad, be = FakePad(), CursorBlockedBackend()
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=lambda: be)
    svc.start()
    try:
        api = Api(files, svc)
        assert wait(lambda: svc.status.running)
        pad.set(set(), left=(1.0, 0.0))                             # solo mover el stick
        assert wait(lambda: svc.status.input_blocked)
        assert api.status()["state"] in ("blocked", "anticheat")
        be.blocked = False
        assert wait(lambda: not svc.status.input_blocked)            # se recupera al volver a moverse
        pad.set(set())
    finally:
        be.blocked = False
        svc.stop()


def test_focus_is_asked_once_per_tick(files):
    pad, be = FakePad(), FakeBackend()
    calls = [0]
    real = be.game_focused

    def counting(match):
        calls[0] += 1
        return real(match)

    be.game_focused = counting
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=lambda: be)
    svc.start()
    try:
        assert wait(lambda: svc.status.running)
        start_calls, start_seq = calls[0], svc.status.seq
        assert ticks_pass(svc, 100)
        ticks = svc.status.seq - start_seq
        assert calls[0] - start_calls <= ticks * 1.1                 # antes eran dos por ciclo
    finally:
        svc.stop()


# ---------- segunda revisión: servicio y ventana ----------
class KeyBlocking(FakeBackend):
    def __init__(self):
        super().__init__()
        self.blocked = False
        self.closed = False

    def key(self, name, down):
        if self.blocked:
            raise OSError("bloqueado")
        super().key(name, down)

    def close(self):
        self.closed = True


def test_commands_survive_a_rejected_release(files):
    pad, be = FakePad(), KeyBlocking()
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=lambda: be)
    svc.start()
    try:
        assert wait(lambda: svc.status.running)
        pad.set({"X"})                                              # tecla apretada
        assert wait(lambda: ("key", "d", True) in be.log)
        be.blocked = True
        for cmd in ("pause", "pause", "calibrate", "play", "padtest", "play", "reload"):   # todos sueltan teclas
            svc.send(cmd)
            assert ticks_pass(svc, 5)
            assert svc.status.running, cmd                          # el servicio sigue vivo
        assert svc.status.input_blocked
    finally:
        svc.stop()
    assert be.closed                                                # y cerró el backend aunque soltar fallara


def test_window_fits_small_screens():
    from hexpad.app import window_size
    assert window_size(None) == ((520, 860), (480, 720))
    assert window_size(1040) == ((520, 860), (480, 720))           # monitor 1080p al 100 %
    (w, h), (mw, mh) = window_size(696)                            # 1080p al 150 % con barra de tareas
    assert h <= 696 - 24 and mh <= h
    (w, h), (mw, mh) = window_size(300)                            # absurdo: no baja de 420
    assert h == 420 and mh == 420


# ---------- 1.2.1: revisión de código ----------
def test_calibration_rejects_points_outside_the_game(files):
    """A1: un punto en otro monitor (-74 %) no se guarda ni avanza el paso."""
    from hexpad.calibrate import Calibration
    with open(files.layout, "rb") as f:
        cal = Calibration(load(files.config), FakeBackend(), tomllib.load(f))
    assert cal.capture(-74.0, 50.0) == "outside" and cal.index == 0 and not cal.points
    assert cal.capture(50.0, 120.0) == "outside"
    assert cal.capture(10.0, 20.0) == "captured" and cal.index == 1


def test_mouse_click_outside_the_game_during_calibration_keeps_the_service_alive(files):
    pad, be = FakePad(), FakeBackend()
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=lambda: be)
    svc.start()
    try:
        assert wait(lambda: svc.status.running)
        before = files.layout.read_text(encoding="utf-8")
        svc.send("calibrate")
        assert wait(lambda: svc.status.mode == CALIBRATE)
        svc.send(("cal_click", -1400, 200))                     # otro monitor, a la izquierda
        assert wait(lambda: svc.status.cal_last == "outside")
        assert svc.status.cal_progress[0] == 1 and svc.status.running
        assert files.layout.read_text(encoding="utf-8") == before
    finally:
        svc.stop()


def test_failed_calibration_save_keeps_the_old_layout(files, monkeypatch):
    """M3: si guardar falla, queda el layout anterior y el servicio sigue andando."""
    import hexpad.calibrate as calmod
    monkeypatch.setattr(calmod, "build_toml", lambda pts, old: "[board]\nrows = 5\n")   # algo inválido
    pad, be = FakePad(), FakeBackend()
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=lambda: be)
    svc.start()
    try:
        assert wait(lambda: svc.status.running)
        before = files.layout.read_text(encoding="utf-8")
        svc.send("calibrate")
        assert wait(lambda: svc.status.mode == CALIBRATE)
        for i in range(len(STEPS)):
            svc.send(("cal_click", 50 + i * 30, 100 + i * 20))
        assert wait(lambda: svc.status.mode == PLAY and svc.status.cal_last == "failed")
        assert svc.status.running and files.layout.read_text(encoding="utf-8") == before
    finally:
        svc.stop()


def test_service_restarts_after_a_crash_and_stops_after_too_many(files):
    """A3: un error inesperado no deja el joystick muerto; si se repite, queda detenido y se puede reiniciar."""
    calls = {"n": 0}

    def flaky_pad(*_):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("se desconectó raro")
        return FakePad()
    svc = Service(files, pad_factory=flaky_pad, backend_factory=FakeBackend)
    svc.RESTART_DELAY = 0.01
    svc.start()
    try:
        assert wait(lambda: svc.status.running and calls["n"] == 2)          # se recuperó solo
    finally:
        svc.stop()

    def broken(*_):
        raise RuntimeError("siempre falla")
    svc = Service(files, pad_factory=broken, backend_factory=FakeBackend)
    svc.RESTART_DELAY = 0.01
    svc.start()
    assert wait(lambda: not svc._thread.is_alive())                         # 3 caídas: queda detenido
    assert not svc.status.running and svc.status.error
    from hexpad.app import Api
    api = Api(files, svc)
    assert api.status()["state"] == "stopped"
    svc._pad_factory = lambda *_: FakePad()
    assert api.restart_service() is True
    try:
        assert wait(lambda: svc.status.running)
        assert api.status()["state"] != "stopped"
    finally:
        svc.stop()


# ---------- 1.2.1: segunda pasada ----------
def test_broken_config_does_not_stop_the_service_when_saving_the_mouse_mode(files):
    class NoSetCursor(FakeBackend):
        def set_cursor(self, x, y):
            raise OSError("bloqueado")
    pad = FakePad()
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=NoSetCursor)
    svc.start()
    try:
        assert wait(lambda: svc.status.running)
        broken = files.config.read_text(encoding="utf-8") + "\nroto = ["
        files.config.write_text(broken, encoding="utf-8")
        seq = svc.status.seq
        pad.set(set(), (0.9, 0))
        assert wait(lambda: svc.status.seq > seq + 40)
        assert svc.status.running and svc.status.error is None
        assert files.config.read_text(encoding="utf-8") == broken       # no se tocó
    finally:
        svc.stop()


def test_extra_click_on_the_last_point_still_finishes_the_calibration(files):
    class NoPad(FakePad):            # sin joystick el ciclo es de 100 ms: entran dos clics juntos
        name = None

        def poll(self):
            return None
    svc = Service(files, pad_factory=lambda *_: NoPad(), backend_factory=FakeBackend)
    svc.start()
    try:
        assert wait(lambda: svc.status.running)
        svc.send("calibrate")
        assert wait(lambda: svc.status.mode == CALIBRATE)
        for i in range(len(STEPS) + 1):
            svc.send(("cal_click", 50 + i * 30, 100 + i * 20))
        assert wait(lambda: svc.status.mode == PLAY and svc.status.cal_last == "done")
    finally:
        svc.stop()


@pytest.mark.parametrize("paused", [True, False])
def test_calibrating_keeps_the_pause_state(files, paused):
    text = files.config.read_text(encoding="utf-8")
    start = "false" if paused else "true"                # arranca al revés de como va a quedar
    files.config.write_text(text.replace("start_paused = false", f"start_paused = {start}"), encoding="utf-8")
    svc = Service(files, pad_factory=lambda *_: FakePad(), backend_factory=FakeBackend)
    svc.start()
    try:
        assert wait(lambda: svc.status.running)
        svc.send("pause")
        assert wait(lambda: svc.status.paused is paused)
        svc.send("calibrate")
        assert wait(lambda: svc.status.mode == CALIBRATE)
        for i in range(len(STEPS)):
            svc.send(("cal_click", 50 + i * 30, 100 + i * 20))
        assert wait(lambda: svc.status.cal_last == "done" and svc.status.mode == PLAY)
        ticks_pass(svc)
        assert svc.status.paused is paused
    finally:
        svc.stop()


def test_layout_saved_with_bom_loads(files):
    files.layout.write_text(files.layout.read_text(encoding="utf-8"), encoding="utf-8-sig")
    assert Layout.load(files.layout).zone("bench")


def test_commands_sent_while_stopped_do_not_run_after_restarting(files):
    broken = {"v": True}

    def pad(*_):
        if broken["v"]:
            raise RuntimeError("falla")
        return FakePad()
    svc = Service(files, pad_factory=pad, backend_factory=FakeBackend)
    svc.RESTART_DELAY = 0.01
    svc.start()
    assert wait(lambda: not svc._thread.is_alive())
    svc.send("calibrate")
    broken["v"] = False
    assert svc.restart()
    try:
        assert wait(lambda: svc.status.running)
        ticks_pass(svc)
        assert svc.status.mode == PLAY
    finally:
        svc.stop()
