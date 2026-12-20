"""Carga y validación de config.toml con mensajes de error claros."""
from __future__ import annotations

import os
import threading
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .bindings import ACTION_KINDS, BUTTONS, DIRECTIONS, MOUSE_BUTTONS, Action
from .cursor import CursorSettings
from .keys import KEY_NAMES
from .layout import LAYERS, ZONES
from .window_match import WindowMatch

THEMES = ("hextech", "gold", "arcane")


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
    if kind == "pause":
        arg = ""
    return Action(kind, arg, alias)


def _num(sec: dict, name: str, default: float, lo: float, hi: float, where: str) -> float:
    v = sec.get(name, default)
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not lo <= v <= hi:
        raise ConfigError(f"[{where}] {name} tiene que ser un número entre {lo} y {hi} (llegó {v!r})")
    return float(v)


def from_dict(d: dict) -> Config:
    g, c, t, r = d.get("general", {}), d.get("cursor", {}), d.get("triggers", {}), d.get("repeat", {})
    keys = {str(k).lower(): str(v).lower() for k, v in d.get("keys", {}).items()}
    for alias, real in keys.items():
        if real not in KEY_NAMES:
            raise ConfigError(f"[keys] {alias} = '{real}': tecla desconocida")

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

    bindings: dict[str, Action] = {}
    for combo, text in d.get("bindings", {}).items():
        combo_u = str(combo).upper().replace(" ", "")
        parts = combo_u.split("+")
        where = f"[bindings] \"{combo}\""
        if len(parts) > 2 or any(p not in BUTTONS for p in parts):
            raise ConfigError(f"{where}: botón desconocido. Válidos: {', '.join(BUTTONS)}")
        if len(parts) == 2 and parts[0] not in mods:
            raise ConfigError(f"{where}: '{parts[0]}' no está declarado en [modifiers] buttons")
        if len(parts) == 1 and parts[0] in mods:
            raise ConfigError(f"{where}: '{parts[0]}' es modificador; no puede tener acción propia")
        bindings[combo_u] = parse_action(text, keys, where)

    trig_p = _num(t, "press", 0.45, 0.05, 0.99, "triggers")
    trig_r = _num(t, "release", 0.30, 0.01, 0.98, "triggers")
    if trig_r >= trig_p:
        raise ConfigError("[triggers] release tiene que ser menor que press")

    return Config(
        tick_rate=int(_num(g, "tick_rate", 200, 30, 1000, "general")),
        only_when_focused=bool(g.get("only_when_focused", True)),
        window_titles=tuple(titles),
        window_processes=tuple(procs),
        start_paused=bool(g.get("start_paused", False)),
        rumble=bool(g.get("rumble", True)),
        language=str(g.get("language", "auto")).lower(),
        close_to_tray=bool(g.get("close_to_tray", True)),
        drag_toggle=bool(g.get("drag_toggle", False)),
        check_updates=bool(g.get("check_updates", True)),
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
    if any(a.kind == "layer" for a in cfg.bindings.values()):
        return
    for combo, action in LAYER_DEFAULTS.items():
        if combo.split("+")[0] in cfg.modifiers and combo not in cfg.bindings:
            cfg.bindings[combo] = action


def load(path: Path) -> Config:
    try:
        with open(path, "rb") as f:
            cfg = from_dict(tomllib.load(f))
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path.name}: error de sintaxis TOML: {e}") from e
    add_missing_layer_bindings(cfg)
    return cfg


_write_lock = threading.Lock()


def update_file(path: Path, section: str, key: str, value) -> None:
    """Cambia una clave del archivo de configuración.

    Con lock (la interfaz y el servicio escriben desde hilos distintos) y de forma atómica:
    se escribe un archivo temporal y se reemplaza, así un corte nunca deja el archivo a medias.
    """
    with _write_lock:
        text = path.read_text(encoding="utf-8")
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(set_value(text, section, key, value), encoding="utf-8")
        _replace(tmp, path)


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


def set_value(text: str, section: str, key: str, value) -> str:
    """Cambia `key = ...` dentro de [section] conservando comentarios y formato.

    Si la clave no existe, la agrega al final de la sección.
    """
    def q(v: str) -> str:
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'

    if isinstance(value, bool):
        literal = "true" if value else "false"
    elif isinstance(value, str):
        literal = q(value)
    elif isinstance(value, (list, tuple)):
        literal = "[" + ", ".join(q(str(v)) for v in value) + "]"
    elif isinstance(value, float):
        literal = f"{value:.4g}" if not value.is_integer() else str(int(value))
    else:
        literal = str(value)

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
        return f"{text}{sep}\n[{section}]\n{key} = {literal}\n"
    lines.insert(insert_at, f"{key} = {literal}\n")
    return "".join(lines)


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
