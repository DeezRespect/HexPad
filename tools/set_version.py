"""Pone la misma versión en todos lados. Uso: python tools/set_version.py 1.2.3"""
import re
import sys
from pathlib import Path

import build_pages

ROOT = Path(__file__).resolve().parent.parent


def pin_landing(version: str) -> None:
    """Los botones de la landing traen fijo el link a la última versión YA publicada (la anterior a esta).

    Así bajan el .exe aunque la API de GitHub no conteste, y nunca apuntan a un archivo que todavía no
    existe. La página los cambia sola por los de la versión nueva cuando su instalador está subido.
    """
    known = re.findall(r"^## (\d+\.\d+\.\d+)", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), flags=re.M)
    previous = next((v for v in known if v != version), None)
    page = ROOT / "docs" / "index.html"
    if previous is None or not page.exists():
        return
    text = page.read_text(encoding="utf-8")
    for name in (r"HexPad-Setup-{}\.exe", r"HexPad-{}-portable\.zip"):
        old = r"releases/download/v\d+\.\d+\.\d+/" + name.format(r"\d+\.\d+\.\d+")
        new = f"releases/download/v{previous}/" + name.format(previous).replace("\\", "")
        text = re.sub(old, new, text)
    page.write_text(text, encoding="utf-8")


def main(version: str) -> None:
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        sys.exit("Formato: X.Y.Z")
    nums = ", ".join(version.split(".") + ["0"])
    edits = {
        "hexpad/__init__.py": [(r'__version__ = "[^"]+"', f'__version__ = "{version}"')],
        "pyproject.toml": [(r'^version = "[^"]+"', f'version = "{version}"')],
        "installer/version_info.txt": [
            (r"filevers=\([^)]*\)", f"filevers=({nums})"),
            (r"prodvers=\([^)]*\)", f"prodvers=({nums})"),
            (r"'FileVersion', '[^']+'", f"'FileVersion', '{version}'"),
            (r"'ProductVersion', '[^']+'", f"'ProductVersion', '{version}'"),
        ],
    }
    for rel, subs in edits.items():
        p = ROOT / rel
        text = p.read_text(encoding="utf-8")
        for pat, rep in subs:
            text, n = re.subn(pat, rep, text, flags=re.M)
            if n == 0:
                sys.exit(f"No encontré {pat!r} en {rel}")
        p.write_text(text, encoding="utf-8")
    pin_landing(version)
    build_pages.main()                                   # las páginas por idioma copian esos links
    print(f"Versión {version} aplicada")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")
