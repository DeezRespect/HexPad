"""Arma docs/es, en, zh y ko a partir de docs/index.html, y docs/sitemap.xml.

docs/index.html es la única página que se edita. Elige el idioma según el navegador, y por eso un buscador
no sabe en cuál mostrarla: estas copias tienen cada una su idioma fijo, su texto ya traducido en el HTML y
su propia vista previa al compartirlas.

Uso: python tools/build_pages.py   (tools/set_version.py lo corre solo; un test avisa si falta correrlo)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"
BASE = "https://deezrespect.github.io/HexPad/"
# Lo que cambia en <head>. El texto de la página sale de los diccionarios que ya están en index.html.
PAGES = {
    "es": {"locale": "es_AR", "image": "og.jpg"},
    "en": {"locale": "en_US", "image": "og-en.jpg", "dict": "EN",
           "title": "HexPad - Play Teamfight Tactics with a controller",
           "description": "Play Teamfight Tactics (TFT) on PC with a controller. No drivers, no scripts, no Python to install. "
                          "Free and open source.",
           "short": "No drivers, no setup. Free and open source."},
    "zh": {"locale": "zh_CN", "image": "og-zh.jpg", "dict": "ZH",
           "title": "HexPad - 用手柄玩云顶之弈",
           "description": "在 PC 上用手柄玩云顶之弈。无需驱动、无需脚本、无需安装 Python。免费开源。",
           "short": "无需驱动，无需设置。免费开源。"},
    "ko": {"locale": "ko_KR", "image": "og-ko.jpg", "dict": "KO",
           "title": "HexPad - 게임패드로 전략적 팀 전투를",
           "description": "PC에서 게임패드로 전략적 팀 전투를 플레이하세요. 드라이버, 스크립트, Python 설치가 필요 없습니다. "
                          "무료 오픈소스.",
           "short": "드라이버도 설정도 필요 없습니다. 무료 오픈소스."},
}
NOTE = "<!-- Página generada por tools/build_pages.py: editá docs/index.html y volvé a correrlo -->\n"


def _sub(pattern: str, new: str, text: str) -> str:
    out, n = re.subn(pattern, lambda m: m[1] + new + m[2], text, count=1, flags=re.S)
    if n != 1:
        raise SystemExit(f"build_pages: no encontré {pattern} en docs/index.html")
    return out


def _attr(text: str) -> str:
    return text.replace("&", "&amp;").replace('"', "&quot;")


def alternates() -> str:
    rows = [f'<link rel="alternate" hreflang="{lang}" href="{BASE}{lang}/">' for lang in PAGES]
    return "\n".join([*rows, f'<link rel="alternate" hreflang="x-default" href="{BASE}">'])


def structured() -> str:
    """Datos para que Google sepa que este HexPad es un programa, y no otra cosa con el mismo nombre."""
    data = {"@context": "https://schema.org", "@type": "SoftwareApplication", "name": "HexPad", "url": BASE,
            "applicationCategory": "UtilitiesApplication", "operatingSystem": "Windows 10, Windows 11",
            "description": "Free, open source app to play Teamfight Tactics on PC with a controller.",
            "image": f"{BASE}img/og-en.jpg", "license": "https://www.gnu.org/licenses/gpl-3.0.html",
            "sameAs": ["https://github.com/DeezRespect/HexPad"],
            "author": {"@type": "Person", "name": "DeezRespect", "url": "https://github.com/DeezRespect"},
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"}}
    return f'<script type="application/ld+json">{json.dumps(data, ensure_ascii=False)}</script>'


def links(path: str) -> str:
    return f'<link rel="canonical" href="{BASE}{path}">\n{alternates()}\n{structured()}'


def strings(page: str, name: str) -> dict[str, str]:
    """El diccionario `const EN = {...}` de index.html: clave: "texto" o clave: 'texto'."""
    start = page.index(f"const {name} = {{")
    body = page[start:page.index("\n};", start)]
    out = {}
    for key, double, single in re.findall(r"(\w+): (?:(\"(?:[^\"\\\\]|\\\\.)*\")|'([^']*)')", body):
        out[key] = json.loads(double) if double else single
    return out


def translate(page: str, texts: dict[str, str]) -> str:
    """Pone el texto de cada data-i="clave" en el HTML (el JavaScript de la página hace lo mismo al abrirla)."""
    for key, text in texts.items():
        for m in reversed(list(re.finditer(rf'<(\w+)[^>]*\bdata-i="{key}"[^>]*>', page))):
            depth, end = 1, m.end()
            for tag in re.finditer(rf"<(/?){m[1]}\b[^>]*>", page[m.end():]):      # cierre que le corresponde
                depth += -1 if tag[1] else 1
                if depth == 0:
                    end = m.end() + tag.start()
                    break
            page = page[:m.end()] + text + page[end:]
    return page


def build(root: str) -> dict[str, str]:
    """{ruta dentro de docs/: contenido}. root: el texto de docs/index.html."""
    root = _sub(r"(<!-- links:inicio -->).*?(<!-- links:fin -->)", f"\n{links('')}\n", root)
    root = _sub(r'(property="og:url" content=")[^"]*(")', BASE, root)
    for prop in ('property="og:image"', 'name="twitter:image"'):
        root = _sub(rf'({prop} content=")[^"]*(")', f"{BASE}img/og.jpg", root)
    out = {"index.html": root}
    script = root.index("\n<script>\n")                       # el HTML de la página termina acá
    for lang, p in PAGES.items():
        head, code = root[:script], root[script:]
        if "dict" in p:
            head = translate(head, strings(root, p["dict"]))
            for name, value in (("name=\"description\"", p["description"]), ("property=\"og:title\"", p["title"]),
                                ("property=\"og:description\"", p["short"])):
                head = _sub(rf'({name} content=")[^"]*(")', _attr(value), head)
            head = _sub(r"(<title>).*?(</title>)", p["title"], head)
            head = re.sub(r'(src="img/(?:main|controls))-es(\.webp")', r"\1-en\2", head)      # capturas en inglés
        page = head + code
        page = _sub(r'(<html lang=")[^"]*(")', f'{lang}" data-page="{lang}', page)
        page = _sub(r"(<!-- links:inicio -->).*?(<!-- links:fin -->)", f"\n{links(lang + '/')}\n", page)
        page = _sub(r'(property="og:url" content=")[^"]*(")', f"{BASE}{lang}/", page)
        page = _sub(r'(property="og:locale" content=")[^"]*(")', p["locale"], page)
        for prop in ('property="og:image"', 'name="twitter:image"'):
            page = _sub(rf'({prop} content=")[^"]*(")', f"{BASE}img/{p['image']}", page)
        page = re.sub(r"""([\"'`(])img/""", r"\1../img/", page)
        out[f"{lang}/index.html"] = page.replace("<!doctype html>\n", "<!doctype html>\n" + NOTE, 1)
    rows = []
    for path in ("", *(f"{lang}/" for lang in PAGES)):
        alts = "".join(f'<xhtml:link rel="alternate" hreflang="{lang}" href="{BASE}{lang}/"/>' for lang in PAGES)
        rows.append(f"  <url><loc>{BASE}{path}</loc>{alts}</url>")
    out["sitemap.xml"] = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
                          'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + "\n".join(rows) + "\n</urlset>\n")
    return out


def main() -> None:
    for name, text in build((DOCS / "index.html").read_text(encoding="utf-8")).items():
        path = DOCS / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
    print("Páginas de docs/ actualizadas:", ", ".join(PAGES))


if __name__ == "__main__":
    sys.exit(main())
