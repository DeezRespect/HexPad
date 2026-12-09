from pathlib import Path

import pytest

from hexpad.bindings import Action, BindingResolver
from hexpad.config import ConfigError, from_dict, load
from hexpad.cursor import AnalogCursor, CursorSettings, Rect, stick_response
from hexpad.engine import Engine
from hexpad.gamepad_fake import FakePad
from hexpad.layout import Layout
from hexpad.winapi import FakeBackend

DEFAULTS = Path(__file__).resolve().parent.parent / "hexpad" / "defaults"


@pytest.fixture
def layout():
    return Layout.load(DEFAULTS / "layout.toml")


@pytest.fixture
def cfg():
    return load(DEFAULTS / "config.toml")


# ---------- layout / navegación ----------
def test_slot_counts(layout):
    assert len(layout.zone("board")) == 28
    assert len(layout.zone("bench")) == 9
    assert len(layout.zone("shop")) == 5
    assert len(layout.zone("items")) == 10
    assert len(layout.zone("players")) == 8


def slot(layout, zone, i):
    return layout.zone(zone)[i]


def test_down_does_not_skip_hex_row(layout):
    # Fila 1 -> fila 2 (desfasada), nunca directo a la fila 3.
    n = layout.neighbor(slot(layout, "board", 0), "down")
    assert n.zone == "board" and 7 <= n.index < 14


def test_right_stays_in_row(layout):
    for r in range(4):
        for c in range(6):
            n = layout.neighbor(slot(layout, "board", r * 7 + c), "right")
            assert n.index == r * 7 + c + 1


def test_board_edges_and_zones(layout):
    last_row_first = slot(layout, "board", 21)
    assert layout.neighbor(last_row_first, "down").zone == "bench"
    assert layout.neighbor(slot(layout, "bench", 0), "down").zone == "shop"
    assert layout.neighbor(slot(layout, "shop", 2), "up").zone == "bench"
    assert layout.neighbor(slot(layout, "bench", 0), "left").zone == "items"
    assert layout.neighbor(slot(layout, "board", 6), "right").zone == "players"


def test_full_walk_reaches_everything(layout):
    """Desde cualquier casilla se puede llegar a todas con la cruceta."""
    start = slot(layout, "board", 0)
    seen, todo = {start}, [start]
    while todo:
        s = todo.pop()
        for d in ("up", "down", "left", "right"):
            n = layout.neighbor(s, d)
            if n and n not in seen:
                seen.add(n)
                todo.append(n)
    assert len(seen) == len(layout.slots)


def test_home(layout):
    assert layout.home("shop").index == 2
    assert layout.home("bench").index == 4


# ---------- stick ----------
def test_deadzone_and_curve():
    assert stick_response(0.1, 0.0, 0.12, 0.97, 2) == (0.0, 0.0)
    x, y = stick_response(1.0, 0.0, 0.12, 0.97, 2)
    assert x == pytest.approx(1.0) and y == 0
    half, _ = stick_response(0.545, 0.0, 0.12, 0.97, 2)
    assert half == pytest.approx(0.25, abs=0.01)


def test_cursor_respects_physical_mouse():
    be = FakeBackend()
    cur = AnalogCursor(be, CursorSettings())
    r = Rect(0, 0, 1920, 1080)
    cur.update(0, 0.01, (1, 0), (0, 0), r)
    be.cursor = (100, 100)          # el usuario movió el mouse a mano
    cur.update(0.01, 0.01, (1, 0), (0, 0), r)
    assert be.cursor[0] > 100 and be.cursor[1] == 100


def test_cursor_clamped_to_game():
    be = FakeBackend()
    cur = AnalogCursor(be, CursorSettings())
    r = Rect(100, 50, 800, 600)
    for i in range(200):
        cur.update(i * 0.01, 0.01, (1, 1), (0, 0), r)
    assert be.cursor == (899, 649)


# ---------- bindings ----------
def make_resolver():
    return BindingResolver(
        {"X": Action("key", "d"), "LB+X": Action("key", "r"), "DPAD_UP": Action("snap", "up"),
         "A": Action("mouse", "left")},
        ("LB",), 0.25, 0.1)


def test_combo_and_fallback():
    r = make_resolver()
    ev = r.update(frozenset({"LB", "X"}), 0)
    assert [(e.type, e.action.arg) for e in ev] == [("press", "r")]
    ev = r.update(frozenset({"LB"}), 0.1)
    assert [(e.type, e.action.arg) for e in ev] == [("release", "r")]
    ev = r.update(frozenset({"LB", "A"}), 0.2)   # sin combo -> acción base
    assert ev[0].action == Action("mouse", "left")


def test_combo_kept_until_release_even_if_modifier_released_first():
    r = make_resolver()
    r.update(frozenset({"LB", "X"}), 0)
    ev = r.update(frozenset({"X"}), 0.05)
    assert ev == []
    ev = r.update(frozenset(), 0.1)
    assert ev[0].action.arg == "r"


def test_repeat():
    r = make_resolver()
    assert len(r.update(frozenset({"DPAD_UP"}), 0)) == 1
    assert r.update(frozenset({"DPAD_UP"}), 0.2) == []
    assert r.update(frozenset({"DPAD_UP"}), 0.26)[0].type == "repeat"
    assert r.update(frozenset({"DPAD_UP"}), 0.3) == []
    assert r.update(frozenset({"DPAD_UP"}), 0.37)[0].type == "repeat"


# ---------- config ----------
def test_default_config_valid(cfg):
    assert cfg.bindings["X"] == Action("key", "d")
    assert cfg.bindings["LB+DPAD_UP"] == Action("jump", "board")


@pytest.mark.parametrize("bad", [
    {"bindings": {"Z": "pause"}},
    {"bindings": {"A": "teleport"}},
    {"bindings": {"A": "key:nonexistent"}},
    {"bindings": {"LB": "pause"}},
    {"bindings": {"RB+A": "pause"}},
    {"cursor": {"deadzone": 0.9, "outer_deadzone": 0.5}},
    {"triggers": {"press": 0.3, "release": 0.4}},
])
def test_config_errors(bad):
    with pytest.raises(ConfigError):
        from_dict(bad)


# ---------- engine de punta a punta ----------
def run(engine, pad, frames, t0=0.0, dt=0.005):
    t = t0
    for buttons, left in frames:
        pad.set(buttons, left)
        t += dt
        engine.tick(t, dt)
    return t


def test_engine_drag_unit_from_bench_to_board(cfg, layout):
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, layout, pad, be)
    t = run(eng, pad, [({"L3"}, (0, 0)), (set(), (0, 0))] + [(set(), (0, 0))] * 40)
    bench_mid = Rect(0, 0, 1920, 1080).to_screen(layout.home("bench").x, layout.home("bench").y)
    assert be.cursor == (round(bench_mid[0]), round(bench_mid[1]))
    frames = [({"A"}, (0, 0))] + [({"A", "DPAD_UP"}, (0, 0))] + [({"A"}, (0, 0))] * 40 + [(set(), (0, 0))]
    run(eng, pad, frames, t)
    clicks = [e for e in be.log if e[0] == "mouse"]
    assert clicks == [("mouse", "left", True), ("mouse", "left", False)]
    sx, sy = be.cursor
    slot_ = layout.nearest(*Rect(0, 0, 1920, 1080).to_percent(sx, sy))[0]
    assert slot_.zone == "board"


def test_engine_releases_keys_on_focus_loss(cfg, layout):
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, layout, pad, be)
    run(eng, pad, [({"RB"}, (0, 0))])
    be.focused = False
    run(eng, pad, [({"RB"}, (0, 0))], 1)
    assert be.log[-1] == ("key", "e", False)
    run(eng, pad, [(set(), (0, 0))], 2)
    assert [e for e in be.log if e[0] == "key"] == [("key", "e", True), ("key", "e", False)]


def test_engine_pause(cfg, layout):
    cfg.bindings["BACK"] = Action("pause")        # ya no viene asignado de fábrica
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, layout, pad, be)
    run(eng, pad, [({"BACK"}, (0, 0)), (set(), (0, 0)), ({"X"}, (1, 0)), (set(), (0, 0))])
    assert eng.paused and be.log == []
    run(eng, pad, [({"BACK"}, (0, 0)), (set(), (0, 0)), ({"X"}, (0, 0))], 1)
    assert ("key", "d", True) in be.log


# ---------- modos del mouse ----------
class PinnedBackend(FakeBackend):
    """Juego que fija el cursor de Windows: solo ve los desplazamientos."""
    def __init__(self):
        super().__init__()
        self.game_cursor = list(self.cursor)

    def move_by(self, dx, dy):
        self.game_cursor[0] += dx
        self.game_cursor[1] += dy
        self.log.append(("rel", dx, dy))


def test_relative_mode_works_when_game_pins_cursor():
    be = PinnedBackend()
    cur = AnalogCursor(be, CursorSettings(glide_ms=0, mode="relative"))
    r = Rect(0, 0, 1920, 1080)
    cur.update(0.0, 0.01, (0, 0), (0, 0), r)
    cur.glide_to((100.0, 200.0), 0.0)
    for i in range(1, 4):
        cur.update(i * 0.01, 0.01, (0, 0), (0, 0), r)
    assert tuple(be.game_cursor) == (100, 200)
    assert cur.tracks_os is False
    assert be.cursor == (960, 540)            # Windows nunca se movió


def test_relative_mode_corrects_windows_acceleration():
    class Accel(FakeBackend):
        def move_by(self, dx, dy):         # Windows mueve el doble ("precisión mejorada")
            super().move_by(dx * 2, dy * 2)
    be = Accel()
    cur = AnalogCursor(be, CursorSettings(glide_ms=50, mode="relative"))
    r = Rect(0, 0, 1920, 1080)
    cur.update(0.0, 0.01, (0, 0), (0, 0), r)
    cur.glide_to((400.0, 300.0), 0.0)
    for i in range(1, 30):
        cur.update(i * 0.01, 0.01, (0, 0), (0, 0), r)
    assert abs(be.cursor[0] - 400) <= 3 and abs(be.cursor[1] - 300) <= 3


def test_absolute_mode():
    be = FakeBackend()
    cur = AnalogCursor(be, CursorSettings(glide_ms=0, mode="absolute"))
    r = Rect(0, 0, 1920, 1080)
    cur.update(0.0, 0.01, (0, 0), (0, 0), r)
    cur.glide_to((10.0, 20.0), 0.0)
    cur.update(0.01, 0.01, (0, 0), (0, 0), r)
    assert be.cursor == (10, 20) and be.log[-1] == ("move", 10, 20)


def test_blocked_movement_falls_back_to_setcursorpos_and_buttons_keep_working(cfg, layout):
    from hexpad.winapi import InputBlocked

    class Vanguard(FakeBackend):          # rechaza el movimiento simulado, deja pasar clics y teclas
        def move_by(self, dx, dy):
            raise InputBlocked("bloqueado")

        def move_to(self, x, y):
            raise InputBlocked("bloqueado")

    be, pad = Vanguard(), FakePad()
    cfg.cursor = CursorSettings(mode="relative")   # como un usuario con la config vieja
    eng = Engine(cfg, layout, pad, be)
    run(eng, pad, [(set(), (1, 0))] * 5 + [({"X"}, (1, 0)), (set(), (0, 0))])
    assert eng.cursor.mode == "system" and eng.mode_changed == "system"
    assert any(e[0] == "set" for e in be.log)
    assert ("key", "d", True) in be.log and ("key", "d", False) in be.log
