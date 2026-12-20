"""Resolución de botones -> acciones: combos con modificador, mantener y repetición."""
from __future__ import annotations

from dataclasses import dataclass, field

BUTTONS: tuple[str, ...] = (
    "A", "B", "X", "Y", "LB", "RB", "LT", "RT", "BACK", "START", "GUIDE",
    "L3", "R3", "DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT",
)
_ORDER = {b: i for i, b in enumerate(BUTTONS)}

ACTION_KINDS = ("mouse", "key", "snap", "jump", "pause", "layer")
MOUSE_BUTTONS = ("left", "right", "middle")
DIRECTIONS = ("up", "down", "left", "right")


@dataclass(frozen=True)
class Action:
    kind: str
    arg: str = ""
    name: str = field(default="", compare=False)   # alias de [keys], solo para mostrar

    @property
    def holdable(self) -> bool:
        """Se refleja 1:1: baja al apretar, sube al soltar."""
        return self.kind in ("mouse", "key")

    @property
    def repeats(self) -> bool:
        return self.kind == "snap"

    def __str__(self) -> str:
        return f"{self.kind}:{self.arg}" if self.arg else self.kind


@dataclass(frozen=True)
class Event:
    type: str  # "press" | "repeat" | "release"
    action: Action
    button: str = ""   # botón físico que lo generó (p. ej. "RT")


@dataclass
class _Active:
    action: Action
    next_repeat: float | None = None


@dataclass
class BindingResolver:
    bindings: dict[str, Action]
    modifiers: tuple[str, ...] = ("LB",)
    repeat_delay: float = 0.26
    repeat_interval: float = 0.085
    _prev: frozenset[str] = field(default_factory=frozenset)
    _active: dict[str, _Active] = field(default_factory=dict)

    def update(self, pressed: frozenset[str], now: float) -> list[Event]:
        events: list[Event] = []

        for b in sorted(self._prev - pressed, key=_ORDER.get):
            st = self._active.pop(b, None)
            if st and st.action.holdable:
                events.append(Event("release", st.action, b))

        for b in sorted(pressed - self._prev, key=_ORDER.get):
            if b in self.modifiers:
                continue
            action = None
            mod = next((m for m in self.modifiers if m in pressed), None)
            if mod is not None:
                action = self.bindings.get(f"{mod}+{b}")
            if action is None:
                action = self.bindings.get(b)
            if action is None:
                continue
            nxt = now + self.repeat_delay if action.repeats else None
            self._active[b] = _Active(action, nxt)
            events.append(Event("press", action, b))

        for b, st in self._active.items():
            if st.next_repeat is not None and now >= st.next_repeat:
                events.append(Event("repeat", st.action, b))
                st.next_repeat = now + self.repeat_interval

        self._prev = pressed
        return events

    def release_all(self) -> list[Event]:
        events = [Event("release", st.action, b) for b, st in self._active.items() if st.action.holdable]
        self._active.clear()
        return events
