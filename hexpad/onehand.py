"""Modo de una mano: todo HexPad con un solo lado del joystick.

Los dos lados son espejo uno del otro, así que alcanza con decir qué botón cumple cada rol:

                    mano izquierda     mano derecha
  flechas           D-pad              botones de la derecha (Y arriba, A abajo, X izq., B der.)
  gatillo           LT                 RT               clic; mantener = arrastrar
  stick (apretar)   L3                 R3               un toque agarra, otro suelta
  chico             BACK               START            mejoras; dentro de una capa, salir
  modificador       LB                 RB               segunda capa: se mantiene o se toca una vez

El cursor lo mueve el stick de ese lado. Con el modificador mantenido, el mismo stick va lento.
El otro lado queda sin función, para que un roce contra el cuerpo o la mesa no haga nada.
"""
from __future__ import annotations

from dataclasses import dataclass

MODES = ("off", "left", "right")
SECTIONS = {"off": "bindings", "left": "bindings_left", "right": "bindings_right"}   # sección de config.toml


@dataclass(frozen=True)
class Side:
    up: str
    down: str
    left: str
    right: str
    trigger: str
    stick: str
    small: str
    modifier: str


SIDES = {
    "left": Side("DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT", "LT", "L3", "BACK", "LB"),
    "right": Side("Y", "A", "X", "B", "RT", "R3", "START", "RB"),
}


def preset(mode: str) -> dict[str, str]:
    """Botones de fábrica del modo de una mano (como en [bindings] de config.toml)."""
    s = SIDES[mode]
    m = s.modifier
    return {
        s.up: "snap:up", s.down: "snap:down", s.left: "snap:left", s.right: "snap:right",
        s.trigger: "mouse:left", s.stick: "grab", s.small: "layer:augments",
        f"{m}+{s.up}": "jump:board", f"{m}+{s.down}": "jump:shop",
        f"{m}+{s.left}": "jump:items", f"{m}+{s.right}": "jump:players",
        f"{m}+{s.trigger}": "key:reroll", f"{m}+{s.stick}": "key:buy_xp", f"{m}+{s.small}": "layer:menu",
    }


def layer_exit(mode: str) -> str:
    """Botón que sale de una capa abierta."""
    return "B" if mode == "off" else SIDES[mode].small


def layer_shortcuts(mode: str) -> dict[str, dict[str, str]]:
    """Atajos dentro de una capa: el botón lleva el cursor al punto y hace clic ahí."""
    if mode == "off":
        return {"menu": {"Y": "accept", "X": "cancel"}}
    return {"menu": {SIDES[mode].stick: "accept"}}


def calibration_buttons(mode: str) -> tuple[str, str, str]:
    """(marcar, saltear o volver, cancelar)."""
    if mode == "off":
        return "A", "B", "START"
    s = SIDES[mode]
    return s.trigger, s.stick, s.small


def sticks(mode: str, state) -> tuple[tuple[float, float], tuple[float, float]]:
    """(stick del cursor, stick fino) según el modo."""
    if mode == "off":
        return state.left, state.right
    main = state.left if mode == "left" else state.right
    still = (0.0, 0.0)
    return (still, main) if SIDES[mode].modifier in state.buttons else (main, still)
