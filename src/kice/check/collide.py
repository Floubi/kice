"""collide.py PDF: glyph cores that overlap each other or a picture, pictures / glyphs past the page foot. Prints
each hit per page and 'total N'."""
import sys, pymupdf
from kice.check.pdfink import glyph_cores
d = pymupdf.open(sys.argv[1]); tot = 0
for pn, p in enumerate(d):
    W, H = p.rect.width, p.rect.height
    # glyph boxes (chars), images
    chars = [(c, core) for c, core, _ in glyph_cores(p)]
    imgs = [pymupdf.Rect(i['bbox']) for i in p.get_image_info()]
    bad = []
    for i in range(len(chars)):
        for j in range(i + 1, len(chars)):
            a, b = chars[i][1], chars[j][1]
            if a.intersects(b):
                x = a & b
                if x.get_area() > 0.25 * min(a.get_area(), b.get_area()):
                    bad.append(('글자겹침', chars[i][0] + chars[j][0], round(a.x0), round(a.y0)))
        for im in imgs:
            if chars[i][1].intersects(im) and (chars[i][1] & im).get_area() > 0.5 * chars[i][1].get_area():
                bad.append(('글자-그림', chars[i][0], round(chars[i][1].x0), round(chars[i][1].y0)))
    for im in imgs:
        if im.y1 > H - 40 or im.x1 > W - 20: bad.append(('그림 밖', '', round(im.x0), round(im.y1)))
    for c, r in chars:
        if r.y1 > H - 30 and not c.isdigit(): bad.append(('아래 밖', c, round(r.x0), round(r.y1)))
    tot += len(bad)
    if bad: print('p%d' % (pn + 1), len(bad), bad[:8])
print('total', tot)
