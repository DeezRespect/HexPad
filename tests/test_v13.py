"""1.3.0: modo de una mano, editor de botones, calibración por proporción y por capa, varios joysticks."""
import re
import threading
import time
import tomllib
from pathlib import Path

import pytest

from hexpad import onehand
from hexpad.app import Api, action_choices
from hexpad.bindings import BUTTONS, Action, BindingResolver
from hexpad.calibrate import STEP_SETS, STEPS, Calibration, build_toml, target_slot
from hexpad.config import ConfigError, from_dict, load, reset_section, update_file
from hexpad.cursor import Rect
from hexpad.engine import Engine
from hexpad.gamepad_fake import FakePad
from hexpad.i18n import STRINGS
from hexpad.layout import Layout, aspect_key
from hexpad.paths import DEFAULTS, UserFiles
from hexpad.service import CALIBRATE, PLAY, Service
from hexpad.winapi import FakeBackend

ROOT = Path(__file__).resolve().parent.parent
FACTORY = tomllib.loads((DEFAULTS / "config.toml").read_text(encoding="utf-8"))
L = Action("mouse", "left")


@pytest.fixture
def files(tmp_path):
    return UserFiles(tmp_path).ensure()


@pytest.fixture
def layout():
    return Layout.load(DEFAULTS / "layout.toml")


def config(**general):
    return from_dict({**FACTORY, "general": {**FACTORY["general"], **general}})


def wait(pred, timeout=20.0):
    """Vuelve apenas se cumple. El límite es alto porque una máquina de CI cargada puede frenarse varios segundos."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.005)
    return False


class Rig:
    """Motor con joystick y juego simulados. do("LB", "") = apretar LB y soltar todo."""

    def __init__(self, cfg, layout):
        self.be, self.pad, self.t = FakeBackend(), FakePad(), 0.0
        self.eng = Engine(cfg, layout, self.pad, self.be)

    def do(self, *frames, left=(0, 0), right=(0, 0), ticks=30):
        for f in frames:
            self.pad.set(set(f.split()), left, right)
            for _ in range(ticks):
                self.t += 0.005
                self.eng.tick(self.t, 0.005)
        return self

    @property
    def clicks(self):
        return [e[2] for e in self.be.log if e[0] == "mouse"]

    @property
    def keys(self):
        return [e[1] for e in self.be.log if e[0] == "key" and e[2]]

    @property
    def zone(self):
        return self.eng._slot.zone if self.eng._slot else None


# ---------- una mano ----------
def roles(mode):
    s = onehand.SIDES[mode]
    return s.modifier, s.trigger, s.stick, s.small, s


@pytest.mark.parametrize("mode", ["left", "right"])
def test_one_hand_uses_only_its_side(mode):
    cfg = config(one_hand=mode)
    side = {"left": {"DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT", "LT", "L3", "BACK", "LB"},
            "right": {"Y", "A", "X", "B", "RT", "R3", "START", "RB"}}[mode]
    assert {b for combo in cfg.bindings for b in combo.split("+")} == side and cfg.sticky
    kinds = {str(a) for a in cfg.bindings.values()}
    assert {"mouse:left", "grab", "key:d", "key:f", "layer:menu", "layer:augments", "jump:shop"} <= kinds


@pytest.mark.parametrize("mode", ["left", "right"])
def test_one_hand_buys_rerolls_and_sells(layout, mode):
    mod, trigger, stick, small, s = roles(mode)
    r = Rig(config(one_hand=mode), layout)
    r.do(mod, "", s.down, "")                         # tocar el modificador y después abajo: tienda
    assert r.zone == "shop" and r.eng.bindings.latched is None
    r.do(trigger, "")
    assert r.clicks == [True, False]                  # compra
    r.do(mod, "", trigger, "")
    assert r.keys == ["d"] and r.clicks == [True, False]      # refresca, sin clic de más
    r.do(f"{mod}", f"{mod} {stick}", "")              # y mantenerlo también sirve
    assert r.keys == ["d", "f"]
    r.do(mod, "", s.up, "", stick, "")                # tablero, agarrar con un toque
    assert r.zone == "board" and r.clicks[-1] is True and L in r.eng._down
    r.do(mod, "", s.down, "", stick, "")              # llevar a la tienda y soltar = vender
    assert r.zone == "shop" and r.clicks == [True, False, True, False] and not r.eng._down


@pytest.mark.parametrize("mode", ["left", "right"])
def test_one_hand_layers(layout, mode):
    mod, trigger, stick, small, s = roles(mode)
    r = Rig(config(one_hand=mode), layout)
    r.do(mod, "", small, "")
    assert r.eng.layer == "menu"
    r.do(stick, "")                                   # atajo: aceptar la partida
    assert r.clicks == [True, False] and r.eng.layer == "game"
    r.do(small, "")
    assert r.eng.layer == "augments"
    r.do(s.left, "")                                  # en la mano derecha X es una flecha, no "cancelar"
    assert r.eng._slot.name == "card1" and r.eng.layer == "augments"
    r.do(small, "")                                   # el mismo botón chico sale de cualquier capa
    assert r.eng.layer == "game"
    r.do(mod, "", small, "", small, "")
    assert r.eng.layer == "game" and r.clicks == [True, False]


def test_one_hand_stick_moves_and_goes_slow_with_the_modifier(layout):
    r = Rig(config(one_hand="right"), layout)
    x0 = r.be.cursor[0]
    r.do("", left=(1, 0))                             # el otro stick no hace nada
    assert r.be.cursor[0] == x0
    r.do("", right=(1, 0))
    fast = r.be.cursor[0] - x0
    x1 = r.be.cursor[0]
    r.do("RB", right=(1, 0))
    slow = r.be.cursor[0] - x1
    assert fast > 0 and 0 < slow < fast * 0.5


def test_one_hand_ignores_the_right_trigger_toggle(layout):
    """Con "arrastrar sin mantener" activado de antes, un toque del gatillo tiene que seguir siendo un clic."""
    r = Rig(config(one_hand="right", drag_toggle=True), layout).do("RT", "")
    assert r.clicks == [True, False]


def test_sticky_tap_rules():
    b = {"A": Action("mouse", "left"), "LB+A": Action("key", "d")}
    r = BindingResolver(b, ("LB",), sticky=True)

    def go(*steps):
        return [str(e.action) for t, btn in steps for e in r.update(frozenset(btn.split()), t) if e.type == "press"]
    assert go((0, "LB"), (0.1, ""), (0.2, "A"), (0.3, "")) == ["key:d"]           # toque + botón
    assert go((0.4, "A"), (0.5, "")) == ["mouse:left"]                            # vale una sola vez
    assert go((1, "LB"), (1.1, ""), (1.2, "LB"), (1.3, ""), (1.4, "A"), (1.5, "")) == ["mouse:left"]   # otro toque cancela
    assert go((2, "LB"), (3, ""), (3.1, "A"), (3.2, "")) == ["mouse:left"]        # mantenido y soltado: no es un toque
    assert go((4, "LB"), (4.1, "LB A"), (4.2, ""), (4.3, "A"), (4.4, "")) == ["key:d", "mouse:left"]   # usado como combo
    assert go((5, "LB"), (5.1, ""), (9.5, "A"), (9.6, "")) == ["mouse:left"]      # se vence a los 4 s
    off = BindingResolver(b, ("LB",))
    off.update(frozenset({"LB"}), 0)
    off.update(frozenset(), 0.1)
    assert [str(e.action) for e in off.update(frozenset({"A"}), 0.2)] == ["mouse:left"]     # apagado: como siempre


def test_config_one_hand_is_validated_and_keeps_two_hand_buttons():
    with pytest.raises(ConfigError):
        config(one_hand="both")
    d = {**FACTORY, "general": {**FACTORY["general"], "one_hand": "left"}, "bindings_left": {"L3": "key:sell"}}
    cfg = from_dict(d)
    assert cfg.bindings["L3"] == Action("key", "e") and cfg.bindings["LT"] == L and cfg.modifiers == ("LB",)
    d["general"] = {**d["general"], "one_hand": "off"}
    assert from_dict(d).bindings["L3"] == Action("jump", "bench")
    d["bindings_right"] = {"LB+A": "grab"}                       # con la derecha el modificador es RB
    with pytest.raises(ConfigError):
        from_dict(d)


@pytest.mark.parametrize("mode", ["left", "right"])
def test_one_hand_calibration(files, mode):
    ok, skip, cancel = onehand.calibration_buttons(mode)
    pad = FakePad()
    cal = Calibration(config(one_hand=mode), FakeBackend(), tomllib.loads(files.layout.read_text(encoding="utf-8")))

    def press(b):
        for held in ({b}, set()):
            pad.set(held)
            ev = cal.feed(pad.poll(), 0, 0.005)
            if held:
                got = ev
        return got
    assert press(ok) == "captured" and press(skip) == "back" and press(cancel) == "cancelled"
    assert press("A" if mode == "left" else "LT") is None


def test_settings_from_1_2_0_still_load(files):
    """Un config.toml de antes no tiene ninguna de las claves nuevas."""
    new = ("one_hand", "sticky_layer", "controller", "notice_seen")
    text = files.config.read_text(encoding="utf-8")
    files.config.write_text("\n".join(x for x in text.splitlines() if not x.startswith(new)), encoding="utf-8")
    svc = Service(files, pad_factory=lambda *_: FakePad(), backend_factory=FakeBackend)
    api = Api(files, svc)
    assert api.config()["settings"]["one_hand"] == "off" and svc.cfg.bindings["A"] == L
    api.set_setting("one_hand", "right")
    assert load(files.config).one_hand == "right"


# ---------- editor de botones ----------
def test_editor_saves_only_the_current_mode(files):
    svc = Service(files, pad_factory=lambda *_: FakePad(), backend_factory=FakeBackend)
    api = Api(files, svc)
    api.set_binding("LB+X", "grab")                              # las claves con + van entre comillas
    api.set_binding("BACK", "key:menu")
    assert svc.cfg.bindings["LB+X"].kind == "grab" and svc.cfg.bindings["BACK"].arg == "esc"
    api.set_setting("one_hand", "left")
    api.set_binding("L3", "none")
    assert svc.cfg.bindings["L3"].kind == "none" and not svc.cfg.bindings.get("LB+X")
    parsed = tomllib.loads(files.config.read_text(encoding="utf-8"))
    assert parsed["bindings_left"] == {"L3": "none"} and parsed["bindings"]["LB+X"] == "grab"
    api.reset_bindings()
    assert svc.cfg.bindings["L3"].kind == "grab"
    api.set_setting("one_hand", "off")
    assert svc.cfg.bindings["LB+X"].kind == "grab"               # lo de dos manos no se tocó
    api.reset_bindings()
    assert {k: a.text for k, a in svc.cfg.bindings.items()} == FACTORY["bindings"]
    assert "# Capa LB" in files.config.read_text(encoding="utf-8")


def test_editor_rejects_nonsense(files):
    svc = Service(files, pad_factory=lambda *_: FakePad(), backend_factory=FakeBackend)
    api, before = Api(files, svc), files.config.read_text(encoding="utf-8")
    for combo, action in (("LB", "grab"), ("A", "volar"), ("RB+A", "grab"), ("Z", "grab")):
        with pytest.raises(ConfigError):
            api.set_binding(combo, action)
    assert files.config.read_text(encoding="utf-8") == before


def test_every_choice_is_valid_and_translated():
    keys = {k: str(v) for k, v in FACTORY["keys"].items()}
    from hexpad.config import parse_action
    for group in action_choices([Action("key", "1")]):
        for value, text in group["items"]:
            assert parse_action(value, keys, "x").text == value and text and not text.startswith("act.")
    assert set(STRINGS["es"]) == set(STRINGS["en"])


def test_a_custom_key_does_not_break_the_window(files):
    """Una tecla propia ("key:1") hacía fallar config() y la ventana quedaba vacía."""
    svc = Service(files, pad_factory=lambda *_: FakePad(), backend_factory=FakeBackend)
    api = Api(files, svc)
    api.set_binding("X", "key:1")
    c = api.config()
    assert "1" in c["diagram"]["base"]["X"]["text"]
    assert "key:1" in [v for g in c["actions"] for v, _ in g["items"]]


def test_no_action_really_does_nothing(layout):
    cfg = config()
    cfg.bindings["LB+X"] = Action("none")
    r = Rig(cfg, layout).do("LB", "LB X", "")
    assert r.keys == []                                          # ni la de la capa ni la de la base


def test_update_file_on_a_file_without_final_newline(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text('[bindings]\n"A" = "mouse:left"', encoding="utf-8")
    update_file(p, "bindings", "LB+A", "grab")
    assert load(p).bindings["LB+A"].kind == "grab" and load(p).bindings["A"] == L
    reset_section(p, "bindings_left", DEFAULTS / "config.toml")  # sección que no está: no hace nada
    assert load(p).bindings["LB+A"].kind == "grab"


def test_diagram_of_each_mode(files):
    svc = Service(files, pad_factory=lambda *_: FakePad(), backend_factory=FakeBackend)
    api = Api(files, svc)
    for mode, main, off in (("left", "LSTICK", "RSTICK"), ("right", "RSTICK", "LSTICK")):
        api.set_setting("one_hand", mode)
        c = api.config()
        assert c["modifier"] == onehand.SIDES[mode].modifier and c["sticky"] and c["has_click"]
        assert c["diagram"]["base"][main]["cat"] == "nav" and c["diagram"]["base"][off]["text"] == "—"
        assert set(c["diagram"]["base"]) == {*BUTTONS, "LSTICK", "RSTICK"}
    base = api.config()["diagram"]["base"]
    assert len({base[b]["text"] for b in "ABXY"}) == 4           # con la derecha, cada botón dice hacia dónde va


# ---------- calibración ----------
@pytest.mark.parametrize("w,h,key", [(1920, 1080, "16x9"), (1366, 768, "16x9"), (1920, 1200, "16x10"), (1280, 800, "16x10"),
                                     (2560, 1080, "21x9"), (3440, 1440, "21x9"), (5120, 1440, "32x9"), (2256, 1504, "3x2"),
                                     (1024, 768, "4x3"), (1920, 1009, "1.9"), (0, 0, "16x9")])
def test_aspect_key(w, h, key):
    assert aspect_key(w, h) == key


def test_each_aspect_keeps_its_own_calibration(files):
    """ROG Ally (16:10) y monitor (16:9): cada una con lo suyo, y el cambio es automático."""
    be, pad = FakeBackend(Rect(0, 0, 1920, 1200)), FakePad()
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=lambda: be)
    svc.start()
    try:
        assert wait(lambda: svc.status.aspect == "16x10")
        factory = svc.layout.zone("bench")[0]
        svc.send("calibrate")
        assert wait(lambda: svc.status.mode == CALIBRATE)
        for i in range(len(STEPS)):
            svc.send(("cal_click", 100 + i * 30, 100 + i * 20))
        assert wait(lambda: svc.status.cal_last == "done" and svc.status.mode == PLAY)
        assert files.layout_for("16x10").exists() and not files.layout_for("16x9").exists()
        ally = svc.layout.zone("bench")[0]
        assert ally != factory
        be.rect = Rect(0, 0, 1920, 1080)
        assert wait(lambda: svc.status.aspect == "16x9")
        assert svc.layout.zone("bench")[0] == factory
        be.rect = Rect(0, 0, 1280, 800)
        assert wait(lambda: svc.status.aspect == "16x10" and svc.layout.zone("bench")[0] == ally)
        seq = svc.status.seq
        svc.send("reload")                                       # recargar ajustes no lo pierde
        assert wait(lambda: svc.status.seq > seq + 5)
        assert svc.layout.zone("bench")[0] == ally
    finally:
        svc.stop()
    files.restore_defaults()
    assert not files.layout_for("16x10").exists()                # queda como copia .bak
    assert (files.root / "layout-16x10.toml.bak").exists()


def test_a_broken_calibration_of_another_aspect_does_not_stop_the_service(files):
    files.layout_for("16x10").write_text("[board\n", encoding="utf-8")
    be, pad = FakeBackend(), FakePad()
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=lambda: be)
    svc.start()
    try:
        assert wait(lambda: svc.status.aspect == "16x9")
        be.rect = Rect(0, 0, 1920, 1200)
        assert wait(lambda: svc.status.aspect == "16x10")
        seq = svc.status.seq
        assert wait(lambda: svc.status.seq > seq + 10) and svc.status.running and svc.layout.zone("bench")
    finally:
        svc.stop()


@pytest.mark.parametrize("which", ["menu", "augments"])
def test_calibrating_a_layer_only_changes_what_you_mark(files, which):
    old = tomllib.loads(files.layout.read_text(encoding="utf-8"))
    cal = Calibration(config(), FakeBackend(), old, which)
    assert all(s.optional and not s.prompt.startswith("cal.") for s in cal.steps)
    second = cal.steps[1].key.split(":")[1]
    assert cal.skip_or_back() == "skipped" and cal.capture(12.0, 34.0) == "captured"
    while cal.step:
        cal.skip_or_back()
    cal.save(files.layout_for("16x9"))
    new = tomllib.loads(files.layout_for("16x9").read_text(encoding="utf-8"))
    assert new[which].pop(second) == [12.0, 34.0]
    old[which].pop(second)
    assert new == old


def test_steps_have_a_visual_guide(layout):
    for steps in STEP_SETS.values():
        for s in steps:
            assert target_slot(s.key, layout), s.key


def test_build_toml_keeps_custom_rows():
    old = {"board": {"rows": [{"first": [10, 10], "last": [20, 10], "count": 3}]},
           "bench": {"first": [1, 2], "last": [3, 2], "count": 4}}
    new = tomllib.loads(build_toml({"menu:play": (50.0, 50.0)}, old))
    assert new["board"]["rows"][0]["count"] == 3 and new["bench"]["count"] == 4 and new["menu"] == {"play": [50.0, 50.0]}


# ---------- varios joysticks ----------
class FakeController:
    def __init__(self, name):
        self.name, self.here = name, True

    def attached(self):
        return self.here


def test_choosing_between_controllers(monkeypatch):
    pygame = pytest.importorskip("pygame")
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    from hexpad import gamepad
    plugged = [FakeController("Xbox"), FakeController("DualSense"), FakeController("DualSense")]
    monkeypatch.setattr(gamepad, "sdl_controller", type("S", (), {
        "init": staticmethod(lambda: None), "get_count": staticmethod(lambda: len(plugged)),
        "is_controller": staticmethod(lambda i: True), "Controller": staticmethod(lambda i: plugged[i])}))
    g = gamepad.Gamepad()
    assert g.names == ("Xbox", "DualSense", "DualSense (2)") and g.current == "Xbox"
    g.prefer("DualSense (2)")
    assert g.current == "DualSense (2)" and g._pad is plugged[2]
    g.prefer("Uno que no está")
    assert g.current == "DualSense (2)"                          # sigue con el que tenía
    g.prefer("auto")
    assert g.current == "Xbox"
    g.prefer("DualSense")
    g._scan()
    assert g._pad is plugged[1]                                  # volver a buscar no cambia de control
    assert gamepad.os.environ["SDL_GAMECONTROLLER_USE_BUTTON_LABELS"] == "0"
    pygame.quit()


def test_controller_choice_reaches_the_pad(files):
    class Two(FakePad):
        names, chosen = ("Uno", "Dos"), None

        def prefer(self, name):
            self.chosen = name
    pad = Two()
    svc = Service(files, pad_factory=lambda *_: pad, backend_factory=FakeBackend)
    svc.start()
    api = Api(files, svc)
    try:
        assert wait(lambda: svc.status.running) and pad.chosen == "auto"
        api.set_setting("controller", "Dos")
        assert wait(lambda: pad.chosen == "Dos") and api.status()["pads"] == ["Uno", "Dos"]
    finally:
        svc.stop()


# ---------- aviso, landing y publicación ----------
def test_notice_shows_once(files):
    svc = Service(files, pad_factory=lambda *_: FakePad(), backend_factory=FakeBackend)
    api = Api(files, svc)
    assert api.config()["notice"] is True
    api.set_setting("notice_seen", True)
    assert api.config()["notice"] is False
    api.restore_defaults()
    assert api.config()["notice"] is False


def test_landing_buttons_download_a_published_installer():
    """Ni la página de Releases, ni una versión que todavía no existe."""
    from hexpad import __version__
    page = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    links = re.findall(r'class="(?:btn(?: lg)? )?js-(?:dl|zip)"[^>]*href="([^"]+)"', page)
    assert len(links) == 5
    versions = re.findall(r"^## (\d+\.\d+\.\d+)", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), flags=re.M)
    for link in links:
        v = re.search(r"/releases/download/v([\d.]+)/HexPad-(?:Setup-\1\.exe|\1-portable\.zip)$", link)
        assert v and v[1] in versions and v[1] != __version__, link


def test_nothing_the_repo_needs_is_ignored_by_git():
    ignored = {line.strip().strip("/") for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()}
    for action in (ROOT / ".github").rglob("action.yml"):
        assert not ignored & set(action.relative_to(ROOT).parts), action


# ---------- dos hilos leyendo la configuración ----------
def test_a_slow_reload_does_not_bring_back_the_old_setting(files):
    """El servicio leía el archivo viejo, la interfaz guardaba algo nuevo y el servicio lo pisaba al terminar:
    el control volvía solo al valor anterior aunque se hubiera guardado bien."""
    svc = Service(files, pad_factory=lambda *_: FakePad(), backend_factory=FakeBackend)
    real, reading = svc.load, threading.Event()

    def slow():
        out = real()
        if threading.current_thread() is svc._thread:
            reading.set()
            time.sleep(0.3)                                      # ya leyó, todavía no lo asignó
        return out
    svc.load = slow
    svc.start()
    api = Api(files, svc)
    try:
        assert wait(lambda: svc.status.running)
        svc.send("reload")
        assert reading.wait(20)
        api.set_setting("speed", 3000)
        end = time.monotonic() + 1.0
        while time.monotonic() < end:
            assert api.config()["settings"]["speed"] == 3000
            time.sleep(0.005)
    finally:
        svc.stop()


# ---------- guía ----------
def test_every_text_the_interface_asks_for_exists():
    """Una clave mal escrita en el HTML o el JS se vería cruda en la ventana ("g.move.title")."""
    ui = ROOT / "hexpad" / "ui"
    text = "".join(p.read_text(encoding="utf-8") for p in [*ui.glob("*.js"), *ui.glob("*.html")])
    keys = set(re.findall(r'data-(?:t|title)="([^"]+)"', text)) | set(re.findall(r'\bt\("([^"]+)"', text))
    keys |= set(re.findall(r'"((?:g|act)\.[a-z_.]+)"', text))
    guide = (ui / "guide.js").read_text(encoding="utf-8")
    pages = re.findall(r'\{ id: "(\w+)"', guide)
    assert len(pages) == 6
    keys |= {f"g.{p}.title" for p in pages} | {f"g.{p}.text" for p in pages} | {f"g.hand.{m}" for m in onehand.MODES}
    assert len(keys) > 60 and not {k for k in keys if k not in STRINGS["es"]}
    assert not {k for k in STRINGS["es"] if k.startswith("g.") and k not in keys}        # ni textos de más


@pytest.mark.parametrize("mode,exit_,accept", [("off", "B", "Y"), ("left", "BACK", "L3"), ("right", "START", "R3")])
def test_guide_gets_the_layer_buttons(files, mode, exit_, accept):
    svc = Service(files, pad_factory=lambda *_: FakePad(), backend_factory=FakeBackend)
    api = Api(files, svc)
    api.set_setting("one_hand", mode)
    b = api.config()["layer_buttons"]
    assert b["exit"] == exit_ and b["accept"] == accept and b.get("cancel") == ("X" if mode == "off" else None)
