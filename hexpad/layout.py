"""Grilla de casillas de TFT y navegación espacial con la cruceta.

Todas las coordenadas están en % del área cliente del juego (0-100), así que
funcionan con cualquier resolución 16:9 y en ventana o pantalla completa.
"""
from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass
from pathlib import Path

ZONES = ("board", "bench", "shop", "items", "players")   # zonas con salto (jump:)
# Zonas de puntos con nombre y la capa en la que se navegan. Las capas "menu" y "augments"
# se abren y cierran con un combo: así sus puntos nunca se mezclan con el tablero.
NAMED_ZONES = {"shop_buttons": "game", "menu": "menu", "augments": "augments"}
LAYERS = ("game", "menu", "augments")
ZONE_NAMES_ES = {
    "board": "tablero", "bench": "banco", "shop": "tienda",
    "items": "objetos", "players": "jugadores",
    "shop_buttons": "botones de tienda", "menu": "menú", "augments": "mejoras",
}
# En el menú conviven puntos de pantallas distintas (Play, modos, Aceptar), así que el vecino
# por cercanía confunde: estos enlaces mandan y lo que falte se busca por cercanía.
LINKS = {
    ("menu", "play"): {"left": "normal", "up": "accept", "down": "cancel"},
    ("menu", "accept"): {"down": "play", "right": "play", "left": "normal", "up": "normal"},
    ("menu", "normal"): {"right": "ranked", "down": "double_up", "up": "back", "left": "back"},
    ("menu", "ranked"): {"left": "normal", "down": "tockers_trials", "right": "play"},
    ("menu", "double_up"): {"up": "normal", "right": "tockers_trials", "down": "play"},
    ("menu", "tockers_trials"): {"up": "ranked", "left": "double_up", "right": "play", "down": "play"},
    ("menu", "back"): {"down": "normal", "right": "normal"},
    ("menu", "cancel"): {"right": "play", "up": "accept"},
    # El botón de esconder las mejoras queda centrado abajo: se llega desde cualquier reroll.
    ("augments", "reroll1"): {"down": "hide"},
    ("augments", "reroll3"): {"down": "hide"},
    ("augments", "hide"): {"up": "reroll2", "left": "reroll1", "right": "reroll3"},
}
# Proporciones de pantalla conocidas. Cada una puede tener su propia calibración.
ASPECTS = {"16x9": 16 / 9, "16x10": 16 / 10, "21x9": 2.38, "32x9": 32 / 9, "4x3": 4 / 3, "3x2": 3 / 2, "5x4": 5 / 4}
ASPECT = 16 / 9            # relación de aspecto por defecto; el motor la ajusta a la ventana real del juego
MAX_COUNT = 40             # casillas por fila o zona: más que esto es un archivo roto
_DIRS = {"up": (0.0, -1.0), "down": (0.0, 1.0), "left": (-1.0, 0.0), "right": (1.0, 0.0)}
LINE_TOLERANCE = 2.5   # misma fila/columna si el desvío es menor (unidades de %)
CONE = 2.0             # desvío máximo permitido = avance * CONE


class LayoutError(ValueError):
    pass


def aspect_key(width: int, height: int) -> str:
    """Nombre de la proporción de una ventana: "16x9", "16x10"... o el número ("1.9") si no es ninguna."""
    if width <= 0 or height <= 0:
        return "16x9"
    ratio = width / height
    name, value = min(ASPECTS.items(), key=lambda kv: abs(kv[1] - ratio) / kv[1])
    return name if abs(value - ratio) / value <= 0.03 else f"{ratio:.1f}"


def read_toml(path: Path) -> dict:
    """Lee un TOML aceptando el BOM que a veces agrega el Bloc de notas (tomllib lo rechaza)."""
    return tomllib.loads(Path(path).read_text(encoding="utf-8-sig"))


@dataclass(frozen=True)
class Slot:
    zone: str
    index: int
    x: float
    y: float
    name: str = ""          # en las zonas de puntos con nombre ("play", "card1"...)

    @property
    def layer(self) -> str:
        return NAMED_ZONES.get(self.zone, "game")

    @property
    def label(self) -> str:
        return f"{ZONE_NAMES_ES[self.zone]} {self.name or self.index + 1}"


def _line(first: list[float], last: list[float], count: int) -> list[tuple[float, float]]:
    if count == 1:
        return [(float(first[0]), float(first[1]))]
    return [
        (first[0] + (last[0] - first[0]) * i / (count - 1),
         first[1] + (last[1] - first[1]) * i / (count - 1))
        for i in range(count)
    ]


def _count(v, where: str) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= MAX_COUNT:
        raise LayoutError(f"{where}: count tiene que ser un número entero entre 1 y {MAX_COUNT}")
    return v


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
        self.aspect = ASPECT
        self._layers: dict[str, Layout | None] = {}
        self._by_zone: dict[str, list[Slot]] = {}
        for s in slots:
            self._by_zone.setdefault(s.zone, []).append(s)

    # ---------- carga ----------
    @classmethod
    def from_dict(cls, data: dict) -> Layout:
        """Arma el layout; cualquier dato roto termina en LayoutError, que la app ofrece restaurar."""
        try:
            return cls._parse(data)
        except LayoutError:
            raise
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            raise LayoutError(f"layout.toml tiene un formato inválido ({type(e).__name__}: {e})") from e

    @classmethod
    def _parse(cls, data: dict) -> Layout:
        slots: list[Slot] = []

        def add(zone: str, pts: list[tuple[float, float]]) -> None:
            for i, (x, y) in enumerate(pts):
                slots.append(Slot(zone, i, x, y))

        board = data.get("board", {}).get("rows", [])
        pts: list[tuple[float, float]] = []
        for r, row in enumerate(board):
            if not isinstance(row, dict) or not {"first", "last", "count"} <= row.keys():
                raise LayoutError(f"board.rows[{r}]: necesita first, last y count")
            pts += _line(_pt(row["first"], f"board.rows[{r}].first"),
                         _pt(row["last"], f"board.rows[{r}].last"), _count(row["count"], f"board.rows[{r}]"))
        add("board", pts)

        for zone in ("bench", "shop", "players", "items"):
            z = data.get(zone)
            if z is not None and not isinstance(z, dict):
                raise LayoutError(f"[{zone}]: se esperaba una sección con first, last y count")
            if z and "first" in z:          # sin first: formato viejo de objetos (más abajo)
                if not {"last", "count"} <= z.keys():
                    raise LayoutError(f"[{zone}]: necesita first, last y count")
                add(zone, _line(_pt(z["first"], f"{zone}.first"), _pt(z["last"], f"{zone}.last"),
                                _count(z["count"], f"[{zone}]")))

        # Formato viejo (antes del cliente 18.6): objetos sueltos en la esquina, punto por punto.
        items = data.get("items", {}).get("points", [])
        if items and "first" not in data.get("items", {}):
            add("items", [tuple(_pt(p, f"items.points[{i}]")) for i, p in enumerate(items)])

        for zone in NAMED_ZONES:
            sec = data.get(zone, {})
            if not isinstance(sec, dict):
                raise LayoutError(f"[{zone}]: se esperaban puntos con nombre, como play = [x, y]")
            for i, (name, v) in enumerate(sec.items()):
                x, y = _pt(v, f"{zone}.{name}")
                slots.append(Slot(zone, i, x, y, name))
        return cls(slots)

    @classmethod
    def load(cls, path: Path, defaults: Path | None = None) -> Layout:
        """Lee el layout. Las zonas con nombre que falten, o puntos que falten dentro de ellas
        (archivos de versiones viejas), salen de fábrica. El archivo del usuario no se toca."""
        data = read_toml(path)
        if defaults is None:
            from .paths import DEFAULTS
            defaults = DEFAULTS / "layout.toml"
        if Path(defaults).resolve() != Path(path).resolve() and Path(defaults).exists():
            factory = read_toml(defaults)
            for zone in NAMED_ZONES:
                if not isinstance(factory.get(zone), dict):
                    continue
                if not isinstance(data.get(zone), dict):
                    data[zone] = dict(factory[zone])
                else:   # por clave: un punto nuevo de fábrica llega aunque la zona ya exista
                    data[zone] = {**factory[zone], **data[zone]}
        return cls.from_dict(data)

    def layer(self, name: str) -> Layout | None:
        """Las casillas de una capa, navegables solo entre sí. None si no tiene ninguna."""
        if name not in self._layers:
            slots = [s for s in self.slots if s.layer == name]
            self._layers[name] = Layout(slots) if slots else None
            if self._layers[name] is not None:
                self._layers[name].aspect = self.aspect
        return self._layers[name]

    def set_aspect(self, aspect: float) -> None:
        """Ancho/alto real de la ventana del juego (16:10 en algunas portátiles, ultrawide...)."""
        self.aspect = aspect
        for sub in self._layers.values():
            if sub is not None:
                sub.set_aspect(aspect)

    def named(self, zone: str, name: str) -> Slot | None:
        return next((s for s in self.zone(zone) if s.name == name), None)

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
        return min(z, key=lambda s: math.hypot((s.x - cx) * self.aspect, s.y - cy))

    def nearest(self, x: float, y: float) -> tuple[Slot, float]:
        """Casilla más cercana a un punto (en %) y su distancia."""
        best = min(self.slots, key=lambda s: math.hypot((s.x - x) * self.aspect, s.y - y))
        return best, math.hypot((best.x - x) * self.aspect, best.y - y)

    def neighbor(self, slot: Slot, direction: str) -> Slot | None:
        """La casilla más natural en esa dirección (como la navegación de una TV).

        Horizontal: primero busca en la misma fila; si no hay, la más cercana en
        un cono. Vertical: siempre por cono, así las filas hexagonales
        desfasadas del tablero no se saltean.
        """
        link = LINKS.get((slot.zone, slot.name), {}).get(direction) if slot.name else None
        if link:
            target = self.named(slot.zone, link)
            if target is not None:
                return target
        dx, dy = _DIRS[direction]
        horizontal = dx != 0
        best: tuple[float, Slot] | None = None
        best_line: tuple[float, Slot] | None = None
        for s in self.slots:
            if s is slot:
                continue
            vx, vy = (s.x - slot.x) * self.aspect, s.y - slot.y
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
