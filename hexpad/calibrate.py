"""Calibración guiada como máquina de pasos: se le pasa el estado del joystick
en cada tick y devuelve qué pasó. La usan tanto la app como la consola.

Solo pide los extremos de cada fila (el resto se interpola).
"""
from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from .config import Config
from .cursor import AnalogCursor
from .gamepad_state import PadState
from .i18n import t
from .layout import NAMED_ZONES


@dataclass(frozen=True)
class Step:
    key: str
    optional: bool = False

    @property
    def prompt(self) -> str:
        k = self.key
        if k.startswith("board"):
            row, end = k[5], k.split("_")[1]
            return t("cal.board", row=int(row) + 1, side=t("cal.left" if end == "first" else "cal.right"))
        return t(f"cal.{k}")


STEPS: list[Step] = [
    *[Step(f"board{r}_{end}") for r in range(4) for end in ("first", "last")],
    Step("bench_first"), Step("bench_last"), Step("shop_first"), Step("shop_last"),
    Step("players_first", True), Step("players_last", True),
    Step("items_first", True), Step("items_last", True),
]


def _fmt(p) -> str:
    return f"[{p[0]:.1f}, {p[1]:.1f}]"


def _defaults() -> dict:
    import tomllib

    from .paths import DEFAULTS
    with open(DEFAULTS / "layout.toml", "rb") as f:
        return tomllib.load(f)


def build_toml(pts: dict[str, tuple[float, float]], old: dict) -> str:
    lines = ["# Generado por la calibración de HexPad. Coordenadas en % del área del juego (0-100).",
             "", "[board]", "rows = ["]
    for r in range(4):
        lines.append(f"  {{ first = {_fmt(pts[f'board{r}_first'])}, last = {_fmt(pts[f'board{r}_last'])}, count = 7 }},")
    lines += ["]", ""]
    for zone, count in (("bench", 9), ("shop", 5), ("players", 8), ("items", 10)):
        if f"{zone}_first" in pts and f"{zone}_last" in pts:
            first, last = _fmt(pts[f"{zone}_first"]), _fmt(pts[f"{zone}_last"])
        elif zone in old and "first" in old[zone]:
            first, last = _fmt(old[zone]["first"]), _fmt(old[zone]["last"])
        elif zone in _defaults():          # p. ej. layout viejo con objetos en la esquina
            first, last = _fmt(_defaults()[zone]["first"]), _fmt(_defaults()[zone]["last"])
        else:
            continue
        lines += [f"[{zone}]", f"first = {first}", f"last = {last}", f"count = {count}", ""]
    # La calibración no toca los botones de la tienda ni las capas: se conservan tal cual.
    for zone in NAMED_ZONES:
        if isinstance(old.get(zone), dict) and old[zone]:
            lines += [f"[{zone}]", *(f"{name} = {_fmt(v)}" for name, v in old[zone].items()), ""]
    return "\n".join(lines)


def target_slot(key: str, layout) -> tuple[float, float] | None:
    """Dónde está hoy (según el layout actual) el punto que pide un paso. Sirve de guía visual."""
    if layout is None:
        return None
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

    def __init__(self, cfg: Config, backend, old_layout: dict):
        self.cfg, self.backend, self.old = cfg, backend, old_layout
        self.cursor = AnalogCursor(backend, cfg.cursor)
        self.points: dict[str, tuple[float, float]] = {}
        self.index = 0
        self._prev: frozenset[str] = frozenset()
        self.last_capture: tuple[float, float] | None = None

    @property
    def step(self) -> Step | None:
        return STEPS[self.index] if self.index < len(STEPS) else None

    @property
    def progress(self) -> tuple[int, int]:
        return min(self.index + 1, len(STEPS)), len(STEPS)

    def _rect(self):
        return self.backend.game_rect(self.cfg.window) or self.backend.screen_rect()

    # ---------- acciones (joystick o mouse) ----------
    def capture(self, px: float, py: float) -> str | None:
        """Marca el paso actual en (px, py), en % del área del juego."""
        step = self.step
        if step is None:
            return None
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
            self.points.pop(STEPS[self.index].key, None)
            return "back"
        return None

    def feed(self, st: PadState, now: float, dt: float) -> str | None:
        rect = self._rect()
        self.cursor.update(now, dt, st.left, st.right, rect)
        new = st.buttons - self._prev
        self._prev = st.buttons
        if self.step is None:
            return None
        if "START" in new:
            return "cancelled"
        if "A" in new:
            return self.capture(*rect.to_percent(*self.cursor.position))
        if "B" in new:
            return self.skip_or_back()
        return None

    def save(self, path: Path) -> None:
        if path.exists():
            shutil.copy(path, path.with_suffix(".toml.bak"))
        path.write_text(build_toml(self.points, self.old), encoding="utf-8")
