"""La landing: las páginas por idioma tienen que estar al día con docs/index.html."""
import importlib.util
import re
from pathlib import Path
from xml.dom import minidom

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
_spec = importlib.util.spec_from_file_location("build_pages", ROOT / "tools" / "build_pages.py")
pages = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pages)


def _read(name):
    return (DOCS / name).read_text(encoding="utf-8")


def test_paginas_por_idioma_al_dia():
    for name, text in pages.build(_read("index.html")).items():
        assert _read(name) == text, f"docs/{name} quedó viejo: corré `python tools/build_pages.py`"


def test_cada_pagina_tiene_su_idioma_y_su_direccion():
    for lang in pages.PAGES:
        page = _read(f"{lang}/index.html")
        assert f'<html lang="{lang}" data-page="{lang}"' in page
        assert f'<link rel="canonical" href="{pages.BASE}{lang}/">' in page
        assert page.count('rel="canonical"') == 1 and page.count('rel="alternate"') == len(pages.PAGES) + 1
        for src in set(re.findall(r"""["'`(](\.\./img/[\w-]+\.\w+)""", page)):       # las imágenes existen desde ahí
            assert (DOCS / lang / src).resolve().exists(), src
        assert not re.search(r"""["'`(]img/""", page)


def test_no_falta_ninguna_traduccion():
    root = _read("index.html")
    keys = set(re.findall(r'data-i="(\w+)"', root[:root.index("\n<script>\n")]))
    for name in ("EN", "ZH", "KO"):
        assert keys <= set(pages.strings(root, name)), name


def test_sitemap():
    urls = [n.firstChild.data for n in minidom.parse(str(DOCS / "sitemap.xml")).getElementsByTagName("loc")]
    assert urls == [pages.BASE, *(f"{pages.BASE}{lang}/" for lang in pages.PAGES)]
