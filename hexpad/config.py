"""Carga y validación de config.toml con mensajes de error claros."""
from __future__ import annotations

import os
import re
import shutil
import threading
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from . import onehand
from .bindings import ACTION_KINDS, BUTTONS, DIRECTIONS, MOUSE_BUTTONS, Action
from .cursor import CursorSettings
from .keys import KEY_NAMES
from .layout import LAYERS, ZONES
from .window_match import WindowMatch

THEMES = ("hextech", "gold", "arcane")
# Teclas de fábrica de TFT: valen aunque falten en [keys] (config vieja o recortada a mano).
FACTORY_KEYS = {"reroll": "d", "buy_xp": "f", "sell": "e", "place": "w", "center_camera": "space",
                "next_board": "q", "prev_board": "r", "menu": "esc"}


class ConfigError(ValueError):
    pass


@dataclass
class Config:
    tick_rate: int = 200
    only_when_focused: bool = True
    window_titles: tuple[str, ...] = ("Teamfight Tactics",)
    window_processes: tuple[str, ...] = ()
    start_paused: bool = False
    rumble: bool = True
    language: str = "auto"
    theme: str = "hextech"
    close_to_tray: bool = True
    drag_toggle: bool = False           # el gatillo derecho agarra con un toque y suelta con otro
    check_updates: bool = True          # al abrir, preguntarle a GitHub si hay una versión nueva
    one_hand: str = "off"               # "left" / "right": todo con un solo lado del joystick
    sticky_layer: bool = False          # la segunda capa se abre con un toque, sin mantener
    controller: str = "auto"            # nombre del joystick elegido cuando hay más de uno
    notice_seen: bool = False           # ya vio el aviso de que no es una app de Riot
    trigger_press: float = 0.45
    trigger_release: float = 0.30
    repeat_delay: float = 0.26
    repeat_interval: float = 0.085
    snap_radius: float = 4.0
    cursor: CursorSettings = field(default_factory=CursorSettings)
    modifiers: tuple[str, ...] = ("LB",)
    bindings: dict[str, Action] = field(default_factory=dict)

    @property
    def window(self) -> WindowMatch:
        return WindowMatch(self.window_titles, self.window_processes)

    @property
    def sticky(self) -> bool:
        return self.sticky_layer or self.one_hand != "off"

    @property
    def bindings_section(self) -> str:
        """Sección de config.toml donde están los botones del modo actual."""
        return onehand.SECTIONS[self.one_hand]


def parse_action(text: str, keys: dict[str, str], where: str) -> Action:
    kind, _, arg = str(text).partition(":")
    kind, arg = kind.strip().lower(), arg.strip().lower()
    alias = ""
    if kind not in ACTION_KINDS:
        raise ConfigError(f"{where}: acción desconocida '{text}'. Válidas: {', '.join(ACTION_KINDS)}")
    if kind == "mouse" and arg not in MOUSE_BUTTONS:
        raise ConfigError(f"{where}: botón de mouse inválido '{arg}' ({', '.join(MOUSE_BUTTONS)})")
    if kind == "snap" and arg not in DIRECTIONS:
        raise ConfigError(f"{where}: dirección inválida '{arg}' ({', '.join(DIRECTIONS)})")
    if kind == "jump" and arg not in ZONES:
        raise ConfigError(f"{where}: zona inválida '{arg}' ({', '.join(ZONES)})")
    if kind == "layer" and arg not in LAYERS[1:]:
        raise ConfigError(f"{where}: capa inválida '{arg}' ({', '.join(LAYERS[1:])})")
    if kind == "key":
        real = keys.get(arg, arg)
        if real not in KEY_NAMES:
            raise ConfigError(f"{where}: tecla '{arg}' no está en [keys] ni es una tecla conocida")
        alias = arg if arg in keys else ""
        arg = real
    if kind in ("pause", "grab", "none"):
        arg = ""
    return Action(kind, arg, alias)


def _num(sec: dict, name: str, default: float, lo: float, hi: float, where: str) -> float:
    v = sec.get(name, default)
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not lo <= v <= hi:
        raise ConfigError(f"[{where}] {name} tiene que ser un número entre {lo} y {hi} (llegó {v!r})")
    return float(v)


def _bool(sec: dict, name: str, default: bool, where: str) -> bool:
    v = sec.get(name, default)
    if not isinstance(v, bool):        # "false" entre comillas sería verdadero: mejor avisar
        raise ConfigError(f"[{where}] {name} tiene que ser true o false, sin comillas (llegó {v!r})")
    return v


def _bindings(sec: dict, section: str, mods: tuple[str, ...], keys: dict[str, str]) -> dict[str, Action]:
    out: dict[str, Action] = {}
    for combo, text in sec.items():
        combo_u = str(combo).upper().replace(" ", "")
        parts = combo_u.split("+")
        where = f"[{section}] \"{combo}\""
        if len(parts) > 2 or any(p not in BUTTONS for p in parts):
            raise ConfigError(f"{where}: botón desconocido. Válidos: {', '.join(BUTTONS)}")
        if len(parts) == 2 and parts[0] not in mods:
            raise ConfigError(f"{where}: '{parts[0]}' no está declarado en [modifiers] buttons")
        if len(parts) == 1 and parts[0] in mods:
            raise ConfigError(f"{where}: '{parts[0]}' es modificador; no puede tener acción propia")
        out[combo_u] = parse_action(text, keys, where)
    return out


def from_dict(d: dict) -> Config:
    for name in ("general", "cursor", "triggers", "repeat", "keys", "modifiers", *onehand.SECTIONS.values()):
        if name in d and not isinstance(d[name], dict):
            raise ConfigError(f"[{name}] tiene que ser una sección (con sus claves abajo), no un valor suelto")
    g, c, t, r = d.get("general", {}), d.get("cursor", {}), d.get("triggers", {}), d.get("repeat", {})
    keys = {str(k).lower(): str(v).lower() for k, v in d.get("keys", {}).items()}
    for alias, real in keys.items():
        if real not in KEY_NAMES:
            raise ConfigError(f"[keys] {alias} = '{real}': tecla desconocida")
    keys = {**FACTORY_KEYS, **keys}

    titles = g.get("window_titles", list(Config.window_titles))
    procs = g.get("window_processes", [])
    for name, v in (("window_titles", titles), ("window_processes", procs)):
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            raise ConfigError(f"[general] {name} tiene que ser una lista de textos")

    cursor = CursorSettings(
        deadzone=_num(c, "deadzone", 0.12, 0, 0.9, "cursor"),
        outer_deadzone=_num(c, "outer_deadzone", 0.97, 0.1, 1, "cursor"),
        curve=_num(c, "curve", 2.2, 0.5, 5, "cursor"),
        max_speed=_num(c, "max_speed", 2200, 100, 20000, "cursor"),
        precision_factor=_num(c, "precision_factor", 0.3, 0.01, 1, "cursor"),
        glide_ms=_num(c, "glide_ms", 70, 0, 1000, "cursor"),
        mode=str(c.get("mode", "system")).lower(),
    )
    if cursor.mode not in ("relative", "absolute", "system"):
        raise ConfigError("[cursor] mode tiene que ser \"relative\", \"absolute\" o \"system\"")
    if cursor.outer_deadzone <= cursor.deadzone:
        raise ConfigError("[cursor] outer_deadzone tiene que ser mayor que deadzone")

    mods = tuple(str(m).upper() for m in d.get("modifiers", {}).get("buttons", ["LB"]))
    for m in mods:
        if m not in BUTTONS:
            raise ConfigError(f"[modifiers] botón desconocido '{m}'")

    bindings = _bindings(d.get("bindings", {}), "bindings", mods, keys)      # se valida siempre, se use o no

    one_hand = str(g.get("one_hand", "off")).lower()
    if one_hand not in onehand.MODES:
        raise ConfigError("[general] one_hand tiene que ser \"off\", \"left\" o \"right\"")
    for side in ("left", "right"):          # de fábrica + lo que el usuario cambió para esa mano
        section, side_mods = onehand.SECTIONS[side], (onehand.SIDES[side].modifier,)
        own = _bindings(d.get(section, {}), section, side_mods, keys)
        if side == one_hand:
            mods, bindings = side_mods, {**_bindings(onehand.preset(side), section, side_mods, keys), **own}

    trig_p = _num(t, "press", 0.45, 0.05, 0.99, "triggers")
    trig_r = _num(t, "release", 0.30, 0.01, 0.98, "triggers")
    if trig_r >= trig_p:
        raise ConfigError("[triggers] release tiene que ser menor que press")

    return Config(
        tick_rate=int(_num(g, "tick_rate", 200, 30, 1000, "general")),
        only_when_focused=_bool(g, "only_when_focused", True, "general"),
        window_titles=tuple(titles),
        window_processes=tuple(procs),
        start_paused=_bool(g, "start_paused", False, "general"),
        rumble=_bool(g, "rumble", True, "general"),
        language=str(g.get("language", "auto")).lower(),
        close_to_tray=_bool(g, "close_to_tray", True, "general"),
        drag_toggle=_bool(g, "drag_toggle", False, "general"),
        check_updates=_bool(g, "check_updates", True, "general"),
        one_hand=one_hand,
        sticky_layer=_bool(g, "sticky_layer", False, "general"),
        controller=str(g.get("controller", "auto")),
        notice_seen=_bool(g, "notice_seen", False, "general"),
        theme=str(g.get("theme", "hextech")).lower() if str(g.get("theme", "hextech")).lower() in THEMES else "hextech",
        trigger_press=trig_p,
        trigger_release=trig_r,
        repeat_delay=_num(r, "delay_ms", 260, 50, 2000, "repeat") / 1000,
        repeat_interval=_num(r, "interval_ms", 85, 20, 1000, "repeat") / 1000,
        snap_radius=_num(g, "snap_radius", 4.0, 0.5, 30, "general"),
        cursor=cursor,
        modifiers=mods,
        bindings=bindings,
    )


# Combos de las capas para configuraciones de versiones viejas, que no los tienen.
LAYER_DEFAULTS = {"LB+START": Action("layer", "menu"), "LB+A": Action("layer", "augments")}


def add_missing_layer_bindings(cfg: Config) -> None:
    """Si la configuración no abre ninguna capa, suma los combos de fábrica que estén libres."""
    if cfg.one_hand != "off" or any(a.kind == "layer" for a in cfg.bindings.values()):
        return
    for combo, action in LAYER_DEFAULTS.items():
        if combo.split("+")[0] in cfg.modifiers and combo not in cfg.bindings:
            cfg.bindings[combo] = action


def parse_config(text: str) -> Config:
    cfg = from_dict(tomllib.loads(text))
    add_missing_layer_bindings(cfg)
    return cfg


def load(path: Path) -> Config:
    try:
        # utf-8-sig: el Bloc de notas a veces guarda con BOM y tomllib lo rechaza.
        return parse_config(path.read_text(encoding="utf-8-sig"))
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path.name}: error de sintaxis TOML: {e}") from e
    except UnicodeDecodeError as e:
        raise ConfigError(f"{path.name}: el archivo no está en UTF-8") from e
    except (TypeError, AttributeError, KeyError) as e:      # algo con un tipo inesperado
        raise ConfigError(f"{path.name}: valor con un formato inesperado ({e})") from e


_write_lock = threading.Lock()


def update_file(path: Path, section: str, key: str, value) -> None:
    """Cambia una clave del archivo de configuración.

    Con lock (la interfaz y el servicio escriben desde hilos distintos) y de forma atómica:
    se escribe un archivo temporal y se reemplaza, así un corte nunca deja el archivo a medias.
    """
    with _write_lock:
        text = path.read_text(encoding="utf-8-sig")
        new = set_value(text, section, key, value)
        # Antes de reemplazar: el resultado tiene que ser TOML válido, con el valor nuevo y una
        # configuración que cargue. Si no (p. ej. una lista escrita en varios renglones), no se toca nada.
        try:
            parsed = tomllib.loads(new)
            got = parsed.get(section, {}).get(key)
            ok = got == value or (isinstance(value, float) and isinstance(got, (int, float)) and abs(got - value) < 1e-6)
            if not ok:
                raise ConfigError(f"[{section}] {key}: no pude escribir el valor nuevo")
            from_dict(parsed)
        except tomllib.TOMLDecodeError as e:
            raise ConfigError(f"[{section}] {key}: el cambio dejaría el archivo inválido ({e})") from e
        write_atomic(path, new)


def _replace(src: Path, dst: Path, tries: int = 25, wait: float = 0.02) -> None:
    """os.replace con reintentos.

    En Windows falla con PermissionError si otro hilo o proceso tiene `dst` abierto en ese
    instante (el servicio recargando la config, el antivirus, el indexador). Dura milisegundos,
    así que se reintenta hasta ~0,5 s antes de rendirse.
    """
    for i in range(tries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(wait)


def write_atomic(path: Path, text: str, backup: bool = False) -> None:
    """Escribe en un temporal y reemplaza: un corte nunca deja el archivo a medias."""
    if backup and path.exists():
        shutil.copy(path, path.with_name(path.name + ".bak"))
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    _replace(tmp, path)


def rewrite(path: Path, change) -> None:
    """Reemplaza el archivo por change(texto), solo si el resultado es una configuración que carga."""
    with _write_lock:
        new = change(path.read_text(encoding="utf-8-sig"))
        from_dict(tomllib.loads(new))
        write_atomic(path, new)


def _quote(v: str) -> str:
    out = v.replace("\\", "\\\\").replace('"', '\\"')
    # Los caracteres de control (un salto de línea en el nombre de un joystick) romperían el archivo.
    return '"' + "".join(ch if ch.isprintable() else f"\\U{ord(ch):08x}" for ch in out) + '"'


def toml_key(key: str) -> str:
    return key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else _quote(key)      # "LB+A" necesita comillas


def toml_value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return _quote(value)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_quote(str(v)) for v in value) + "]"
    if isinstance(value, float):
        return f"{value:.10g}" if not value.is_integer() else str(int(value))
    return str(value)


def set_value(text: str, section: str, key: str, value) -> str:
    """Cambia `key = ...` dentro de [section] conservando comentarios y formato.

    Si la clave no existe, la agrega al final de la sección.
    """
    literal, name_out = toml_value(value), toml_key(key)
    lines = text.splitlines(keepends=True)
    in_sec, insert_at = False, None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("[") and not stripped.startswith("[["):
            if in_sec:
                break
            in_sec = stripped.split("#")[0].strip() == f"[{section}]"
            if in_sec:
                insert_at = i + 1
            continue
        if in_sec:
            name = stripped.split("=", 1)[0].strip().strip('"')
            if "=" in stripped and name == key and not stripped.startswith("#"):
                eq = line.index("=")
                rest = line[eq + 1:]
                comment = ""
                hash_pos = _comment_pos(rest)
                if hash_pos is not None:
                    comment = rest[hash_pos:].rstrip("\r\n")
                    pad = len(rest[:hash_pos]) - len(rest[:hash_pos].rstrip())
                    comment = " " * max(pad, 1) + comment
                nl = "\n" if line.endswith("\n") else ""
                lines[i] = f"{line[:eq + 1]} {literal}{comment}{nl}"
                return "".join(lines)
            if stripped and not stripped.startswith("#"):
                insert_at = i + 1
    if insert_at is None:
        sep = "" if text.endswith("\n") or not text else "\n"
        return f"{text}{sep}\n[{section}]\n{name_out} = {literal}\n"
    if insert_at > 0 and not lines[insert_at - 1].endswith("\n"):
        lines[insert_at - 1] += "\n"         # archivo sin salto de línea al final
    lines.insert(insert_at, f"{name_out} = {literal}\n")
    return "".join(lines)


def section_body(text: str, section: str) -> tuple[int, int] | None:
    """Líneas (desde, hasta) del contenido de [section], sin el encabezado. None si no está."""
    start = None
    lines = text.splitlines()
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("[") and not stripped.startswith("[["):
            if start is not None:
                return start, i
            if stripped.split("#")[0].strip() == f"[{section}]":
                start = i + 1
    return None if start is None else (start, len(lines))


def replace_section(text: str, section: str, body: list[str]) -> str:
    """Cambia todo el contenido de [section] por `body`. Si no está, la agrega al final (salvo vacía)."""
    span, lines = section_body(text, section), text.splitlines()
    if span is None:
        if not body:
            return text
        return "\n".join([*lines, "", f"[{section}]", *body]) + "\n"
    after = lines[span[1]:]
    if after and body and body[-1].strip():
        body = [*body, ""]
    return "\n".join([*lines[:span[0]], *body, *after]).rstrip("\n") + "\n"


def reset_section(path: Path, section: str, factory: Path) -> None:
    """Vuelve [section] a como viene de fábrica (vacía si de fábrica no existe). El resto no se toca."""
    fresh = factory.read_text(encoding="utf-8")
    src = section_body(fresh, section)
    body = fresh.splitlines()[src[0]:src[1]] if src else []
    rewrite(path, lambda text: replace_section(text, section, body) if section_body(text, section) else text)


def _comment_pos(s: str) -> int | None:
    """Dónde empieza el comentario (#) fuera de strings "..." (con \\ y \\" ) y '...'."""
    quote, escaped = None, False
    for i, ch in enumerate(s):
        if quote == '"':
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                quote = None
        elif quote == "'":
            if ch == "'":
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#":
            return i
    return None
