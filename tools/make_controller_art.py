"""Prepara los dibujos de los joysticks para la app.

Entrada: tools/art_src/controller_{ps,xbox,nintendo}.png (líneas negras sobre fondo transparente).
Salida (hexpad/assets/):
  controller_<f>.png       líneas en blanco con su transparencia, recortadas
  controller_<f>_body.png  cuerpo relleno con degradé (va debajo de las líneas)
Además quita los logos de marca (PlayStation / Xbox) para no distribuirlos.
Uso: python tools/make_controller_art.py   (requiere Pillow, numpy y scipy)
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
SRC, OUT = ROOT / "tools" / "art_src", ROOT / "hexpad" / "ui" / "img"
MARGIN = 8

# Zonas a borrar (coordenadas del dibujo original de 1024 px).
ERASE = {
    "ps": [("rect", (470, 470, 556, 538))],                 # logo PS
    "xbox": [("circle", (512, 272, 47))],                   # botón guía con logo (se redibuja limpio)
    "nintendo": [("rect", (486, 554, 538, 606))],           # botón C: solo está en el de Switch 2 y HexPad no lo lee
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for fam in ERASE:
        a = np.array(Image.open(SRC / f"controller_{fam}.png").convert("RGBA"))[..., 3].astype(np.float32)
        yy, xx = np.mgrid[: a.shape[0], : a.shape[1]]
        for kind, v in ERASE[fam]:
            if kind == "rect":
                x0, y0, x1, y1 = v
                a[y0:y1, x0:x1] = 0
            else:
                cx, cy, r = v
                a[(xx - cx) ** 2 + (yy - cy) ** 2 <= r * r] = 0
        lines = a > 60
        ys, xs = np.where(lines)
        x0, y0 = max(xs.min() - MARGIN, 0), max(ys.min() - MARGIN, 0)
        x1, y1 = min(xs.max() + MARGIN + 1, a.shape[1]), min(ys.max() + MARGIN + 1, a.shape[0])
        # silueta: todo lo encerrado por el contorno exterior
        fill = ndimage.binary_fill_holes(ndimage.binary_closing(lines, iterations=2))
        alpha = a[y0:y1, x0:x1].clip(0, 255).astype(np.uint8)
        rgba = np.zeros((*alpha.shape, 4), np.uint8)
        rgba[..., :3] = 255
        rgba[..., 3] = alpha
        Image.fromarray(rgba).save(OUT / f"controller_{fam}.png", optimize=True)
        # cuerpo: silueta rellena con degradé (la interfaz la apila debajo de las líneas)
        f = fill[y0:y1, x0:x1]
        top, bottom = np.array([44, 63, 102]), np.array([22, 34, 56])
        k = np.linspace(0, 1, f.shape[0])[:, None, None]
        body = np.zeros((*f.shape, 4), np.uint8)
        body[..., :3] = (top + (bottom - top) * k).astype(np.uint8)
        body[..., 3] = f * 255
        body_img = Image.fromarray(body).filter(ImageFilter.GaussianBlur(0.6))   # borde suave
        body_img.save(OUT / f"controller_{fam}_body.png", optimize=True)
        print(f"{fam}: recorte en ({x0},{y0}), tamaño {x1 - x0}x{y1 - y0}")


if __name__ == "__main__":
    main()
