"""Dónde viven los archivos del usuario.

- Normal: %APPDATA%\\HexPad (Windows) o ~/.config/hexpad (otros).
- Portable: si hay un archivo "portable.txt" junto al .exe, todo queda en esa carpeta.
La primera vez se copian los valores por defecto que vienen dentro del programa.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import sys
import tomllib
from pathlib import Path

log = logging.getLogger(__name__)

DEFAULTS = Path(__file__).resolve().parent / "defaults"
CONFIG_NAME, LAYOUT_NAME, LOG_NAME = "config.toml", "layout.toml", "hexpad.log"


# Huellas de las casillas de fábrica de cada versión publicada (layout_digest de defaults/layout.toml).
# Si el layout.toml del usuario es igual a alguna, nunca lo tocó: se le pone el de esta versión. Así las
# correcciones por un parche de TFT llegan a todos, y las calibraciones propias quedan como estaban.
# Al cambiar defaults/layout.toml hay que SUMAR acá la huella nueva (un test avisa cuál es), sin sacar ninguna.
FACTORY_LAYOUTS = (
    "a1e834c9bad555ed",      # 1.0.0
    "f25b1ac796459164",      # 1.1.0, 1.2.0, 1.3.0
)


def layout_digest(path: Path) -> str | None:
    """Huella de los datos de un layout: no cambia por comentarios, espacios ni saltos de línea."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8-sig"))
        return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16]
    except (OSError, ValueError, TypeError, RecursionError):      # no se puede leer: no es de fábrica
        return None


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

    def layout_for(self, aspect: str) -> Path:
        """Calibración propia de una proporción de pantalla (puede no existir: se usa layout.toml)."""
        return self.root / f"layout-{aspect}.toml"

    def ensure(self) -> UserFiles:
        self.root.mkdir(parents=True, exist_ok=True)
        for name, dst in ((CONFIG_NAME, self.config), (LAYOUT_NAME, self.layout)):
            if not dst.exists():
                shutil.copy(DEFAULTS / name, dst)
        self._refresh_factory_layout()
        return self

    def _refresh_factory_layout(self) -> None:
        mine = layout_digest(self.layout)
        if mine not in FACTORY_LAYOUTS or mine == layout_digest(DEFAULTS / LAYOUT_NAME):
            return
        tmp = self.layout.with_name(self.layout.name + ".tmp")
        try:
            shutil.copy(DEFAULTS / LAYOUT_NAME, tmp)
            os.replace(tmp, self.layout)
            log.info("Casillas de fábrica actualizadas a las de esta versión")
        except OSError as e:                 # archivo en uso: se intenta de nuevo la próxima vez que se abra
            log.warning("No pude actualizar las casillas de fábrica: %s", e)

    def own_layouts(self, aspect: str) -> dict[str, Path]:
        """Las calibraciones hechas por el usuario: {proporción: archivo}. Las de fábrica no cuentan.

        layout.toml calibrado es de antes de la 1.3 y no dice de qué pantalla: se toma por `aspect`.
        """
        out = {p.stem.removeprefix("layout-"): p for p in sorted(self.root.glob("layout-*.toml"))}
        if aspect not in out and layout_digest(self.layout) not in (None, *FACTORY_LAYOUTS):
            out[aspect] = self.layout
        return out

    def restore_defaults(self, which: str = "both") -> None:
        """Vuelve a los valores de fábrica, guardando copia de lo anterior."""
        pairs = {"config": [(CONFIG_NAME, self.config)], "layout": [(LAYOUT_NAME, self.layout)]}
        for name, dst in pairs.get(which, pairs["config"] + pairs["layout"]):
            if dst.exists():
                shutil.copy(dst, dst.with_suffix(dst.suffix + ".bak"))
            shutil.copy(DEFAULTS / name, dst)
        if which != "config":
            for own in list(self.root.glob("layout-*.toml")):      # las de cada proporción quedan como .bak
                own.replace(own.with_name(own.name + ".bak"))
