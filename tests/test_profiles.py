"""Perfiles (.hexpad) y actualización de las casillas de fábrica."""
import random
import shutil
import tomllib

import pytest

from hexpad import paths, profiles
from hexpad.app import ACTION_CHOICES, Api
from hexpad.bindings import BUTTONS, Action
from hexpad.config import ConfigError, load, set_value, update_file
from hexpad.cursor import Rect
from hexpad.gamepad_fake import FakePad
from hexpad.layout import Layout
from hexpad.paths import DEFAULTS, UserFiles
from hexpad.profiles import ProfileError
from hexpad.service import Service
from hexpad.winapi import FakeBackend

HEAD = '[profile]\nformat = 1\nname = "x"\n'


class Dialogs:
    """La ventana: contesta con el archivo que se le diga, como lo hace cada versión de pywebview."""

    def __init__(self):
        self.answer, self.asked = None, []

    def create_file_dialog(self, kind, **kw):
        self.asked.append(kw)
        return self.answer


@pytest.fixture
def make(tmp_path):
    def _make(name):
        files = UserFiles(tmp_path / name).ensure()
        svc = Service(files, pad_factory=lambda *_: FakePad(), backend_factory=FakeBackend)
        api = Api(files, svc)
        api._window = Dialogs()
        return api, files, svc
    return _make


@pytest.fixture(autouse=True)
def screen(monkeypatch):
    """Sin partida abierta se usa la pantalla de la PC, y la de GitHub en Windows es 4:3 (1024x768)."""
    monkeypatch.setattr("hexpad.winapi.screen_rect", lambda: Rect(0, 0, 1920, 1080))


@pytest.fixture(autouse=True)
def webview(monkeypatch):
    import sys
    import types
    monkeypatch.setitem(sys.modules, "webview", types.SimpleNamespace(OPEN_DIALOG=10, SAVE_DIALOG=30))


def calibrate(files, aspect, shift=2.0):
    data = tomllib.loads((DEFAULTS / "layout.toml").read_text(encoding="utf-8"))
    data["shop"]["first"][0] += shift
    from hexpad.calibrate import build_toml
    files.layout_for(aspect).write_text(build_toml({}, data), encoding="utf-8")


def share(src, dst, tmp_path):
    """src guarda su perfil, dst lo abre. Devuelve la vista previa."""
    path = tmp_path / "compartido.hexpad"
    src._window.answer = str(path)
    assert src.export_profile() == {"file": "compartido.hexpad"}
    dst._window.answer = (str(path),)
    return dst.open_profile()


# ---------- ida y vuelta ----------
def test_a_profile_carries_buttons_settings_and_slots(make, tmp_path):
    a, af, _ = make("a")
    b, bf, bs = make("b")
    a.set_binding("X", "key:sell")
    a.set_binding("LB+A", "none")
    a.set_setting("speed", 3100)
    a.set_setting("sticky", True)
    calibrate(af, "16x10")
    p = share(a, b, tmp_path)
    assert p["name"] == "compartido" and p["cal"] == [{"aspect": "16x10", "kind": "new"}] and p["has_click"]
    assert [r[0] for r in p["buttons"]] == [["X"], ["LB", "A"]] and len(p["settings"]) == 2
    assert load(bf.config).bindings["X"] != load(af.config).bindings["X"]           # abrirlo no cambia nada
    r = b.apply_profile(True, ["16x10"])
    assert r["ok"] and bs.cfg.bindings["X"] == Action("key", "e") and bs.cfg.bindings["LB+A"].kind == "none"
    assert bs.cfg.cursor.max_speed == 3100 and bs.cfg.sticky_layer
    assert Layout.load(bf.layout_for("16x10")).zone("shop") == Layout.load(af.layout_for("16x10")).zone("shop")
    assert share(a, b, tmp_path) | {"name": ""} == {"name": "", "version": p["version"], "family": "", "buttons": [],
                                                    "settings": [], "cal": [], "has_click": True,
                                                    "restore": False}                          # ya es igual


def test_going_back_also_removes_slots_that_were_not_there(make, tmp_path):
    """Sin calibración propia, "perfil-anterior" tiene que volver a las casillas de fábrica, no dejar las ajenas."""
    a, af, _ = make("a")
    b, bf, bs = make("b")
    calibrate(af, "16x9")
    a.set_binding("X", "grab")
    assert share(a, b, tmp_path)["cal"] == [{"aspect": "16x9", "kind": "new"}]
    done = b.apply_profile(True, ["16x9", "../../malo"])
    assert bf.layout_for("16x9").exists() and not (tmp_path / "malo").exists()
    b._window.answer = (str(bf.root / done["backup"]),)
    p = b.open_profile()
    assert p["restore"] and p["cal"] == [{"aspect": "16x9", "kind": "reset"}]
    assert b.apply_profile(True, ["16x9"])["ok"]
    assert not bf.layout_for("16x9").exists() and bs.layout.zone("shop") == Layout.load(DEFAULTS / "layout.toml").zone("shop")
    assert bs.cfg.bindings["X"].arg != "grab" and bs.cfg.bindings["X"].kind == "key"
    # y desde ahí se puede volver a ir: la copia nueva trae las casillas ajenas
    b._window.answer = (str(bf.root / done["backup"]),)
    assert b.open_profile()["cal"] == [{"aspect": "16x9", "kind": "new"}]


def test_a_calibration_from_before_1_3_counts_as_own(make, tmp_path):
    a, af, _ = make("a")
    b, bf, _ = make("b")
    for files, shift in ((af, 2.0), (bf, 3.0)):
        calibrate(files, "16x9", shift)
        files.layout_for("16x9").replace(files.layout)
    assert share(a, b, tmp_path)["cal"] == [{"aspect": "16x9", "kind": "own"}]
    bf.layout.write_text("# un comentario\n" + af.layout.read_text(encoding="utf-8"), encoding="utf-8")
    assert b.open_profile()["cal"] == []                         # las mismas casillas


def test_if_it_fails_halfway_the_app_shows_what_was_left(make, tmp_path, monkeypatch):
    a, af, _ = make("a")
    b, bf, bs = make("b")
    calibrate(af, "16x9")
    a.set_binding("X", "grab")
    share(a, b, tmp_path)
    real = profiles.config_mod.write_atomic

    def full_disk(path, text, backup=False):
        if path.name.startswith("layout-"):
            raise OSError("disco lleno")
        real(path, text, backup)
    monkeypatch.setattr(profiles.config_mod, "write_atomic", full_disk)
    assert b.apply_profile(True, ["16x9"]) == {"error": "profile.err.file"}
    assert bs.cfg.bindings["X"].kind == "grab" == load(bf.config).bindings["X"].kind


def test_the_previous_settings_can_be_loaded_back(make, tmp_path):
    a, _, _ = make("a")
    b, bf, bs = make("b")
    b.set_binding("Y", "grab")
    calibrate(bf, "16x9", shift=5)
    before = (dict(bs.cfg.bindings), Layout.load(bf.layout_for("16x9")).zone("shop"))
    a.set_binding("Y", "key:place")
    a.set_setting("one_hand", "left")
    calibrate(a._files, "16x9", shift=1)
    assert share(a, b, tmp_path)["cal"] == [{"aspect": "16x9", "kind": "own"}]
    r = b.apply_profile(True, ["16x9"])
    assert bs.cfg.one_hand == "left" and bf.layout_for("16x9").with_name("layout-16x9.toml.bak").exists()
    b._window.answer = str(bf.root / r["backup"])
    b.open_profile()
    assert b.apply_profile(True, ["16x9"])["ok"]
    assert bs.cfg.one_hand == "off"
    assert (dict(bs.cfg.bindings), Layout.load(bf.layout_for("16x9")).zone("shop")) == before


def test_changing_mode_lists_only_what_differs_from_that_mode(make, tmp_path):
    a, _, _ = make("a")
    b, _, bs = make("b")
    a.set_setting("one_hand", "right")
    a.set_binding("R3", "key:sell")
    a.set_setting("speed", 5000)
    p = share(a, b, tmp_path)
    assert [r[0] for r in p["buttons"]] == [["R3"]] and p["settings"][1][2] == "100 %" and len(p["settings"]) == 2
    assert b.apply_profile(True, [])["ok"] and bs.cfg.bindings["RT"] == Action("mouse", "left")


def test_you_choose_what_to_take(make, tmp_path):
    a, af, _ = make("a")
    b, bf, bs = make("b")
    a.set_binding("X", "grab")
    calibrate(af, "16x10")
    share(a, b, tmp_path)
    b.apply_profile(False, ["16x10"])
    assert bs.cfg.bindings["X"].kind == "key" and bf.layout_for("16x10").exists()
    bf.layout_for("16x10").unlink()
    share(a, b, tmp_path)
    b.apply_profile(True, [])
    assert bs.cfg.bindings["X"].kind == "grab" and not bf.layout_for("16x10").exists()
    assert "error" in b.apply_profile(True, [])                  # sin elegir uno de nuevo no hay nada que aplicar


def test_what_belongs_to_each_pc_is_neither_shared_nor_changed(make, tmp_path):
    a, af, _ = make("a")
    b, bf, bs = make("b")
    for key, value in (("only_when_focused", False), ("language", "en"), ("theme", "arcane"), ("controller", "Mi pad"),
                       ("window_processes", ["secreto.exe"]), ("check_updates", False)):
        update_file(af.config, "general", key, value)
    update_file(af.config, "cursor", "mode", "absolute")
    update_file(af.config, "keys", "reroll", "g")                # su tecla de TFT, no la de los demás
    a._reload_now()
    a.set_binding("Y", "key:reroll")
    share(a, b, tmp_path)
    text = (tmp_path / "compartido.hexpad").read_text(encoding="utf-8")
    assert not [w for w in ("secreto", "Mi pad", "arcane", "focused", "absolute", "language", str(tmp_path)) if w in text]
    before = bs.cfg
    b.apply_profile(True, [])
    c = bs.cfg
    assert (c.only_when_focused, c.theme, c.controller, c.window_processes, c.cursor.mode, c.check_updates) == \
           (before.only_when_focused, before.theme, before.controller, before.window_processes, before.cursor.mode, True)
    assert c.bindings["Y"] == Action("key", "d")                 # refrescar, con la tecla de quien lo carga


def test_a_made_up_key_name_travels_as_the_real_key(make, tmp_path):
    a, af, _ = make("a")
    b, _, bs = make("b")
    update_file(af.config, "keys", "emote", "1")
    a._reload_now()
    a.set_binding("R3", "key:emote")
    share(a, b, tmp_path)
    assert b.apply_profile(True, [])["ok"] and bs.cfg.bindings["R3"].arg == "1"


def test_an_old_calibration_without_a_screen_shape_is_included(make, tmp_path):
    a, af, _ = make("a")
    b, _, _ = make("b")
    calibrate(af, "tmp")
    af.layout_for("tmp").replace(af.layout)                      # como quedaba al calibrar antes de la 1.3
    assert [c["aspect"] for c in share(a, b, tmp_path)["cal"]] == ["16x9"]


def test_round_trip_with_random_profiles(make, tmp_path):
    r = random.Random(7)
    actions = [v for vs in ACTION_CHOICES.values() for v in vs] + ["key:1", "mouse:middle"]
    b, bf, bs = make("b")
    for i in range(25):
        a, af, sa = make(f"a{i}")
        a.set_setting("one_hand", r.choice(["off", "left", "right"]))
        mod = sa.cfg.modifiers[0]
        for _ in range(r.randint(0, 12)):
            btn = r.choice([x for x in BUTTONS if x != mod])
            a.set_binding(r.choice([btn, f"{mod}+{btn}"]), r.choice(actions))
        for name, lo, hi in (("speed", 500, 5000), ("curve", 1, 3.5), ("deadzone", 0.02, 0.35)):
            a.set_setting(name, round(r.uniform(lo, hi), 2))
        share(a, b, tmp_path)
        assert b.apply_profile(True, [])["ok"]
        assert {k: (v.kind, v.arg) for k, v in bs.cfg.bindings.items()} == {k: (v.kind, v.arg) for k, v in sa.cfg.bindings.items()}
        for get in profiles.SCALARS.values():
            want = get(sa.cfg)
            assert get(bs.cfg) == (pytest.approx(want, rel=1e-3) if isinstance(want, float) else want)
    assert "# " in bf.config.read_text(encoding="utf-8")         # los comentarios del archivo siguen


# ---------- archivos ajenos ----------
@pytest.mark.parametrize("text", [
    "", "hola", "[profile", HEAD.replace("1", '"1"'), HEAD.replace("1", "true"), 'profile = 3',
    HEAD + "[bindings]\nA = 'volar'", HEAD + "[bindings]\nZ = 'grab'", HEAD + "[bindings]\nA = {x = 1}", "bindings = 3\n" + HEAD,
    HEAD + "[cursor]\nmax_speed = 999999", HEAD + "[cursor]\ncurve = nan", HEAD + "[general]\none_hand = 'pie'",
    HEAD + "[general]\nsticky_layer = 'si'", HEAD + "[modifiers]\nbuttons = 'LB'", HEAD + "[modifiers]\nbuttons = [1]",
    "calibration = 1\n" + HEAD, HEAD + '[calibration."16x9"]\nboard = 1',
    HEAD + '[calibration."16x9".bench]\nfirst=[1,2]\nlast=[900,2]\ncount=9',
    HEAD + '[calibration."16x9".bench]\nfirst=[1,2]\nlast=[9,2]\ncount=99999999',
    HEAD + '[calibration."../../evil".bench]\nfirst=[1,2]\nlast=[9,2]\ncount=9',
    HEAD + '[calibration."16x9".menu]\n"a = 1\\n[general]\\nx" = [1, 2]',
    "a = " + "[" * 5000, HEAD + "a = " + "[" * 100000 + "]" * 100000,
])
def test_damaged_or_hostile_files_change_nothing(make, tmp_path, text):
    api, files, _ = make("a")
    path = tmp_path / "raro.hexpad"
    path.write_text(text, encoding="utf-8")
    api._window.answer = [str(path)]
    before = {p.name: p.read_bytes() for p in files.root.iterdir()}
    assert api.open_profile() == {"error": "profile.err.invalid"}
    assert "error" in api.apply_profile(True, ["16x9", "../../evil"])
    assert {p.name: p.read_bytes() for p in files.root.iterdir()} == before


def test_binary_huge_and_missing_files(make, tmp_path):
    api, _, _ = make("a")
    path = tmp_path / "x.hexpad"
    for data in (bytes(range(256)), b"#" * (profiles.MAX_BYTES + 1)):
        path.write_bytes(data)
        api._window.answer = str(path)
        assert api.open_profile() == {"error": "profile.err.invalid"}
    api._window.answer = str(tmp_path / "no-existe.hexpad")
    assert api.open_profile() == {"error": "profile.err.file"}


def test_a_newer_format_asks_to_update(make, tmp_path):
    with pytest.raises(ProfileError) as e:
        profiles.parse(HEAD.replace("format = 1", "format = 2"))
    assert profiles.check_error(e.value) == "profile.err.newer"


def test_unknown_keys_are_ignored_and_the_name_is_cleaned():
    p = profiles.parse('[profile]\nformat = 1\nname = "a\\nb\\u202e   ' + "x" * 200 + '"\ncontroller = "otro"\n'
                       '[general]\nonly_when_focused = false\nwindow_processes = ["x"]\n[keys]\nreroll = "f4"\n')
    assert p.config == {} and p.family == "" and len(p.name) <= 60 and "\n" not in p.name and "\u202e" not in p.name


def test_cancelling_and_the_file_extension(make, tmp_path):
    api, files, _ = make("a")
    for nothing in (None, (), [], ""):
        api._window.answer = nothing
        assert api.export_profile() == {"cancelled": True} and api.open_profile() == {"cancelled": True}
    api._window.answer = str(tmp_path / "sin-extension")
    assert api.export_profile() == {"file": "sin-extension.hexpad"}
    api._window.answer = str(tmp_path / "carpeta-que-no-esta" / "x.hexpad")
    assert api.export_profile() == {"error": "profile.err.file"}
    files.config.write_text("roto = [", encoding="utf-8")
    api._window.answer = str(tmp_path / "x.hexpad")
    assert api.export_profile() == {"error": "profile.err.export"} and not (tmp_path / "x.hexpad").exists()


def test_a_profile_with_one_hand_only_keeps_the_two_hand_buttons(make):
    _, files, _ = make("a")
    update_file(files.config, "bindings", "X", "grab")
    profiles.apply_config(files.config, profiles.parse(HEAD + '[bindings_left]\nL3 = "key:sell"\n'))
    raw = tomllib.loads(files.config.read_text(encoding="utf-8"))
    assert raw["bindings"]["X"] == "grab" and raw["bindings_left"] == {"L3": "key:sell"}


def test_a_controller_name_with_odd_characters_does_not_break_the_settings():
    text = set_value("[general]\n", "general", "controller", 'Pad "X"\\ \n\x00 ñ')
    assert tomllib.loads(text)["general"]["controller"] == 'Pad "X"\\ \n\x00 ñ'


# ---------- casillas de fábrica ----------
def new_factory(tmp_path, monkeypatch):
    """Una versión futura de HexPad con la tienda corrida por un parche."""
    d = tmp_path / "defaults"
    shutil.copytree(DEFAULTS, d)
    text = (d / "layout.toml").read_text(encoding="utf-8")
    shop = tomllib.loads(text)["shop"]["first"]
    i = text.index("[shop]")
    (d / "layout.toml").write_text(text[:i] + text[i:].replace(f"{shop[0]}", f"{shop[0] + 3}", 1), encoding="utf-8")
    monkeypatch.setattr(paths, "DEFAULTS", d)
    return Layout.load(d / "layout.toml").zone("shop")


def test_new_factory_slots_reach_people_who_never_calibrated(tmp_path, monkeypatch):
    files = UserFiles(tmp_path / "u").ensure()
    files.layout.write_bytes(files.layout.read_bytes().replace(b"\n", b"\r\n"))     # como queda en Windows
    fixed = new_factory(tmp_path, monkeypatch)
    assert Layout.load(files.layout).zone("shop") != fixed
    assert Layout.load(files.ensure().layout).zone("shop") == fixed


def test_own_and_broken_slots_are_left_alone(tmp_path, monkeypatch):
    files = UserFiles(tmp_path / "u").ensure()
    mine = files.layout.read_text(encoding="utf-8").replace("count = 9", "count = 8")
    new_factory(tmp_path, monkeypatch)
    for text in (mine, "[board"):
        files.layout.write_text(text, encoding="utf-8")
        assert files.ensure().layout.read_text(encoding="utf-8") == text


def test_every_published_factory_layout_is_listed():
    digest = paths.layout_digest(DEFAULTS / "layout.toml")
    assert digest in paths.FACTORY_LAYOUTS, (
        f'Cambiaron las casillas de fábrica: agregá "{digest}" al final de FACTORY_LAYOUTS en hexpad/paths.py '
        "(sin sacar las anteriores), así les llegan a los que nunca calibraron.")


def test_errors_are_config_errors_not_crashes(make):
    _, files, _ = make("a")
    with pytest.raises((ConfigError, ProfileError)):
        profiles.apply_config(files.config, profiles.Profile("x", config={"cursor": {"deadzone": 0.8, "outer_deadzone": 0.2}}))
