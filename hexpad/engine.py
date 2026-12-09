"""Loop principal: lee el joystick, resuelve acciones y las manda al juego."""
from __future__ import annotations

import logging
import time

from .bindings import Action, BindingResolver, Event
from .config import Config
from .cursor import AnalogCursor, Rect
from .layout import Layout, Slot

log = logging.getLogger(__name__)


class Engine:
    def __init__(self, cfg: Config, layout: Layout, pad, backend):
        self.cfg, self.layout, self.pad, self.backend = cfg, layout, pad, backend
        self.bindings = BindingResolver(cfg.bindings, cfg.modifiers, cfg.repeat_delay, cfg.repeat_interval)
        self.cursor = AnalogCursor(backend, cfg.cursor)
        self.mode_changed: str | None = None
        self.cursor.on_mode_change = lambda m: setattr(self, "mode_changed", m)
        self.paused = cfg.start_paused
        self._down: set[Action] = set()          # lo que realmente está apretado en Windows
        self._slot: Slot | None = None
        self._last_in_zone: dict[str, Slot] = {}
        self._rect: Rect | None = None
        self._rect_checked = -1.0
        self._was_active = False
        self.focused = False
        self.running = True

    # ---------- utilidades ----------
    def _bounds(self, now: float) -> Rect:
        if now - self._rect_checked > 1.0 or self._rect is None:
            self._rect_checked = now
            self._rect = self.backend.game_rect(self.cfg.window) or self.backend.screen_rect()
        return self._rect

    def _buzz(self, low: float, high: float, ms: int) -> None:
        if self.cfg.rumble:
            self.pad.rumble(low, high, ms)

    def _release_everything(self) -> None:
        self.bindings.release_all()
        for a in list(self._down):
            self._output(a, False)

    def _output(self, action: Action, down: bool) -> None:
        if down == (action in self._down):
            return
        if action.kind == "mouse":
            self.backend.mouse(action.arg, down)
        else:
            self.backend.key(action.arg, down)
        (self._down.add if down else self._down.discard)(action)

    # ---------- navegación ----------
    def _go(self, slot: Slot, now: float) -> None:
        if self._slot is None or slot.zone != self._slot.zone:
            self._buzz(0.0, 0.25, 35)
        self._slot = slot
        self._last_in_zone[slot.zone] = slot
        self.cursor.glide_to(self._bounds(now).to_screen(slot.x, slot.y), now)
        log.debug("→ %s", slot.label)

    def _snap(self, direction: str, now: float) -> None:
        rect = self._bounds(now)
        px, py = rect.to_percent(*self.cursor.position)
        near, dist = self.layout.nearest(px, py)
        if dist > self.cfg.snap_radius:
            self._go(near, now)       # primer toque: engancha a la grilla
            return
        target = self.layout.neighbor(near, direction)
        if target is None:
            self._buzz(0.35, 0.0, 40)  # tope: no hay nada en esa dirección
            return
        self._go(target, now)

    def _jump(self, zone: str, now: float) -> None:
        slot = self._last_in_zone.get(zone) or self.layout.home(zone)
        if slot is None:
            log.warning("La zona '%s' no está definida en el layout", zone)
            return
        self._go(slot, now)

    # ---------- control externo ----------
    def toggle_pause(self) -> None:
        self.paused = not self.paused
        log.info("%s", "Pausa" if self.paused else "Reanudado")
        if self.paused:
            self._release_everything()
            self._buzz(0.6, 0.6, 180)
        else:
            self._buzz(0.0, 0.5, 60)

    def on_disconnect(self) -> None:
        if self._down:
            self._release_everything()

    def release(self) -> None:
        self._release_everything()

    # ---------- eventos ----------
    def _handle(self, ev: Event, active: bool, now: float) -> None:
        a = ev.action
        if a.kind == "pause" and ev.type == "press":
            self.toggle_pause()
            return
        if not active:
            return
        if a.holdable:
            self._output(a, ev.type != "release")
        elif a.kind == "snap":
            self._snap(a.arg, now)
        elif a.kind == "jump" and ev.type == "press":
            self._jump(a.arg, now)

    def tick(self, now: float, dt: float, state=None) -> None:
        if state is None:
            state = self.pad.poll()
        if state is None:
            self.on_disconnect()
            return
        focused = not self.cfg.only_when_focused or self.backend.game_focused(self.cfg.window)
        self.focused = focused
        active = focused and not self.paused
        if self._was_active and not active:
            self._release_everything()
        self._was_active = active

        for ev in self.bindings.update(state.buttons, now):
            self._handle(ev, active, now)
        if focused and not self.paused:
            self.cursor.update(now, dt, state.left, state.right, self._bounds(now))

    def run(self) -> None:
        period = 1.0 / self.cfg.tick_rate
        last = time.perf_counter()
        waiting_logged = False
        try:
            while self.running:
                now = time.perf_counter()
                dt = min(now - last, 0.05)
                last = now
                self.tick(now, dt)
                if self.pad.name is None and not waiting_logged:
                    log.info("Esperando joystick... (conectalo cuando quieras)")
                    waiting_logged = True
                elif self.pad.name is not None:
                    waiting_logged = False
                spent = time.perf_counter() - now
                time.sleep(max(period - spent, 0.0) if self.pad.name else 0.25)
        finally:
            self._release_everything()
