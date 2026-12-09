"""Pone la misma versión en todos lados. Uso: python tools/set_version.py 1.2.3"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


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
    print(f"Versión {version} aplicada")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")
