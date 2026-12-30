"""Lectura del joystick con SDL2 (pygame-ce).

SDL trae el mapeo unificado de controles: Xbox, PS4, PS5, Switch Pro y
genéricos aparecen con los mismos nombres de botones. Soporta conectar y
desconectar en caliente.
"""
from __future__ import annotations

import logging
import os

# Tiene que ir antes de importar pygame: sin esto SDL deja de leer el
# joystick cuando la ventana enfocada es el juego y no nosotros.
os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
# Que Ctrl+C cierre el programa en vez de quedar atrapado por SDL.
os.environ.setdefault("SDL_NO_SIGNAL_HANDLERS", "1")
# Botones por posición, no por la letra impresa: "A" es siempre el de abajo. En los controles de
# Nintendo (A a la derecha, B abajo) SDL usa la letra por defecto y los carteles quedaban cruzados.
os.environ.setdefault("SDL_GAMECONTROLLER_USE_BUTTON_LABELS", "0")

import pygame  # noqa: E402
from pygame._sdl2 import controller as sdl_controller  # noqa: E402

from .gamepad_state import PadState  # noqa: E402

log = logging.getLogger(__name__)

_BUTTON_MAP = {
    "A": pygame.CONTROLLER_BUTTON_A, "B": pygame.CONTROLLER_BUTTON_B,
    "X": pygame.CONTROLLER_BUTTON_X, "Y": pygame.CONTROLLER_BUTTON_Y,
    "LB": pygame.CONTROLLER_BUTTON_LEFTSHOULDER, "RB": pygame.CONTROLLER_BUTTON_RIGHTSHOULDER,
    "BACK": pygame.CONTROLLER_BUTTON_BACK, "START": pygame.CONTROLLER_BUTTON_START,
    "GUIDE": pygame.CONTROLLER_BUTTON_GUIDE,
    "L3": pygame.CONTROLLER_BUTTON_LEFTSTICK, "R3": pygame.CONTROLLER_BUTTON_RIGHTSTICK,
    "DPAD_UP": pygame.CONTROLLER_BUTTON_DPAD_UP, "DPAD_DOWN": pygame.CONTROLLER_BUTTON_DPAD_DOWN,
    "DPAD_LEFT": pygame.CONTROLLER_BUTTON_DPAD_LEFT, "DPAD_RIGHT": pygame.CONTROLLER_BUTTON_DPAD_RIGHT,
}
_AXIS_MAX = 32767.0


class Gamepad:
    def __init__(self, trigger_press: float = 0.45, trigger_release: float = 0.30):
        pygame.display.init()  # necesario para el bombeo de eventos; no abre ventana
        sdl_controller.init()
        self._pad = None
        self._press, self._release = trigger_press, trigger_release
        self._lt_on = self._rt_on = False
        self._preferred = "auto"
        self._current: str | None = None         # nombre (con número si hay repetidos) del que se usa
        self._count = -1
        self._opened: list = []
        self.names: tuple[str, ...] = ()         # todos los conectados
        self._scan()

    def set_thresholds(self, press: float, release: float) -> None:
        self._press, self._release = press, release

    @property
    def name(self) -> str | None:
        return self._pad.name if self._pad else None

    def prefer(self, name: str) -> None:
        """Qué joystick usar si hay más de uno ("auto" = el primero). Si ese no está, se usa otro."""
        if name != self._preferred:
            self._preferred = name
            if name == "auto":
                self._pad = None                 # vuelve al primero
            self._scan()

    @property
    def current(self) -> str | None:
        """El que se usa, como figura en `names`."""
        return self._current if self._pad is not None else None

    def _scan(self) -> None:
        self._count = sdl_controller.get_count()
        # Se abren todos: pygame no da el nombre sin abrir, y devuelve el mismo objeto si ya estaba
        # abierto (cerrar uno para "probar" cerraría también el que se está usando).
        found: dict[str, object] = {}
        for i in range(self._count):
            if sdl_controller.is_controller(i):
                pad = sdl_controller.Controller(i)
                name = pad.name or "?"
                label, n = name, 2
                while label in found:                    # dos iguales: "DualSense", "DualSense (2)"
                    label, n = f"{name} ({n})", n + 1
                found[label] = pad
        self.names, self._opened = tuple(found), list(found.values())
        if not found:
            self._pad = self._current = None
            return
        want = self._preferred if self._preferred in found else None
        now = next((label for label, pad in found.items() if pad is self._pad), None)
        if now is not None and want in (None, now):
            self._current = now                          # el que estaba sigue bien
            return
        self._current = want or next(iter(found))
        self._pad = found[self._current]
        self._lt_on = self._rt_on = False
        log.info("Joystick conectado: %s", self._current)

    def poll(self) -> PadState | None:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                raise KeyboardInterrupt
        if self._pad is not None and not self._pad.attached():
            log.warning("Joystick desconectado")
            self._pad = None
        if self._pad is None or sdl_controller.get_count() != self._count:    # se conectó o se fue alguno
            self._scan()
        if self._pad is None:
            return None

        p = self._pad
        pressed = {name for name, code in _BUTTON_MAP.items() if p.get_button(code)}
        lt = max(p.get_axis(pygame.CONTROLLER_AXIS_TRIGGERLEFT) / _AXIS_MAX, 0.0)
        rt = max(p.get_axis(pygame.CONTROLLER_AXIS_TRIGGERRIGHT) / _AXIS_MAX, 0.0)
        # Gatillos como botones, con histéresis para que no "tiemblen".
        self._lt_on = lt >= (self._release if self._lt_on else self._press)
        self._rt_on = rt >= (self._release if self._rt_on else self._press)
        if self._lt_on:
            pressed.add("LT")
        if self._rt_on:
            pressed.add("RT")

        def ax(code: int) -> float:
            return max(-1.0, p.get_axis(code) / _AXIS_MAX)

        return PadState(
            frozenset(pressed),
            (ax(pygame.CONTROLLER_AXIS_LEFTX), ax(pygame.CONTROLLER_AXIS_LEFTY)),
            (ax(pygame.CONTROLLER_AXIS_RIGHTX), ax(pygame.CONTROLLER_AXIS_RIGHTY)),
            lt, rt,
        )

    def rumble(self, low: float, high: float, ms: int) -> None:
        if self._pad is not None:
            try:
                self._pad.rumble(low, high, ms)
            except pygame.error:
                pass

    def close(self) -> None:
        sdl_controller.quit()
        pygame.quit()
