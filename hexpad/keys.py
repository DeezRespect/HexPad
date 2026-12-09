"""Nombres de teclas -> virtual-key codes de Windows."""
from __future__ import annotations

VK: dict[str, int] = {
    **{chr(c).lower(): c for c in range(ord("A"), ord("Z") + 1)},
    **{str(d): 0x30 + d for d in range(10)},
    **{f"f{i}": 0x6F + i for i in range(1, 13)},
    "space": 0x20, "esc": 0x1B, "escape": 0x1B, "tab": 0x09, "enter": 0x0D,
    "backspace": 0x08, "shift": 0x10, "ctrl": 0x11, "alt": 0x12,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "insert": 0x2D, "delete": 0x2E, "`": 0xC0,
}
# Teclas que necesitan la bandera "extended" al mandarse por scancode.
EXTENDED = {"up", "down", "left", "right", "home", "end", "pageup", "pagedown", "insert", "delete"}
KEY_NAMES = frozenset(VK)
