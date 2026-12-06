"""KICE 국어 paper (PDF) -> line files (TR) for kice.layout.typeset.

usage: python -m kice.convert.kor2tr PDF OUTDIR
  -> OUTDIR/<sec>/tr/*.lines.txt, OUTDIR/<sec>/pages/Pnn.png, OUTDIR/sections.json
     sections: common (questions 1-34) and one per elective (35-45), found from the elective title on its first page.
  KTR_TRACE=trace.json: also write which PDF glyphs each TR line was made from (for kice.convert.korcheck and `kice measure kor`).

The text layer is read glyph by glyph: KICE's own line breaks are kept, fonts give the marks (견명조 bold **,
태고딕 sans ^^), thin rules under a baseline give underlines (__), small frames around a word give [[ ]], other
frames give <<BOX>> (<보기> titles on the top rule), framed grids give <<TABLE>>, raster figures (with the text
printed over them) are cropped from a 200 dpi page picture at KICE's printed size (<<IMG>>)."""
import sys, os, re, json, collections
import pymupdf as fitz
from kice import config, paths
from kice.convert import fontshape

TRACE = config.get('KTR_TRACE')
DPI = 200
PW = 842.0
COLS = [(87.9, 405.4), (436.6, 754.1)]
HAN = 10.32                 # one Hangul advance of the 11.5pt body face (typeset.HAN)
PASS_IN = 8.5               # passage text starts 8.5 in from the column edge (typeset.PASS_W)
TEXT_X = 11.3               # question text / choice marker offset from the column edge
TOP, BOT = 150.0, 1075.0    # running head above, page box and copyright line below
TITLE_Y = 224.0             # a section's first page: its title block ends at the rule 218.3
ELECTIVES = ('화법과 작문', '언어와 매체')
DROPPED = []                # inline pictures left out: (page, bbox)
KEEP_Q_IND = False          # a question's own lines keep their indent (eng2tr: the passage set in the question)


def font_name(f):
    try:
        return f.encode('latin-1').decode('cp949')      # KICE font names are EUC-KR bytes read as Latin-1
    except (UnicodeEncodeError, UnicodeDecodeError):
        return f


FIG_FONTS = ('Gulim', 'Malgun', 'Dotum', '가지', '오이', 'MD', 'Pyunji', 'TT', 'HCR', 'Batang', '굴림', '돋움', '바탕')


def role(fn):
    """B bold (견명조), G sans bold (태고딕), g sans (중고딕), T elective title, F figure lettering, R body"""
    if '신그래픽' in fn:
        return 'T'
    if '견명조' in fn:
        return 'B'
    if '태고딕' in fn or '태그래픽' in fn:
        return 'G'
    if '중고딕' in fn:
        return 'g'
    if 'HaansoftBatang' in fn:          # 「」 come from this face in body text
        return 'R'
    if any(k in fn for k in FIG_FONTS) and '신명' not in fn and '한양' not in fn:
        return 'F'
    return 'R'


_pua = None


def old_hangul(ch):
    """Hanyang PUA syllable -> conjoining jamo (the engine draws old Hangul from jamo)"""
    global _pua
    if _pua is None:
        _pua = {chr(v): k for k, v in json.load(open(paths.data('hypua.json'), encoding='utf-8')).items()}
    return _pua.get(ch, ch)


def glyphs(pg, pi):
    """every glyph of the text layer, overprinted copies dropped (KICE sets some marks twice)"""
    out, seen = [], set()
    shape = fontshape.roles(pg.parent)          # hidden font names (2028 sample): roles from the glyph shapes
    bold = fontshape.fake_bold(pg) if shape else ()
    for sp in pg.get_texttrace():
        fn = font_name(sp['font'])
        r = shape.get(sp['font']) or role(fn)
        for u, _, org, bb in sp['chars']:
            ch = chr(u)
            if ch == '​':
                continue
            k = (ch, round(org[0] / 0.3), round(org[1] / 0.3))
            if k in seen:
                continue
            seen.add(k)
            rr = 'B' if r == 'R' and k in bold else r     # a 명조 glyph overprinted with its stroke: bold
            out.append(dict(c=ch, x=org[0], y=org[1], x1=max(bb[2], org[0] + 0.1), y0=bb[1], s=sp['size'], r=rr, f=fn, pi=pi))
    return out


def col_of(x):
    return 0 if x < (COLS[0][1] + COLS[1][0]) / 2 else 1


def segments(pg):
    """thin rules as (x0, y0, x1, y1, width); rectangles split into their four sides"""
    hs, vs, fills = [], [], []
    for d in pg.get_drawings():
        if d.get('fill') is not None and d['type'] in ('f', 'fs'):
            r = d['rect']
            if d['fill'] != (1.0, 1.0, 1.0) and r.width > 3 and r.height > 3:
                fills.append(r)
        if d['type'] == 'f':
            continue
        w = d.get('width') or 0.0
        for it in d['items']:
            if it[0] == 'l':
                a, b = it[1], it[2]
                pts = [(a.x, a.y, b.x, b.y)]
            elif it[0] == 're':
                r = it[1]
                pts = [(r.x0, r.y0, r.x1, r.y0), (r.x0, r.y1, r.x1, r.y1), (r.x0, r.y0, r.x0, r.y1), (r.x1, r.y0, r.x1, r.y1)]
            else:
                continue
            for x0, y0, x1, y1 in pts:
                if abs(y1 - y0) < 0.6 and abs(x1 - x0) > 0.6:
                    hs.append((min(x0, x1), (y0 + y1) / 2, max(x0, x1), w))
                elif abs(x1 - x0) < 0.6 and abs(y1 - y0) > 0.6:
                    vs.append(((x0 + x1) / 2, min(y0, y1), max(y0, y1), w))
    return sorted(set(hs)), sorted(set(vs)), fills


def runs(spans, gap):
    """merge 1-D intervals closer than gap"""
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def covered(spans, a, b, slack):
    return any(s <= a + slack and e >= b - slack for s, e in spans)


def rects(hs, vs):
    """frames: two vertical sides at the same height with rules on top and bottom (a top rule may be broken
    around a title such as <보기>)"""
    vx = collections.defaultdict(list)
    for x, y0, y1, _ in vs:
        vx[round(x, 0)].append((y0, y1))
    vr = {x: runs(v, 2.5) for x, v in vx.items()}
    hy = collections.defaultdict(list)
    for x0, y, x1, _ in hs:
        hy[round(y, 0)].append((x0, x1))
    hr = {y: runs(v, 1.0) for y, v in hy.items()}
    out = set()
    xs = sorted(vr)
    for i, xa in enumerate(xs):
        for xb in xs[i + 1:]:
            if xb - xa < 8:
                continue
            for ya, yb in vr[xa]:
                for yc, yd in vr[xb]:
                    t, b = max(ya, yc), min(yb, yd)
                    if b - t < 8 or abs(ya - yc) > 2 or abs(yb - yd) > 2:
                        continue
                    top = [y for y in hr if abs(y - t) <= 1.5]
                    bot = [y for y in hr if abs(y - b) <= 1.5]
                    if not top or not bot:
                        continue
                    tsp = [s for y in top for s in hr[y]]
                    bsp = [s for y in bot for s in hr[y]]
                    if not covered(bsp, xa, xb, 1.5):
                        continue
                    # the top rule: whole, or broken once around a centred title
                    tt = [s for s in tsp if s[1] > xa - 1.5 and s[0] < xb + 1.5]
                    cov = sum(min(e, xb) - max(s, xa) for s, e in tt)
                    if cov < 0.5 * (xb - xa):
                        continue
                    out.add((xa, t, xb, b, not covered(tsp, xa, xb, 1.5)))
    return sorted(out, key=lambda r: (r[1], r[0]))


def inside(g, r, pad=0.5):
    cx = (g['x'] + g['x1']) / 2
    cy = g['y'] - 0.3 * g['s']
    return r[0] - pad <= cx <= r[2] + pad and r[1] - pad <= cy <= r[3] + pad


def page_items(doc, pi, sec_first, sec_last, outpages):
    """one page -> [(col, tree)] where tree is the column's content as nested nodes:
    ('line', glyphs, ctx), ('img', bbox, glyphs), ('box', rect, title, title_glyphs, children), ('table', rect, rows, glyphs)"""
    pg = doc[pi]
    gs = glyphs(pg, pi)
    hs, vs, fills = segments(pg)
    # furniture: running head, title block, footer, closing notice
    top = TITLE_Y if sec_first else TOP
    notice = None
    if sec_last:
        for g in gs:
            if g['c'] in '※*\ue02a' and col_of(g['x']) == 1 and g['y'] > 700 and \
                    '확인' in ''.join(h['c'] for h in gs if abs(h['y'] - g['y']) < 2 and h['x'] > g['x']):
                notice = g['y'] - 20
    def furniture(g):
        if g['y'] < top or g['y'] > BOT or g['r'] == 'T':
            return True
        return notice is not None and col_of(g['x']) == 1 and g['y'] > notice
    body = [g for g in gs if not furniture(g) and not g['c'].isspace() or (g['c'].isspace() and not furniture(g))]
    hs = [h for h in hs if top - 6 < h[1] < BOT and not (notice is not None and h[0] > 421 and h[1] > notice - 10)]
    vs = [v for v in vs if v[2] > top - 6 and v[1] < BOT and not (notice is not None and v[0] > 421 and v[2] > notice - 10)]
    # figures: raster images, strips merged, with the lettering printed over or around them
    ims = []
    for info in pg.get_image_info():
        b = list(info['bbox'])
        if b[3] < top or b[1] > BOT or b[2] - b[0] < 4 or b[3] - b[1] < 4:
            continue
        ims.append(b)
    # small pictures standing in a text line (hand-drawn marks quoted in a choice) have no TR form: dropped
    inl = [b for b in ims if b[3] - b[1] < 16 and any(g['r'] != 'F' and not g['c'].isspace() and abs(g['y'] - b[3]) < 7
                                                       and b[0] - 60 < g['x'] < b[2] + 60 for g in body)]
    ims = [b for b in ims if b not in inl]
    DROPPED.extend((pi, b) for b in inl)
    merged = True
    while merged:
        merged = False
        for i in range(len(ims)):
            for j in range(i + 1, len(ims)):
                a, b = ims[i], ims[j]
                near = a[0] - 4 <= b[2] and b[0] - 4 <= a[2] and a[1] - 4 <= b[3] and b[1] - 4 <= a[3]
                # side by side in one row of the same column: one picture
                row = col_of((a[0] + a[2]) / 2) == col_of((b[0] + b[2]) / 2) and \
                    min(a[3], b[3]) - max(a[1], b[1]) > 0.5 * min(a[3] - a[1], b[3] - b[1])
                if near or row:
                    ims[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    del ims[j]
                    merged = True
                    break
            if merged:
                break
    frames = rects(hs, vs)
    # a frame holding a picture, or a grid holding one, is cropped whole
    figs = [list(b) for b in ims]
    for r in frames:
        # (a raster's white margin may stick out past the rule: 2022_6월 42's last sketch by 4.6pt)
        held = [b for b in ims if b[0] >= r[0] - 2 and b[2] <= r[2] + 2 and b[1] >= r[1] - 2 and b[3] <= r[3] + 2 or
                min(b[2], r[2]) > max(b[0], r[0]) and
                (min(b[2], r[2]) - max(b[0], r[0])) * (min(b[3], r[3]) - max(b[1], r[1])) > 0.9 * area(b)]
        if held:
            inner_h = [h for h in hs if r[1] + 3 < h[1] < r[3] - 3 and h[0] <= r[0] + 2 and h[2] >= r[2] - 2]
            inner_v = [v for v in vs if r[0] + 3 < v[0] < r[2] - 3 and v[1] <= r[1] + 2 and v[2] >= r[3] - 2]
            if inner_h or inner_v:
                figs.append([min([r[0]] + [b[0] for b in held]), min([r[1]] + [b[1] for b in held]),
                             max([r[2]] + [b[2] for b in held]), max([r[3]] + [b[3] for b in held])])
    # figure lettering outside the raster (axis labels, captions set in the figure's face) joins it
    changed = True
    while changed:
        changed = False
        for g in body:
            if g['r'] != 'F' or g['c'].isspace() or any(inside(g, f, 1.5) for f in figs):
                continue
            # a symbol in a text line ('김◇◇ 기자', 2025_6월 언매 40) is the line's, not the picture's
            if any(h['r'] != 'F' and not h['c'].isspace() and abs(h['y'] - g['y']) < 2.5 and abs(h['x'] - g['x']) < 30
                   for h in body):
                continue
            near = [f for f in figs if f[0] - 25 < g['x'] < f[2] + 25 and f[1] - 25 < g['y'] < f[3] + 25]
            if near:
                f = near[0]
                f[0], f[1], f[2], f[3] = min(f[0], g['x']), min(f[1], g['y0']), max(f[2], g['x1']), max(f[3], g['y'] + 2)
                changed = True
    # a choice mark alone on its line at a picture's side, level with it ('①' ... '⑤' pointing at parts of a drawing,
    # KICE 2025_9월 8 / 화작 39) is part of the drawing: the crop takes it
    # or led to it by a run of '·' starting at the picture's edge (2028 예시 24: '······①' right of a question list)
    for g in body:
        if g['c'] not in '①②③④⑤' or any(inside(g, f, 1.5) for f in figs):
            continue
        same = [h for h in body if h is not g and not h['c'].isspace() and abs(h['y'] - g['y']) < 2 and col_of(h['x']) == col_of(g['x'])
                and not any(inside(h, k, 1.5) for k in figs)]
        lead = bool(same) and all(h['c'] == '·' and h['x'] < g['x'] for h in same)
        reach = g['x'] - min(h['x'] for h in same) + 6 if lead else 6
        # only a picture of its own: a sketch nested in a framed grid row is that grid's, and its mark the row's
        f = next((f for f in figs if not any(k is not f and k[0] - 1 <= f[0] and f[2] <= k[2] + 1 and k[1] - 1 <= f[1]
                                                and f[3] <= k[3] + 1 for k in figs) and f[1] < g['y'] - 4 and g['y'] < f[3] and (-3 < g['x'] - f[2] < reach or -3 < f[0] - g['x1'] < 6)), None)
        # alone on its line apart from what the picture itself holds (or its leader)
        if f is not None and (not same or lead and -3 < min(h['x'] for h in same) - f[2] < 6):
            f[0], f[2] = min(f[0], g['x'] - 0.5), max(f[2], g['x1'] + 0.5)
    # nested figure boxes collapse into the outer one
    figs.sort(key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))
    keep = []
    for b in figs:
        if not any(k[0] - 1 <= b[0] and b[2] <= k[2] + 1 and k[1] - 1 <= b[1] and b[3] <= k[3] + 1 for k in keep):
            keep.append(b)
    figs = keep
    # a caption line centred under the pictures ('[자료1]  [자료2]') is set with them: cropping it keeps its
    # placement and the figure's printed height
    for f in figs:
        c = COLS[col_of((f[0] + f[2]) / 2)]
        band = [g for g in body if not g['c'].isspace() and f[3] < g['y'] < f[3] + 18 and c[0] - 2 < g['x'] < c[1] + 2
                and not any(inside(g, h, 1.5) for h in figs)]
        if band and len({round(g['y']) for g in band}) <= 2 and min(g['x'] for g in band) > c[0] + 30 \
                and all(f[0] - 4 < g['x'] and g['x1'] < f[2] + 4 for g in band) and len(band) < 30:
            f[3] = max(g['y'] + 2 for g in band)
            f[0], f[2] = min(f[0], min(g['x'] for g in band)), max(f[2], max(g['x1'] for g in band))
    fig_g = {i: [] for i in range(len(figs))}
    rest = []
    for g in body:
        hit = next((i for i, f in enumerate(figs) if inside(g, f, 1.5)), None)
        if hit is None:
            rest.append(g)
        elif not g['c'].isspace():
            fig_g[hit].append(g)
    # frames that are not figures: word frames (around a word on one line), tables (inner rules), boxes
    frames = [r for r in frames if not any(f[0] - 2 <= r[0] and r[2] <= f[2] + 2 and f[1] - 2 <= r[1] and r[3] <= f[3] + 2 for f in figs)]
    wordf, tables, boxes = [], [], []
    within = lambda r, o: o[0] - 1.5 <= r[0] and r[2] <= o[2] + 1.5 and o[1] - 1.5 <= r[1] and r[3] <= o[3] + 1.5
    for r in sorted(frames, key=lambda r: -area(r)):
        if any(within(r, t) for t in tables):
            continue                      # a cell or a run of cells of a grid already taken
        inner_h = [h for h in hs if r[1] + 3 < h[1] < r[3] - 3 and h[0] <= r[0] + 2 and h[2] >= r[2] - 2]
        inner_v = [v for v in vs if r[0] + 3 < v[0] < r[2] - 3 and v[1] <= r[1] + 2 and v[2] >= r[3] - 2]
        if inner_h or inner_v:
            tables.append(r)
    for r in frames:
        if r in tables or any(within(r, t) for t in tables):
            continue
        ing = [g for g in rest if inside(g, r) and not g['c'].isspace()]
        if r[3] - r[1] < 22 and ing and max(g['y'] for g in ing) - min(g['y'] for g in ing) < 3 and r[2] - r[0] < 200:
            wordf.append(r)
        else:
            boxes.append(r)
    frames = tables + wordf + boxes
    # rules used by frames are not underlines
    def on_frame(h):
        for r in frames + [tuple(f) for f in figs]:
            if r[0] - 2 <= h[0] and h[2] <= r[2] + 2 and r[1] - 2 <= h[1] <= r[3] + 2:
                if abs(h[1] - r[1]) < 1.5 or abs(h[1] - r[3]) < 1.5 or any(abs(h[1] - t[1]) < 0.01 for t in hs if False):
                    return True
                if r in tables or isinstance(r, tuple) and len(r) == 4:
                    return True
        return False
    unders = [h for h in hs if h[3] <= 0.8 and not on_frame(h)]
    for g in rest:
        cx = (g['x'] + g['x1']) / 2
        g['u'] = any(h[0] - 0.6 <= cx <= h[2] + 0.6 and 0.4 < h[1] - g['y'] < 5.5 for h in unders)
        g['wfr'] = next((r for r in wordf if inside(g, r, 1.0)), None)
        g['w'] = g['wfr'] is not None
    # tables: cells between the inner rules
    tnodes = []
    for r in tables:
        ys_ = sorted({r[1], r[3]} | {round(h[1], 1) for h in hs if r[1] + 3 < h[1] < r[3] - 3 and h[2] - h[0] > 0.3 * (r[2] - r[0])
                                     and h[0] >= r[0] - 2 and h[2] <= r[2] + 2})
        rows, tg, geo = [], [], []
        for ya, yb in zip(ys_, ys_[1:]):
            if yb - ya < 4:
                continue
            xs_ = sorted({r[0], r[2]} | {round(v[0], 1) for v in vs if r[0] + 3 < v[0] < r[2] - 3 and v[1] <= ya + 2 and v[2] >= yb - 2})
            cells = []
            for xa, xb in zip(xs_, xs_[1:]):
                cg = [g for g in rest if inside(g, (xa, ya, xb, yb))]
                tg += [g for g in cg if not g['c'].isspace()]
                cells.append(cg)
            rows.append(cells)
            geo.append((ya, yb, xs_))
        tnodes.append((r, rows, tg, geo))
    # two grids side by side with the same rows (2022_9월 27: '(가) ⓐ~ⓔ' ⇒ '(나) ...') are one grid; the space between
    # them is an open cell (no rules) holding what stands there, the arrows. Its left x is written ('g', x)
    joined = True
    while joined:
        joined = False
        for A in tnodes:
            B = next((B for B in tnodes if B is not A and 0 < B[0][0] - A[0][2] < 40 and col_of(A[0][0]) == col_of(B[0][2])
                      and len(A[3]) == len(B[3]) and all(abs(a[0] - b[0]) < 2.5 and abs(a[1] - b[1]) < 2.5
                                                         for a, b in zip(A[3], B[3]))), None)
            if B is None:
                continue
            rows, tg, geo = [], A[2] + B[2], []
            for ca, ga, cb, gb in zip(A[1], A[3], B[1], B[3]):
                ya, yb = min(ga[0], gb[0]), max(ga[1], gb[1])
                mid = [g for g in rest if inside(g, (A[0][2], ya, B[0][0], yb))]
                tg += [g for g in mid if not g['c'].isspace()]
                rows.append(ca + [mid] + cb)
                geo.append((ya, yb, ga[2][:-1] + [('g', ga[2][-1])] + gb[2]))
            r = (A[0][0], min(A[0][1], B[0][1]), B[0][2], max(A[0][3], B[0][3])) + tuple(A[0][4:])
            tnodes = [t for t in tnodes if t is not A and t is not B] + [(r, rows, tg, geo)]
            joined = True
            break
    used = {id(g) for _, _, tg, _ in tnodes for g in tg}
    rest = [g for g in rest if id(g) not in used and not any(inside(g, t[0]) for t in tnodes)]
    # side brackets ([A] .. with a ']' or '[' rule beside the lines it marks): label + the rule's span
    brackets = []
    def on_rect(v):
        return any(abs(v[0] - r[0]) < 1.5 or abs(v[0] - r[2]) < 1.5 for r in frames if r[1] - 2 <= v[1] and v[2] <= r[3] + 2) or \
            any(f[0] - 2 <= v[0] <= f[2] + 2 and f[1] - 2 <= v[1] and v[2] <= f[3] + 2 for f in figs)
    # a ']' rule is broken around its label: its two pieces join across a gap that holds a label glyph, never
    # across the 15.5 between two brackets stacked one over the other (KICE 2023_9월 p14 [A]/[B]: pieces 17.04 apart)
    labs_ = [g for g in rest if re.fullmatch(r'[\[\]A-Z가-하]', g['c'])]
    def held(x, a, b):
        return any(abs((g['x'] + g['x1']) / 2 - x) < 12 and a - 2 < g['y'] - 0.35 * g['s'] < b + 2 for g in labs_)
    bv = []
    for x, a, b in runs_v([v for v in vs if not on_rect(v)], 2.0):
        if bv and bv[-1][0] == x and a - bv[-1][2] <= 22 and held(x, bv[-1][2], a):
            bv[-1] = (x, bv[-1][1], b)
        else:
            bv.append((x, a, b))
    for x, y0, y1 in bv:
        if y1 - y0 < 15:
            continue
        ticks = [h for h in hs if h[2] - h[0] < 14 and (abs(h[0] - x) < 1 or abs(h[2] - x) < 1) and
                 (abs(h[1] - y0) < 1.5 or abs(h[1] - y1) < 1.5)]
        if not ticks:
            continue
        lab = [g for g in rest if abs((g['x'] + g['x1']) / 2 - x) < 30 and y0 - 12 < g['y'] < y1 + 12 and not g['c'].isspace()]
        lt = sorted(lab, key=lambda g: g['x'])
        lab_ = []
        for k in range(len(lt) - 2):
            a, b, c = lt[k:k + 3]
            if a['c'] == '[' and re.fullmatch(r'[A-Z가-하]', b['c']) and c['c'] == ']' and abs(a['y'] - c['y']) < 1:
                lab_ = [a, b, c]
                break
        if lab_ and not any(id(lab_[0]) == id(b[3][0]) for b in brackets):
            brackets.append((x, y0, y1, lab_))
    bset = {id(g) for b in brackets for g in b[3]}
    rest = [g for g in rest if id(g) not in bset]
    # box titles sit on the top rule
    titles = {}
    for r in boxes:
        tg = [g for g in rest if r[0] < g['x'] < r[2] and abs((g['y'] - 0.35 * g['s']) - r[1]) < 5]
        if tg:
            titles[r] = tg
    tset = {id(g) for v in titles.values() for g in v}
    rest = [g for g in rest if id(g) not in tset]
    # tree per column
    trees = []
    for ci, (cx0, cx1) in enumerate(COLS):
        nodes = []
        for i, f in enumerate(figs):
            if col_of((f[0] + f[2]) / 2) == ci:
                nodes.append(('img', f, fig_g[i]))
        for r, rows, tg, geo in tnodes:
            if col_of((r[0] + r[2]) / 2) == ci:
                nodes.append(('table', r, rows, tg, geo))
        cg = [g for g in rest if col_of((g['x'] + g['x1']) / 2) == ci]
        bx = [r for r in boxes if col_of((r[0] + r[2]) / 2) == ci]
        nodes += [('lines', g) for g in cg]
        nodes += [('bracket', (x, y0, x, y1), lab) for x, y0, y1, lab in brackets if col_of(x) == ci]
        trees.append(nest(bx, nodes, titles))
    if outpages is not None:
        pg.get_pixmap(dpi=DPI).save(outpages)
    return trees


def runs_v(vs, gap):
    """vertical rules at one x joined where they come within gap, by x then top"""
    by = collections.defaultdict(list)
    for x, y0, y1, _ in vs:
        by[round(x, 1)].append((y0, y1))
    return [(x, a, b) for x, sp in sorted(by.items()) for a, b in runs(sp, gap)]


def area(r):
    return (r[2] - r[0]) * (r[3] - r[1])


def node_box(n):
    if n[0] == 'lines':
        g = n[1]
        return (g['x'], g['y'] - 0.3 * g['s'], g['x1'], g['y'] - 0.3 * g['s'])
    return n[1]


def nest(boxes, nodes, titles):
    """boxes (outer first) take the nodes inside them; returns the column's top-level list"""
    boxes = sorted(boxes, key=area)              # innermost first
    holder = {}
    for r in boxes:
        holder[r] = []
    top = []
    for n in nodes:
        b = node_box(n)
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        r = next((r for r in boxes if r[0] - 0.5 <= cx <= r[2] + 0.5 and r[1] - 0.5 <= cy <= r[3] + 0.5), None)
        (holder[r] if r else top).append(n)
    for i, r in enumerate(boxes):
        outer = next((o for o in boxes[i + 1:] if o[0] - 1 <= r[0] and r[2] <= o[2] + 1 and o[1] - 1 <= r[1] and r[3] <= o[3] + 1), None)
        node = ('box', r, titles.get(r, []), holder[r])
        (holder[outer] if outer else top).append(node)
    return group(top)


def group(nodes):
    """loose glyphs -> lines by baseline; nodes ordered top to bottom"""
    gl = [n[1] for n in nodes if n[0] == 'lines']
    other = [n for n in nodes if n[0] != 'lines']
    out = []
    for n in other:
        if n[0] == 'box':
            n = ('box', n[1], n[2], group(n[3]))
        out.append(n)
    # small raised / lowered figures (exponents 'W^0.67', subscripts) belong to the line they sit on
    main = [g for g in gl if g['s'] >= 9 and not g['c'].isspace()]
    for g in gl:
        g.pop('sup', None); g['yl'] = g['y']
        if g['s'] < 8.5:
            for h in main:
                d = h['y'] - g['y']
                if (1.5 < d < 7.5 or -5 < d < -1.0) and h['x'] - 12 < g['x'] < h['x1'] + 12:
                    g['yl'], g['sup'] = h['y'], ('^' if d > 0 else '_')
                    break
    gl.sort(key=lambda g: (g['yl'], g['x']))
    lines = []
    for g in gl:
        if lines and abs(g['yl'] - lines[-1][0]) < 3.0:
            lines[-1][1].append(g)
        else:
            lines.append([g['yl'], [g]])
    for y, l in lines:
        l.sort(key=lambda g: g['x'])
        while l and l[0]['c'].isspace():
            l.pop(0)
    lines = [l for l in lines if l[1]]
    # a choice marker set between the two lines of a braced choice ('① ㉠ { .. / .. }') opens the upper line
    for i, (y, l) in enumerate(lines):
        t = ''.join(g['c'] for g in l if not g['c'].isspace())
        if re.fullmatch(r'[①-⑤][㉠-㉻ⓐ-ⓩ]?', t):
            for j in (i - 1, i + 1):
                if 0 <= j < len(lines) and lines[j][1] and abs(lines[j][0] - y) < 12 and lines[j][1][0]['x'] > l[-1]['x1']:
                    lines[j][1][:0] = l
                    lines[i] = (y, [])
                    break
    for y, l in lines:
        if l:
            out.append(('line', l))
    key = lambda n: (min(g['y'] for g in n[1]) - 8) if n[0] == 'line' else n[1][1]
    return sorted(out, key=key)


# ---------------------------------------------------------------- text of a line

WEIGHT = {'B': 1, 'G': 2}          # glyph role -> cell weight (eng2tr adds its own)
WMARK = {1: '**', 2: '^^'}          # cell weight -> inline mark


def flags(g):
    b = WEIGHT.get(g['r'], 0)
    return (b, g.get('u', False), g.get('w', False))


def line_text(gl, right=None):
    """glyphs of one printed line -> (text with inline marks, glyphs used); a part set apart at the right edge goes
    after a tab"""
    # word spaces: a space glyph, or a gap wider than a thin space (from a wide word frame's edge: KICE 2024_6월 q12
    # '㉮은/는' has the frame on the word)
    def edge(g, k):
        r = g.get('wfr')
        wide = r is not None and (g['x'] - r[0] > 6 if k == 0 else r[2] - g['x1'] > 6)
        return r[k] if wide else g['x' if k == 0 else 'x1']
    cells = []
    for i, g in enumerate(gl):
        if g['c'].isspace():
            if cells and cells[-1][0] != ' ':
                cells.append([' ', None])
            continue
        h = cells[-1][1] if cells else None
        if h is not None and (g['x'] - h['x1'] if g.get('wfr') == h.get('wfr') else edge(g, 0) - edge(h, 2)) > 2.6:
            cells.append([' ', None])
        cells.append([old_hangul(g['c']), g])
    while cells and cells[-1][0] == ' ':
        cells.pop()
    # a word frame wider than its mark (KICE 2024_6월 q12 ㉮: frame 614.34~654.06, ink 628.75~639.67): spaces inside
    # it make up the room (a tight frame pads 0.9~3.6; 2.4 of it the typesetter's own, a space 5.16)
    pads = {}
    k = 0
    while k < len(cells):
        g = cells[k][1]
        if g is not None and g.get('wfr') and (k == 0 or cells[k - 1][1] is None or cells[k - 1][1].get('wfr') != g['wfr']):
            j = k
            while j + 1 < len(cells) and (cells[j + 1][1] is None or cells[j + 1][1].get('wfr') == g['wfr']) and \
                    any(h[1] is not None and h[1].get('wfr') == g['wfr'] for h in cells[j + 1:]):
                j += 1
            r = g['wfr']
            nl = round((g['x'] - r[0] - 2.4) / 5.16) if g['x'] - r[0] > 6 else 0
            nr = round((r[2] - cells[j][1]['x1'] - 2.4) / 5.16) if r[2] - cells[j][1]['x1'] > 6 else 0
            for _ in range(nr):
                pc = [' ', None]; pads[id(pc)] = g; cells.insert(j + 1, pc)
            for _ in range(nl):
                pc = [' ', None]; pads[id(pc)] = g; cells.insert(k, pc)
            k = j + 1 + nl + nr
        else:
            k += 1
    tab = None
    if right is not None and len(cells) > 2:
        for i in range(len(cells) - 1, 0, -1):
            a, b = cells[i - 1], cells[i]
            if b[0] == ' ' and a[1] and i + 1 < len(cells) and cells[i + 1][1] and cells[i + 1][1]['x'] - a[1]['x1'] > 18 \
                    and cells[-1][1]['x1'] > right - 3 and not a[1].get('w') and not cells[i + 1][1].get('w'):
                tab = i
                break
    fl = []
    for i, (c, g) in enumerate(cells):
        if g is not None:
            fl.append(flags(g))
        elif id(cells[i]) in pads:
            fl.append(flags(pads[id(cells[i])]))
        else:
            p = next((cells[j][1] for j in range(i - 1, -1, -1) if cells[j][1]), None)
            n = next((cells[j][1] for j in range(i + 1, len(cells)) if cells[j][1]), None)
            if p and n:
                fp, fn = flags(p), flags(n)
                fl.append((fp[0] if fp[0] == fn[0] else 0, fp[1] and fn[1], fp[2] and fn[2]))
            else:
                fl.append((0, False, False))
    # exponent / index runs -> $^{..}$ / $_{..}$ (eqtype sets them)
    k = 0
    while k < len(cells):
        g = cells[k][1]
        if g is not None and g.get('sup'):
            j = k
            while j < len(cells) and cells[j][1] is not None and cells[j][1].get('sup') == g['sup']:
                j += 1
            run = ''.join(c for c, _ in cells[k:j])
            cells[k:j] = [[f"${g['sup']}{{{run}}}$", g]] + [['', h] for _, h in cells[k + 1:j]]
            fl[k:j] = [fl[k]] * (j - k)
            k = j
        else:
            k += 1
    out, cur = [], (0, False, False)
    def switch(a, b):
        s = ''
        if a[2] and not b[2]: s += ']]'
        if a[1] and not b[1]: s += '__'
        if a[0] != b[0] and a[0]: s += WMARK[a[0]]
        if a[0] != b[0] and b[0]: s += WMARK[b[0]]
        if b[1] and not a[1]: s += '__'
        if b[2] and not a[2]: s += '[['
        return s
    for i, ((c, g), f) in enumerate(zip(cells, fl)):
        if tab is not None and i == tab:
            out.append(switch(cur, (0, False, False)) + '\t'); cur = (0, False, False)
            continue
        out.append(switch(cur, f) + c)
        cur = f
    out.append(switch(cur, (0, False, False)))
    return ''.join(out), [g for c, g in cells if g is not None]


# ---------------------------------------------------------------- section assembly

HEAD = re.compile(r'^\[(\d+)\s*[～~∼]\s*(\d+)\]')


def is_num(l, cx0):
    """question number: 견명조 digits and a period at the column edge"""
    g = l[0]
    if g['r'] != 'B' or abs(g['x'] - cx0) > 2.5 or not g['c'].isdigit():
        return None
    t = ''
    for h in l:
        if h['r'] != 'B':
            break
        t += h['c']
    m = re.match(r'(\d+)\.', t)
    return int(m.group(1)) if m else None


def is_head(l, cx0):
    t = ''.join(g['c'] for g in l[:12])
    return abs(l[0]['x'] - cx0) < 2.5 and l[0]['r'] == 'G' and HEAD.match(t)


class Writer:
    def __init__(self):
        self.files = []             # [{num, header, passage, question, brackets, page, trace}]
        self.cur = None             # open set: {'header':..., 'passage': [...], 'brackets', 'qs': []}
        self.q = None
        self.mode = None

    def emit(self, kind, entry):
        """entry: (text-or-marker, glyphs, geometry info)"""
        if self.mode == 'q' and self.q is not None:
            self.q['items'].append(entry)
        else:
            if self.cur is None:
                self.cur = dict(header=None, hg=[], passage=[], qs=[], page=None)
            self.cur['passage'].append(entry)


def fmt_ind(v):
    v = max(0.0, v)
    r = round(v * 2) / 2
    if abs(v - r) < 0.12:
        v = r
    s = f'{v:.2f}'.rstrip('0').rstrip('.')
    return s or '0'


def convert(pdf, out):
    doc = fitz.open(pdf)
    n = min(len(doc), 20)
    # sections from the elective titles (the running head is not reliable)
    starts = [(0, 'common', None)]
    for pi in range(1, n):
        t = ''.join(g['c'] for g in glyphs(doc[pi], pi) if g['r'] == 'T' and g['s'] > 25 and TOP < g['y'] < TITLE_Y)
        for e in ELECTIVES:
            if e.replace(' ', '') in t.replace(' ', ''):
                starts.append((pi, {'화법과 작문': 'speech', '언어와 매체': 'language'}[e], e))
    secs = []
    for k, (p0, name, el) in enumerate(starts):
        p1 = starts[k + 1][0] if k + 1 < len(starts) else n
        secs.append(dict(name=name, elective=el, pages=list(range(p0, p1))))
    for k, s in enumerate(secs):
        s['closing'] = secs[k + 1]['elective'] if k + 1 < len(secs) else ''
    trace = {}
    for s in secs:
        od = f"{out}/{s['name']}"
        os.makedirs(od + '/tr', exist_ok=True)
        os.makedirs(od + '/pages', exist_ok=True)
        for f_ in os.listdir(od + '/tr'):
            os.remove(f'{od}/tr/{f_}')
        sets, order = [], []
        cur = None          # current set
        q = None            # current question
        for pi in s['pages']:
            trees = page_items(doc, pi, pi == s['pages'][0], pi == s['pages'][-1], f"{od}/pages/P{pi + 1:02d}.png")
            for ci, tree in enumerate(trees):
                cx0, cx1 = COLS[ci]
                first_in_col = True
                for node in tree:
                    if node[0] == 'line':
                        l = node[1]
                        h = is_head(l, cx0)
                        num = is_num(l, cx0)
                        if h:
                            cur = dict(header=[l], passage=[], brackets=[], qs=[], a=int(h.group(1)), b=int(h.group(2)), page=pi, col=ci)
                            sets.append(cur)
                            q = None
                            first_in_col = False
                            continue
                        if cur is not None and q is None and len(cur['header']) and not cur['passage'] and \
                                abs(l[0]['x'] - (cx0 + 20)) < 3 and l[0]['y'] - cur['header'][-1][0]['y'] < 21:
                            cur['header'].append(l)      # a header running over two lines
                            continue
                        if num is not None:
                            if cur is None or not (cur['a'] <= num <= cur['b']):
                                cur = dict(header=[], passage=[], brackets=[], qs=[], a=num, b=num, page=pi, col=ci)
                                sets.append(cur)
                            q = dict(num=num, items=[], page=pi, col=ci)
                            cur['qs'].append(q)
                    if q is not None:
                        # where the source runs a question or passage on into the next column (<<COLBREAK>>;
                        # the typesetter follows it with SRC_PAGES; KOR_COLBREAK=0 leaves the markers out)
                        if first_in_col and q['items'] and os.environ.get('KOR_COLBREAK', '1') != '0':
                            q['items'].append(('COLBREAK', None, None))
                        q['items'].append((node, ci, pi))
                    elif cur is not None:
                        if first_in_col and cur['passage'] and os.environ.get('KOR_COLBREAK', '1') != '0':
                            cur['passage'].append(('COLBREAK', None, None))
                        cur['passage'].append((node, ci, pi))
                    first_in_col = False
        tr = write_section(sets, od, s, n)
        trace.update({f"{s['name']}/{k}": v for k, v in tr.items()})
    json.dump(dict(pdf=os.path.abspath(pdf), pages=n, sections=secs,
                   dropped=[dict(page=p + 1, bbox=[round(v, 1) for v in b]) for p, b in DROPPED]), open(f'{out}/sections.json', 'w'), ensure_ascii=False, indent=1)
    if TRACE:
        json.dump(trace, open(TRACE, 'w'), ensure_ascii=False)


def gl_trace(gs):
    return [[g['pi'], round(g['x'], 2), round(g['y'], 2), g['c']] for g in gs if not g['c'].isspace()]


def render(items, ctx):
    """items of a passage or a question -> [(TR line, glyphs)]; ctx 'P' passage, 'Q' question"""
    out = []
    rowmark = {}
    def find_marks(nodes):
        # choice marks set left of a grid's rows ('①' beside each row, KICE 화작/문학 학습 활동 tables): they go with
        # their row, before a tab
        for t_ in nodes:
            if t_[0] != 'table' or len(t_) < 5:
                continue
            for n in nodes:
                if n[0] != 'line' or id(n) in rowmark:
                    continue
                cs = [g for g in n[1] if not g['c'].isspace()]
                if not cs or len(cs) > 2 or not re.match(r'[①②③④⑤ⓐ-ⓩ㉠-㉯]', cs[0]['c']) or cs[-1]['x1'] > t_[1][0] \
                        or t_[1][0] - cs[0]['x'] > 40 or not t_[3] or cs[0]['pi'] != t_[3][0]['pi']:
                    continue
                ri = next((i for i, (ya, yb, _) in enumerate(t_[4]) if ya - 1 < cs[0]['y'] < yb + 1), None)
                if ri is not None:
                    rowmark[id(n)] = (id(t_), ri, cs)
    find_marks([it[0] for it in items if it[0] != 'COLBREAK'])
    def lines_of(nodes, left, right, inbox, ci, pi):
        """nodes in one container -> TR lines; left = the text edge indents are measured from"""
        res = []
        find_marks(nodes)
        for k, n in enumerate(nodes):
            if id(n) in rowmark:
                continue
            if n[0] == 'line':
                gl = n[1]
                t, used = line_text(gl, right)
                x0 = used[0]['x'] if used else left
                x1 = used[-1]['x1'] if used else right
                ind = fmt_ind((x0 - left) / HAN)
                topq = ctx == 'Q' and not inbox
                if topq and (not KEEP_Q_IND or re.match(r'^\*\*\d+\.\*\*', t)):
                    ind = '0'
                    t = re.sub(r'^\*\*(\d+\.)\*\*', r'\1', t)      # the engine sets the number in its own bold
                elif x0 - left > 30 and abs(x1 - right) < 3 and '\t' not in t:
                    ind = 'R'
                elif x0 - left > 30 and abs((x0 + x1) / 2 - (left + right) / 2) < 4:
                    ind = 'C'
                res.append(dict(t=t, g=used, ind=ind, x0=x0, x1=x1, right=right, line=True, topq=topq, pc=(pi, ci), y=gl[0]['y'], yr=(gl[0]['y'] - 8, gl[0]['y']), inbox=inbox))
            elif n[0] == 'img':
                f = n[1]
                full = (right - left) if inbox or ctx == 'P' else (COLS[ci][1] - COLS[ci][0] - 11.2)
                if ctx == 'P' and not inbox:
                    full = 300.46
                w = min(1.0, (f[2] - f[0]) / full)
                k_ = DPI / 72.0
                spec = f"P{pi + 1:02d} {int(f[0] * k_)},{int(f[1] * k_)},{int(f[2] * k_ + 0.999)},{int(f[3] * k_ + 0.999)} w={w:.2f}"
                res.append(dict(t=f'<<IMG {spec}>>', g=n[2], marker=True, pc=(pi, ci), yr=(f[1], f[3]), xr=(f[0], f[2])))
            elif n[0] == 'table':
                r, rows, tg = n[1], n[2], n[3]
                body_ = [x['s'] for row in rows for x in row[0] if not x['c'].isspace()]
                if all(len(row) == 1 for row in rows) and max(len(row[0]) for row in rows) > 60 \
                        and body_ and sorted(body_)[len(body_) // 2] >= 10.5:
                    # a one-column grid of running text in body type (KICE 화작 '◦초고 ...' / '◦의견 ...' rows): KICE sets
                    # it as body text, label line then wrapped lines at the passage pitch, so it goes out as a plain frame
                    # (body glyphs 10.9 in the PDF; small-type grids, e.g. 2026_수능 16 at 10.0 / 15.4 pitch, stay tables)
                    # with the PDF's own lines (a TABLE row is one unbroken line)
                    res.append(dict(t='<<BOX>>', g=[], marker=True))
                    for row in rows:
                        lines = group([('lines', g) for g in row[0]])
                        for li, ln in enumerate(lines):
                            t, used = line_text(ln[1])
                            res.append(dict(t='0|' + t + ('¶' if li == len(lines) - 1 else ''), g=used, marker=True))
                    res.append(dict(t='<<END>>', g=[], marker=True))
                    continue
                # 국어 grids keep their geometry: rule positions from the column's left edge (one list for all rows, or
                # one per row where cells are merged), the cells' type size, and each cell's own line breaks ('⏎')
                geo = n[4]
                xs_rows = [','.join(f'g{x[1] - COLS[ci][0]:.1f}' if isinstance(x, tuple) else f'{x - COLS[ci][0]:.1f}'
                                    for x in xs) for _, _, xs in geo]
                xs_t = xs_rows[0] if len(set(xs_rows)) == 1 else '/'.join(xs_rows)
                sz_ = sorted(x['s'] for x in tg if not x['c'].isspace())
                res.append(dict(t=f'<<TABLE xs={xs_t} s={sz_[len(sz_) // 2]:.1f}>>' if sz_ else '<<TABLE>>', g=[], marker=True))
                marks = {}
                for (tid, ri, cs) in sorted(rowmark.values(), key=lambda v: v[2][0]['y']):
                    if tid == id(n):
                        marks.setdefault(ri, []).extend(cs)      # (영어 10: one tall row, a mark per text line)
                for ri, row in enumerate(rows):
                    cells = []
                    gs_ = list(marks.get(ri, []))
                    for cg in row:
                        lines = group([('lines', g) for g in cg])
                        parts = []
                        for ln in lines:
                            t, used = line_text(ln[1])
                            parts.append(t); gs_ += used
                        cells.append('⏎'.join(parts))
                    mk = ''.join(g['c'] for g in marks[ri]) + '\t' if ri in marks else ''
                    res.append(dict(t='0|' + mk + '‖'.join(cells) + '¶', g=gs_, marker=True))
                res.append(dict(t='<<END>>', g=[], marker=True))
            elif n[0] == 'bracket':
                if ctx == 'P' and not inbox:
                    res.append(dict(bracket=n[1], g=n[2], pc=(pi, ci)))
                else:
                    t, used = line_text(n[2])
                    res.append(dict(t=t, g=used, ind='0', x0=used[0]['x'], x1=used[-1]['x1'], right=right, line=True))
            elif n[0] == 'box' and ctx == 'P' and not inbox and abs(n[1][0] - COLS[ci][0]) < 3 and abs(n[1][2] - COLS[ci][1]) < 3:
                res += lines_of(n[3], left, right, False, ci, pi)     # the passage's own frame: the engine draws it
            elif n[0] == 'box':
                r, tg, kids = n[1], n[2], n[3]
                tt, tused = line_text(sorted(tg, key=lambda g: g['x'])) if tg else ('', [])
                title = re.sub(r'[*_^\[\]]', '', tt).strip()
                title = re.sub(r'^<\s*(.*?)\s*>$', r'\1', title)
                if len(title.replace(' ', '')) == 2:
                    title = title.replace(' ', '')        # '<보 기>': the engine spaces a two-syllable title itself
                inner = lines_of(kids, r[0] + PASS_IN, r[2] - PASS_IN, True, ci, pi)
                # a frame set in small type (KICE 9.5~10.45 against 10.9, pitch 15.4~17.8 against 18.4): its own
                # line pitch and size, ' p=… s=…' (work2/boxsize.py)
                ys_ = sorted({round(sorted(g['y'] for g in e['g'])[len(e['g']) // 2], 1)
                              for e in inner if e.get('line') and e.get('g')})
                sz_ = sorted(g['s'] for e in inner if e.get('line') for g in e.get('g', []) if not g['c'].isspace())
                dy_ = sorted(b - a for a, b in zip(ys_, ys_[1:]) if 8 < b - a < 25)
                ps_ = ''
                if len(ys_) >= 3 and dy_ and sz_ and sz_[len(sz_) // 2] < 10.6:
                    ps_ = f' p={dy_[len(dy_) // 2]:.2f} s={sz_[len(sz_) // 2]:.2f}'
                res.append(dict(t=' '.join(['<<BOX'] + [x for x in (title, ps_.strip()) if x]) + '>>',
                                g=tused, marker=True, pc=(pi, ci), yr=(r[1], r[1]), rect=tuple(r[:4])))
                res += inner
                res.append(dict(t='<<END>>', g=[], marker=True, pc=(pi, ci), yr=(r[3], r[3])))
        return res
    # top-level nodes keep their column and page
    flat = []
    for it in items:
        node, ci, pi = it
        if node == 'COLBREAK':
            flat.append(dict(t='<<COLBREAK>>', g=[], marker=True))
            continue
        cx0, cx1 = COLS[ci]
        left, right = (cx0 + PASS_IN, cx1 - PASS_IN) if ctx == 'P' else (cx0 + TEXT_X, cx1)
        flat += lines_of([node], left, right, False, ci, pi)
    # a picture with source lines set beside it (text wrapped around it) takes no height of its own: ' float'
    for e in flat:
        if 'xr' in e and any(f.get('line') and f.get('pc') == e['pc'] and e['yr'][0] + 4 < f['y'] < e['yr'][1] - 2 and
                             (f['x1'] < e['xr'][0] - 2 or f['x0'] > e['xr'][1] + 2) for f in flat):
            e['t'] = e['t'][:-2] + ' float>>'
    # a label frame set left of a content frame, the same height ('제목' | '◦… 교체한다.', KICE 2023_9월 화작 42): one
    # frame with the label beside it, '<<BOX 제목 side=29.0>>' (the label frame's width)
    k = 0
    while k + 3 < len(flat):
        a_, m_, z_, b_ = flat[k:k + 4]
        ra, rb = a_.get('rect'), b_.get('rect')
        if ra and rb and m_.get('line') and z_.get('t') == '<<END>>' and abs(ra[1] - rb[1]) < 1 and \
                abs(ra[3] - rb[3]) < 1 and 0 < rb[0] - ra[2] < 15 and ra[2] - ra[0] < 80 and b_['t'] == '<<BOX>>':
            lab = re.sub(r'[*_^\[\]¶]', '', m_['t']).strip()
            b_['t'] = f'<<BOX {lab} side={ra[2] - ra[0]:.1f}>>'
            b_['g'] = m_['g'] + b_['g']
            del flat[k:k + 3]
            continue
        k += 1
    # a small frame holding only a mark ('[A]', 'ⓐ') beside a line (an answer blank: '제목: [A]'): the mark is set at
    # the right of that line, not as a frame of its own (KICE: same baseline, 2023_수능 ~ 2026_수능 작문); two tabs
    # ('\t\t') say the frame was there: the typesetter draws it to the line's end with the mark centred
    k = 0
    while k + 2 < len(flat):
        a_, m_, z_ = flat[k:k + 3]
        if a_.get('t', '').startswith('<<BOX') and z_.get('t') == '<<END>>' and m_.get('line') and \
                len(re.sub(r'[*_^\[\]\s¶]', '', m_['t'])) <= 2:
            host = next((f for f in flat if f.get('line') and not f.get('inbox') and f is not m_ and f.get('pc') == m_['pc']
                         and abs(f['y'] - m_['y']) < 3 and '\t' not in f['t']), None)
            if host is not None:
                host['t'] = host['t'] + '\t\t' + m_['t']
                host['g'] = host['g'] + m_['g']
                del flat[k:k + 3]
                continue
        k += 1
    # ... and a centred mark line ('㉠' in an answer blank) on the baseline of a line beside it ('학생:'): KICE sets
    # them as one line (2024_9월 언매 38: 학생 197.94, ㉠ 199.08), so the mark goes to that line's right ('\t')
    for m_ in [f for f in flat if f.get('line') and f.get('ind') == 'C' and len(re.sub(r'[*_^\[\]\s¶]', '', f['t'])) <= 2]:
        host = next((f for f in flat if f.get('line') and f is not m_ and f.get('pc') == m_['pc'] and f.get('inbox') == m_.get('inbox')
                     and abs(f['y'] - m_['y']) < 3 and '\t' not in f['t'] and f.get('ind') != 'C'), None)
        if host is not None:
            i_ = flat.index(m_)
            framed = 0 < i_ < len(flat) - 1 and flat[i_ - 1].get('t') == '<<BOX>>' and flat[i_ + 1].get('t') == '<<END>>'
            host['t'] = host['t'] + ('\t\t' if framed else '\t') + m_['t']      # '\t\t': it had a frame (see above)
            host['g'] = host['g'] + m_['g']
            if framed:
                del flat[i_ - 1:i_ + 2]      # the answer blank's own frame goes with its mark
            else:
                flat.remove(m_)
    # paragraph ends: a line short of the block's right edge, a new indent after a continuation line, a new
    # speaker label or choice, or a marker next
    lines_ = [e for e in flat if e.get('line')]
    bs = [e for e in flat if 'bracket' in e]
    under = lambda f: next((id(b) for b in bs if b['pc'] == f.get('pc') and 'yr' in f and
                            f['yr'][1] > b['bracket'][1] - 4 and f['yr'][0] < b['bracket'][3] - 2), None)
    for k, e in enumerate(lines_):
        # lines beside a side bracket stop short of it: measure them against each other
        near = [f['x1'] for f in lines_[max(0, k - 6):k + 7] if f.get('pc') == e.get('pc') and f['right'] == e['right']
                and under(f) == under(e)]
        rmax = max(near) if near else e['right']
        e['full'] = e['x1'] >= (rmax if rmax > e['right'] - 40 else e['right']) - 6
    for k, e in enumerate(flat):
        if not e.get('line'):
            continue
        nx = next((f for f in flat[k + 1:] if 'bracket' not in f), None)
        pv = next((f for f in reversed(flat[:k]) if 'bracket' not in f), None)
        end = nx is None or not nx.get('line') or e['ind'] in ('R', 'C') or nx['ind'] in ('R', 'C') or not e['full'] or '\t' in e['t']
        plain = re.sub(r'[*_\[\]]', '', nx['t']) if nx and nx.get('line') else ''
        if not end and (plain.startswith('^^') or re.match(r'[①-⑤]', plain)):
            end = True
        if not end and not e.get('topq'):
            cont = pv is not None and pv.get('line') and not pv.get('end', True) and abs(pv['x0'] - e['x0']) < 3
            # (a first line followed by deeper lines is a hanging paragraph: speaker, item label)
            if cont and abs(nx['x0'] - e['x0']) > 4:
                end = True
        e['end'] = end
    brk = []
    for e in [e for e in flat if 'bracket' in e]:
        x, y0, x_, y1 = e['bracket']
        rows = [k for k, f in enumerate(f for f in flat if 'bracket' not in f) if f.get('pc') == e['pc'] and 'yr' in f
                and f['yr'][1] > y0 - 4 and f['yr'][0] < y1 - 2]
        lab = ''.join(g['c'] for g in e['g'])
        if rows:      # x=: the rule's x from the column's right edge (KICE sets it by passage: 389.8 = 405.4 - 15.6 ..)
            brk.append((f'{lab}: {rows[0] + 1}-{rows[-1] + 1} x={x - COLS[col_of(x)][1]:.1f}', e['g']))
        else:
            print('bracket without lines:', lab, e['pc'], round(y0), round(y1), file=sys.stderr)
    # a blank line where the source leaves one between two plain passage lines (stanzas, a paragraph set apart): the
    # gaps the typesetter makes by rule (labels, (중략), footnotes, plot summaries) are not written
    plain_ = lambda e: e.get('line') and not e.get('inbox') and e['ind'] not in ('R', 'C') and \
        not re.fullmatch(r'\([가-라]\)', re.sub(r'[*_^\[\]¶]', '', e['t']).strip()) and \
        not (e['t'].startswith('*') and not e['t'].startswith('**'))
    pv, insum = None, False
    # its size: the gap over the column's line pitch, at the full pitch (KICE stanza breaks run 10.0~18.3 by
    # passage, a squeezed column's in proportion; work2/blanksurvey.py): '~ 12.0'
    pgap = collections.defaultdict(list)
    for a, b in zip(flat, flat[1:]):
        if a.get('line') and b.get('line') and a.get('pc') == b.get('pc') and 15 < b['y'] - a['y'] < 19.5:
            pgap[a['pc']].append(b['y'] - a['y'])
    for e in flat:
        if 'bracket' in e:
            continue
        if ctx == 'P' and pv is not None and plain_(pv) and plain_(e) and not insum and pv['pc'] == e['pc'] and \
                not re.sub(r'[*_]', '', e['t']).startswith('^^[') and e['y'] - pv['y'] > 18.38 + 9:
            gs_ = sorted(pgap[e['pc']])
            p_ = gs_[len(gs_) // 2] if len(gs_) >= 4 else 18.38
            out.append((f"~ {(e['y'] - pv['y'] - p_) * 18.38 / p_:.1f}", []))
        if e.get('line'):
            insum = (insum or re.sub(r'[*_]', '', e['t']).startswith('^^[')) and not e['end']
        pv = e
        if e.get('line'):
            out.append((f"{e['ind']}|{e['t']}{'¶' if e['end'] else ''}", e['g']))
        else:
            out.append((e['t'], e['g']))
    return (out, brk) if ctx == 'P' else out


def write_section(sets, od, s, n):
    trace = {}
    for st in sets:
        for k, q in enumerate(st['qs'] or [dict(num=st['a'], items=[], page=st['page'], col=st['col'])]):
            fn = f"q{q['num']:02d}.lines.txt"
            tq = []
            L = [f"PAGE: {q['page'] + 1}/{n}", f"COL: {q['col']}"]     # the question number's source page and column
            if k == 0 and st['header']:
                ht, hg = [], []
                for l in st['header']:
                    t, used = line_text(l)
                    ht.append(re.sub(r'[*_^]{2}', '', t)); hg += used
                L += [f"HPAGE: {st['page'] + 1}/{n}", f"HCOL: {st['col']}"]   # the set header's own source page and column
                L.append('HEADER: ' + '⏎'.join(ht))       # KICE's own header line breaks
                tq.append([L[-1], gl_trace(hg)])
            else:
                L.append('HEADER: NONE')
            L += ['TOPCUT: no', 'BOTTOMCUT: no', 'PASSAGE:']
            brk = []
            if k == 0:
                pl, brk = render(st['passage'], 'P')
                for t, g in pl:
                    L.append(t); tq.append([t, gl_trace(g)])
            else:
                L.append('<<SAME x>>')
            L.append('QUESTION:')
            for t, g in render(q['items'], 'Q'):
                L.append(t); tq.append([t, gl_trace(g)])
            L.append('BRACKETS:')
            for t, g in brk:
                L.append(t); tq.append([t, gl_trace(g)])
            open(f'{od}/tr/{fn}', 'w', encoding='utf-8').write('\n'.join(L) + '\n')
            trace[fn] = tq
    return trace


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    convert(sys.argv[1], sys.argv[2])
