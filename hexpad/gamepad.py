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
        self._scan()

    def set_thresholds(self, press: float, release: float) -> None:
        self._press, self._release = press, release

    @property
    def name(self) -> str | None:
        return self._pad.name if self._pad else None

    def _scan(self) -> None:
        for i in range(sdl_controller.get_count()):
            if sdl_controller.is_controller(i):
                self._pad = sdl_controller.Controller(i)
                log.info("Joystick conectado: %s", self._pad.name)
                return
        self._pad = None

    def poll(self) -> PadState | None:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                raise KeyboardInterrupt
        if self._pad is not None and not self._pad.attached():
            log.warning("Joystick desconectado")
            self._pad = None
        if self._pad is None:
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
