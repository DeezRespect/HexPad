"""Genera el ícono (hexágono dorado + joystick) en PNG e ICO. Uso: python tools/make_icon.py"""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parent.parent / "hexpad" / "assets"
S = 1024
SHIFT = 50   # cuánto se sube el joystick dentro del hexágono
GOLD, GOLD_DARK, NAVY, NAVY_2, TEAL = (200, 170, 110), (120, 90, 40), (11, 18, 32), (22, 34, 58), (10, 200, 185)


def hexagon(cx, cy, r):
    return [(cx + r * math.cos(math.radians(60 * i - 90)), cy + r * math.sin(math.radians(60 * i - 90))) for i in range(6)]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = S / 2
    d.polygon(hexagon(c, c, 500), fill=GOLD_DARK)
    d.polygon(hexagon(c, c, 470), fill=GOLD)
    d.polygon(hexagon(c, c, 430), fill=NAVY)

    # El joystick se dibuja aparte y se sube: sus agarres bajan más que la parte de arriba,
    # así que centrado por su caja quedaba visualmente bajo dentro del hexágono.
    joy = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((c - 300, c - 230, c + 300, c + 330), fill=(*TEAL, 70))
    joy.alpha_composite(glow.filter(ImageFilter.GaussianBlur(70)))
    d = ImageDraw.Draw(joy)

    # Cuerpo del joystick
    body = (c - 300, c - 150, c + 300, c + 140)
    d.rounded_rectangle(body, radius=130, fill=NAVY_2, outline=GOLD, width=22)
    for sx in (-1, 1):
        x = c + sx * 205
        d.ellipse((x - 105, c + 20, x + 105, c + 250), fill=NAVY_2, outline=GOLD, width=22)
    d.rounded_rectangle((c - 300 + 22, c - 150 + 22, c + 300 - 22, c + 140 - 22), radius=110, fill=NAVY_2)
    for sx in (-1, 1):
        x = c + sx * 205
        d.ellipse((x - 83, c + 42, x + 83, c + 228), fill=NAVY_2)

    # Cruceta
    px, py, a, w = c - 165, c - 10, 70, 34
    d.rounded_rectangle((px - a, py - w, px + a, py + w), 10, fill=GOLD)
    d.rounded_rectangle((px - w, py - a, px + w, py + a), 10, fill=GOLD)
    # Botones (diamante)
    bx, by, o, br = c + 165, c - 10, 62, 30
    for dx, dy in ((0, -o), (o, 0), (0, o), (-o, 0)):
        d.ellipse((bx + dx - br, by + dy - br, bx + dx + br, by + dy + br), fill=TEAL)

    img.alpha_composite(joy, (0, -SHIFT))
    img.resize((256, 256), Image.LANCZOS).save(OUT / "icon.png")
    img.resize((256, 256), Image.LANCZOS).save(OUT.parent / "ui" / "img" / "icon.png")
    img.save(OUT / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("Ícono generado en", OUT)


if __name__ == "__main__":
    main()
