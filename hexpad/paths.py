"""Dónde viven los archivos del usuario.

- Normal: %APPDATA%\\HexPad (Windows) o ~/.config/hexpad (otros).
- Portable: si hay un archivo "portable.txt" junto al .exe, todo queda en esa carpeta.
La primera vez se copian los valores por defecto que vienen dentro del programa.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

DEFAULTS = Path(__file__).resolve().parent / "defaults"
CONFIG_NAME, LAYOUT_NAME, LOG_NAME = "config.toml", "layout.toml", "hexpad.log"


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def user_dir() -> Path:
    if (app_dir() / "portable.txt").exists():
        return app_dir()
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home())) / "HexPad"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "hexpad"


class UserFiles:
    def __init__(self, root: Path | None = None):
        self.root = root or user_dir()
        self.config = self.root / CONFIG_NAME
        self.layout = self.root / LAYOUT_NAME
        self.log = self.root / LOG_NAME

    def ensure(self) -> UserFiles:
        self.root.mkdir(parents=True, exist_ok=True)
        for name, dst in ((CONFIG_NAME, self.config), (LAYOUT_NAME, self.layout)):
            if not dst.exists():
                shutil.copy(DEFAULTS / name, dst)
        return self

    def restore_defaults(self, which: str = "both") -> None:
        """Vuelve a los valores de fábrica, guardando copia de lo anterior."""
        pairs = {"config": [(CONFIG_NAME, self.config)], "layout": [(LAYOUT_NAME, self.layout)]}
        for name, dst in pairs.get(which, pairs["config"] + pairs["layout"]):
            if dst.exists():
                shutil.copy(dst, dst.with_suffix(dst.suffix + ".bak"))
            shutil.copy(DEFAULTS / name, dst)
