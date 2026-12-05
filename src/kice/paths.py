"""Where kice finds things. No path here is fixed to one machine.

KICE_FONT_DIR  the fonts you supply (FONTS.md lists them and where they come from); default ~/.local/share/kice/fonts
KICE_CACHE     what kice writes for itself: glyph outlines made from your fonts, the figure failure log;
               default ~/.cache/kice
KICE_CORPUS    optional, only for `kice measure`, `kice convert` defaults and the corpus tests: your own measuring
               workspace with the KICE papers (kicepdf/), their line files (all14/, made by `kice convert kice`),
               papers.txt and gold3_formulas.jsonl. kice never ships KICE's papers.
DATA           numbers kice ships: widths and corrections measured on KICE's papers (src/kice/data)."""
import os, sys
from kice import config

PKG = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(PKG, 'data')
PY = sys.executable

# free fonts kice takes from the system when they are not in KICE_FONT_DIR
SYSTEM_FONT_DIRS = ['/usr/share/fonts/truetype/unfonts-core', '/usr/share/fonts/truetype/baekmuk',
                    '/usr/share/fonts/truetype/liberation',
                    '/usr/share/texmf/fonts/opentype/public/lm-math',
                    '/usr/share/texlive/texmf-dist/fonts/opentype/public/lm-math', '/usr/share/fonts/opentype/lm-math']


def font_dir():
    return os.path.expanduser(config.get('KICE_FONT_DIR', '~/.local/share/kice/fonts'))


def font(name):
    """a font you supply: KICE_FONT_DIR/name (it may be missing; callers check)"""
    return os.path.join(font_dir(), name)


def free_font(name):
    """a free font: KICE_FONT_DIR first, then the usual system folders (the font-dir path when found nowhere)"""
    for d in [font_dir()] + SYSTEM_FONT_DIRS:
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
    return font(name)


def cache_dir(*parts):
    d = os.path.join(os.path.expanduser(config.get('KICE_CACHE', '~/.cache/kice')), *parts)
    os.makedirs(d, exist_ok=True)
    return d


def data(*parts):
    return os.path.join(DATA, *parts)


def corpus(*parts):
    """a path in the measuring workspace; stops with a clear message when KICE_CORPUS is not set"""
    root = config.get('KICE_CORPUS')
    if not root:
        raise SystemExit('kice: this needs KICE_CORPUS, a folder with your KICE papers and their line files (README)')
    return os.path.join(os.path.expanduser(root), *parts)
