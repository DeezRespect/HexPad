"""Cursor analógico: zona muerta radial, curva de respuesta, subpíxel y deslizamiento."""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Rect:
    left: int
    top: int
    width: int
    height: int

    def to_screen(self, px: float, py: float) -> tuple[float, float]:
        return self.left + px / 100 * self.width, self.top + py / 100 * self.height

    def to_percent(self, x: float, y: float) -> tuple[float, float]:
        return (x - self.left) / self.width * 100, (y - self.top) / self.height * 100

    def clamp(self, x: float, y: float) -> tuple[float, float]:
        return (min(max(x, self.left), self.left + self.width - 1),
                min(max(y, self.top), self.top + self.height - 1))


@dataclass(frozen=True)
class CursorSettings:
    deadzone: float = 0.12
    outer_deadzone: float = 0.97
    curve: float = 2.2
    max_speed: float = 2200.0       # px/s con el juego a 1080 de alto
    precision_factor: float = 0.3   # stick derecho = movimiento fino
    glide_ms: float = 70.0
    mode: str = "system"            # "system" (SetCursorPos) | "relative" | "absolute"


def stick_response(x: float, y: float, inner: float, outer: float, curve: float) -> tuple[float, float]:
    """Zona muerta radial + curva exponencial. Devuelve un vector de módulo 0..1."""
    mag = math.hypot(x, y)
    if mag <= inner:
        return 0.0, 0.0
    n = min(max((mag - inner) / (outer - inner), 0.0), 1.0) ** curve
    return x / mag * n, y / mag * n


def _scaled(d: int, gain: float) -> int:
    if d == 0:
        return 0
    v = round(d / gain)
    return v if v != 0 else (1 if d > 0 else -1)


class Glide:
    """Desplazamiento suave (ease-out cúbico) hacia una casilla."""

    def __init__(self, start: tuple[float, float], end: tuple[float, float], t0: float, duration: float):
        self.start, self.end, self.t0, self.duration = start, end, t0, max(duration, 1e-6)

    def at(self, now: float) -> tuple[tuple[float, float], bool]:
        t = min(max((now - self.t0) / self.duration, 0.0), 1.0)
        k = 1 - (1 - t) ** 3
        x = self.start[0] + (self.end[0] - self.start[0]) * k
        y = self.start[1] + (self.end[1] - self.start[1]) * k
        return (x, y), t >= 1.0


class AnalogCursor:
    """Mueve el cursor del juego.

    Modo "relative" (por defecto): manda desplazamientos, como un mouse real.
    Es lo que leen los juegos en Unreal (el cliente nuevo de TFT ignora los
    saltos absolutos). Si el cursor de Windows acompaña, se corrige en lazo
    cerrado; si el juego lo tiene fijo, se sigue la posición estimada.
    Modo "absolute": pone el cursor en una coordenada exacta.

    En ambos casos respeta el mouse físico: si lo movés a mano, sigue desde ahí.
    """

    def __init__(self, backend, settings: CursorSettings):
        self.backend = backend
        self.s = settings
        self._pos: tuple[float, float] | None = None
        self._last_real: tuple[int, int] | None = None
        self._moved_last_tick = False
        self._glide: Glide | None = None
        self._target: tuple[float, float] | None = None   # destino a "asentar" tras deslizarse
        self._settle = 0
        self._last_sent = (0, 0)
        self.gain = 1.0                        # cuánto mueve Windows por cada unidad enviada
        self.tracks_os: bool | None = None     # None = todavía no se sabe
        self.mode = settings.mode              # puede cambiar solo si el juego bloquea un modo
        self.move_blocked = False
        self.on_mode_change = lambda mode: None   # para guardar el modo que funcionó

    @property
    def position(self) -> tuple[float, float]:
        self._sync()
        return self._pos  # type: ignore[return-value]

    def _sync(self) -> None:
        real = self.backend.get_cursor_pos()
        if self._pos is None or self._last_real is None:
            self._pos, self._last_real = (float(real[0]), float(real[1])), real
            return
        moved = real != self._last_real
        if self._moved_last_tick:
            if moved:
                if self.tracks_os is not True:
                    (log.debug if self.tracks_os is not None else log.info)("El cursor de Windows sigue al joystick")
                self.tracks_os = True
                sx, sy = self._last_sent
                mag = sx * sx + sy * sy
                if mag >= 9 and self.mode == "relative":   # aprender la aceleración de Windows
                    ratio = ((real[0] - self._last_real[0]) * sx + (real[1] - self._last_real[1]) * sy) / mag
                    self.gain = 0.6 * self.gain + 0.4 * min(max(ratio, 0.25), 4.0)
                if abs(real[0] - round(self._pos[0])) > 2 or abs(real[1] - round(self._pos[1])) > 2:
                    self._pos = (float(real[0]), float(real[1]))   # aceleración de Windows: corregir
            else:
                if self.tracks_os is not False:
                    (log.debug if self.tracks_os is not None else log.info)("El juego fija el cursor: posición estimada")
                self.tracks_os = False
        elif moved:                      # se movió sin que mandáramos nada: mouse físico
            self._pos = (float(real[0]), float(real[1]))
            self._glide = self._target = None
        self._last_real = real
        self._moved_last_tick = False

    def _emit(self, x: float, y: float, bounds: Rect) -> None:
        x, y = bounds.clamp(x, y)
        ox, oy = self._pos  # type: ignore[misc]
        try:
            self._send_move(x, y, ox, oy)
            self._mark_ok()
        except OSError:
            # Si un modo está bloqueado (Vanguard rechaza el movimiento simulado),
            # probamos los otros en orden en vez de cortar todo.
            for alt in [m for m in ("system", "relative", "absolute") if m != self.mode]:
                log.warning("El juego bloquea el modo '%s'. Pruebo '%s'.", self.mode, alt)
                self.mode = alt
                try:
                    self._send_move(x, y, ox, oy)
                    self._mark_ok()
                    self.on_mode_change(alt)
                    break
                except OSError:
                    continue
            else:
                self.mode = self.s.mode       # nada funcionó: volver al modo configurado, no quedar en el último probado
                self._mark_blocked()
        self._pos = (x, y)

    def _mark_ok(self) -> None:
        if self.move_blocked:
            log.info("El cursor se vuelve a mover")
            self.move_blocked = False

    def _mark_blocked(self) -> None:
        if not self.move_blocked:
            log.error("El juego bloquea todos los modos de movimiento: el joystick no puede mover el cursor.")
        self.move_blocked = True

    def _send_move(self, x: float, y: float, ox: float, oy: float) -> None:
        if self.mode in ("absolute", "system"):
            if (round(x), round(y)) != (round(ox), round(oy)):
                if self.mode == "system":
                    self.backend.set_cursor(round(x), round(y))
                else:
                    self.backend.move_to(round(x), round(y))
                self._moved_last_tick = True
        else:
            dx, dy = round(x) - round(ox), round(y) - round(oy)
            if dx or dy:
                sx, sy = _scaled(dx, self.gain), _scaled(dy, self.gain)
                self.backend.move_by(sx, sy)
                self._last_sent = (sx, sy)
                self._moved_last_tick = True

    @property
    def gliding(self) -> bool:
        return self._glide is not None

    def glide_to(self, target: tuple[float, float], now: float) -> None:
        self._sync()
        self._glide = Glide(self._pos, target, now, self.s.glide_ms / 1000)  # type: ignore[arg-type]
        self._target, self._settle = target, 0

    def update(self, now: float, dt: float, left: tuple[float, float], right: tuple[float, float],
               bounds: Rect) -> None:
        self._sync()
        s = self.s
        lx, ly = stick_response(*left, s.deadzone, s.outer_deadzone, s.curve)
        rx, ry = stick_response(*right, s.deadzone, s.outer_deadzone, s.curve)
        speed = s.max_speed * bounds.height / 1080
        vx = (lx + rx * s.precision_factor) * speed
        vy = (ly + ry * s.precision_factor) * speed
        if vx or vy:
            self._glide = self._target = None
            x, y = self._pos  # type: ignore[misc]
            self._emit(x + vx * dt, y + vy * dt, bounds)
        elif self._glide is not None:
            (x, y), done = self._glide.at(now)
            self._emit(x, y, bounds)
            if done:
                self._glide = None
        elif self._target is not None:
            # Windows puede no mover exactamente lo pedido: corregir unos ticks más.
            tx, ty = bounds.clamp(*self._target)
            px, py = self._pos  # type: ignore[misc]
            self._settle += 1
            if self.tracks_os and self._settle <= 15 and (abs(tx - px) > 1 or abs(ty - py) > 1):
                self._emit(tx, ty, bounds)
            else:
                self._target = None
