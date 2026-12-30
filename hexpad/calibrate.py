"""Calibración guiada como máquina de pasos: se le pasa el estado del joystick
en cada tick y devuelve qué pasó. La usan tanto la app como la consola.

Solo pide los extremos de cada fila (el resto se interpola).
"""
from __future__ import annotations

import shutil
import tomllib
from dataclasses import dataclass
from pathlib import Path

from . import onehand
from .config import Config
from .cursor import AnalogCursor
from .gamepad_state import PadState
from .i18n import t
from .layout import NAMED_ZONES, Layout, read_toml


@dataclass(frozen=True)
class Step:
    """Un punto a marcar. key: "board0_first", "bench_last"... o "zona:nombre" en las zonas con nombre."""
    key: str
    optional: bool = False

    @property
    def prompt(self) -> str:
        k = self.key
        if ":" in k:
            return t("cal." + k.replace(":", "."))
        if k.startswith("board"):
            row, end = k[5], k.split("_")[1]
            return t("cal.board", row=int(row) + 1, side=t("cal.left" if end == "first" else "cal.right"))
        return t(f"cal.{k}")


STEPS: list[Step] = [
    *[Step(f"board{r}_{end}") for r in range(4) for end in ("first", "last")],
    Step("bench_first"), Step("bench_last"), Step("shop_first"), Step("shop_last"),
    Step("players_first", True), Step("players_last", True),
    Step("items_first", True), Step("items_last", True),
    Step("shop_buttons:buy_xp", True), Step("shop_buttons:reroll", True),
]
# El menú y las mejoras son opcionales punto por punto: no se ven todos a la vez en el juego.
STEP_SETS: dict[str, list[Step]] = {
    "game": STEPS,
    "menu": [Step(f"menu:{n}", True) for n in
             ("play", "normal", "ranked", "double_up", "tockers_trials", "accept", "cancel", "back")],
    "augments": [Step(f"augments:{n}", True) for n in
                 ("card1", "card2", "card3", "reroll1", "reroll2", "reroll3", "hide")],
}


def _fmt(p) -> str:
    return f"[{p[0]:.1f}, {p[1]:.1f}]"


def _defaults() -> dict:
    from .paths import DEFAULTS
    return read_toml(DEFAULTS / "layout.toml")


def build_toml(pts: dict[str, tuple[float, float]], old: dict) -> str:
    """El layout nuevo: lo marcado ahora y, para todo lo demás, lo que ya había."""
    lines = ["# Generado por la calibración de HexPad. Coordenadas en % del área del juego (0-100).",
             "", "[board]", "rows = ["]
    rows = (old.get("board") or {}).get("rows") or _defaults()["board"]["rows"]
    if "board0_first" in pts:
        rows = [{"first": pts[f"board{r}_first"], "last": pts[f"board{r}_last"], "count": 7} for r in range(4)]
    for row in rows:
        lines.append(f"  {{ first = {_fmt(row['first'])}, last = {_fmt(row['last'])}, count = {row['count']} }},")
    lines += ["]", ""]
    for zone, count in (("bench", 9), ("shop", 5), ("players", 8), ("items", 10)):
        if f"{zone}_first" in pts and f"{zone}_last" in pts:
            src = {"first": pts[f"{zone}_first"], "last": pts[f"{zone}_last"], "count": count}
        elif "first" in (old.get(zone) or {}):
            src = old[zone]
        else:                              # p. ej. layout viejo con objetos en la esquina
            src = _defaults()[zone]
        lines += [f"[{zone}]", f"first = {_fmt(src['first'])}", f"last = {_fmt(src['last'])}",
                  f"count = {src['count']}", ""]
    for zone in NAMED_ZONES:
        own = {k.split(":")[1]: v for k, v in pts.items() if k.startswith(f"{zone}:")}
        named = {**(old[zone] if isinstance(old.get(zone), dict) else {}), **own}
        if named:
            lines += [f"[{zone}]", *(f"{name} = {_fmt(v)}" for name, v in named.items()), ""]
    return "\n".join(lines)


def target_slot(key: str, layout) -> tuple[float, float] | None:
    """Dónde está hoy (según el layout actual) el punto que pide un paso. Sirve de guía visual."""
    if layout is None:
        return None
    if ":" in key:
        slot = layout.named(*key.split(":"))
        return (slot.x, slot.y) if slot else None
    if key.startswith("board"):
        row, end = int(key[5]), key.split("_")[1]
        zone, idx = "board", row * 7 + (0 if end == "first" else 6)
    else:
        zone, end = key.rsplit("_", 1)
        idx = 0 if end == "first" else -1
    slots = layout.zone(zone)
    if not slots:
        return None
    try:
        s = slots[idx]
    except IndexError:
        return None
    return s.x, s.y


class Calibration:
    """Eventos: 'captured', 'skipped', 'back', 'cancelled', 'done' o None.

    Se maneja con el joystick (feed) o con el mouse (capture / skip_or_back / cancel).
    """

    def __init__(self, cfg: Config, backend, old_layout: dict, which: str = "game"):
        self.cfg, self.backend, self.old = cfg, backend, old_layout
        self.which, self.steps = which, STEP_SETS[which]
        self._ok, self._skip, self._cancel = onehand.calibration_buttons(cfg.one_hand)
        self.cursor = AnalogCursor(backend, cfg.cursor)
        self.points: dict[str, tuple[float, float]] = {}
        self.index = 0
        self._prev: frozenset[str] = frozenset()
        self.last_capture: tuple[float, float] | None = None

    @property
    def step(self) -> Step | None:
        return self.steps[self.index] if self.index < len(self.steps) else None

    @property
    def progress(self) -> tuple[int, int]:
        return min(self.index + 1, len(self.steps)), len(self.steps)

    def _rect(self):
        return self.backend.game_rect(self.cfg.window) or self.backend.screen_rect()

    # ---------- acciones (joystick o mouse) ----------
    def capture(self, px: float, py: float) -> str | None:
        """Marca el paso actual en (px, py), en % del área del juego."""
        step = self.step
        if step is None:
            return None
        if not (0 <= px <= 100 and 0 <= py <= 100):
            # El cursor estaba fuera del juego (otro monitor, borde): ese punto rompería el layout.
            return "outside"
        self.last_capture = (px, py)
        self.points[step.key] = self.last_capture
        self.index += 1
        return "done" if self.step is None else "captured"

    def capture_screen(self, x: int, y: int) -> str | None:
        return self.capture(*self._rect().to_percent(x, y))

    def skip_or_back(self) -> str | None:
        step = self.step
        if step is None:
            return None
        if step.optional:
            self.index += 1
            return "done" if self.step is None else "skipped"
        if self.index > 0:
            self.index -= 1
            self.points.pop(self.steps[self.index].key, None)
            return "back"
        return None

    def feed(self, st: PadState, now: float, dt: float) -> str | None:
        rect = self._rect()
        self.cursor.update(now, dt, *onehand.sticks(self.cfg.one_hand, st), rect)
        new = st.buttons - self._prev
        self._prev = st.buttons
        if self.step is None:
            return None
        if self._cancel in new:
            return "cancelled"
        if self._ok in new:
            return self.capture(*rect.to_percent(*self.cursor.position))
        if self._skip in new:
            return self.skip_or_back()
        return None

    def save(self, path: Path) -> None:
        """Valida el layout completo en memoria y recién ahí reemplaza el archivo (de forma atómica).

        Si algo falla, el archivo anterior queda intacto y se lanza LayoutError u OSError.
        """
        from .config import _replace
        text = build_toml(self.points, self.old)
        Layout.from_dict(tomllib.loads(text))          # lanza LayoutError si quedó algo imposible
        if path.exists():
            shutil.copy(path, path.with_suffix(".toml.bak"))
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        _replace(tmp, path)
