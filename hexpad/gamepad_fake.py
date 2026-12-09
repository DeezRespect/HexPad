"""Joystick simulado para tests (sin SDL)."""
from __future__ import annotations

from .gamepad_state import PadState


class FakePad:
    name = "Fake"

    def __init__(self):
        self.state = PadState(frozenset(), (0.0, 0.0), (0.0, 0.0), 0.0, 0.0)
        self.rumbles: list[tuple] = []

    def set(self, buttons, left=(0.0, 0.0), right=(0.0, 0.0)) -> None:
        self.state = PadState(frozenset(buttons), left, right, 0.0, 0.0)

    def poll(self) -> PadState:
        return self.state

    def rumble(self, low, high, ms) -> None:
        self.rumbles.append((low, high, ms))
