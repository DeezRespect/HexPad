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
def full_layout():
    return Layout.load(DEFAULTS / "layout.toml")


@pytest.fixture
def layout(full_layout):
    """La capa del juego: lo que se navega durante la partida."""
    return full_layout.layer("game")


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
    assert [s.name for s in layout.zone("shop_buttons")] == ["buy_xp", "reroll"]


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
    assert layout.neighbor(slot(layout, "bench", 0), "down").name == "buy_xp"   # justo debajo
    assert layout.neighbor(slot(layout, "bench", 1), "down").zone == "shop"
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


# ---------- arrastrar sin mantener (drag_toggle) ----------
def clicks(be):
    return [e for e in be.log if e[0] == "mouse"]


def test_drag_toggle_off_keeps_hold_behaviour(cfg, layout):
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, layout, pad, be)
    run(eng, pad, [({"RT"}, (0, 0)), (set(), (0, 0))])
    assert clicks(be) == [("mouse", "left", True), ("mouse", "left", False)]


def test_drag_toggle_grabs_and_drops_with_two_taps(cfg, layout):
    cfg.drag_toggle = True
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, layout, pad, be)
    run(eng, pad, [({"RT"}, (0, 0)), (set(), (0, 0))])           # toque 1: agarra y queda apretado
    assert clicks(be) == [("mouse", "left", True)]
    t = run(eng, pad, [(set(), (1, 0))] * 20, 1)                   # mover sin tocar nada: sigue arrastrando
    assert clicks(be) == [("mouse", "left", True)]
    run(eng, pad, [({"RT"}, (0, 0)), (set(), (0, 0))], t)        # toque 2: suelta
    assert clicks(be) == [("mouse", "left", True), ("mouse", "left", False)]


def test_drag_toggle_only_affects_right_trigger(cfg, layout):
    cfg.drag_toggle = True
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, layout, pad, be)
    run(eng, pad, [({"A"}, (0, 0)), (set(), (0, 0))])            # A sigue siendo un clic normal
    assert clicks(be) == [("mouse", "left", True), ("mouse", "left", False)]
    run(eng, pad, [({"RB"}, (0, 0)), (set(), (0, 0))], 1)        # y las teclas también
    assert [e for e in be.log if e[0] == "key"] == [("key", "e", True), ("key", "e", False)]


def test_drag_toggle_releases_on_focus_loss(cfg, layout):
    cfg.drag_toggle = True
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, layout, pad, be)
    run(eng, pad, [({"RT"}, (0, 0)), (set(), (0, 0))])
    be.focused = False                                            # alt-tab con algo agarrado
    run(eng, pad, [(set(), (0, 0))], 1)
    assert clicks(be) == [("mouse", "left", True), ("mouse", "left", False)]


def test_drag_toggle_config_parsed():
    assert from_dict({"general": {"drag_toggle": True}}).drag_toggle is True
    assert from_dict({}).drag_toggle is False


def test_events_carry_their_button():
    r = make_resolver()
    evs = r.update(frozenset({"A"}), 0.0) + r.update(frozenset(), 0.1)
    assert [(e.type, e.button) for e in evs] == [("press", "A"), ("release", "A")]
    evs = r.update(frozenset({"LB", "X"}), 0.2)                   # un combo informa el botón, no el modificador
    assert [(e.action.arg, e.button) for e in evs] == [("r", "X")]
    assert [e.button for e in r.release_all()] == ["X"]


# ---------- capas: menú y mejoras ----------
SCREEN = Rect(0, 0, 1920, 1080)


def tap(eng, pad, buttons, t, idle=30):
    """Apretar y soltar, y esperar a que el cursor llegue."""
    return run(eng, pad, [(set(buttons), (0, 0)), (set(), (0, 0))] + [(set(), (0, 0))] * idle, t)


def under_cursor(full_layout, be):
    s, dist = full_layout.nearest(*SCREEN.to_percent(*be.cursor))
    assert dist < 0.5, "el cursor no quedó sobre una casilla"
    return s.zone, (s.name or s.index)


def test_layers_load_from_layout(full_layout):
    aug, menu, game = full_layout.layer("augments"), full_layout.layer("menu"), full_layout.layer("game")
    assert [s.name for s in aug.slots] == ["card1", "card2", "card3", "reroll1", "reroll2", "reroll3", "hide"]
    assert {s.name for s in menu.slots} == {"play", "normal", "ranked", "double_up", "tockers_trials",
                                            "accept", "cancel", "back"}
    assert not any(s.layer != "game" for s in game.slots)        # el juego no ve las capas
    assert len(game.slots) == 28 + 9 + 5 + 10 + 8 + 2


def test_augments_layer_navigation_pick_and_return(cfg, full_layout):
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, full_layout, pad, be)
    t = tap(eng, pad, {"L3"}, 0)                                   # estoy en el banco
    assert under_cursor(full_layout, be) == ("bench", 4)

    t = tap(eng, pad, {"LB", "A"}, t)                              # abre la capa: carta del medio
    assert eng.layer == "augments" and under_cursor(full_layout, be) == ("augments", "card2")
    t = tap(eng, pad, {"DPAD_RIGHT"}, t)
    assert under_cursor(full_layout, be) == ("augments", "card3")
    t = tap(eng, pad, {"DPAD_RIGHT"}, t)                           # tope: no se va a los jugadores
    assert under_cursor(full_layout, be) == ("augments", "card3")
    t = tap(eng, pad, {"DPAD_DOWN"}, t)
    assert under_cursor(full_layout, be) == ("augments", "reroll3")
    t = tap(eng, pad, {"DPAD_DOWN"}, t)
    assert under_cursor(full_layout, be) == ("augments", "hide")
    t = tap(eng, pad, {"DPAD_UP"}, t)
    t = tap(eng, pad, {"DPAD_UP"}, t)
    t = tap(eng, pad, {"DPAD_LEFT"}, t)
    assert under_cursor(full_layout, be) == ("augments", "card1")

    t = tap(eng, pad, {"DPAD_DOWN"}, t)                            # reroll: hace clic y sigue en la capa
    t = tap(eng, pad, {"A"}, t)
    assert eng.layer == "augments" and under_cursor(full_layout, be) == ("augments", "reroll1")
    t = tap(eng, pad, {"DPAD_UP"}, t)
    t = tap(eng, pad, {"A"}, t)                                    # elegir: cierra y vuelve al banco
    assert eng.layer == "game" and under_cursor(full_layout, be) == ("bench", 4)
    assert [e for e in be.log if e[0] == "mouse"] == [("mouse", "left", True), ("mouse", "left", False)] * 2


def test_layer_exits_with_b_or_the_same_combo_without_clicking(cfg, full_layout):
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, full_layout, pad, be)
    t = tap(eng, pad, {"LB", "A"}, 0)
    t = tap(eng, pad, {"B"}, t)                                    # B sale, sin clic derecho
    assert eng.layer == "game" and not [e for e in be.log if e[0] == "mouse"]
    t = tap(eng, pad, {"LB", "A"}, t)
    t = tap(eng, pad, {"LB", "A"}, t)                              # el mismo combo también sale
    assert eng.layer == "game"
    tap(eng, pad, {"B"}, t)                                        # y afuera B vuelve a ser clic derecho
    assert [e for e in be.log if e[0] == "mouse"] == [("mouse", "right", True), ("mouse", "right", False)]


def test_menu_layer_play_mode_start_accept(cfg, full_layout):
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, full_layout, pad, be)
    t = tap(eng, pad, {"LB", "START"}, 0)
    assert eng.layer == "menu" and under_cursor(full_layout, be) == ("menu", "play")
    t = tap(eng, pad, {"A"}, t)                                    # Play: abre los modos, el cursor queda
    t = tap(eng, pad, {"DPAD_LEFT"}, t)
    assert under_cursor(full_layout, be) == ("menu", "normal")
    t = tap(eng, pad, {"A"}, t)                                    # elegir modo: vuelve solo a Start
    assert under_cursor(full_layout, be) == ("menu", "play")
    t = tap(eng, pad, {"A"}, t)                                    # Start: busca partida
    t = tap(eng, pad, {"DPAD_UP"}, t)
    assert under_cursor(full_layout, be) == ("menu", "accept")
    tap(eng, pad, {"A"}, t)                                        # Aceptar: cierra la capa
    assert eng.layer == "game"
    assert len([e for e in be.log if e[0] == "mouse"]) == 8       # 4 clics


@pytest.mark.parametrize("layer,start", [("menu", "play"), ("augments", "card2")])
def test_every_layer_point_is_reachable_with_the_dpad(full_layout, layer, start):
    menu = full_layout.layer(layer)
    seen, todo = {menu.named(layer, start)}, [menu.named(layer, start)]
    while todo:
        s = todo.pop()
        for d in ("up", "down", "left", "right"):
            n = menu.neighbor(s, d)
            if n and n not in seen:
                seen.add(n)
                todo.append(n)
    assert len(seen) == len(menu.slots)


def test_layer_does_not_open_while_dragging(cfg, full_layout):
    cfg.drag_toggle = True
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, full_layout, pad, be)
    t = tap(eng, pad, {"RT"}, 0)                                   # agarré una unidad
    t = tap(eng, pad, {"LB", "A"}, t)
    assert eng.layer == "game" and ("mouse", "left", True) in be.log
    assert ("mouse", "left", False) not in be.log                  # sigue agarrada, nada quedó colgado
    tap(eng, pad, {"RT"}, t)
    assert be.log[-1] == ("mouse", "left", False)


def test_layer_survives_focus_loss_but_closes_on_jump(cfg, full_layout):
    """Esperar la cola en otra ventana es normal: la capa sigue abierta al volver."""
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, full_layout, pad, be)
    t = tap(eng, pad, {"LB", "START"}, 0)
    run(eng, pad, [({"A"}, (0, 0))], t)                            # apretando ✕ justo cuando se va el foco
    be.focused = False
    t = tap(eng, pad, set(), t + 0.01)
    assert eng.layer == "menu" and be.log[-1] == ("mouse", "left", False)   # se soltó igual
    be.focused = True
    t = tap(eng, pad, {"Y"}, t)                                    # al volver, △ acepta
    assert eng.layer == "game"
    t = tap(eng, pad, {"LB", "A"}, t)
    t = tap(eng, pad, {"LB", "START"}, t)
    t = tap(eng, pad, {"LB", "DPAD_UP"}, t)                        # saltar al tablero sale de la capa
    assert eng.layer == "game" and under_cursor(full_layout, be)[0] == "board"


def test_old_layout_file_gets_named_zones_from_defaults(tmp_path):
    old = tmp_path / "layout.toml"
    old.write_text((DEFAULTS / "layout.toml").read_text(encoding="utf-8").split("[shop_buttons]")[0],
                   encoding="utf-8")
    before = old.read_bytes()
    lay = Layout.load(old)
    assert lay.named("menu", "accept") is not None and lay.named("shop_buttons", "buy_xp") is not None
    assert old.read_bytes() == before                                # se completa en memoria, el archivo no se toca


def test_partial_named_zone_gets_missing_points_by_key(tmp_path):
    """Un punto nuevo de fábrica (p. ej. tras un parche) llega aunque el usuario ya tenga la zona."""
    text = (DEFAULTS / "layout.toml").read_text(encoding="utf-8")
    head, tail = text.split("[menu]")
    rest = tail.split("\n[", 1)[1]                                  # lo que viene después de [menu]
    p = tmp_path / "layout.toml"
    p.write_text(head + "[menu]\naccept = [51.0, 66.0]\n\n[" + rest, encoding="utf-8")
    before = p.read_bytes()
    lay = Layout.load(p)
    acc = lay.named("menu", "accept")
    assert (acc.x, acc.y) == (51.0, 66.0)                            # lo del usuario manda
    assert lay.named("menu", "cancel") is not None and lay.named("menu", "play") is not None
    assert p.read_bytes() == before


def test_custom_named_zones_survive_calibration():
    import tomllib

    from hexpad.calibrate import build_toml
    old = tomllib.loads((DEFAULTS / "layout.toml").read_text(encoding="utf-8"))
    old["menu"]["accept"] = [51.0, 66.0]                            # alguien lo corrigió a mano
    pts = {f"board{r}_{e}": (30.0, 40.0 + r) for r in range(4) for e in ("first", "last")}
    new = tomllib.loads(build_toml(pts, old))
    assert new["menu"]["accept"] == [51.0, 66.0] and new["augments"]["card2"] == [50.0, 50.0]


def test_old_config_gets_layer_combos_but_keeps_custom_ones(tmp_path):
    text = (DEFAULTS / "config.toml").read_text(encoding="utf-8")
    old = "\n".join(line for line in text.splitlines() if "layer:" not in line)
    p = tmp_path / "config.toml"
    p.write_text(old, encoding="utf-8")
    before = p.read_bytes()
    c = load(p)
    assert str(c.bindings["LB+A"]) == "layer:augments" and str(c.bindings["LB+START"]) == "layer:menu"
    assert p.read_bytes() == before                                  # en memoria: el archivo queda igual

    p.write_text(old.replace('"LB+B" = "key:center_camera"', '"LB+B" = "key:center_camera"\n"LB+A" = "key:sell"'),
                 encoding="utf-8")
    c = load(p)                                                     # LB+A ya estaba usado: se respeta
    assert str(c.bindings["LB+A"]) == "key:e" and str(c.bindings["LB+START"]) == "layer:menu"


def test_menu_shortcuts_accept_and_cancel_queue(cfg, full_layout):
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, full_layout, pad, be)
    t = tap(eng, pad, {"L3"}, 0)                                   # venía del banco
    t = tap(eng, pad, {"LB", "START"}, t)
    t = tap(eng, pad, {"X"}, t)                                    # □: cancelar la cola, sin mandar la tecla D
    assert under_cursor(full_layout, be) == ("menu", "cancel") and eng.layer == "menu"
    assert not [e for e in be.log if e[0] == "key"]
    assert [e for e in be.log if e[0] == "mouse"] == [("mouse", "left", True), ("mouse", "left", False)]

    t = tap(eng, pad, {"Y"}, t)                                    # △: aceptar y salir al juego
    assert eng.layer == "game" and under_cursor(full_layout, be) == ("bench", 4)
    clicks = [e for e in be.log if e[0] == "mouse"]
    assert len(clicks) == 4 and not [e for e in be.log if e[0] == "key"]

    tap(eng, pad, {"Y"}, t)                                        # afuera, △ vuelve a ser Comprar XP
    assert ("key", "f", True) in be.log


def test_menu_shortcut_clicks_only_after_the_cursor_arrives(cfg, full_layout):
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, full_layout, pad, be)
    t = tap(eng, pad, {"LB", "START"}, 0)
    accept = SCREEN.to_screen(*(lambda s: (s.x, s.y))(full_layout.named("menu", "accept")))
    clicked_at = []
    real_mouse = be.mouse
    be.mouse = lambda b, down: clicked_at.append(be.cursor) or real_mouse(b, down)
    tap(eng, pad, {"Y"}, t)
    assert clicked_at and all(abs(x - accept[0]) <= 1 and abs(y - accept[1]) <= 1 for x, y in clicked_at)


def test_opening_another_layer_drops_a_pending_shortcut_click(cfg, full_layout):
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, full_layout, pad, be)
    t = tap(eng, pad, {"LB", "START"}, 0)
    # △ y enseguida L1+✕, antes de que el cursor llegue a Aceptar
    run(eng, pad, [({"Y"}, (0, 0)), (set(), (0, 0)), ({"LB", "A"}, (0, 0)), (set(), (0, 0))]
        + [(set(), (0, 0))] * 40, t)
    assert eng.layer == "augments"
    assert not [e for e in be.log if e[0] == "mouse"]               # el clic de la capa anterior no se dispara


def test_lb_combos_keep_working_inside_the_menu_layer(cfg, full_layout):
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, full_layout, pad, be)
    t = tap(eng, pad, {"LB", "START"}, 0)
    tap(eng, pad, {"LB", "X"}, t)                                  # L1 + □ no cancela la cola
    assert eng.layer == "menu" and ("key", "r", True) in be.log
    assert not [e for e in be.log if e[0] == "mouse"]


# ---------- arreglos de la revisión ----------
def test_old_items_points_format_loads():
    lay = Layout.from_dict({"board0": {"first": [29, 42], "last": [65, 42], "count": 7},
                            "items": {"points": [[1.5, 26.0], [1.5, 31.0], [1.5, 36.0]]}})
    assert [(s.x, s.y) for s in lay.zone("items")] == [(1.5, 26.0), (1.5, 31.0), (1.5, 36.0)]


@pytest.mark.parametrize("line", [
    'x = "a # b"  # nota',
    'x = "dijo \\"hola\\" # no"  # nota',
    "x = 'literal # no'  # nota",
    'x = "barra \\\\" # nota',
    'x = 3',
])
def test_comment_pos_ignores_hashes_inside_strings(line):
    from hexpad.config import _comment_pos
    expected = line.rindex("# nota") if "# nota" in line else None   # solo el comentario real cuenta
    assert _comment_pos(line) == expected


def test_set_value_keeps_comment_after_escaped_quotes():
    import tomllib

    from hexpad.config import set_value
    text = '[general]\nname = "x"  # comentario\n'
    out = set_value(text, "general", "name", 'dijo "hola" # no es comentario')
    assert out.endswith("  # comentario\n")
    assert tomllib.loads(out)["general"]["name"] == 'dijo "hola" # no es comentario'


def test_update_file_is_atomic_and_serialized(tmp_path):
    import threading
    import tomllib

    from hexpad.config import update_file
    p = tmp_path / "config.toml"
    p.write_text('[general]\na = 0\nb = 0\n', encoding="utf-8")

    def writer(key):
        for i in range(60):
            update_file(p, "general", key, i)

    threads = [threading.Thread(target=writer, args=(k,)) for k in ("a", "b")]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    data = tomllib.loads(p.read_text(encoding="utf-8"))
    assert data["general"] == {"a": 59, "b": 59}                  # ninguna escritura pisó a la otra
    assert not list(tmp_path.glob("*.tmp"))


def test_cursor_reports_and_recovers_from_total_block(cfg, layout):
    class Blocking(FakeBackend):
        blocked = True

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

    be, pad = Blocking(), FakePad()
    eng = Engine(cfg, layout, pad, be)
    t = run(eng, pad, [(set(), (1, 0))] * 5)
    assert eng.cursor.move_blocked
    be.blocked = False
    run(eng, pad, [(set(), (1, 0))] * 5, t)
    assert not eng.cursor.move_blocked


def test_screen_rect_without_backend():
    from hexpad.winapi import screen_rect
    r = screen_rect()
    assert r.width > 0 and r.height > 0


# ---------- segunda revisión: liberaciones fallidas, layout roto, proporción ----------
class KeyBlockingBackend(FakeBackend):
    def __init__(self):
        super().__init__()
        self.blocked = False

    def key(self, name, down):
        if self.blocked:
            raise OSError("bloqueado")
        super().key(name, down)


def test_failed_key_up_is_retried_and_the_button_keeps_working(cfg, layout):
    be, pad = KeyBlockingBackend(), FakePad()
    eng = Engine(cfg, layout, pad, be)
    run(eng, pad, [({"X"}, (0, 0))])                               # reroll apretado
    be.blocked = True
    with pytest.raises(OSError):                                    # Windows rechaza el soltar
        run(eng, pad, [(set(), (0, 0))], 0.1)
    be.blocked = False
    run(eng, pad, [(set(), (0, 0))], 0.2)                          # el ciclo siguiente lo reintenta
    assert be.log[-1] == ("key", "d", False)
    run(eng, pad, [({"X"}, (0, 0)), (set(), (0, 0))], 0.3)         # y el botón sigue andando
    assert be.log[-2:] == [("key", "d", True), ("key", "d", False)]


def test_pressing_again_resyncs_a_pending_release(cfg, layout):
    be, pad = KeyBlockingBackend(), FakePad()
    eng = Engine(cfg, layout, pad, be)
    run(eng, pad, [({"X"}, (0, 0))])
    be.blocked = True
    with pytest.raises(OSError):
        run(eng, pad, [(set(), (0, 0))], 0.1)
    be.blocked = False
    eng.bindings.update(frozenset({"X"}), 0.15)                     # vuelve a apretar antes del reintento
    eng._output(Action("key", "d"), True)
    assert be.log[-2:] == [("key", "d", False), ("key", "d", True)]  # primero suelta, después aprieta


def test_new_engine_inherits_pending_releases(cfg, layout):
    be, pad = KeyBlockingBackend(), FakePad()
    old = Engine(cfg, layout, pad, be)
    run(old, pad, [({"X"}, (0, 0))])
    be.blocked = True
    with pytest.raises(OSError):
        old.release()
    be.blocked = False
    new = Engine(cfg, layout, pad, be)
    new.adopt_pending(old)
    run(new, pad, [(set(), (0, 0))], 0.2)
    assert be.log[-1] == ("key", "d", False)


@pytest.mark.parametrize("data", [
    {"board": {"rows": [{"first": [29, 42], "last": [65, 42]}]}},                       # sin count
    {"board": {"rows": [{"first": [29, 42], "last": [65, 42], "count": 0}]}},           # count 0
    {"board": {"rows": [{"first": [29, 42], "last": [65, 42], "count": 500}]}},         # count absurdo
    {"board": "hola"},                                                                  # board no es tabla
    {"board": {"rows": ["fila"]}},                                                      # fila no es tabla
    {"bench": [1, 2, 3]},                                                               # zona mal armada
    {"bench": {"first": [1, 2], "count": 3}},                                           # sin last
    {"menu": {"play": "abajo"}},                                                        # punto mal escrito
])
def test_broken_layout_raises_layout_error(data):
    from hexpad.layout import LayoutError
    base = {"board": {"rows": [{"first": [29, 42], "last": [65, 42], "count": 7}]}}
    with pytest.raises(LayoutError):
        Layout.from_dict({**base, **data})


def test_navigation_uses_the_real_aspect_ratio(cfg, full_layout):
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, full_layout, pad, be)
    run(eng, pad, [(set(), (0, 0))])
    assert abs(full_layout.aspect - 16 / 9) < 1e-6
    be.rect = Rect(0, 0, 2560, 1600)                               # portátil 16:10
    run(eng, pad, [(set(), (0, 0))] * 3, 2.0)
    assert abs(full_layout.aspect - 1.6) < 1e-6
    assert abs(full_layout.layer("augments").aspect - 1.6) < 1e-6  # también las capas


def test_update_file_retries_when_windows_locks_the_file(tmp_path, monkeypatch):
    """En Windows os.replace falla si otro hilo tiene el archivo abierto; se reintenta."""
    import os

    from hexpad import config as config_mod
    path = tmp_path / "config.toml"
    path.write_text('[general]\nlanguage = "es"\n', encoding="utf-8")
    real, calls = os.replace, []

    def flaky(src, dst):
        calls.append(1)
        if len(calls) < 3:
            raise PermissionError(5, "Access is denied")
        real(src, dst)

    monkeypatch.setattr(config_mod.os, "replace", flaky)
    monkeypatch.setattr(config_mod.time, "sleep", lambda s: None)
    config_mod.update_file(path, "general", "language", "en")
    assert len(calls) == 3 and 'language = "en"' in path.read_text(encoding="utf-8")

    calls.clear()
    monkeypatch.setattr(config_mod.os, "replace", lambda s, d: (_ for _ in ()).throw(PermissionError(5, "x")))
    with pytest.raises(PermissionError):
        config_mod.update_file(path, "general", "language", "es")


# ---------- aviso de versión nueva ----------
def _release(tag, exe=True, **extra):
    assets = [{"name": f"HexPad-Setup-{tag.lstrip('v')}.exe"}] if exe else []
    return {"tag_name": tag, "assets": assets + [{"name": "SHA256SUMS.txt"}], **extra}


def test_parse_version():
    from hexpad.updates import parse_version
    assert parse_version("v1.2.3") == (1, 2, 3) and parse_version("1.10.0") == (1, 10, 0)
    assert parse_version("1.2") is None and parse_version("v1.2.3-beta") is None and parse_version(None) is None


def test_update_check_only_reports_newer_releases_with_an_installer():
    from hexpad.updates import DOWNLOAD_URL, check
    assert check("1.1.1", fetch=lambda u: _release("v1.2.0")) == {"version": "1.2.0", "url": DOWNLOAD_URL}
    assert check("1.1.1", fetch=lambda u: _release("v1.10.0"))["version"] == "1.10.0"   # no compara texto
    assert check("1.1.1", fetch=lambda u: _release("v1.1.1")) is None
    assert check("1.2.0", fetch=lambda u: _release("v1.1.9")) is None
    assert check("1.1.1", fetch=lambda u: _release("v1.2.0", exe=False)) is None   # Actions todavía compilando
    assert check("1.1.1", fetch=lambda u: _release("v1.2.0", prerelease=True)) is None
    assert check("1.1.1", fetch=lambda u: _release("v1.2.0", html_url="https://evil.example")) == {
        "version": "1.2.0", "url": DOWNLOAD_URL}                    # nunca abre una URL de la respuesta


@pytest.mark.parametrize("bad", [None, [], "texto", {"tag_name": 5}, {"assets": "x", "tag_name": "v9.0.0"}])
def test_update_check_never_breaks_on_odd_answers(bad):
    from hexpad.updates import check
    assert check("1.1.1", fetch=lambda u: bad) is None


def test_update_check_survives_no_internet():
    from hexpad.updates import UpdateChecker, check

    def offline(url):
        raise OSError("sin internet")
    assert check("1.1.1", fetch=offline) is None
    uc = UpdateChecker(fetch=lambda u: _release("v99.0.0"))
    uc.start()
    uc.start()                                                      # una sola consulta
    assert uc.done.wait(2) and uc.result["version"] == "99.0.0"


def test_check_updates_setting_defaults_on_and_old_configs_get_it(tmp_path):
    from hexpad import config as config_mod
    assert config_mod.load(DEFAULTS / "config.toml").check_updates is True
    text = "\n".join(line for line in (DEFAULTS / "config.toml").read_text(encoding="utf-8").splitlines()
                     if "check_updates" not in line)
    p = tmp_path / "config.toml"
    p.write_text(text, encoding="utf-8")
    assert config_mod.load(p).check_updates is True


# ---------- 1.2.1: revisión de código ----------
def test_shortcut_click_is_dropped_if_the_stick_interrupts_the_trip(cfg, full_layout):
    """A2: si el stick corta el viaje a Aceptar, el clic no sale donde haya quedado el cursor."""
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, full_layout, pad, be)
    t = tap(eng, pad, {"LB", "START"}, 0)
    t = run(eng, pad, [({"Y"}, (0, 0))] + [(set(), (0.8, 0.0))] * 6 + [(set(), (0, 0))] * 40, t)
    assert not [e for e in be.log if e[0] == "mouse"]
    assert eng.layer == "menu"                                       # no se cerró como si hubiera aceptado


def test_rt_tap_does_not_drop_a_unit_held_with_a(cfg, layout):
    """M1: A sostiene el clic; tocar y soltar RT (también clic izquierdo) no lo suelta."""
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, layout, pad, be)
    t = run(eng, pad, [({"A"}, (0, 0)), ({"A", "RT"}, (0, 0)), ({"A"}, (0, 0)), ({"A"}, (0, 0))])
    assert [e for e in be.log if e[0] == "mouse"] == [("mouse", "left", True)]
    run(eng, pad, [(set(), (0, 0))], t)
    assert [e for e in be.log if e[0] == "mouse"] == [("mouse", "left", True), ("mouse", "left", False)]


def test_rt_toggle_does_not_drop_a_unit_held_with_a(layout):
    text = (DEFAULTS / "config.toml").read_text(encoding="utf-8").replace("drag_toggle = false", "drag_toggle = true")
    import tomllib
    cfg = from_dict(tomllib.loads(text))
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, layout, pad, be)
    run(eng, pad, [({"A"}, (0, 0)), ({"A", "RT"}, (0, 0)), ({"A"}, (0, 0))])
    assert [e for e in be.log if e[0] == "mouse"] == [("mouse", "left", True)]


def test_layer_stays_open_if_a_was_pressed_with_the_game_in_background(cfg, full_layout):
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, full_layout, pad, be)
    t = tap(eng, pad, {"LB", "START"}, 0)
    t = tap(eng, pad, {"DPAD_UP"}, t)                              # sobre Aceptar, que cierra la capa
    assert under_cursor(full_layout, be) == ("menu", "accept")
    be.focused = False
    t = run(eng, pad, [({"A"}, (0, 0))] * 3, t)
    be.focused = True
    run(eng, pad, [({"A"}, (0, 0)), (set(), (0, 0))] + [(set(), (0, 0))] * 5, t)
    assert eng.layer == "menu" and not [e for e in be.log if e[0] == "mouse"]


def test_buttons_held_when_leaving_calibration_do_not_reach_the_game(cfg, layout):
    """M4: START (cancelar) o A (último punto) no llegan al juego como Esc o clic."""
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, layout, pad, be)
    eng.ignore_held({"START", "A"})
    t = run(eng, pad, [({"START", "A"}, (0, 0))] * 3 + [(set(), (0, 0))])
    assert not [e for e in be.log if e[0] in ("key", "mouse")]
    run(eng, pad, [({"A"}, (0, 0)), (set(), (0, 0))], t)               # después anda normal
    assert ("mouse", "left", True) in be.log


def test_title_only_window_does_not_replace_the_game_found_by_process():
    from hexpad.window_match import WindowInfo, WindowMatch, takes_focus
    m = WindowMatch()
    game = WindowInfo(1, "Teamfight Tactics", "TFTClient-Win64-Shipping.exe", 1920, 1080)
    guide = WindowInfo(2, "Guía de Teamfight Tactics - Zen", "zen.exe", 1920, 1080)
    other = WindowInfo(3, "Teamfight Tactics tier list", "someapp.exe", 1920, 1080)
    assert m.score(game) == 2 and m.score(guide) == 0 and m.score(other) == 1
    assert not takes_focus(2, m.score(other))          # con el juego encontrado por proceso, no
    assert takes_focus(0, m.score(other))              # sin juego encontrado, el título sirve
    assert takes_focus(1, m.score(game)) and takes_focus(2, m.score(game))


def test_held_dpad_keeps_advancing_with_a_slow_glide(layout):
    """Con glide_ms alto, la repetición sigue desde el destino y no desde la mitad del viaje."""
    import dataclasses
    import tomllib
    cfg = from_dict(tomllib.loads((DEFAULTS / "config.toml").read_text(encoding="utf-8")))
    cfg = dataclasses.replace(cfg, cursor=dataclasses.replace(cfg.cursor, glide_ms=300))
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, layout, pad, be)
    t = run(eng, pad, [({"L3"}, (0, 0)), (set(), (0, 0))] + [(set(), (0, 0))] * 80)
    for _ in range(6):
        t = run(eng, pad, [({"DPAD_LEFT"}, (0, 0)), (set(), (0, 0))] + [(set(), (0, 0))] * 80, t)
    run(eng, pad, [({"DPAD_RIGHT"}, (0, 0))] * 160, t)                 # 0,8 s apretado
    assert eng._slot.zone == "bench" and eng._slot.index >= 5         # sin el arreglo se queda en 3


def test_cursor_returns_to_the_configured_mode_when_every_mode_fails():
    class Blocked(FakeBackend):
        def move_to(self, x, y): raise OSError("bloqueado")
        def move_by(self, dx, dy): raise OSError("bloqueado")
        def set_cursor(self, x, y): raise OSError("bloqueado")
    be = Blocked()
    cur = AnalogCursor(be, CursorSettings(mode="system"))
    cur.update(0.0, 0.01, (0.9, 0.0), (0.0, 0.0), SCREEN)
    assert cur.move_blocked and cur.mode == "system"


def test_config_rejects_quoted_booleans_and_loose_sections(tmp_path):
    import tomllib
    base = (DEFAULTS / "config.toml").read_text(encoding="utf-8")
    with pytest.raises(ConfigError, match="rumble"):
        from_dict(tomllib.loads(base.replace("rumble = true", 'rumble = "false"', 1)))
    with pytest.raises(ConfigError, match="general"):
        from_dict({"general": 5})
    p = tmp_path / "config.toml"
    p.write_text(base, encoding="utf-8-sig")                        # con BOM (Bloc de notas)
    assert load(p).rumble is True


def test_update_file_never_leaves_an_invalid_config(tmp_path):
    from hexpad import config as config_mod
    base = (DEFAULTS / "config.toml").read_text(encoding="utf-8")
    p = tmp_path / "config.toml"
    p.write_text(base.replace("window_processes = []", 'window_processes = [\n  "a.exe",\n]', 1), encoding="utf-8")
    before = p.read_text(encoding="utf-8")
    try:
        config_mod.update_file(p, "general", "window_processes", ["a.exe", "b.exe"])
    except ConfigError:
        assert p.read_text(encoding="utf-8") == before                # no se tocó
    assert load(p) is not None                                       # siempre queda un archivo que carga


# ---------- 1.2.1: segunda pasada ----------
def test_drag_toggle_a_click_also_drops_what_rt_grabbed(cfg, layout):
    cfg.drag_toggle = True
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, layout, pad, be)
    t = run(eng, pad, [({"RT"}, (0, 0)), (set(), (0, 0)), ({"A"}, (0, 0)), (set(), (0, 0))])
    assert clicks(be) == [("mouse", "left", True), ("mouse", "left", False)]
    run(eng, pad, [({"RT"}, (0, 0)), (set(), (0, 0))], t)         # y el toque siguiente vuelve a agarrar
    assert clicks(be)[-1] == ("mouse", "left", True)


def test_drag_toggle_rt_held_while_a_layer_closes_does_not_stay_down(cfg, full_layout):
    cfg.drag_toggle = True
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, full_layout, pad, be)
    t = run(eng, pad, [({"LB", "START"}, (0, 0)), (set(), (0, 0))] + [(set(), (0, 0))] * 40)
    assert eng.layer == "menu"
    run(eng, pad, [({"RT"}, (0, 0)), ({"RT", "B"}, (0, 0)), ({"RT"}, (0, 0)), (set(), (0, 0))], t)
    assert eng.layer == "game" and not eng._down
    assert clicks(be)[-1] == ("mouse", "left", False)


def test_shortcut_does_not_click_after_reconnecting(cfg, full_layout):
    be, pad = FakeBackend(), FakePad()
    eng = Engine(cfg, full_layout, pad, be)
    t = run(eng, pad, [({"LB", "START"}, (0, 0)), (set(), (0, 0))] + [(set(), (0, 0))] * 40)
    t = run(eng, pad, [({"Y"}, (0, 0)), (set(), (0, 0))], t)       # Aceptar, todavía viajando
    eng.on_disconnect()
    run(eng, pad, [(set(), (0, 0))] * 40, t + 10)
    assert clicks(be) == []
