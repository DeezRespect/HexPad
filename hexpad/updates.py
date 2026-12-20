"""Aviso de versión nueva.

Al abrir la app se le pregunta a GitHub cuál es el último release publicado (una sola consulta,
sin datos del usuario) y, si es más nuevo, la interfaz muestra un cartel con un link a la página
de descargas. No descarga ni instala nada por su cuenta. Se apaga en los ajustes.
"""
from __future__ import annotations

import json
import logging
import threading
import urllib.request

from . import REPO_URL, __version__

log = logging.getLogger(__name__)

API_URL = "https://api.github.com/repos/DeezRespect/hexpad/releases/latest"
DOWNLOAD_URL = f"{REPO_URL}/releases/latest"     # armado acá: nunca se abre una URL que venga de la respuesta


def parse_version(text) -> tuple[int, ...] | None:
    """'v1.2.3' -> (1, 2, 3). None si no es una versión X.Y.Z."""
    if not isinstance(text, str):
        return None
    parts = text.strip().lstrip("vV").split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return None
    return tuple(int(p) for p in parts)


def _fetch(url: str, timeout: float = 5.0):
    req = urllib.request.Request(url, headers={
        "User-Agent": f"HexPad/{__version__}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:   # noqa: S310 (URL fija, https)
        return json.loads(r.read(200_000).decode("utf-8"))


def check(current: str = __version__, fetch=_fetch) -> dict | None:
    """{'version': 'X.Y.Z', 'url': ...} si hay una versión más nueva con instalador listo; si no, None.

    Nunca lanza: sin internet, GitHub caído o una respuesta rara simplemente no hay aviso.
    """
    try:
        data = fetch(API_URL)
        if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
            return None
        latest, mine = parse_version(data.get("tag_name")), parse_version(current)
        if latest is None or mine is None or latest <= mine:
            return None
        # El release se publica antes de que Actions suba el instalador (~15 min): sin .exe, no avisar.
        assets = data.get("assets") or []
        if not any(isinstance(a, dict) and str(a.get("name", "")).lower().endswith(".exe") for a in assets):
            return None
        return {"version": ".".join(map(str, latest)), "url": DOWNLOAD_URL}
    except Exception as e:  # noqa: BLE001
        log.info("No pude buscar actualizaciones: %s", e)
        return None


class UpdateChecker:
    """Hace la consulta una sola vez, en segundo plano, para no demorar el arranque."""

    def __init__(self, fetch=_fetch):
        self._fetch = fetch
        self._started = False
        self._lock = threading.Lock()
        self.result: dict | None = None
        self.done = threading.Event()

    def start(self) -> None:
        with self._lock:
            if self._started:
                return
            self._started = True
        threading.Thread(target=self._run, name="hexpad-updates", daemon=True).start()

    def _run(self) -> None:
        self.result = check(fetch=self._fetch)
        if self.result:
            log.info("Hay una versión nueva: %s", self.result["version"])
        self.done.set()
