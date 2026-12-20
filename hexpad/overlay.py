"""Superposición que dibuja las casillas encima del juego.

Se renderiza con Pillow (bordes suaves, texto con antialiasing) y se muestra en
una ventana "layered" de Windows con transparencia por píxel: no hay bordes
dentados ni fondo de color clave, y los clics pasan al juego. Se cierra con ESC
o desde la app.
"""
from __future__ import annotations

import functools
import logging
import sys
import threading
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

from .cursor import Rect
from .layout import Layout

log = logging.getLogger(__name__)

COLORS = {"board": (10, 200, 185), "bench": (240, 196, 25), "shop": (124, 255, 79), "items": (255, 91, 209),
          "players": (255, 138, 61), "shop_buttons": (124, 255, 79), "menu": (10, 200, 185),
          "augments": (200, 155, 60)}


@functools.lru_cache(maxsize=32)
def _font(px: int, bold: bool = True, symbols: bool = False):
    if sys.platform == "win32":
        names = ["seguisym.ttf", "segoeui.ttf"] if symbols else (["segoeuib.ttf", "seguisb.ttf"] if bold else ["segoeui.ttf"])
    else:
        names = ["DejaVuSans-Bold.ttf"] if bold else ["DejaVuSans.ttf"]
    dirs = [Path(r"C:\Windows\Fonts")] if sys.platform == "win32" else [Path("/usr/share/fonts/truetype/dejavu")]
    for d in dirs:
        for n in names:
            if (d / n).exists():
                return ImageFont.truetype(str(d / n), px)
    return ImageFont.load_default(size=px)


def render_overlay(layout: Layout, width: int, height: int, hint: str, hint_top: float = 14) -> Image.Image:
    """Imagen RGBA del tamaño del juego con cada casilla marcada (sin premultiplicar).

    hint_top: altura del cartel en px a 1080p (más abajo para no tapar el temporizador del juego).
    """
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    u = height / 1080                     # unidad: 1 px a 1080p
    r = 11 * u
    num_font = _font(round(13 * u))
    for s in layout.slots:
        x, y = s.x / 100 * width, s.y / 100 * height
        col = COLORS.get(s.zone, (255, 255, 255))
        d.ellipse((x - r - 2 * u, y - r - 2 * u, x + r + 2 * u, y + r + 2 * u), fill=(5, 10, 20, 110))
        d.ellipse((x - r, y - r, x + r, y + r), outline=(*col, 255), width=max(2, round(2.4 * u)))
        d.ellipse((x - 2.2 * u, y - 2.2 * u, x + 2.2 * u, y + 2.2 * u), fill=(*col, 255))
        label = str(s.index + 1)
        tx, ty = x, y - r - 11 * u
        d.text((tx, ty), label, font=num_font, fill=(*col, 255), anchor="mm",
               stroke_width=max(1, round(2 * u)), stroke_fill=(5, 10, 20, 220))

    hint_font = _font(round(16 * u))
    tw = d.textlength(hint, font=hint_font)
    bw, bh = tw + 44 * u, 38 * u
    bx, by = (width - bw) / 2, hint_top * u
    d.rounded_rectangle((bx, by, bx + bw, by + bh), radius=bh / 2, fill=(11, 18, 32, 225),
                        outline=(200, 170, 110, 255), width=max(1, round(1.5 * u)))
    d.text((width / 2, by + bh / 2), hint, font=hint_font, fill=(230, 232, 238, 255), anchor="mm")
    return img


def render_hint(width: int, height: int, text: str, top: float = 70) -> Image.Image:
    """Solo el cartel de una capa abierta, sin casillas. top: altura en px a 1080p."""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    u = height / 1080
    font = _font(round(17 * u), symbols=True)      # la negrita de Windows no tiene ✕ ni △
    tw = d.textlength(text, font=font)
    bw, bh = tw + 48 * u, 40 * u
    bx, by = (width - bw) / 2, top * u
    d.rounded_rectangle((bx, by, bx + bw, by + bh), radius=bh / 2, fill=(11, 18, 32, 230),
                        outline=(200, 170, 110, 255), width=max(1, round(1.5 * u)))
    d.text((width / 2, by + bh / 2), text, font=font, fill=(236, 238, 244, 255), anchor="mm")
    return img


def render_calibration(layout: Layout, width: int, height: int, step: dict, texts: dict) -> Image.Image:
    """Superposición de calibración: casilla pedida (aro dorado), lo ya marcado y las instrucciones.

    step: {"key", "target": (x%, y%) | None, "points": [(clave, x%, y%)], "n", "total", "prompt", "optional"}
    """
    u = height / 1080
    img = Image.new("RGBA", (width, height), (4, 8, 16, 96))     # velo: también hace que los clics lleguen acá
    d = ImageDraw.Draw(img)
    gold, teal, green = (200, 155, 60), (10, 200, 185), (61, 220, 132)

    # contexto: todas las casillas actuales, tenues
    for s in layout.slots:
        x, y = s.x / 100 * width, s.y / 100 * height
        r = 7 * u
        d.ellipse((x - r, y - r, x + r, y + r), outline=(*COLORS.get(s.zone, (255, 255, 255)), 90), width=max(1, round(1.5 * u)))

    # lo que ya marcaste
    for _k, px, py in step.get("points", []):
        x, y = px / 100 * width, py / 100 * height
        r = 9 * u
        d.ellipse((x - r, y - r, x + r, y + r), fill=(*green, 230))
        d.line((x - 4 * u, y, x - 1 * u, y + 3.5 * u, x + 4.5 * u, y - 3.5 * u), fill=(5, 20, 10, 255), width=max(2, round(2 * u)))

    # casilla pedida: aro dorado con mira y cartel
    tgt = step.get("target")
    if tgt:
        x, y = tgt[0] / 100 * width, tgt[1] / 100 * height
        for rr, a in ((34, 40), (26, 90)):
            d.ellipse((x - rr * u, y - rr * u, x + rr * u, y + rr * u), outline=(*gold, a), width=max(2, round(3 * u)))
        r = 18 * u
        d.ellipse((x - r, y - r, x + r, y + r), outline=(*gold, 255), width=max(2, round(3 * u)))
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            d.line((x + dx * 22 * u, y + dy * 22 * u, x + dx * 30 * u, y + dy * 30 * u), fill=(*gold, 255),
                   width=max(2, round(2.5 * u)))
        tag = texts.get("here", "")
        if tag:
            f = _font(round(14 * u))
            tw = d.textlength(tag, font=f)
            bx = x + 40 * u if x + 40 * u + tw + 24 * u < width else x - 40 * u - tw - 24 * u
            d.rounded_rectangle((bx, y - 15 * u, bx + tw + 24 * u, y + 15 * u), radius=6 * u, fill=(11, 18, 32, 235),
                                outline=(*gold, 255), width=max(1, round(1.5 * u)))
            d.text((bx + 12 * u, y), tag, font=f, fill=(240, 230, 210, 255), anchor="lm")

    # cartel superior: paso, instrucción y ayuda
    n, total = step.get("n", 0), step.get("total", 0)
    # la ayuda lleva ✕ ○ △ □: en Windows esos símbolos están en Segoe UI Symbol
    title_f, prompt_f, help_f = _font(round(13 * u)), _font(round(22 * u)), _font(round(14 * u), bold=False, symbols=True)
    prompt = step.get("prompt", "")
    help_line = texts.get("help", "")
    opt = texts.get("optional", "") if step.get("optional") else ""
    bw = max(d.textlength(prompt, font=prompt_f), d.textlength(help_line, font=help_f)) + 70 * u
    bw = min(max(bw, 520 * u), width - 40 * u)
    bh = 116 * u if not opt else 136 * u
    bx, by = (width - bw) / 2, 18 * u
    d.rounded_rectangle((bx, by, bx + bw, by + bh), radius=12 * u, fill=(11, 18, 32, 240), outline=(*gold, 255),
                        width=max(1, round(1.5 * u)))
    d.text((bx + 26 * u, by + 22 * u), f"{texts.get('title', '')}  ·  {n} / {total}", font=title_f, fill=(*teal, 255), anchor="lm")
    # barra de progreso
    px0, px1, py0 = bx + 26 * u, bx + bw - 26 * u, by + 38 * u
    d.rounded_rectangle((px0, py0, px1, py0 + 5 * u), radius=3 * u, fill=(255, 255, 255, 30))
    if total:
        d.rounded_rectangle((px0, py0, px0 + (px1 - px0) * (n - 1) / total, py0 + 5 * u), radius=3 * u, fill=(*teal, 255))
    d.text((bx + 26 * u, by + 66 * u), prompt, font=prompt_f, fill=(240, 230, 210, 255), anchor="lm")
    y_help = by + 96 * u
    if opt:
        d.text((bx + 26 * u, y_help), opt, font=help_f, fill=(255, 176, 32, 255), anchor="lm")
        y_help += 22 * u
    d.text((bx + 26 * u, y_help), help_line, font=help_f, fill=(170, 180, 200, 255), anchor="lm")
    return img


def premultiplied_bgra(img: Image.Image) -> bytes:
    """Formato que pide UpdateLayeredWindow: BGRA con el color multiplicado por el alfa."""
    r, g, b, a = img.split()
    r, g, b = (ImageChops.multiply(c, a) for c in (r, g, b))
    return Image.merge("RGBA", (b, g, r, a)).tobytes()


_CLOSE = object()   # render_fn pidió cerrar la superposición


class Overlay(threading.Thread):
    """Ventana transparente y siempre arriba. Corre en su propio hilo.

    Modo normal: muestra las casillas y deja pasar los clics al juego.
    Con render_fn() -> (versión, dibujar) se redibuja sola cuando cambia la versión: dibujar()
    arma la imagen y solo se llama si la versión cambió, así no se genera una imagen de pantalla
    completa en cada ciclo. Se cierra sola si render_fn devuelve None.
    Modo interactivo (calibración): además pasa on_input(tipo, x, y) y recibe los clics
    (izquierdo = marcar, derecho = saltear/volver, Esc = cancelar). Sin on_input, los clics
    pasan al juego (la pista de las capas).
    """

    def __init__(self, layout: Layout, rect: Rect, hint: str, render_fn=None, on_input=None):
        super().__init__(name="hexpad-overlay", daemon=True)
        self.layout, self.rect, self.hint = layout, rect, hint
        self.render_fn, self.on_input = render_fn, on_input
        self.dynamic = render_fn is not None
        self.interactive = self.dynamic and on_input is not None
        self._hwnd = None
        self._post = None   # user32.PostMessageW con sus tipos, lo arma _run_windows
        self._version = None
        self._closed = threading.Event()

    def _next_frame(self):
        """Con render_fn: la imagen nueva, None si nada cambió, o _CLOSE para cerrar."""
        res = self.render_fn()
        if res is None:
            return _CLOSE
        version, draw = res
        if version == self._version:
            return None
        image = draw()
        self._version = version
        return image

    def close(self) -> None:
        self._closed.set()
        post = self._post
        if self._hwnd and post is not None:
            post(self._hwnd, 0x0010, 0, 0)  # WM_CLOSE, con la instancia de user32 ya tipada

    def run(self) -> None:
        if sys.platform != "win32":
            log.info("La superposición solo está disponible en Windows")
            return
        try:
            self._run_windows()
        except Exception:  # noqa: BLE001
            log.exception("No pude mostrar la superposición")

    def _run_windows(self) -> None:
        import ctypes
        from ctypes import wintypes

        # Instancias propias: los tipos de abajo no tocan los de ctypes.windll, que comparten pywebview y pystray.
        user32, gdi32, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32"), ctypes.WinDLL("kernel32")
        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        user32.DefWindowProcW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        user32.DefWindowProcW.restype = LRESULT
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.CreateWindowExW.argtypes = (wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                           ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                           wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID)
        user32.GetDC.restype = wintypes.HDC
        gdi32.CreateCompatibleDC.restype = wintypes.HDC
        gdi32.CreateDIBSection.restype = wintypes.HBITMAP
        gdi32.SelectObject.restype = wintypes.HGDIOBJ
        gdi32.SelectObject.argtypes = (wintypes.HDC, wintypes.HGDIOBJ)
        gdi32.CreateDIBSection.argtypes = (wintypes.HDC, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p),
                                           wintypes.HANDLE, wintypes.DWORD)
        gdi32.DeleteObject.argtypes = (wintypes.HGDIOBJ,)
        gdi32.DeleteDC.argtypes = (wintypes.HDC,)
        user32.ReleaseDC.argtypes = (wintypes.HWND, wintypes.HDC)
        user32.UpdateLayeredWindow.argtypes = (wintypes.HWND, wintypes.HDC, ctypes.c_void_p, ctypes.c_void_p,
                                               wintypes.HDC, ctypes.c_void_p, wintypes.COLORREF, ctypes.c_void_p,
                                               wintypes.DWORD)
        user32.DestroyWindow.argtypes = (wintypes.HWND,)
        user32.SetTimer.argtypes = (wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p)
        user32.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
        user32.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        self._post = user32.PostMessageW
        # Handles y punteros miden 64 bits en Windows x64: sin estos tipos, ctypes los trata como int de 32.
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        kernel32.GetModuleHandleW.argtypes = (wintypes.LPCWSTR,)
        user32.UnregisterClassW.argtypes = (wintypes.LPCWSTR, wintypes.HINSTANCE)
        user32.GetDC.argtypes = (wintypes.HWND,)
        gdi32.CreateCompatibleDC.argtypes = (wintypes.HDC,)
        user32.IsWindow.argtypes = (wintypes.HWND,)
        user32.GetMessageW.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT)
        user32.TranslateMessage.argtypes = (ctypes.POINTER(wintypes.MSG),)
        user32.DispatchMessageW.argtypes = (ctypes.POINTER(wintypes.MSG),)
        user32.DispatchMessageW.restype = LRESULT
        user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
        user32.GetAsyncKeyState.restype = ctypes.c_short
        user32.PostQuitMessage.argtypes = (ctypes.c_int,)

        WM_DESTROY, WM_CLOSE, WM_TIMER = 0x0002, 0x0010, 0x0113
        WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_SETCURSOR = 0x0201, 0x0204, 0x0020
        user32.LoadCursorW.restype = wintypes.HANDLE
        user32.LoadCursorW.argtypes = (wintypes.HINSTANCE, ctypes.c_void_p)
        user32.SetCursor.argtypes = (wintypes.HANDLE,)
        cross = user32.LoadCursorW(None, ctypes.c_void_p(32515))    # IDC_CROSS
        esc_was_down = [False]

        def screen_xy(lparam):
            x = ctypes.c_short(lparam & 0xFFFF).value
            y = ctypes.c_short((lparam >> 16) & 0xFFFF).value
            return self.rect.left + x, self.rect.top + y

        @WNDPROC
        def wndproc(hwnd, msg, wparam, lparam):
            if msg == WM_TIMER:
                esc = bool(user32.GetAsyncKeyState(0x1B) & 0x8000)
                if self._closed.is_set():
                    user32.DestroyWindow(hwnd)
                elif esc and not esc_was_down[0]:
                    if self.interactive and self.on_input:
                        self.on_input("cancel", 0, 0)
                    else:
                        user32.DestroyWindow(hwnd)
                esc_was_down[0] = esc
                if self.dynamic and not self._closed.is_set():
                    redraw(hwnd)
                return 0
            if self.interactive and msg == WM_SETCURSOR:
                user32.SetCursor(cross)
                return 1
            if self.interactive and msg in (WM_LBUTTONDOWN, WM_RBUTTONDOWN) and self.on_input:
                self.on_input("click" if msg == WM_LBUTTONDOWN else "skip", *screen_xy(lparam))
                return 0
            if msg == WM_CLOSE:
                user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        class WNDCLASSEXW(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
                        ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                        ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                        ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR), ("hIconSm", wintypes.HICON)]

        user32.RegisterClassExW.argtypes = (ctypes.POINTER(WNDCLASSEXW),)
        user32.RegisterClassExW.restype = wintypes.ATOM
        hinst = kernel32.GetModuleHandleW(None)
        cls_name = f"HexPadOverlay{id(self)}"
        wc = WNDCLASSEXW(ctypes.sizeof(WNDCLASSEXW), 0, wndproc, 0, 0, hinst, None, None, None, None, cls_name, None)
        if not user32.RegisterClassExW(ctypes.byref(wc)):
            raise OSError("RegisterClassExW falló")

        r = self.rect
        WS_POPUP = 0x80000000
        ex = 0x00080000 | 0x00000008 | 0x00000080 | 0x08000000      # LAYERED|TOPMOST|TOOLWINDOW|NOACTIVATE
        if not self.interactive:
            ex |= 0x00000020                                          # TRANSPARENT: los clics pasan al juego
        hwnd = user32.CreateWindowExW(ex, cls_name, "HexPad overlay", WS_POPUP, r.left, r.top, r.width, r.height,
                                      None, None, hinst, None)
        if not hwnd:
            user32.UnregisterClassW(cls_name, hinst)
            raise OSError("CreateWindowExW falló")
        self._hwnd = hwnd

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                        ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                        ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                        ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

        class BLENDFUNCTION(ctypes.Structure):
            _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                        ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]

        # Todo lo que se crea a partir de acá se libera en el finally, aunque algo falle a mitad de camino.
        screen_dc = mem_dc = hbmp = old = None
        try:
            if self.dynamic:
                img = self._next_frame()
                if img is _CLOSE or img is None:
                    return
            else:
                img = render_overlay(self.layout, r.width, r.height, self.hint)
            data = premultiplied_bgra(img)

            screen_dc = user32.GetDC(None)
            mem_dc = gdi32.CreateCompatibleDC(screen_dc) if screen_dc else None
            if not mem_dc:
                raise OSError("No se pudo crear el contexto de dibujo")
            bmi = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), r.width, -r.height, 1, 32, 0, 0, 0, 0, 0, 0)
            bits = ctypes.c_void_p()
            hbmp = gdi32.CreateDIBSection(mem_dc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
            if not hbmp or not bits:
                raise OSError("No se pudo crear la imagen de la superposición")
            ctypes.memmove(bits, data, len(data))
            old = gdi32.SelectObject(mem_dc, hbmp)
            size, src, dst = wintypes.SIZE(r.width, r.height), wintypes.POINT(0, 0), wintypes.POINT(r.left, r.top)
            blend = BLENDFUNCTION(0, 0, 255, 1)  # AC_SRC_OVER, alfa por píxel
            user32.UpdateLayeredWindow(hwnd, screen_dc, ctypes.byref(dst), ctypes.byref(size), mem_dc,
                                       ctypes.byref(src), 0, ctypes.byref(blend), 2)  # ULW_ALPHA

            def redraw(h):
                image = self._next_frame()
                if image is _CLOSE:
                    user32.DestroyWindow(h)
                    return
                if image is None:
                    return
                buf = premultiplied_bgra(image)
                ctypes.memmove(bits, buf, len(buf))
                user32.UpdateLayeredWindow(h, screen_dc, ctypes.byref(dst), ctypes.byref(size), mem_dc,
                                           ctypes.byref(src), 0, ctypes.byref(blend), 2)

            user32.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE
            user32.SetTimer(hwnd, 1, 50, None)

            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            if old:
                gdi32.SelectObject(mem_dc, old)
            if hbmp:
                gdi32.DeleteObject(hbmp)
            if mem_dc:
                gdi32.DeleteDC(mem_dc)
            if screen_dc:
                user32.ReleaseDC(None, screen_dc)
            if user32.IsWindow(hwnd):
                user32.DestroyWindow(hwnd)
            user32.UnregisterClassW(cls_name, hinst)
            self._hwnd = None
