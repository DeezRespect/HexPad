"""Loop principal: lee el joystick, resuelve acciones y las manda al juego."""
from __future__ import annotations

import logging
import time

from . import onehand
from .bindings import Action, BindingResolver, Event
from .config import Config
from .cursor import AnalogCursor, Rect
from .layout import Layout, Slot

log = logging.getLogger(__name__)

DRAG_BUTTON = "RT"   # con drag_toggle, este botón agarra con un toque y suelta con otro
LAYER_HOME = {"menu": "play", "augments": "card2"}
# Clic en estos puntos: la capa se cierra sola y el cursor vuelve a donde estaba en el juego.
CLOSES_LAYER = {("menu", "accept"), ("augments", "card1"), ("augments", "card2"), ("augments", "card3")}
# Clic en un modo: lo siguiente es Start, que está donde Play.
AFTER_CLICK = {("menu", m): "play" for m in ("normal", "ranked", "double_up", "tockers_trials")}
CLICK = Action("mouse", "left")
LATCH = "latch"        # "botón" que sostiene el clic cuando RT agarra con un toque (drag_toggle)
ARRIVE_PX = 8          # un atajo solo hace clic si el cursor llegó a menos de esto del destino (o 1,2 % del ancho)


class Engine:
    def __init__(self, cfg: Config, layout: Layout, pad, backend):
        self.cfg, self.pad, self.backend = cfg, pad, backend
        self.full_layout = layout
        self.layout = layout.layer("game") or layout     # el juego: tablero, banco, tienda...
        self.layer = "game"                              # o "menu" / "augments" mientras están abiertas
        self._return_slot: Slot | None = None
        self._pending_click: Slot | None = None          # atajo: clic cuando el cursor llegue
        self._stale: set[Action] = set()                 # su "soltar" falló: se reintenta en cada ciclo
        self.bindings = BindingResolver(cfg.bindings, cfg.modifiers, cfg.repeat_delay, cfg.repeat_interval,
                                        sticky=cfg.sticky)
        self._exit_button = onehand.layer_exit(cfg.one_hand)
        self._shortcuts = onehand.layer_shortcuts(cfg.one_hand)
        self._drag_toggle = cfg.drag_toggle and cfg.one_hand == "off"   # con una mano está la acción "grab"
        self.cursor = AnalogCursor(backend, cfg.cursor)
        self.mode_changed: str | None = None
        self.cursor.on_mode_change = lambda m: setattr(self, "mode_changed", m)
        self.paused = cfg.start_paused
        self._down: set[Action] = set()          # lo que realmente está apretado en Windows
        self._holders: dict[Action, set[str]] = {}   # qué botones sostienen cada acción (A y RT pueden ser el mismo clic)
        self._slot: Slot | None = None
        self._last_in_zone: dict[str, Slot] = {}
        self._rect: Rect | None = None
        self._rect_checked = -1.0
        self._was_active = False
        self.focused = False
        self.game_focused = False
        self.running = True

    # ---------- utilidades ----------
    def _bounds(self, now: float) -> Rect:
        if now - self._rect_checked > 1.0 or self._rect is None:
            self._rect_checked = now
            self._rect = self.backend.game_rect(self.cfg.window) or self.backend.screen_rect()
            if self._rect.height > 0:     # la navegación mide distancias con la proporción real
                self.full_layout.set_aspect(min(4.0, max(1.0, self._rect.width / self._rect.height)))
        return self._rect

    def _buzz(self, low: float, high: float, ms: int) -> None:
        if self.cfg.rumble:
            self.pad.rumble(low, high, ms)

    def _release_everything(self) -> None:
        self.bindings.release_all()
        self._holders.clear()
        failed = None
        for a in list(self._down):          # intenta soltar todo, aunque alguna falle
            try:
                self._output(a, False)
            except OSError as e:
                failed = failed or e
        if failed is not None:
            raise failed

    def _output(self, action: Action, down: bool) -> None:
        if down and action in self._stale:
            self._output(action, False)      # primero el "soltar" que había quedado pendiente
        if down == (action in self._down):
            return
        try:
            if action.kind == "mouse":
                self.backend.mouse(action.arg, down)
            else:
                self.backend.key(action.arg, down)
        except OSError:
            if not down:
                self._stale.add(action)       # Windows no lo soltó: se reintenta, no se pierde
            raise
        (self._down.add if down else self._down.discard)(action)
        if not down:
            self._stale.discard(action)

    def ignore_held(self, buttons) -> None:
        """Los botones que ya están apretados no cuentan hasta soltarlos.

        Al salir de la calibración con START o confirmar el último punto con A, ese mismo
        botón no tiene que llegar al juego como Esc o como clic.
        """
        self.bindings._prev = frozenset(buttons)

    def adopt_pending(self, old: Engine) -> None:
        """Al reemplazar el motor: lo que el anterior no pudo soltar, lo sigue intentando este."""
        self._down |= old._down
        self._stale |= old._down

    def _retry_stale(self) -> None:
        """Reintenta soltar lo que Windows rechazó antes, para que nada quede apretado."""
        for a in list(self._stale):
            self._output(a, False)

    # ---------- navegación ----------
    def _go(self, slot: Slot, now: float) -> None:
        if self._slot is None or slot.zone != self._slot.zone:
            self._buzz(0.0, 0.25, 35)
        self._slot = slot
        self._last_in_zone[slot.zone] = slot
        self.cursor.glide_to(self._bounds(now).to_screen(slot.x, slot.y), now)
        log.debug("→ %s", slot.label)

    @property
    def _nav(self) -> Layout:
        """Las casillas que se navegan ahora: las del juego o las de la capa abierta."""
        if self.layer == "game":
            return self.layout
        return self.full_layout.layer(self.layer) or self.layout

    def _snap(self, direction: str, now: float) -> None:
        if self.cursor.gliding and self._slot is not None and self._slot in self._nav.slots:
            near = self._slot         # todavía viajando (glide_ms alto + repetición): seguir desde el destino
        else:
            rect = self._bounds(now)
            px, py = rect.to_percent(*self.cursor.position)
            near, dist = self._nav.nearest(px, py)
            if dist > self.cfg.snap_radius:
                self._go(near, now)       # primer toque: engancha a la grilla
                return
        target = self._nav.neighbor(near, direction)
        if target is None:
            self._buzz(0.35, 0.0, 40)  # tope: no hay nada en esa dirección
            return
        self._go(target, now)

    def _jump(self, zone: str, now: float) -> None:
        if self.layer != "game":
            self._close_layer(now, restore=False)
        slot = self._last_in_zone.get(zone) or self.layout.home(zone)
        if slot is None:
            log.warning("La zona '%s' no está definida en el layout", zone)
            return
        self._go(slot, now)

    # ---------- capas (menú, mejoras) ----------
    def _toggle_layer(self, name: str, now: float) -> None:
        if self.layer == name:
            self._close_layer(now)
            return
        nav = self.full_layout.layer(name)
        if nav is None:
            log.warning("La capa '%s' no tiene casillas en el layout", name)
            self._buzz(0.35, 0.0, 40)
            return
        if self._down:                       # algo agarrado: abrir la capa lo dejaría colgado
            log.info("No abro la capa '%s' con un botón apretado", name)
            self._buzz(0.35, 0.0, 40)
            return
        if self.layer == "game":
            self._return_slot = self._slot
        self._pending_click = None           # un atajo en vuelo era de la capa anterior
        self.layer = name
        log.info("Capa: %s", name)
        self._buzz(0.0, 0.5, 70)
        home = nav.named(name, LAYER_HOME.get(name, "")) or nav.slots[0]
        self._go(home, now)

    def _close_layer(self, now: float, restore: bool = True) -> None:
        if self.layer == "game":
            return
        self.layer = "game"
        self._pending_click = None
        log.info("Capa: game")
        self._buzz(0.3, 0.0, 60)
        back, self._return_slot = self._return_slot, None
        self._slot = None
        if restore and back is not None:
            self._go(back, now)

    def _shortcut(self, name: str, now: float) -> None:
        """Atajo de capa: lleva el cursor al punto y hace clic cuando llega."""
        slot = self._nav.named(self.layer, name)
        if slot is None:
            log.warning("La capa '%s' no tiene el punto '%s'", self.layer, name)
            return
        self._go(slot, now)
        self._pending_click = slot

    def _click_when_arrived(self, now: float) -> None:
        if self._pending_click is None or self.cursor.gliding:
            return
        slot, self._pending_click = self._pending_click, None
        rect = self._bounds(now)
        tx, ty = rect.to_screen(slot.x, slot.y)
        cx, cy = self.cursor.position
        if max(abs(cx - tx), abs(cy - ty)) > max(ARRIVE_PX, rect.width * 0.012):
            # El viaje se cortó (stick o mouse físico): el clic caería en otro lado. Se descarta.
            log.info("Atajo cancelado: el cursor no llegó a %s", slot.label)
            self._buzz(0.35, 0.0, 40)
            return
        self._output(CLICK, True)
        self._output(CLICK, False)
        self._after_click(now, slot)

    def _reset_layer(self) -> None:
        """Vuelve al juego sin mover el cursor (pausa, calibración o cambio de modo)."""
        self._pending_click = None
        if self.layer != "game":
            self.layer, self._return_slot, self._slot = "game", None, None
            log.info("Capa: game")

    def _after_click(self, now: float, slot: Slot | None = None) -> None:
        near = slot
        if near is None:
            px, py = self._bounds(now).to_percent(*self.cursor.position)
            near, dist = self._nav.nearest(px, py)
            if dist > self.cfg.snap_radius:
                return
        key = (near.zone, near.name)
        if key in CLOSES_LAYER:
            self._close_layer(now)
        elif key in AFTER_CLICK:
            target = self._nav.named(near.zone, AFTER_CLICK[key])
            if target is not None:
                self._go(target, now)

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
        # Sin joystick no hay tick: el foco se actualiza acá para que el cartel de la capa
        # no quede encima de otras ventanas.
        self._pending_click = None            # un atajo en vuelo no hace clic solo al reconectar
        self.game_focused = self.backend.game_focused(self.cfg.window)
        if self._down:
            self._release_everything()

    def release(self) -> None:
        try:
            self._release_everything()
        finally:
            self._reset_layer()

    def _toggle_latch(self, a: Action) -> None:
        """Un toque lo deja apretado y otro lo suelta (arrastrar sin mantener)."""
        holders = self._holders.setdefault(a, set())
        if LATCH in holders:
            holders.discard(LATCH)
            if not holders:
                self._output(a, False)
        elif not holders:                         # si otro botón ya lo sostiene, no se lo pisa
            holders.add(LATCH)
            self._output(a, True)

    # ---------- eventos ----------
    def _handle(self, ev: Event, active: bool, now: float) -> None:
        a = ev.action
        if a.kind == "pause" and ev.type == "press":
            self.toggle_pause()
            return
        if not active:
            return
        in_layer = self.layer != "game"
        if a.kind == "layer" and not (in_layer and ev.button == self._exit_button):
            if ev.type == "press":
                self._toggle_layer(a.arg, now)
            return
        shortcut = self._shortcuts.get(self.layer, {}).get(ev.button)
        # El botón solo (no un combo con LB) reemplaza su acción normal dentro de la capa.
        if shortcut and self.cfg.bindings.get(ev.button) == a:
            if ev.type == "press":
                self._shortcut(shortcut, now)
            return
        if in_layer and ev.button == self._exit_button:
            if ev.type == "press":                # B sale de la capa, no hace clic derecho
                self._close_layer(now)
            return
        if a.kind == "grab":
            if in_layer:
                self._buzz(0.35, 0.0, 40)         # en una capa no hay nada que arrastrar
            elif ev.type == "press":
                self._toggle_latch(CLICK)
        elif a.holdable and self._drag_toggle and ev.button == DRAG_BUTTON and not in_layer:
            holders = self._holders.setdefault(a, set())
            if ev.type == "press":                # soltar el gatillo no hace nada
                self._toggle_latch(a)
            elif ev.button in holders:            # se apretó dentro de una capa, que ya se cerró: soltar normal
                holders.discard(ev.button)
                if not holders:
                    self._output(a, False)
        elif a.holdable:
            holders = self._holders.setdefault(a, set())
            if ev.type == "release":
                was_held = ev.button in holders
                holders.discard(ev.button)
                holders.discard(LATCH)            # un clic con A también suelta lo agarrado con un toque de RT
                if holders:                       # otro botón lo sigue sosteniendo (A + RT)
                    return
                was_down = a in self._down
                self._output(a, False)
                # Solo si el clic de verdad pasó acá (no si se apretó con el juego en segundo plano).
                if (in_layer and was_held and was_down and a.kind == "mouse" and a.arg == "left"):
                    self._after_click(now)
            else:
                holders.add(ev.button)
                self._output(a, True)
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
        self.game_focused = self.backend.game_focused(self.cfg.window)   # el servicio lo reusa
        focused = not self.cfg.only_when_focused or self.game_focused
        self.focused = focused
        active = focused and not self.paused
        if self._was_active and not active:
            self._release_everything()           # la capa queda abierta: esperar la cola en otra ventana es normal
            self._pending_click = None
        self._was_active = active
        if active and self._stale:
            self._retry_stale()

        latched = self.bindings.latched
        for ev in self.bindings.update(state.buttons, now):
            self._handle(ev, active, now)
        if active and self.bindings.latched and not latched:
            self._buzz(0.0, 0.5, 60)              # la segunda capa quedó lista para el próximo botón
        if focused and not self.paused:
            self.cursor.update(now, dt, *onehand.sticks(self.cfg.one_hand, state), self._bounds(now))
            self._click_when_arrived(now)

    def run(self) -> None:
        period = 1.0 / self.cfg.tick_rate
        last = time.perf_counter()
        waiting_logged = False
        try:
            while self.running:
                now = time.perf_counter()
                dt = min(now - last, 0.05)
                last = now
                try:
                    self.tick(now, dt)
                except OSError as e:          # Windows bloqueó la entrada: soltar y seguir, no cortar
                    log.warning("Entrada bloqueada: %s", e)
                    try:
                        self._release_everything()
                    except OSError:
                        pass
                    time.sleep(0.5)
                if self.pad.name is None and not waiting_logged:
                    log.info("Esperando joystick... (conectalo cuando quieras)")
                    waiting_logged = True
                elif self.pad.name is not None:
                    waiting_logged = False
                spent = time.perf_counter() - now
                time.sleep(max(period - spent, 0.0) if self.pad.name else 0.25)
        finally:
            self._release_everything()
