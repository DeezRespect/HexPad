"""Salida de mouse/teclado y detección de la ventana del juego (Windows, vía ctypes).

Usa SendInput con scancodes (lo que leen los juegos) y coordenadas absolutas
sobre el escritorio virtual, así funciona con varios monitores y escalado DPI.
"""
from __future__ import annotations

import os
import sys
import time

from .cursor import Rect
from .keys import EXTENDED, VK
from .window_match import WindowInfo, WindowMatch, takes_focus

IS_WINDOWS = sys.platform == "win32"


class InputBlocked(OSError):
    """Windows no dejó mandar la entrada (el juego corre con más permisos que nosotros)."""


def enable_dpi_awareness() -> None:
    """Coordenadas reales aunque Windows tenga escalado (125 %, 150 %...).

    Tiene que llamarse antes de crear cualquier ventana.
    """
    if not IS_WINDOWS:
        return
    import ctypes
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # per-monitor v2
    except (AttributeError, OSError):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            pass


class FakeBackend:
    """Backend de prueba (Linux/tests): no toca nada, solo registra."""

    def __init__(self, rect: Rect | None = None):
        rect = rect or Rect(0, 0, 1920, 1080)
        self.rect = rect
        self.cursor = (rect.width // 2, rect.height // 2)
        self.log: list[tuple] = []
        self.focused = True

    def get_cursor_pos(self) -> tuple[int, int]:
        return self.cursor

    def move_to(self, x: int, y: int) -> None:
        self.cursor = (x, y)
        self.log.append(("move", x, y))

    def move_by(self, dx: int, dy: int) -> None:
        self.cursor = (self.cursor[0] + dx, self.cursor[1] + dy)
        self.log.append(("move", *self.cursor))

    def set_cursor(self, x: int, y: int) -> None:
        self.cursor = (x, y)
        self.log.append(("set", x, y))

    def mouse(self, button: str, down: bool) -> None:
        self.log.append(("mouse", button, down))

    def key(self, name: str, down: bool) -> None:
        self.log.append(("key", name, down))

    def game_rect(self, match) -> Rect | None:
        return self.rect

    def game_focused(self, match) -> bool:
        return self.focused

    def list_windows(self) -> list:
        return []

    def screen_rect(self) -> Rect:
        return self.rect

    def close(self) -> None:
        pass


if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    winmm = ctypes.WinDLL("winmm")

    INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
    MOUSEEVENTF_MOVE, MOUSEEVENTF_ABSOLUTE, MOUSEEVENTF_VIRTUALDESK = 0x0001, 0x8000, 0x4000
    _MOUSE_FLAGS = {
        "left": (0x0002, 0x0004), "right": (0x0008, 0x0010), "middle": (0x0020, 0x0040),
    }
    KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_SCANCODE = 0x0001, 0x0002, 0x0008
    SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79
    ULONG_PTR = ctypes.c_size_t

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]

    class _U(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _U)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = (WNDENUMPROC, wintypes.LPARAM)
    user32.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
    user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    user32.GetForegroundWindow.restype = wintypes.HWND
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    user32.GetClientRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
    user32.ClientToScreen.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.POINT))
    user32.GetCursorPos.argtypes = (ctypes.POINTER(wintypes.POINT),)
    user32.SetCursorPos.argtypes = (ctypes.c_int, ctypes.c_int)
    for _fn in (user32.IsWindow, user32.IsWindowVisible, user32.IsIconic):
        _fn.argtypes = (wintypes.HWND,)
    user32.GetSystemMetrics.argtypes = (ctypes.c_int,)
    kernel32.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                    ctypes.POINTER(wintypes.DWORD))
    _proc_cache: dict[int, tuple[str, float]] = {}
    _PROC_TTL = 5.0      # segundos: Windows recicla los PID, así que el nombre no se guarda para siempre

    def _pid(hwnd: int) -> int:
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return pid.value

    def process_name(hwnd: int) -> str:
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        now = time.monotonic()
        cached = _proc_cache.get(pid.value)
        if cached is not None and now - cached[1] < _PROC_TTL:
            return cached[0]
        name = ""
        handle = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if handle:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                name = os.path.basename(buf.value)
            kernel32.CloseHandle(handle)
        if len(_proc_cache) > 512:
            _proc_cache.clear()
        _proc_cache[pid.value] = (name, now)
        return name

    def foreground_window() -> WindowInfo | None:
        """La ventana que está al frente ahora (para "Detectar ventana")."""
        fg = user32.GetForegroundWindow()
        if not fg:
            return None
        n = user32.GetWindowTextLengthW(fg)
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(fg, buf, n + 1)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
        if pid.value == os.getpid():
            return None
        return WindowInfo(fg, buf.value, process_name(fg))

    user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
    user32.SendInput.restype = wintypes.UINT
    user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
    user32.MapVirtualKeyW.restype = wintypes.UINT

    class WinBackend:
        def __init__(self):
            enable_dpi_awareness()
            winmm.timeBeginPeriod(1)  # timer de 1 ms para un loop estable
            self._hwnd = None
            self._hwnd_score = 0          # 2 = encontrado por proceso, 1 = por título
            self._scanned_at = -1.0

        def close(self) -> None:
            winmm.timeEndPeriod(1)

        def _send(self, *inputs: INPUT) -> None:
            arr = (INPUT * len(inputs))(*inputs)
            if user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT)) != len(inputs):
                raise InputBlocked(
                    "Windows bloqueó la entrada simulada. Si el juego corre como "
                    "administrador, ejecutá HexPad como administrador también.")

        def get_cursor_pos(self) -> tuple[int, int]:
            p = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(p))
            return p.x, p.y

        def move_to(self, x: int, y: int) -> None:
            vx, vy = user32.GetSystemMetrics(SM_XVIRTUALSCREEN), user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
            vw, vh = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN), user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
            nx = round((x - vx) * 65535 / max(vw - 1, 1))
            ny = round((y - vy) * 65535 / max(vh - 1, 1))
            i = INPUT(type=INPUT_MOUSE)
            i.mi = MOUSEINPUT(nx, ny, 0, MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, 0, 0)
            self._send(i)

        def set_cursor(self, x: int, y: int) -> None:
            """Coloca el cursor sin generar entrada simulada (no pasa por SendInput)."""
            if not user32.SetCursorPos(int(x), int(y)):
                raise InputBlocked("SetCursorPos rechazado")

        def move_by(self, dx: int, dy: int) -> None:
            i = INPUT(type=INPUT_MOUSE)
            i.mi = MOUSEINPUT(dx, dy, 0, MOUSEEVENTF_MOVE, 0, 0)
            self._send(i)

        def mouse(self, button: str, down: bool) -> None:
            flag = _MOUSE_FLAGS[button][0 if down else 1]
            i = INPUT(type=INPUT_MOUSE)
            i.mi = MOUSEINPUT(0, 0, 0, flag, 0, 0)
            self._send(i)

        def key(self, name: str, down: bool) -> None:
            vk = VK[name]
            scan = user32.MapVirtualKeyW(vk, 0)
            flags = KEYEVENTF_SCANCODE | (0 if down else KEYEVENTF_KEYUP)
            if name in EXTENDED:
                flags |= KEYEVENTF_EXTENDEDKEY
            i = INPUT(type=INPUT_KEYBOARD)
            i.ki = KEYBDINPUT(0, scan, flags, 0, 0)
            self._send(i)

        def _client_size(self, hwnd: int) -> tuple[int, int]:
            rc = wintypes.RECT()
            user32.GetClientRect(hwnd, ctypes.byref(rc))
            return rc.right, rc.bottom

        def _info(self, hwnd: int) -> WindowInfo:
            n = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            w, h = self._client_size(hwnd)
            return WindowInfo(hwnd, buf.value, process_name(hwnd), w, h)

        def list_windows(self) -> list[WindowInfo]:
            """Ventanas visibles de nivel superior (para elegir el juego y para el log)."""
            out: list[WindowInfo] = []

            @WNDENUMPROC
            def cb(hwnd, _lparam):
                if user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd):
                    out.append(self._info(hwnd))
                return True
            user32.EnumWindows(cb, 0)
            return out

        def _find(self, match: WindowMatch) -> int | None:
            h = self._hwnd
            if h and user32.IsWindow(h) and user32.IsWindowVisible(h):
                return h
            now = time.monotonic()
            if now - self._scanned_at < 0.5:       # no recorrer ventanas 200 veces por segundo
                return None
            self._scanned_at = now
            found = match.pick(self.list_windows())
            self._hwnd = found.hwnd if found else None
            self._hwnd_score = match.score(found) if found else 0
            return self._hwnd

        def game_rect(self, match: WindowMatch) -> Rect | None:
            h = self._find(match)
            if not h or user32.IsIconic(h):
                return None
            w, hh = self._client_size(h)
            p = wintypes.POINT(0, 0)
            user32.ClientToScreen(h, ctypes.byref(p))
            if w <= 0 or hh <= 0:
                return None
            return Rect(p.x, p.y, w, hh)

        def game_focused(self, match: WindowMatch) -> bool:
            fg = user32.GetForegroundWindow()
            if not fg:
                return False
            if fg == self._hwnd:
                return True
            # Menús, tooltips y popups del juego son otras ventanas del mismo
            # proceso: siguen contando como "TFT al frente", pero NO reemplazan a
            # la ventana principal (si no, el cursor quedaría encerrado en el popup).
            if self._hwnd and user32.IsWindow(self._hwnd) and _pid(fg) == _pid(self._hwnd):
                return True
            have = self._hwnd and user32.IsWindow(self._hwnd)
            score = match.score(self._info(fg))
            if takes_focus(self._hwnd_score if have else 0, score):
                w, h = self._client_size(fg)
                if not have or w * h >= 0.5 * self._area():
                    self._hwnd, self._hwnd_score = fg, score
                return True
            return False

        def _area(self) -> int:
            if not self._hwnd:
                return 0
            w, h = self._client_size(self._hwnd)
            return w * h

        def screen_rect(self) -> Rect:
            return screen_rect()

    def screen_rect() -> Rect:
        """El monitor principal, sin crear un backend (que pide el timer de 1 ms al sistema)."""
        return Rect(0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1))


if not IS_WINDOWS:
    def foreground_window() -> WindowInfo | None:  # noqa: F811
        return None

    def screen_rect() -> Rect:  # noqa: F811
        return Rect(0, 0, 1920, 1080)


def is_admin() -> bool:
    if not IS_WINDOWS:
        return True
    import ctypes
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def relaunch_as_admin() -> bool:
    """Vuelve a abrir HexPad pidiendo permisos de administrador (aparece el aviso de Windows)."""
    if not IS_WINDOWS:
        return False
    import ctypes
    import subprocess
    from ctypes import wintypes

    from .paths import app_dir
    if getattr(sys, "frozen", False):
        exe, params = sys.executable, subprocess.list2cmdline(sys.argv[1:])
    else:
        exe, params = sys.executable, subprocess.list2cmdline(["-m", "hexpad", *sys.argv[1:]])
    shell32 = ctypes.WinDLL("shell32")
    shell32.ShellExecuteW.restype = wintypes.HINSTANCE
    shell32.ShellExecuteW.argtypes = (wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                      wintypes.LPCWSTR, ctypes.c_int)
    rc = shell32.ShellExecuteW(None, "runas", exe, params, str(app_dir()), 1)
    return (rc or 0) > 32   # <= 32 = error o el usuario dijo que no (un 0 llega como None)


def make_backend():
    return WinBackend() if IS_WINDOWS else FakeBackend()
