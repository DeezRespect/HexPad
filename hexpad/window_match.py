"""Qué ventana es "el juego".

Riot movió TFT a su propio cliente (Unreal Engine, parche 18.6) y puede volver a
cambiarlo, así que no dependemos de un único título: se busca por nombre de
proceso (lo más confiable) o por partes del título, y el usuario puede señalar
la ventana desde la app con "Detectar ventana".
"""
from __future__ import annotations

from dataclasses import dataclass

BUILTIN_TITLES = ("Teamfight Tactics", "League of Legends (TM) Client")
BUILTIN_PROCESSES: tuple[str, ...] = ("TFTClient-Win64-Shipping.exe",)   # cliente Unreal (18.6+)
# Nunca son el juego aunque el título diga "Teamfight Tactics" (pestañas, Discord...).
IGNORED_PROCESSES = frozenset({
    "chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "opera_gx.exe", "brave.exe", "vivaldi.exe",
    "zen.exe", "arc.exe", "librewolf.exe", "waterfox.exe", "floorp.exe", "thorium.exe", "chromium.exe",
    "browser.exe", "msedgewebview2.exe", "steamwebhelper.exe", "spotify.exe", "slack.exe", "telegram.exe",
    "whatsapp.exe", "notepad.exe",
    "explorer.exe", "discord.exe", "obs64.exe", "code.exe", "python.exe", "pythonw.exe", "py.exe",
    "hexpad.exe", "riotclientux.exe", "riotclientservices.exe", "windowsterminal.exe", "powershell.exe", "cmd.exe",
})


@dataclass(frozen=True)
class WindowInfo:
    hwnd: int
    title: str
    process: str
    width: int = 0
    height: int = 0


@dataclass(frozen=True)
class WindowMatch:
    titles: tuple[str, ...] = ()
    processes: tuple[str, ...] = ()

    def score(self, w: WindowInfo) -> int:
        """2 = coincide el proceso, 1 = coincide el título, 0 = no es el juego."""
        proc = w.process.lower()
        if proc in IGNORED_PROCESSES:
            return 0
        if proc and proc in {p.lower() for p in (*self.processes, *BUILTIN_PROCESSES)}:
            return 2
        title = w.title.lower()
        if title and any(t.lower() in title for t in (*self.titles, *BUILTIN_TITLES) if t):
            return 1
        return 0

    def pick(self, windows: list[WindowInfo]) -> WindowInfo | None:
        best = max(((self.score(w), w.width * w.height, w) for w in windows if w.width > 0 and w.height > 0),
                   key=lambda x: (x[0], x[1]), default=None)
        return best[2] if best and best[0] > 0 else None


def takes_focus(current: int, candidate: int) -> bool:
    """¿La ventana al frente (puntaje `candidate`) es el juego, si ya tenemos una de puntaje `current`?

    `current` es 0 si todavía no hay ventana del juego. Si el juego se encontró por su proceso (2),
    otra ventana que solo coincide por el título (1), como una guía en un navegador que no está en
    la lista de ignorados, no es el juego y no lo reemplaza.
    """
    if candidate <= 0:
        return False
    return not (current == 2 and candidate < 2)
