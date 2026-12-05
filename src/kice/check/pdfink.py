"""Shared PDF ink helpers for the page checkers (collide, rules)."""
import pymupdf


def glyph_cores(page):
    """(char, core box, rawdict box) of every visible text glyph; the core drops the ascender/descender room
    (neighbours' boxes overlap normally): 15 % off each side, 30 % off the top, 20 % off the bottom"""
    out = []
    for b in page.get_text('rawdict')['blocks']:
        for l in b.get('lines', []):
            for s in l['spans']:
                for c in s['chars']:
                    r = pymupdf.Rect(c['bbox'])
                    if r.width > 0.3 and r.height > 0.3 and c['c'].strip():
                        out.append((c['c'], pymupdf.Rect(r.x0 + r.width * .15, r.y0 + r.height * .3, r.x1 - r.width * .15, r.y1 - r.height * .2), r))
    return out
