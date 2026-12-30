"""Prueba de punta a punta del instalador y del zip portable, en un Windows de verdad.

La corre GitHub Actions en cada push y antes de publicar cada versión:
  1. instala en silencio y revisa que estén los archivos
  2. abre HexPad.exe en modo "self-test": ventana WebView2, interfaz, servicio, SDL y superposición
  3. desinstala y revisa que no quede el programa
  4. abre el portable y revisa que guarde sus ajustes en su propia carpeta

Uso (consola como administrador, después de compilar): python tools/smoke_test.py 1.3.0
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

DIST = Path(__file__).resolve().parent.parent / "dist"
SILENT = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]


class Failed(Exception):
    pass


def check(cond, what: str) -> None:
    print(("  ok    " if cond else "  FALLA ") + what, flush=True)
    if not cond:
        raise Failed(what)


def run(cmd: list, timeout: float, what: str) -> int:
    try:
        return subprocess.run([str(c) for c in cmd], timeout=timeout, check=False).returncode
    except subprocess.TimeoutExpired:
        raise Failed(f"{what}: no terminó en {timeout:.0f} s") from None


def self_test(exe: Path, version: str, work: Path, extra: list) -> None:
    out, data = work / "self-test.json", None
    if "--data" in extra:
        data = Path(extra[extra.index("--data") + 1])
    log = (data or exe.parent) / "hexpad.log"
    try:
        run([exe, "self-test", "--out", out, *extra], 240, "HexPad.exe")
        check(out.exists(), "HexPad.exe abrió y escribió el resultado")
        result = json.loads(out.read_text(encoding="utf-8"))
        print("  resultado:", json.dumps(result, ensure_ascii=False))
        check(result["version"] == version, f"versión {version}")
        check(result["ok"], "ventana, interfaz, servicio y superposición")
    except Failed:
        if log.exists():
            print(f"---- {log} ----\n{log.read_text(encoding='utf-8', errors='replace')[-8000:]}\n----")
        raise


def wait_gone(path: Path, seconds: float = 90) -> bool:
    end = time.monotonic() + seconds          # el desinstalador sigue en otro proceso y vuelve antes de terminar
    while path.exists() and time.monotonic() < end:
        time.sleep(1)
    return not path.exists()


def main(version: str) -> None:
    if sys.platform != "win32":
        sys.exit("Esta prueba solo corre en Windows")
    work = Path(tempfile.mkdtemp(prefix="hexpad-smoke-"))
    app = Path(os.environ["ProgramFiles"]) / "HexPad"

    print("Instalador", flush=True)
    log = work / "setup.log"
    code = run([DIST / f"HexPad-Setup-{version}.exe", *SILENT, f"/LOG={log}"], 300, "el instalador")
    if code != 0 and log.exists():
        print(log.read_text(encoding="utf-8", errors="replace")[-5000:])
    check(code == 0, "instala sin errores")
    check((app / "HexPad.exe").exists(), f"está en {app}")
    self_test(app / "HexPad.exe", version, work, ["--data", work / "data"])
    check(run([app / "unins000.exe", *SILENT], 120, "el desinstalador") == 0, "desinstala sin errores")
    check(wait_gone(app / "HexPad.exe"), "no queda HexPad.exe")

    print("Portable", flush=True)
    with zipfile.ZipFile(DIST / f"HexPad-{version}-portable.zip") as z:
        z.extractall(work / "portable")
    root = work / "portable" / "HexPad"
    (work / "self-test.json").unlink()
    self_test(root / "HexPad.exe", version, work, [])
    check((root / "config.toml").exists(), "guarda los ajustes en su carpeta")
    shutil.rmtree(work, ignore_errors=True)
    print("Todo bien.")


if __name__ == "__main__":
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else "")
    except Failed as e:
        sys.exit(f"\nFALLÓ: {e}")
