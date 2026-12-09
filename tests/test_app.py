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
def wait(pred, timeout=2.0):
    end = time.time() + timeout
    while time.time() < end:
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
