"""Perfiles: botones, sensibilidad y casillas en un archivo .hexpad, para guardar o pasarle a otro.

Un perfil puede venir de un desconocido y HexPad corre como administrador, así que:
  - se lee como datos (TOML), con un tamaño máximo y una lista cerrada de claves; lo demás se ignora;
  - nunca se copia tal cual: se valida y se vuelve a escribir a partir de los valores ya leídos;
  - no incluye ni acepta lo que es de cada PC: ventana del juego, solo con TFT al frente, teclas del
    juego, joystick elegido, idioma ni modo de mouse;
  - antes de aplicarlo se guarda el perfil actual, que se puede volver a cargar.
"""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__, onehand
from . import config as config_mod
from .calibrate import build_toml
from .config import FACTORY_KEYS, Config, ConfigError
from .layout import ASPECTS, NAMED_ZONES, Layout, LayoutError, read_toml

FORMAT = 1
EXT = ".hexpad"
MAX_BYTES = 200_000
FAMILIES = ("xbox", "ps", "nintendo")

# (sección, clave) -> valor actual. Es todo lo que un perfil puede cambiar además de botones y casillas.
SCALARS = {
    ("general", "one_hand"): lambda c: c.one_hand,
    ("general", "sticky_layer"): lambda c: c.sticky_layer,
    ("general", "drag_toggle"): lambda c: c.drag_toggle,
    ("general", "snap_radius"): lambda c: c.snap_radius,
    ("cursor", "deadzone"): lambda c: c.cursor.deadzone,
    ("cursor", "outer_deadzone"): lambda c: c.cursor.outer_deadzone,
    ("cursor", "curve"): lambda c: c.cursor.curve,
    ("cursor", "max_speed"): lambda c: c.cursor.max_speed,
    ("cursor", "precision_factor"): lambda c: c.cursor.precision_factor,
    ("cursor", "glide_ms"): lambda c: c.cursor.glide_ms,
    ("triggers", "press"): lambda c: c.trigger_press,
    ("triggers", "release"): lambda c: c.trigger_release,
    ("repeat", "delay_ms"): lambda c: c.repeat_delay * 1000,
    ("repeat", "interval_ms"): lambda c: c.repeat_interval * 1000,
}
BINDING_SECTIONS = tuple(onehand.SECTIONS.values())
_NAME = re.compile(r"[A-Za-z0-9_-]{1,40}")


class ProfileError(ValueError):
    """kind: clave de i18n que explica el problema ("newer" o "invalid"). El texto es para el log."""

    def __init__(self, kind: str, detail: str = ""):
        super().__init__(detail or kind)
        self.kind = kind


@dataclass
class Profile:
    name: str
    version: str = ""                                    # con qué HexPad se hizo
    family: str = ""                                     # con qué control: "ps", "xbox", "nintendo"
    config: dict = field(default_factory=dict)           # {sección: {clave: valor}}, solo lo permitido
    layouts: dict[str, str] = field(default_factory=dict)    # {proporción: layout.toml ya normalizado}
    uncalibrated: list[str] = field(default_factory=list)    # copia de seguridad: acá no había calibración propia


def valid_aspect(name: str) -> bool:
    """Va a parar a un nombre de archivo (layout-<proporción>.toml): solo las conocidas o "1.9"."""
    return name in ASPECTS or re.fullmatch(r"\d\.\d", name) is not None


def clean_name(text) -> str:
    text = "".join(ch for ch in str(text) if ch.isprintable())
    return " ".join(text.split())[:60]


# ---------- exportar ----------
def _bindings_text(cfg_raw: dict, section: str) -> dict[str, str]:
    """Los botones de una sección, con las teclas de TFT por su nombre ("key:reroll").

    Un alias inventado por el usuario no existe en otra PC: sale con la tecla real.
    """
    keys = {**FACTORY_KEYS, **{str(k).lower(): str(v).lower() for k, v in cfg_raw.get("keys", {}).items()}}
    mods = tuple(str(m).upper() for m in cfg_raw.get("modifiers", {}).get("buttons", ["LB"]))
    if section != "bindings":
        side = next(s for s, name in onehand.SECTIONS.items() if name == section)
        mods = (onehand.SIDES[side].modifier,)
    actions = config_mod._bindings(cfg_raw.get(section, {}), section, mods, keys)
    return {combo: a.text if a.kind != "key" or a.name in FACTORY_KEYS else f"key:{a.arg}" for combo, a in actions.items()}


def _table(name: str, values: dict) -> list[str]:
    lines = [f"[{name}]"]
    lines += [f"{config_mod.toml_key(k)} = {config_mod.toml_value(v)}" for k, v in values.items()]
    return [*lines, ""]


def dump(name: str, config_path: Path, layouts: dict[str, Path], family: str = "", uncalibrated=()) -> str:
    """El texto del archivo .hexpad con la configuración actual. layouts: {proporción: archivo}.

    uncalibrated: proporciones sin calibración propia que hay que volver a dejar así al cargarlo.
    """
    cfg = config_mod.load(config_path)
    raw = tomllib.loads(config_path.read_text(encoding="utf-8-sig"))
    out = ["# Perfil de HexPad: se carga desde la app, en Ajustes. https://github.com/DeezRespect/HexPad", ""]
    head = {"format": FORMAT, "name": clean_name(name), "hexpad": __version__, "controller": family}
    if uncalibrated:
        head["uncalibrated"] = list(uncalibrated)
    out += _table("profile", head)
    for section in ("general", "cursor", "triggers", "repeat"):
        out += _table(section, {k: get(cfg) for (s, k), get in SCALARS.items() if s == section})
    mods = raw.get("modifiers", {}).get("buttons", ["LB"])
    out += _table("modifiers", {"buttons": [str(m).upper() for m in mods]})
    for section in BINDING_SECTIONS:
        found = _bindings_text(raw, section)
        if found or section == "bindings":
            out += _table(section, found)
    for aspect, path in layouts.items():
        text = normal_layout(read_toml(path))
        body = "\n".join(line for line in text.splitlines() if not line.startswith("#")).strip()
        out += [re.sub(r"^\[(\w+)\]$", rf'[calibration."{aspect}".\1]', body, flags=re.M), ""]
    text = "\n".join(out)
    parse(text)                                          # lo que sale tiene que poder volver a entrar
    return text


def normal_layout(data: dict) -> str:
    """Las casillas validadas y vueltas a escribir. Lanza LayoutError si algo no cierra."""
    Layout.from_dict(data)
    for zone in NAMED_ZONES:
        if any(not _NAME.fullmatch(str(k)) for k in data.get(zone, {})):
            raise LayoutError(f"[{zone}]: nombre de punto inválido")
    text = build_toml({}, data)
    Layout.from_dict(tomllib.loads(text))
    return text


# ---------- leer ----------
def read(path: Path) -> Profile:
    with open(path, "rb") as f:
        raw = f.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ProfileError("invalid", "demasiado grande")
    try:
        prof = parse(raw.decode("utf-8-sig"))
    except UnicodeDecodeError as e:
        raise ProfileError("invalid", "no es UTF-8") from e
    prof.name = prof.name or clean_name(path.stem)
    return prof


def parse(text: str) -> Profile:
    try:
        return _parse(tomllib.loads(text))
    except ProfileError:
        raise
    # RecursionError: miles de corchetes anidados. El resto: tipos que no son los esperados.
    except (ValueError, TypeError, AttributeError, KeyError, RecursionError) as e:
        raise ProfileError("invalid", f"{type(e).__name__}: {e}") from e


def _parse(d: dict) -> Profile:
    head = d.get("profile")
    if not isinstance(head, dict) or isinstance(head.get("format"), bool) or not isinstance(head.get("format"), int):
        raise ProfileError("invalid", "no tiene la sección [profile]")
    if head["format"] > FORMAT:
        raise ProfileError("newer", f"formato {head['format']}")

    cfg: dict[str, dict] = {}
    for section, key in SCALARS:
        if isinstance(d.get(section), dict) and key in d[section]:
            cfg.setdefault(section, {})[key] = d[section][key]
    if isinstance(d.get("modifiers"), dict) and "buttons" in d["modifiers"]:
        buttons = d["modifiers"]["buttons"]
        if not isinstance(buttons, list) or not all(isinstance(b, str) for b in buttons):
            raise ProfileError("invalid", "[modifiers] buttons")
        cfg["modifiers"] = {"buttons": buttons}
    for section in BINDING_SECTIONS:
        if section in d:
            cfg[section] = {str(k).upper().replace(" ", ""): str(v) for k, v in d[section].items()}
    config_mod.from_dict(cfg)                            # rangos, botones y acciones

    layouts = {}
    for aspect, data in d.get("calibration", {}).items():
        if not valid_aspect(aspect):
            raise ProfileError("invalid", f"proporción {aspect!r}")
        layouts[aspect] = normal_layout(data)
    uncalibrated = head.get("uncalibrated", [])
    if not isinstance(uncalibrated, list) or not all(isinstance(a, str) and valid_aspect(a) for a in uncalibrated):
        raise ProfileError("invalid", "[profile] uncalibrated")
    family = head.get("controller")
    return Profile(clean_name(head.get("name", "")), clean_name(head.get("hexpad", ""))[:20],
                   family if family in FAMILIES else "", cfg, layouts,
                   [a for a in dict.fromkeys(uncalibrated) if a not in layouts])


# ---------- aplicar ----------
def merged(text: str, prof: Profile) -> str:
    """El config.toml del usuario con los botones y ajustes del perfil; lo demás queda igual."""
    for (section, key) in SCALARS:
        if key in prof.config.get(section, {}):
            text = config_mod.set_value(text, section, key, prof.config[section][key])
    if "modifiers" in prof.config:
        text = config_mod.set_value(text, "modifiers", "buttons", prof.config["modifiers"]["buttons"])
    if any(s in prof.config for s in BINDING_SECTIONS):
        # Un perfil sin [bindings_left] es de alguien que no lo cambió: ahí van los de fábrica.
        for section in BINDING_SECTIONS:
            if section == "bindings" and section not in prof.config:
                continue                                 # perfil de una mano recortado a mano: no vaciar los de dos
            body = [f"{config_mod.toml_key(k)} = {config_mod.toml_value(v)}"
                    for k, v in prof.config.get(section, {}).items()]
            text = config_mod.replace_section(text, section, body)
    return text


def preview_config(config_path: Path, prof: Profile) -> Config:
    """Cómo quedaría la configuración, sin escribir nada."""
    return config_mod.parse_config(merged(config_path.read_text(encoding="utf-8-sig"), prof))


def apply_config(config_path: Path, prof: Profile) -> None:
    config_mod.rewrite(config_path, lambda text: merged(text, prof))


def check_error(e: Exception) -> str:
    """Clave de i18n para mostrar."""
    if isinstance(e, ProfileError):
        return f"profile.err.{e.kind}"
    return "profile.err.file" if isinstance(e, OSError) else "profile.err.invalid"


__all__ = ["ConfigError", "Profile", "ProfileError", "apply_config", "check_error", "clean_name", "dump", "normal_layout",
           "parse", "preview_config", "read", "valid_aspect"]
