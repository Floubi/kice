"""Tell KICE's type faces apart by the shape of their glyphs, for PDFs whose font names are hidden.

KICE's 2028 sample papers (예시문항, made with Acrobat Distiller) name their fonts 'TT5CF94827tCID' and the like, so the
names 견명조 / 태고딕 / 중고딕 that kor2tr reads the marks from are gone. The faces still differ in their strokes, measured
here on the page itself: Hangul glyphs of each font are rendered at 600 dpi and their ink cut into runs, row by row
(the run length that comes up most often = the vertical stem width) and column by column (= the horizontal stroke
width), both over the type size.

  명조 (serif) faces have thin horizontals: stem / stroke 1.57~2.33, 고딕 (sans) faces 1.00~1.22.
  Bold faces have wide stems: 견명조 0.11, 태고딕 0.10~0.11, against 0.07 for 중명조 and 0.07~0.08 for 중고딕.
  (2027 수능 국어 by name and 2028 예시 국어·수학 by shape, y2028/shape.py; provisional (잠정) until the 2027년 6월
  모의평가 papers in the 2028 format are measured.)

Bold set by overprinting (Distiller: a fill copy and a stroke copy of the same glyphs, GG_Medium question numbers in
the 2028 sample) is found from the stroke copy: fake_bold()."""
import re
import collections
import numpy as np
import pymupdf as fitz

HIDDEN = re.compile(r'^TT[0-9A-F]{8}tCID$')     # Distiller's renamed TrueType CID fonts
SERIF_RATIO = 1.4       # stem / horizontal stroke: 명조 at or above, 고딕 below
BOLD_STEM = 0.095       # stem / type size: bold at or above
DPI = 600
SAMPLES = 40            # Hangul glyphs measured per font

_cache = {}


def _runs(m):
    out = []
    for row in m:
        d = np.diff(np.concatenate([[0], row.astype(np.int8), [0]]))
        out += list(np.where(d == -1)[0] - np.where(d == 1)[0])
    return out


def measure(doc, pages=None):
    """{font name: (stem, stroke, n)} over Hangul glyphs (stem and stroke in hundredths of the type size)"""
    z = DPI / 72.0
    acc = collections.defaultdict(lambda: [collections.Counter(), collections.Counter(), 0])
    for pi in (pages if pages is not None else range(len(doc))):
        pg = doc[pi]
        for sp in pg.get_texttrace():
            if sp['type'] != 0:
                continue
            a = acc[sp['font']]
            s = sp['size']
            for u, _, org, bb in sp['chars']:
                if a[2] >= SAMPLES or not 0xAC00 <= u <= 0xD7A3 or s < 6:
                    continue
                r = fitz.Rect(bb[0] + 0.03 * s, org[1] - 0.85 * s, bb[2] - 0.03 * s, org[1] + 0.1 * s)
                if r.is_empty:
                    continue
                pix = pg.get_pixmap(dpi=DPI, clip=r, colorspace=fitz.csGRAY)
                g = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.stride)[:, :pix.w] < 128
                if g.size == 0 or g.mean() < 0.03:
                    continue
                for L in _runs(g):
                    a[0][round(L / z / s * 100)] += 1
                for L in _runs(g.T):
                    a[1][round(L / z / s * 100)] += 1
                a[2] += 1
        if acc and all(v[2] >= SAMPLES for v in acc.values()):
            break
    return {f: (v[0].most_common(1)[0][0], v[1].most_common(1)[0][0], v[2]) for f, v in acc.items() if v[2] >= 3}


def hidden_names(doc):
    """True when the face holding most of the Hangul has a hidden name (the 2028 sample); KICE's 2022~2027 papers name
    their faces (one figure font in 2024 6월 is hidden, the body never)"""
    cnt = collections.Counter()
    for pg in doc:
        for sp in pg.get_texttrace():
            cnt[sp['font']] += sum(1 for c in sp['chars'] if 0xAC00 <= c[0] <= 0xD7A3)
    return bool(cnt) and bool(HIDDEN.match(cnt.most_common(1)[0][0]))


def roles(doc):
    """{hidden font name: kor2tr role} from the stroke shapes: R 명조, B bold 명조 (견명조), G bold 고딕 (태고딕),
    g 고딕 (중고딕); {} for a paper with named faces"""
    key = doc.name
    if key in _cache:
        return _cache[key]
    out = {}
    if hidden_names(doc):
        for f, (stem, stroke, n) in measure(doc).items():
            if not HIDDEN.match(f):
                continue
            serif = stem / max(stroke, 1) >= SERIF_RATIO
            bold = stem / 100.0 >= BOLD_STEM
            out[f] = ('B' if bold else 'R') if serif else ('G' if bold else 'g')
        out[None] = 'shape'          # marks the paper: fake_bold() applies
    _cache[key] = out
    return out


def fake_bold(pg):
    """(char, x/0.3, y/0.3) of glyphs that also have a stroke copy (render mode 1 or 2): overprinted bold"""
    return {(chr(u), round(org[0] / 0.3), round(org[1] / 0.3))
            for sp in pg.get_texttrace() if sp['type'] in (1, 2) for u, _, org, bb in sp['chars']}
