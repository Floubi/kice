"""python -m kice.check.rules PDF: rules against glyph ink. Frame rules (long stroked horizontal / vertical segments) and thin bars
(fraction bars, overlines, minus signs: filled paths under 0.9pt high) must not touch any glyph: formula glyphs are
filled outline paths (their bbox is the ink), text glyphs are rawdict boxes shrunk to the core as in collide.py.
Prints each hit and 'total N'."""
import sys, pymupdf
from kice.check.pdfink import glyph_cores
d = pymupdf.open(sys.argv[1]); tot = 0
for pn, p in enumerate(d):
    imgs = [pymupdf.Rect(i['bbox']) for i in p.get_image_info()]
    # vector figures (kdkice/mathfig SVG placed with show_pdf_page) arrive as a clipped form: their inside is the
    # figure checker's job (kdkice: labels never on lines), not frame rules against text
    imgs += [pymupdf.Rect(d['scissor']) for d in p.get_drawings(extended=True)
             if d.get('type') == 'clip' and d.get('level') == 0 and pymupdf.Rect(d['scissor']).width < 0.9 * p.rect.width / 2 + 60]
    ink, bars, rules = [], [], []
    for dr in p.get_drawings():
        r = pymupdf.Rect(dr['rect'])
        if any(im.contains(r) or (im & r).get_area() > 0.8 * max(r.get_area(), 1e-6) for im in imgs): continue
        if dr.get('type') in ('f', 'fs') and dr.get('fill') is not None:
            if r.height < 0.9 and r.width > 2.5: bars.append(r)
            elif r.width > 0.2 and r.height > 0.2: ink.append(r)
        if dr.get('type') in ('s', 'fs'):
            for it in dr['items']:
                if it[0] == 'l':
                    a, b = it[1], it[2]
                    if abs(a.y - b.y) < 0.1 and abs(a.x - b.x) > 20: rules.append(pymupdf.Rect(min(a.x, b.x), a.y - 0.18, max(a.x, b.x), a.y + 0.18))
                    if abs(a.x - b.x) < 0.1 and abs(a.y - b.y) > 20: rules.append(pymupdf.Rect(a.x - 0.18, min(a.y, b.y), a.x + 0.18, max(a.y, b.y)))
                if it[0] == 're':
                    q = pymupdf.Rect(it[1])
                    if q.width > 20 or q.height > 20:
                        for e in (pymupdf.Rect(q.x0, q.y0 - .18, q.x1, q.y0 + .18), pymupdf.Rect(q.x0, q.y1 - .18, q.x1, q.y1 + .18),
                                  pymupdf.Rect(q.x0 - .18, q.y0, q.x0 + .18, q.y1), pymupdf.Rect(q.x1 - .18, q.y0, q.x1 + .18, q.y1)):
                            rules.append(e)
    ink += [core for _, core, r in glyph_cores(p) if not any(im.contains(r) for im in imgs)]
    # the page head (title block, head rule) and foot are not question text
    heads = [R.y0 for R in rules if R.width > 600]
    top_, bot_ = (min(heads) + 1.0 if heads else 0.0), p.rect.height - 80
    keep = lambda r: r.y0 > top_ and r.y1 < bot_
    rules = [R for R in rules if keep(R) and R.width < 600]
    rules = [R for R in rules if not (R.height > 20 and abs(R.x0 - 420.96) < 1)]       # the column divider
    ink = [g for g in ink if keep(g)]; bars = [B for B in bars if keep(B)]
    bad = []
    for R in rules:
        for g in ink:
            if R.intersects(g) and (R & g).get_area() > 0.01:
                bad.append(('rule-glyph', round(g.x0, 1), round(g.y0, 1), round(R.y0, 1)))
    for i, B in enumerate(bars):
        for g in ink:
            gg = pymupdf.Rect(g.x0 + .2, g.y0 + .2, g.x1 - .2, g.y1 - .2)
            if B.intersects(gg) and (B & gg).get_area() > 0.01:
                bad.append(('bar-glyph', round(g.x0, 1), round(g.y0, 1), round(B.y0, 1)))
        for R in rules:
            if B.intersects(R): bad.append(('bar-rule', round(B.x0, 1), round(B.y0, 1)))
    tot += len(bad)
    if bad: print('p%d' % (pn + 1), len(bad), bad[:8])
print('total', tot)
