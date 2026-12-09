from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PadState:
    buttons: frozenset[str]
    left: tuple[float, float]
    right: tuple[float, float]
    lt: float
    rt: float
