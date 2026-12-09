"""Grilla de casillas de TFT y navegación espacial con la cruceta.

Todas las coordenadas están en % del área cliente del juego (0-100), así que
funcionan con cualquier resolución 16:9 y en ventana o pantalla completa.
"""
from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass
from pathlib import Path

ZONES = ("board", "bench", "shop", "items", "players")
ZONE_NAMES_ES = {
    "board": "tablero", "bench": "banco", "shop": "tienda",
    "items": "objetos", "players": "jugadores",
}
ASPECT = 16 / 9
_DIRS = {"up": (0.0, -1.0), "down": (0.0, 1.0), "left": (-1.0, 0.0), "right": (1.0, 0.0)}
LINE_TOLERANCE = 2.5   # misma fila/columna si el desvío es menor (unidades de %)
CONE = 2.0             # desvío máximo permitido = avance * CONE


class LayoutError(ValueError):
    pass


@dataclass(frozen=True)
class Slot:
    zone: str
    index: int
    x: float
    y: float

    @property
    def label(self) -> str:
        return f"{ZONE_NAMES_ES[self.zone]} {self.index + 1}"


def _line(first: list[float], last: list[float], count: int) -> list[tuple[float, float]]:
    if count == 1:
        return [(float(first[0]), float(first[1]))]
    return [
        (first[0] + (last[0] - first[0]) * i / (count - 1),
         first[1] + (last[1] - first[1]) * i / (count - 1))
        for i in range(count)
    ]


def _pt(v, where: str) -> list[float]:
    if not (isinstance(v, list) and len(v) == 2 and all(isinstance(n, (int, float)) for n in v)):
        raise LayoutError(f"{where}: se esperaba [x, y], llegó {v!r}")
    if not all(0 <= n <= 100 for n in v):
        raise LayoutError(f"{where}: las coordenadas van de 0 a 100, llegó {v!r}")
    return [float(v[0]), float(v[1])]


class Layout:
    def __init__(self, slots: list[Slot]):
        if not slots:
            raise LayoutError("El layout no tiene casillas")
        self.slots = slots
        self._by_zone: dict[str, list[Slot]] = {}
        for s in slots:
            self._by_zone.setdefault(s.zone, []).append(s)

    # ---------- carga ----------
    @classmethod
    def from_dict(cls, data: dict) -> Layout:
        slots: list[Slot] = []

        def add(zone: str, pts: list[tuple[float, float]]) -> None:
            for i, (x, y) in enumerate(pts):
                slots.append(Slot(zone, i, x, y))

        board = data.get("board", {}).get("rows", [])
        pts: list[tuple[float, float]] = []
        for r, row in enumerate(board):
            pts += _line(_pt(row["first"], f"board.rows[{r}].first"),
                         _pt(row["last"], f"board.rows[{r}].last"), int(row["count"]))
        add("board", pts)

        for zone in ("bench", "shop", "players", "items"):
            z = data.get(zone)
            if z:
                add(zone, _line(_pt(z["first"], f"{zone}.first"), _pt(z["last"], f"{zone}.last"),
                                int(z["count"])))

        # Formato viejo (antes del cliente 18.6): objetos sueltos en la esquina, punto por punto.
        items = data.get("items", {}).get("points", [])
        if items and "first" not in data.get("items", {}):
            add("items", [tuple(_pt(p, f"items.points[{i}]")) for i, p in enumerate(items)])
        return cls(slots)

    @classmethod
    def load(cls, path: Path) -> Layout:
        with open(path, "rb") as f:
            return cls.from_dict(tomllib.load(f))

    # ---------- consultas ----------
    def zone(self, name: str) -> list[Slot]:
        return self._by_zone.get(name, [])

    def home(self, zone: str) -> Slot | None:
        """Casilla de llegada al saltar a una zona: la del medio."""
        z = self.zone(zone)
        if not z:
            return None
        if zone in ("items", "players"):
            return z[0]
        cx = sum(s.x for s in z) / len(z)
        cy = sum(s.y for s in z) / len(z)
        return min(z, key=lambda s: math.hypot((s.x - cx) * ASPECT, s.y - cy))

    def nearest(self, x: float, y: float) -> tuple[Slot, float]:
        """Casilla más cercana a un punto (en %) y su distancia."""
        best = min(self.slots, key=lambda s: math.hypot((s.x - x) * ASPECT, s.y - y))
        return best, math.hypot((best.x - x) * ASPECT, best.y - y)

    def neighbor(self, slot: Slot, direction: str) -> Slot | None:
        """La casilla más natural en esa dirección (como la navegación de una TV).

        Horizontal: primero busca en la misma fila; si no hay, la más cercana en
        un cono. Vertical: siempre por cono, así las filas hexagonales
        desfasadas del tablero no se saltean.
        """
        dx, dy = _DIRS[direction]
        horizontal = dx != 0
        best: tuple[float, Slot] | None = None
        best_line: tuple[float, Slot] | None = None
        for s in self.slots:
            if s is slot:
                continue
            vx, vy = (s.x - slot.x) * ASPECT, s.y - slot.y
            along = vx * dx + vy * dy
            if along <= 0.5:
                continue
            perp = abs(vx * dy - vy * dx)
            if horizontal and perp <= LINE_TOLERANCE:
                if best_line is None or along < best_line[0]:
                    best_line = (along, s)
            if perp <= along * CONE:
                score = along + perp
                if best is None or score < best[0]:
                    best = (score, s)
        if best_line is not None:
            return best_line[1]
        return best[1] if best else None
