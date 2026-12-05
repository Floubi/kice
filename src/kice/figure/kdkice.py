"""ClassGeo DSL -> KICE-style figure.
kdsl.py solves the scene (points, curves, regions) and render.py draws it as a raw SVG in viewBox units; this
redraws what a reader sees with KICE's measured values (kice/values/figure.py STYLE, 2022~2027 papers): axes and
dashed guides 0.39pt, figure lines and curves 0.81pt, dashes 1.50/1.02pt, KICE's arrowhead, shading gray 0.85, and
every label set by our own formula engine (kice/eq/eqtype.py, KICE equation glyphs) at the place the scene gives it.
Nothing is fetched at run time and no outside renderer is run. render.py writes its raw SVG in the shape KICEDraw's
own output has (dashes as separate pieces, one stroke per axis, a white background rect first), so comments below
that say what 'KICEDraw writes' describe that shape.

The figures are made without a person checking them, so anything this script cannot account for stops it with
exit status 2 and a message on stderr: an SVG construct it does not know, a formula command eqtype cannot draw,
a label it cannot place. It never ships a guess.

usage: python -m kice.figure.kdkice in.dsl out.svg|out.pdf [width_mm]"""
import json, math, os, re, sys, time
from kice import config   # every environment switch is listed in kice/config.py
import xml.etree.ElementTree as ET
import numpy as np
# pymupdf.layout (if installed) loads two ONNX models on import: ~2s of a ~4s render, never used here
sys.modules.setdefault('pymupdf.layout', None)
import pymupdf
from kice.eq import eqtype
from kice.figure.mathfig import STYLE
from kice.figure import kdsl, render
from kice import paths
LABEL_PT = STYLE['label_size']
# Every KICE value comes from mathfig.STYLE (one table for both figure paths; re-measured on all 168 figures of
# the 17 papers, latest paper with a sample wins; counts are in values/figure.py):
ARROW_WING, ARROW_HALF, ARROW_NOTCH = STYLE['arrow'], STYLE['arrow_half'], STYLE['arrow_notch']     # axis heads
ARROW_APEX = STYLE['arrow_apex']                         # the axis line runs to the tip; the head's apex sits this far back
VEC_WING, VEC_HALF, VEC_NOTCH = STYLE['vec_arrow'], STYLE['vec_half'], STYLE['vec_notch']           # vector heads
X_RIGHT_FROM_TIP, X_BOTTOM_BELOW_AXIS = STYLE['x_right_from_tip'], STYLE['x_bottom_below_axis']
Y_RIGHT_FROM_AXIS, Y_TOP_BELOW_TIP = STYLE['y_right_from_axis'], STYLE['y_top_below_tip']
O_RIGHT_FROM_AXIS, O_TOP_BELOW_AXIS, O_INK_H = STYLE['o_right_from_axis'], STYLE['o_top_below_axis'], STYLE['o_ink_h']
# A stroke that runs into a label stops KNOCK pt from the label's ink (measured straight ahead: 2026 수능 x=2 and
# x=-p end 4.32 / 4.44pt before the glyph under them, i.e. 1.8pt above the x=2 ink box top). The cut is the label ink
# grown by KNOCK (a disc), so taller glyphs beside the line do not stop it early. A stroke counts as running into a
# label when it comes within TOUCH pt of the ink; only those strokes are cut.
KNOCK, TOUCH = STYLE['knock'], 0.3
WARN_OVERLAP = []
DOT_D = 2 * STYLE['dot_r']                                  # filled dot 3.30
ODOT_R, ODOT_W = STYLE['odot_r'], STYLE['odot_w']          # hollow dot: ring radius 1.71 (centre line), ring 0.42
DIRS = {'top': 'n', 'bottom': 's', 'left': 'w', 'right': 'e', 'top-left': 'nw', 'top-right': 'ne', 'bottom-left': 'sw',
        'bottom-right': 'se'}                                  # DSL labelPosition -> STYLE label_gap key
SVGNS = 'http://www.w3.org/2000/svg'
ET.register_namespace('', SVGNS)
SHAPES = ('path', 'line', 'polyline', 'polygon', 'circle', 'ellipse', 'rect')


def uline(n):
    """line n of the DSL as the user numbers it"""
    return n


class Stop(Exception):
    pass


def die(msg):
    raise Stop(msg)


def tag(e):
    return e.tag.rsplit('}', 1)[-1]


# ----------------------------------------------------------------------------------------------- labels: eqtype ink
_INK = {}
_INK_DOC = None


def ink(tex, size):
    """-> (ink box of the formula drawn at baseline (0, 0), anchor start: (x0, y0, x1, y1) pt, y down; its 8x mask)"""
    key = (tex, round(size, 3))
    if key in _INK:
        return _INK[key]
    bx = eqtype.layout(tex, size)
    if not bx.glyphs and not bx.rules:
        die('label %r draws nothing' % tex)
    pw, ph = bx.w + 2 * size, bx.asc + bx.desc + 2 * size      # page sized from the layout
    # one document for all measurements: MuPDF keeps each font's glyph widths per document (0.1s per font per doc)
    global _INK_DOC
    if _INK_DOC is None: _INK_DOC = pymupdf.open()
    pg = _INK_DOC.new_page(width=pw, height=ph)
    ox, oy = size, size + bx.asc
    eqtype.draw(pg, tex, ox, oy, size)
    z = 8
    pix = pg.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=False, colorspace=pymupdf.csGRAY)
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width) < 128
    ys, xs = np.where(a)
    if not len(xs):
        die('label %r has no ink' % tex)
    if xs.min() == 0 or ys.min() == 0 or xs.max() == a.shape[1] - 1 or ys.max() == a.shape[0] - 1:
        die('label %r: ink runs off the measuring page' % tex)
    box = (xs.min() / z - ox, ys.min() / z - oy, (xs.max() + 1) / z - ox, (ys.max() + 1) / z - oy)
    _INK[key] = (box, a[ys.min():ys.max() + 1, xs.min():xs.max() + 1])
    return _INK[key]


# ------------------------------------------------------------------------------------------------------ DSL reading
def strip_comment(line):
    q = False
    for i, c in enumerate(line):
        if c == '"': q = not q
        elif c == '#' and not q: return line[:i]
    return line


def kv(s, key):
    m = re.search(r'(?:^|[\s,(])%s\s*=\s*("[^"]*"|[^,)\s]+)' % key, s)
    if not m: return None
    v = m.group(1)
    return v[1:-1] if v.startswith('"') else v


def read_dsl(dsl):
    """-> labels [dict(src, kind, latex, visible, pos, line)], @axes dict or None. One statement per line;
    a second statement on a line stops here (KICEDraw reads only the first)."""
    labs, axes = [], None
    for n, raw in enumerate(dsl.splitlines(), 1):
        s = strip_comment(raw).strip()
        if not s: continue
        if len(re.findall(r'(?:^|[;)]\s*)[A-Za-z_]\w*\s*:\s*[A-Z]\w*\s*[(\[]', s)) > 1:
            die('DSL line %d holds two statements; write one statement per line (KICEDraw reads only the first): %s' % (uline(n), s[:80]))
        if s.startswith('@axes'):
            axes = dict(line=n, xLabel=kv(s, 'xLabel') or 'x', yLabel=kv(s, 'yLabel') or 'y', originLabel=kv(s, 'originLabel') or 'O',
                        showLabels=kv(s, 'showLabels') != 'false', showArrows=kv(s, 'showArrows') != 'false',
                        showTickLabels=kv(s, 'showTickLabels') == 'true')
            continue
        m = re.match(r'([A-Za-z_]\w*)\s*:\s*(Annotation|AngleAnnotation|Text)\s*\(', s)
        if not m: continue
        kind = m.group(2)
        src = kv(s, 'text' if kind == 'Text' else 'label')
        if src is None or src == '': continue
        latex = bool(re.fullmatch(r'\$.*\$', src, re.S)) and kv(s, 'isLatex') != 'false'
        pos = 'center' if kind == 'Text' else (kv(s, 'labelPosition') or '')
        tg = re.match(r'[A-Za-z_]\w*\s*:\s*Annotation\s*\(\s*([A-Za-z_]\w*)\s*[,)]', s) if kind == 'Annotation' else None
        labs.append(dict(src=src[1:-1] if latex else src, kind=kind, latex=latex, visible=kv(s, 'visible') != 'false',
                         pos=pos, line=n, id=m.group(1), target=tg.group(1) if tg else None,
                         color=kv(s, 'color') if kind == 'Text' else None))   # plain Text keeps its DSL color
    return labs, axes


def read_directives(dsl):
    """figure-level style switches written as DSL comments (the DSL parser skips them):
      # kdkice: dot D                     filled-dot diameter in pt (STYLE dot_d_paper: older papers 2.4..4.7; default = latest 3.30)
      # kdkice: space                     a solid drawn from hand-projected 2-D points: its dashed lines are hidden edges (dash_hidden)
      # kdkice: thin                      every solid, non-emphasised stroke gets STYLE thin_w (ball figures)
      # kdkice: ball X Y R [center=249 rim=236] [light=ul]   a shaded ball: concentric grays under the strokes; X Y R in DSL units
                                        (light=ul: lit from the upper left, center = highlight gray, rim = lower-right rim gray)
      # kdkice: paper 2022_수능           dash weight of that paper (STYLE dash_w_paper); default = latest papers (aux_w)
      # kdkice: dash ON OFF               dash pattern (pt) of every dashed stroke of the figure (ball equators: 3.08 1.41)
    -> dict(thin, balls, paper, dash, space, dot)"""
    d = dict(thin=False, balls=[], paper=None, dash=None, space=False, dot=None)
    for n, raw in enumerate(dsl.splitlines(), 1):
        m = re.match(r'^\s*#\s*kdkice:\s*(.*?)\s*$', raw)
        if not m: continue
        w = m.group(1).split()
        try:
            if w and w[0] == 'thin' and len(w) == 1:
                d['thin'] = True
            elif w and w[0] == 'space' and len(w) == 1:
                d['space'] = True
            elif w and w[0] == 'dot' and len(w) == 2 and 1.5 <= float(w[1]) <= 6.0:
                d['dot'] = float(w[1])
            elif w and w[0] == 'ball' and len(w) >= 4:
                kw = dict(x.split('=', 1) for x in w[4:])
                g0, g1 = STYLE['ball_gray']
                b = dict(x=float(w[1]), y=float(w[2]), r=float(w[3]), center=float(kw.pop('center', g0)), rim=float(kw.pop('rim', g1)),
                         light=kw.pop('light', None))
                if b['light'] not in (None, 'ul'): raise ValueError('light= must be ul')
                if kw: raise ValueError('unknown option %s' % sorted(kw))
                d['balls'].append(b)
            elif w and w[0] == 'paper' and len(w) == 2 and w[1] in STYLE['dash_w_paper']:
                d['paper'] = w[1]
            elif w and w[0] == 'dash' and len(w) == 3 and 0 < float(w[1]) < 20 and 0 < float(w[2]) < 20:
                d['dash'] = (float(w[1]), float(w[2]))
            else:
                raise ValueError('not understood')
        except ValueError as ex:
            die('DSL line %d: "# kdkice: %s" (%s); known: thin | space | dot D | dash ON OFF | ball X Y R [center= rim=] | paper %s' % (
                uline(n), m.group(1), ex, '|'.join(STYLE['dash_w_paper'])))
    return d


def frame_of_dsl(dsl):
    m = re.search(r'(?m)^\s*@frame:\s*x=(-?[\d.]+),\s*y=(-?[\d.]+),\s*width=([\d.]+),\s*height=([\d.]+)', dsl)
    return tuple(float(v) for v in m.groups()) if m else None


# ------------------------------------------------------------------------------------------------------ SVG helpers
def length_pt(v):
    m = re.fullmatch(r'\s*([-+\d.eE]+)\s*(mm|cm|in|pt|px|)\s*', v or '')
    if not m: die('unsupported length %r' % v)
    return float(m.group(1)) * {'mm': 72 / 25.4, 'cm': 72 / 2.54, 'in': 72, 'pt': 1, 'px': 0.75, '': 0.75}[m.group(2)]


def dsl_rgb(v):
    """DSL color (0xRRGGBB int, decimal or 0x..) -> (r, g, b) 0~255, None when absent"""
    if v in (None, ''): return None
    n = int(str(v), 0)
    return (n >> 16 & 255, n >> 8 & 255, n & 255)


def color_rgb(c):
    c = (c or '').strip().lower()
    c = {'black': '#000000', 'white': '#ffffff', 'gray': '#808080', 'grey': '#808080'}.get(c, c)
    m = re.fullmatch(r'#([0-9a-f])([0-9a-f])([0-9a-f])', c)
    if m: c = '#' + ''.join(x * 2 for x in m.groups())
    m = re.fullmatch(r'#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})', c)
    if m: return tuple(int(x, 16) for x in m.groups())
    m = re.fullmatch(r'rgb\((\d+),\s*(\d+),\s*(\d+)\)', c)
    if m: return tuple(int(x) for x in m.groups())
    return None


def nums(s):
    return [float(v) for v in re.findall(r'[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?', s or '')]


def flatten(d):
    """SVG path data -> list of polylines (subpaths). M L H V Z A C Q, absolute or relative; others stop."""
    toks = re.findall(r'[A-Za-z]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?', d)
    out, cur, i, cmd = [], None, 0, None
    x = y = sx = sy = 0.0

    def take(n):
        nonlocal i
        v = toks[i:i + n]; i += n
        if len(v) < n or any(re.fullmatch(r'[A-Za-z]', q) for q in v): die('bad path data %r' % d[:60])
        return [float(q) for q in v]
    while i < len(toks):
        if re.fullmatch(r'[A-Za-z]', toks[i]):
            cmd = toks[i]; i += 1
            if cmd.upper() not in 'MLHVZACQ': die('path command %r' % cmd)
        if cmd is None: die('bad path data %r' % d[:60])
        rel = cmd.islower(); C = cmd.upper()
        if C == 'Z':
            if cur: cur.append((sx, sy))
            x, y = sx, sy; cur = None; continue
        if C == 'M':
            a, b = take(2); x, y = (x + a, y + b) if rel else (a, b); sx, sy = x, y
            cur = [(x, y)]; out.append(cur); cmd = 'l' if rel else 'L'; continue
        if cur is None:
            cur = [(x, y)]; out.append(cur)
        if C == 'L':
            a, b = take(2); x, y = (x + a, y + b) if rel else (a, b); cur.append((x, y))
        elif C == 'H':
            a, = take(1); x = x + a if rel else a; cur.append((x, y))
        elif C == 'V':
            a, = take(1); y = y + a if rel else a; cur.append((x, y))
        elif C in 'CQ':
            n = 6 if C == 'C' else 4
            v = take(n)
            if rel: v = [v[j] + (x if j % 2 == 0 else y) for j in range(n)]
            pp = [(x, y)] + [(v[j], v[j + 1]) for j in range(0, n, 2)]
            for t in np.linspace(0, 1, 17)[1:]:
                q = [(1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3] if C == 'C' else [(1 - t) ** 2, 2 * (1 - t) * t, t * t]
                cur.append((sum(w * p[0] for w, p in zip(q, pp)), sum(w * p[1] for w, p in zip(q, pp))))
            x, y = pp[-1]
        elif C == 'A':
            rx, ry, phi, fa, fs, ex, ey = take(7)
            if rel: ex, ey = x + ex, y + ey
            cur.extend(arc_points(x, y, rx, ry, phi, int(fa), int(fs), ex, ey)); x, y = ex, ey
    return out


def arc_points(x1, y1, rx, ry, phi, fa, fs, x2, y2):
    """SVG elliptical arc (endpoint form) -> points after the start (SVG 1.1 F.6.5)"""
    if rx == 0 or ry == 0 or (x1, y1) == (x2, y2):
        return [(x2, y2)]
    rx, ry = abs(rx), abs(ry); p = math.radians(phi); cp, sp = math.cos(p), math.sin(p)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    x1p, y1p = cp * dx + sp * dy, -sp * dx + cp * dy
    lam = x1p ** 2 / rx ** 2 + y1p ** 2 / ry ** 2
    if lam > 1: rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p
    co = math.sqrt(max(0.0, num / (rx * rx * y1p * y1p + ry * ry * x1p * x1p)))
    if fa == fs: co = -co
    cxp, cyp = co * rx * y1p / ry, -co * ry * x1p / rx
    cx, cy = cp * cxp - sp * cyp + (x1 + x2) / 2, sp * cxp + cp * cyp + (y1 + y2) / 2
    ang = lambda ux, uy, vx, vy: math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
    t1 = ang(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dt = ang((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if not fs and dt > 0: dt -= 2 * math.pi
    elif fs and dt < 0: dt += 2 * math.pi
    n = max(8, int(abs(dt) / (math.pi / 90)))
    return [(cx + rx * math.cos(t1 + dt * j / n) * cp - ry * math.sin(t1 + dt * j / n) * sp,
             cy + rx * math.cos(t1 + dt * j / n) * sp + ry * math.sin(t1 + dt * j / n) * cp) for j in range(1, n + 1)]


def element_polylines(e):
    t = tag(e)
    if t == 'path': return flatten(e.get('d', ''))
    if t == 'line': return [[(float(e.get('x1', 0)), float(e.get('y1', 0))), (float(e.get('x2', 0)), float(e.get('y2', 0)))]]
    if t in ('polyline', 'polygon'):
        v = nums(e.get('points')); p = list(zip(v[::2], v[1::2]))
        return [p + ([p[0]] if t == 'polygon' and p else [])]
    if t in ('circle', 'ellipse'):
        cx, cy = float(e.get('cx', 0)), float(e.get('cy', 0))
        rx = float(e.get('r', 0) if t == 'circle' else e.get('rx', 0)); ry = float(e.get('r', 0) if t == 'circle' else e.get('ry', 0))
        return [[(cx + rx * math.cos(2 * math.pi * j / 360), cy + ry * math.sin(2 * math.pi * j / 360)) for j in range(361)]]
    if t == 'rect':
        x, y, w, h = (float(e.get(q, 0)) for q in ('x', 'y', 'width', 'height'))
        return [[(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]]
    die('cannot read the outline of a <%s>' % t)


def clip_out(polys, rects):
    """remove the parts of polylines inside any rect (x0, y0, x1, y1) -> polylines"""
    out = []
    for poly in polys:
        cur = None
        for (ax, ay), (bx, by) in zip(poly, poly[1:]):
            ins = []
            for x0, y0, x1, y1 in rects:          # Liang-Barsky: t-interval of the segment inside the rect
                t0, t1 = 0.0, 1.0; dx, dy = bx - ax, by - ay; ok = True
                for p, q in ((-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)):
                    if p == 0:
                        if q < 0: ok = False; break
                    else:
                        r = q / p
                        if p < 0: t0 = max(t0, r)
                        else: t1 = min(t1, r)
                if ok and t0 < t1: ins.append((t0, t1))
            ins.sort(); keep, s = [], 0.0
            for t0, t1 in ins:
                if t0 > s: keep.append((s, t0))
                s = max(s, t1)
            if s < 1: keep.append((s, 1.0))
            if not keep: cur = None
            for t0, t1 in keep:
                p0 = (ax + (bx - ax) * t0, ay + (by - ay) * t0); p1 = (ax + (bx - ax) * t1, ay + (by - ay) * t1)
                if cur is not None and t0 == 0.0: cur.append(p1)
                else: cur = [p0, p1]; out.append(cur)
                if t1 < 1.0: cur = None
    return [p for p in out if len(p) > 1]


def hatch(root, e, defs, w):
    """MuPDF draws an SVG pattern fill as solid black: draw the hatch lines ourselves, inside the shape (even-odd)"""
    pid = re.fullmatch(r'url\(#([^)]+)\)', e.get('fill')).group(1)
    pat = defs.get(pid)
    if pat is None: die('fill pattern #%s not found' % pid)
    pw = float(pat.get('width', 0))
    if pw <= 0: die('fill pattern #%s has no width' % pid)
    ang = re.search(r'rotate\(\s*([-\d.]+)', pat.get('patternTransform', '') or '')
    ang = math.radians(float(ang.group(1))) if ang else 0.0
    region = [p for p in element_polylines(e) if len(p) > 2]
    pts = [q for p in region for q in p]
    if not pts: e.set('fill', 'none'); return
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    R = math.hypot(max(xs) - min(xs), max(ys) - min(ys)) / 2 + pw
    ux, uy = -math.sin(ang), math.cos(ang); nx, ny = math.cos(ang), math.sin(ang)   # pattern lines run along its y axis
    segs = []
    for i in range(-int(R / pw) - 1, int(R / pw) + 2):
        px, py = cx + nx * i * pw, cy + ny * i * pw
        a, b = (px - ux * R, py - uy * R), (px + ux * R, py + uy * R)
        ts = []
        for poly in region:
            for (x1, y1), (x2, y2) in zip(poly, poly[1:] + [poly[0]]):
                dx, dy = x2 - x1, y2 - y1; den = (b[0] - a[0]) * dy - (b[1] - a[1]) * dx
                if abs(den) < 1e-12: continue
                t = ((x1 - a[0]) * dy - (y1 - a[1]) * dx) / den
                s = ((x1 - a[0]) * (b[1] - a[1]) - (y1 - a[1]) * (b[0] - a[0])) / den
                if 0 <= t <= 1 and 0 <= s < 1: ts.append(t)
        ts.sort()
        for t0, t1 in zip(ts[::2], ts[1::2]):
            segs.append(((a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0), (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)))
    e.set('fill', 'none')
    if segs:
        h = ET.Element('{%s}path' % SVGNS, {'d': ' '.join('M %.3f %.3f L %.3f %.3f' % (p[0], p[1], q[0], q[1]) for p, q in segs),
                                             'fill': 'none', 'stroke': '#000000', 'stroke-width': '%.4f' % w})
        root.insert(list(root).index(e) + 1, h)


def vector_head(e, shapes, k):
    """-> (e, direction) when the polygon is a vector's arrowhead: small (under 8pt), black, and its tip on the end of
    a stroke (within 0.5pt of the stroke's last point or of its line beyond it, by up to 8pt). Else None."""
    if color_rgb(e.get('fill')) != (0, 0, 0): return None
    v = nums(e.get('points')); pts = list(zip(v[::2], v[1::2]))
    if len(pts) < 3: return None
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    if (max(xs) - min(xs)) * k > 8 or (max(ys) - min(ys)) * k > 8: return None
    cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
    tip = max(pts, key=lambda q: (q[0] - cx) ** 2 + (q[1] - cy) ** 2)
    # every stroke that ends at the tip is a candidate; the arrow points the way the HEAD points (centroid -> tip), so the
    # candidate whose direction agrees best is the vector's shaft - not whichever stroke the DSL declared first (a
    # segment sharing the end point would otherwise steal the direction)
    hl = math.hypot(tip[0] - cx, tip[1] - cy) or 1.0
    hx, hy = (tip[0] - cx) / hl, (tip[1] - cy) / hl
    best = None
    for s in shapes:
        if tag(s) != 'path' or s.get('stroke') in (None, 'none') or s.get('fill', 'none') != 'none': continue
        for poly in flatten(s.get('d', '')):
            if len(poly) < 2: continue
            for (ax_, ay_), (bx_, by_) in ((poly[-2], poly[-1]), (poly[1], poly[0])):
                L = math.hypot(bx_ - ax_, by_ - ay_)
                if L == 0: continue
                ux, uy = (bx_ - ax_) / L, (by_ - ay_) / L
                along = (tip[0] - bx_) * ux + (tip[1] - by_) * uy
                off = abs(-(tip[0] - bx_) * uy + (tip[1] - by_) * ux)
                if -0.5 / k <= along <= 8 / k and off <= 0.5 / k:
                    dot = ux * hx + uy * hy
                    if best is None or dot > best[0]: best = (dot, (e, (ux, uy), tip, s))
    return best[1] if best else None


def predashed(d):
    """KICEDraw writes a dashed line (lineDash) as one path of separate pieces. -> (the line through all pieces,
    piece length, gap) when the subpaths are such pieces: at least 3, each gap a step along the line (the jump from a
    piece's end to the next start points the way the piece runs), pieces between the two ends and gaps equal within
    15%; else None (an axis with ticks, a hatch, separate segments in one path)."""
    polys = [p for p in flatten(d) if len(p) > 1]
    if len(polys) < 3: return None
    plen = lambda p: sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(p, p[1:]))
    L = [plen(p) for p in polys]
    gaps = []
    for p, q in zip(polys, polys[1:]):
        steps = [(a, b) for a, b in zip(p, p[1:]) if math.hypot(b[0] - a[0], b[1] - a[1]) > 1e-9]
        if not steps: return None
        (ax_, ay_), (bx_, by_) = steps[-1]                  # the piece's last real step (a repeated end point has none)
        gx, gy = q[0][0] - bx_, q[0][1] - by_
        g, l = math.hypot(gx, gy), math.hypot(bx_ - ax_, by_ - ay_)
        if g < 1e-6 or l < 1e-9 or (gx * (bx_ - ax_) + gy * (by_ - ay_)) / (g * l) < 0.9: return None
        gaps.append(g)
    on, gap = float(np.median(L[1:-1])), float(np.median(gaps))
    if any(abs(x - on) > 0.15 * on for x in L[1:-1]) or any(abs(x - gap) > 0.15 * gap for x in gaps): return None
    if L[0] > 1.15 * on or L[-1] > 1.15 * on: return None
    return [q for p in polys for q in p], on, gap


def place_text(tex, t, kind):
    """a plain SVG <text> (tick number, plain label) placed where render.py anchored it, by ink"""
    b = ink(tex, LABEL_PT)[0]
    anc = {'start': 'start', 'middle': 'middle', 'end': 'end'}.get(t['anchor'])
    if anc is None: die('text-anchor %r' % t['anchor'])
    bl = t['baseline']
    if bl in ('hanging', 'text-before-edge'): y = t['y'] - b[1]
    elif bl in ('middle', 'central'): y = t['y'] - (b[1] + b[3]) / 2
    elif bl in ('alphabetic', 'auto', 'baseline'): y = t['y']
    else: die('dominant-baseline %r' % bl)
    return (tex, t['x'], y, LABEL_PT, anc, kind)


def text_src(s, italic):
    """plain label text -> TeX for eqtype"""
    s = s.strip()
    if re.search(r'[\\{}$%&#_^~]', s):
        die('plain label %r holds TeX characters; write it as $...$' % s)
    if re.search('[가-힣]', s): return r'\text{%s}' % s
    s = s.replace('−', '-')
    if italic or not re.fullmatch(r'[A-Za-z]+', s): return s
    return r'\mathrm{%s}' % s


# ------------------------------------------------------------------------------------- label placement 
# KICE never sets a label on a line (168 figures, 1,074 near passes 2.2pt apart). Every label keeps the place the DSL
# gives it unless its ink comes closer than STYLE label_touch (p5 of 1,171 KICE label-stroke gaps) to a stroke, a dot,
# an arrowhead or another label; then it goes to the first free candidate in KICE's order, free meaning label_clear
# (the median gap of KICE's moved axis numbers) or, failing all, label_touch. No free candidate: stop (exit 2).
# A stroke with an end within END_R of the label ink ends AT the label: it is not avoided but cut (KNOCK), as KICE does.
LZ = 8                                                       # placement grid: 1/8 pt, the ink masks' own grid
LPAD = 40.0                                                  # pt around the page (labels may grow the page)
LTOUCH, LCLEAR = STYLE['label_touch'], STYLE['label_clear']
END_R = LCLEAR
NAME_FREQ = ['e', 's', 'w', 'sw', 'n', 'se', 'nw', 'ne']     # KICE dot names by direction (60 names: 18 13 10 7 7 3 2 0)
DIR_ANG = dict(e=0, ne=45, n=90, nw=135, w=180, sw=225, s=270, se=315)
DIR_KO = dict(e='오른쪽', ne='오른쪽 위', n='위', nw='왼쪽 위', w='왼쪽', sw='왼쪽 아래', s='아래', se='오른쪽 아래')
GENERIC_R, GENERIC_STEP = 30.0, 0.5                          # other labels: nearest free spot within 30pt
NUDGE_R = 4.0                                                # curve names: a small nudge before going to an end


def grow_mask(m, r):
    """disc dilation of a bool mask by r px -> (mask padded by R = ceil(r) on each side, R)"""
    R = int(math.ceil(r))
    H, W = m.shape
    big = np.zeros((H + 2 * R, W + 2 * R), bool)
    cs = np.pad(m, ((0, 0), (1, 0))).astype(np.int32).cumsum(1)
    cols = np.arange(W + 2 * R) - R
    for dy in range(-R, R + 1):
        if r * r - dy * dy < 0: continue
        w = int(math.floor(math.sqrt(r * r - dy * dy)))
        lo, hi = np.clip(cols - w, 0, W), np.clip(cols + w + 1, 0, W)
        big[R + dy:R + dy + H] |= (cs[:, hi] - cs[:, lo]) > 0
    return big, R


class Field:
    """what labels must not touch, on a 1/8 pt grid over the page: a count per pixel of the obstacle groups on it
    (strokes, dots, arrowheads, label inks), so any group can be left out of one test"""
    def __init__(self, W, H):
        self.shape = (int((H + 2 * LPAD) * LZ) + 2, int((W + 2 * LPAD) * LZ) + 2)
        self.cnt = np.zeros(self.shape, np.uint8)
        self.g = {}
        self.occ = {}                                        # leave_out set -> obstacle map without it (until a change)

    def pix(self, x, y):
        return int(math.floor((y + LPAD) * LZ)), int(math.floor((x + LPAD) * LZ))

    def add_mask(self, key, m, iy, ix):
        yy, xx = np.nonzero(m)
        yy, xx = yy + iy, xx + ix
        ok = (yy >= 0) & (yy < self.shape[0]) & (xx >= 0) & (xx < self.shape[1])
        yy, xx = yy[ok], xx[ok]
        if key in self.g: self.drop(key)
        self.g[key] = (yy, xx)
        np.add.at(self.cnt, (yy, xx), 1)
        self.occ.clear()

    def drop(self, key):
        yy, xx = self.g.pop(key)
        np.subtract.at(self.cnt, (yy, xx), 1)
        self.occ.clear()

    def add_polys(self, key, polys, w):
        """polylines (pt) stroked w pt wide"""
        pts = []
        for p in polys:
            for (x0, y0), (x1, y1) in zip(p, p[1:]):
                n = max(2, int(math.hypot(x1 - x0, y1 - y0) * LZ * 2) + 1)
                t = np.linspace(0, 1, n)
                pts.append(np.stack([x0 + (x1 - x0) * t, y0 + (y1 - y0) * t], 1))
            if len(p) == 1: pts.append(np.array(p, float))
        if not pts: return
        q = np.concatenate(pts)
        iy = np.floor((q[:, 1] + LPAD) * LZ).astype(int); ix = np.floor((q[:, 0] + LPAD) * LZ).astype(int)
        y0, x0 = iy.min(), ix.min()
        m = np.zeros((iy.max() - y0 + 1, ix.max() - x0 + 1), bool); m[iy - y0, ix - x0] = True
        g, R = grow_mask(m, max(0.5, w / 2 * LZ))
        self.add_mask(key, g, y0 - R, x0 - R)

    def add_disc(self, key, cx, cy, r):
        R = int(math.ceil(r * LZ)) + 1
        iy, ix = self.pix(cx, cy)
        yy, xx = np.mgrid[-R:R + 1, -R:R + 1]
        cyf, cxf = (cy + LPAD) * LZ - iy - 0.5, (cx + LPAD) * LZ - ix - 0.5
        self.add_mask(key, (yy - cyf) ** 2 + (xx - cxf) ** 2 <= (r * LZ) ** 2, iy - R, ix - R)

    def add_polygon(self, key, pts):
        from PIL import Image, ImageDraw
        xs, ys = [(x + LPAD) * LZ for x, _ in pts], [(y + LPAD) * LZ for _, y in pts]
        x0, y0 = int(math.floor(min(xs))) - 1, int(math.floor(min(ys))) - 1
        im = Image.new('1', (int(max(xs)) - x0 + 3, int(max(ys)) - y0 + 3), 0)
        ImageDraw.Draw(im).polygon([(x - x0, y - y0) for x, y in zip(xs, ys)], fill=1, outline=1)
        self.add_mask(key, np.array(im, bool), y0, x0)

    def hits(self, G, iy, ix, leave_out):
        """does mask G placed at pixel (iy, ix) cover any obstacle, groups in leave_out not counted"""
        H, W = G.shape
        y0, x0, y1, x1 = max(0, iy), max(0, ix), min(self.shape[0], iy + H), min(self.shape[1], ix + W)
        if y0 >= y1 or x0 >= x1: return False
        g = G[y0 - iy:y1 - iy, x0 - ix:x1 - ix]
        lk = frozenset(k for k in leave_out if k in self.g)
        if lk not in self.occ:                               # one map per leave-out set: a test is then one slice
            c = self.cnt.astype(np.int16)
            for key in lk: np.subtract.at(c, self.g[key], 1)
            self.occ[lk] = c > 0
        return bool(self.occ[lk][y0:y1, x0:x1][g].any())


def tick_value(tex):
    """a tick label's number: -2, 1.5, \\frac{1}{2}, -\\dfrac{3}{2}; else None"""
    s = tex.replace('−', '-').replace(' ', '')
    if re.fullmatch(r'-?\d+(?:\.\d+)?', s): return float(s)
    m = re.fullmatch(r'(-?)\\[dt]?frac\{?(\d+)\}?\{?(\d+)\}?', s)
    if m and int(m.group(3)): return (-1 if m.group(1) else 1) * int(m.group(2)) / int(m.group(3))
    return None


# ------------------------------------------------------------------- curve names: which curve a y=... label names
EXPR_NAMES = dict(e=math.e, pi=math.pi, exp=np.exp, ln=np.log, log=np.log, log10=np.log10, log2=np.log2, abs=np.abs,
                  sqrt=np.sqrt, sin=np.sin, cos=np.cos, tan=np.tan, asin=np.arcsin, acos=np.arccos, atan=np.arctan)


def read_functions(dsl):
    """-> {id: dict(expr, xmin, xmax, line)} of the DSL's Function / FunctionGraph objects, {@const name: value}"""
    funcs, consts = {}, {}
    for n, raw in enumerate(dsl.splitlines(), 1):
        s = strip_comment(raw).strip()
        if s.startswith('@const'):
            for k_, v_ in re.findall(r'([A-Za-z_]\w*)\s*=\s*([-+]?[\d.]+)', s): consts[k_] = float(v_)
        m = re.match(r'([A-Za-z_]\w*)\s*:\s*(?:Function|FunctionGraph)\s*\(\s*"([^"]*)"', s)
        if m:
            lo, hi = kv(s, 'xMin'), kv(s, 'xMax')
            funcs[m.group(1)] = dict(expr=m.group(2), xmin=float(lo) if lo else None, xmax=float(hi) if hi else None, line=n)
    return funcs, consts


def expr_fn(src, consts):
    """a KICEDraw expression in x ('x^2-4*x+3', '2^(x-1)', 'log(x)/log(2)', implicit products) -> numpy f(x), or None
    when it holds anything else (never eval of unchecked text)"""
    toks = re.findall(r'\d+\.?\d*|\.\d+|[A-Za-z_]\w*|[-+*/^(),]|\s+', src)
    if ''.join(toks) != src: return None
    toks = [t for t in toks if not t.isspace()]
    names = dict(EXPR_NAMES, **consts)
    out, prev = [], None
    for t in toks:
        kind = 'num' if t[0].isdigit() or t[0] == '.' else 'name' if t[0].isalpha() or t[0] == '_' else t
        if kind == 'name' and t != 'x' and t not in names: return None
        if prev in ('num', 'var', ')') and kind in ('num', 'name', '('): out.append('*')     # 2x, (x+1)(x-1), 3sin(x)
        out.append('**' if t == '^' else t)
        prev = 'var' if kind == 'name' and not callable(names.get(t)) else kind
    try:
        c = compile(''.join(out), '<expr>', 'eval')
    except SyntaxError:
        return None
    def f(x):
        x = np.asarray(x, float)
        with np.errstate(all='ignore'):
            return np.asarray(eval(c, {'__builtins__': {}}, dict(names, x=x)), float) * np.ones_like(x)
    try:
        f(np.array([0.5]))
    except Exception:
        return None
    return f


def tex_expr(tex):
    """'y=-\\dfrac{1}{5}x^2+3' -> '-((1)/(5))x^2+3' (the right side, KICEDraw syntax), or None"""
    m = re.fullmatch(r'\s*y\s*=(.*)', tex)
    if not m: return None
    s = m.group(1)
    for a, b in ((r'\left', ''), (r'\right', ''), (r'\,', ''), (r'\;', ''), (r'\ ', ''), (r'\cdot', '*'), (r'\times', '*'),
                 ('−', '-'), (r'\pi', 'pi ')):
        s = s.replace(a, b)
    s = re.sub(r'\\(ln|log|sin|cos|tan|exp|sqrt)(?![A-Za-z])', r'\1', s)
    while True:                                              # \frac{a}{b} -> ((a)/(b)), innermost first
        m = re.search(r'\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}', s)
        if not m: break
        s = s[:m.start()] + '((%s)/(%s))' % m.groups() + s[m.end():]
    if '\\' in s: return None
    return s.replace('{', '(').replace('}', ')')


def box_dist(box, pts):
    """min distance from a box (x0, y0, x1, y1) to points (n x 2), pt"""
    if pts is None or not len(pts): return 1e9
    dx = np.maximum(np.maximum(box[0] - pts[:, 0], pts[:, 0] - box[2]), 0)
    dy = np.maximum(np.maximum(box[1] - pts[:, 1], pts[:, 1] - box[3]), 0)
    return float(np.sqrt(dx * dx + dy * dy).min())


def dense(poly, step=0.25):
    """polyline (pt) -> its points every step pt"""
    out = [np.array(poly[:1], float)]
    for (x0, y0), (x1, y1) in zip(poly, poly[1:]):
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) / step))
        t = np.linspace(0, 1, n + 1)[1:]
        out.append(np.stack([x0 + (x1 - x0) * t, y0 + (y1 - y0) * t], 1))
    return np.concatenate(out)


def curve_owners(jobs, meta, funcs, consts, curves, to_dsl):
    """mark each curve name (a y=... label) with the strokes of the curve it names: meta[i]['curve'] = [stroke keys],
    meta[i]['func'] = DSL id. The curve, in this order: y=ID(x) with ID a Function; y=<expr> equal to a Function's
    expression (compared by value); else,
    when the left side holds y (y=f(x) of a piecewise f, y^2=4px), the Function curve nearest the label's DSL place.
    curves: stroke key -> polylines (pt); to_dsl: pt points -> DSL (X, Y). Functions are matched to strokes by value."""
    fkeys = {}                                               # Function id -> its stroke keys
    for fid, fd in funcs.items():
        f = expr_fn(fd['expr'], consts)
        if f is None: continue
        for key, polys in curves.items():
            X, Y = to_dsl(np.concatenate([np.asarray(p, float) for p in polys]))
            if len(X) < 2: continue
            if fd['xmin'] is not None and np.mean((X >= fd['xmin'] - 1e-3) & (X <= fd['xmax'] + 1e-3)) < 0.9: continue
            r = np.abs(f(X) - Y)
            if np.mean(np.isfinite(r) & (r < 2e-3 * max(1.0, np.ptp(Y)))) >= 0.9: fkeys.setdefault(fid, []).append(key)
    if not fkeys: return
    for i, mt in enumerate(meta):
        if mt['cls'] not in ('text', 'other'): continue
        # (render.py rejects a label set on a Function itself: Annotation(f, label=...))
        tex = jobs[i][0]; own = None
        mm = re.fullmatch(r'\s*y\s*=\s*([A-Za-z]\w*)\s*\(\s*x\s*\)\s*', tex)
        if mm and mm.group(1) in fkeys: own = mm.group(1)
        if own is None and '=' in tex:
            ex = tex_expr(tex); g = expr_fn(ex, consts) if ex else None
            for fid in (fkeys if g is not None else ()):
                fd = funcs[fid]
                xs = np.linspace(fd['xmin'], fd['xmax'], 9)[1:-1] if fd['xmin'] is not None else np.linspace(-1, 1, 7)
                a_, b_ = expr_fn(fd['expr'], consts)(xs), g(xs)
                ok = np.isfinite(a_) & np.isfinite(b_)
                if ok.sum() >= 3 and np.allclose(a_[ok], b_[ok], rtol=1e-6, atol=1e-6): own = fid; break
        if own is None and '=' in tex and 'y' in tex.split('=')[0]:
            _, x_, y_, sz_, an_, _ = jobs[i]
            b = ink(tex, sz_)[0]; w = eqtype.layout(tex, sz_).w
            dx = {'start': 0, 'middle': -w / 2, 'end': -w}[an_]
            box = (x_ + dx + b[0], y_ + b[1], x_ + dx + b[2], y_ + b[3])
            own = min(fkeys, key=lambda fid: min(box_dist(box, dense(p)) for k_ in fkeys[fid] for p in curves[k_]))
        if own is not None:
            mt['curve'], mt['func'] = fkeys[own], own


def place_labels(jobs, meta, field, strokes_pt, ends_pt, ax_pt, dots_by_key, frame):
    """move every label that touches something to KICE's first free place (see above). jobs, meta: the labels;
    field: obstacles without labels; strokes_pt: key -> stroke; ends_pt: key -> stroke ends (pt) that may end at a
    label; ax_pt: axis lines in pt or None; frame: (origin x, origin y, pt per DSL unit x, y) or None.
    -> new jobs, [set of stroke keys that end at each label]"""
    hw = STYLE['aux_w'] / 2
    jobs = list(jobs)
    info = []
    for i, (tex, x, y, size, anc, kind) in enumerate(jobs):
        b, m8 = ink(tex, size)
        w = eqtype.layout(tex, size).w
        dx = {'start': 0, 'middle': -w / 2, 'end': -w}[anc]
        info.append(dict(b=b, m8=m8, tl=(x + dx + b[0], y + b[1]), wi=b[2] - b[0], hi=b[3] - b[1], g={}))
    for i, inf in enumerate(info):
        iy, ix = field.pix(*inf['tl'])
        field.add_mask(('lab', i), inf['m8'], iy, ix)

    def grown(inf, r, box=False):
        if (r, box) not in inf['g']: inf['g'][(r, box)] = grow_mask(np.ones_like(inf['m8']) if box else inf['m8'], r * LZ)
        return inf['g'][(r, box)]

    def check(i, tl, clr, leave, box=False):
        inf = info[i]
        iy, ix = field.pix(*tl)
        Ge, Re = grown(inf, END_R)
        ends = set()
        for key, pts in ends_pt.items():
            for (ex, ey) in pts:
                py, px = field.pix(ex, ey)
                if 0 <= py - iy + Re < Ge.shape[0] and 0 <= px - ix + Re < Ge.shape[1] and Ge[py - iy + Re, px - ix + Re]:
                    ends.add(key); break
        G, R = grown(inf, clr, box)
        return not field.hits(G, iy - R, ix - R, leave | ends | {('lab', i)}), ends

    # classes: axis names stay; O; numbers on the axes; point names; the rest
    def axis_of(i):
        if ax_pt is None or meta[i]['cls'] not in ('text', 'plain', 'tick'): return None
        tex = jobs[i][0]; inf = info[i]
        if '=' in tex or inf['wi'] > 25: return None
        x0, y0 = inf['tl']; x1, y1 = x0 + inf['wi'], y0 + inf['hi']
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        best = None
        gx = max(y0 - ax_pt['Y'], ax_pt['Y'] - y1)
        if gx <= 9 and ax_pt['xl'] + 2 <= cx <= ax_pt['xr'] - 6 and abs(cx - ax_pt['X']) > 1: best = ('x', gx)
        gy = max(x0 - ax_pt['X'], ax_pt['X'] - x1)
        if gy <= 9 and ax_pt['yt'] + 6 <= cy <= ax_pt['yb'] - 2 and abs(cy - ax_pt['Y']) > 1 and (best is None or gy < best[1]):
            best = ('y', gy)
        return best and best[0]

    def tick_cands(i, axis):
        inf = info[i]; wi, hi = inf['wi'], inf['hi']; tex = jobs[i][0]
        cx, cy = inf['tl'][0] + wi / 2, inf['tl'][1] + hi / 2
        v = tick_value(tex)
        if axis == 'x':
            t = cx
            if v is not None and frame:
                tv = frame[0] + v * frame[2]
                if abs(tv - cx) < 12: t = tv
            sides = [('눈금 아래', lambda s: (t - wi / 2 + s, ax_pt['Y'] + hw + STYLE['tick_below'])),
                     ('눈금 위', lambda s: (t - wi / 2 + s, ax_pt['Y'] - hw - STYLE['tick_above'] - hi))]
            smax = wi / 2 + 3
        else:
            t = cy
            if v is not None and frame:
                tv = frame[1] - v * frame[3]
                if abs(tv - cy) < 12: t = tv
            sides = [('눈금 왼쪽', lambda s: (ax_pt['X'] - hw - STYLE['tick_left'] - wi, t - hi / 2 + s)),
                     ('눈금 오른쪽', lambda s: (ax_pt['X'] + hw + STYLE['tick_right'], t - hi / 2 + s))]
            smax = hi / 2 + 3
        slides = [s for n in range(1, int(smax / 0.12) + 1) for s in (-0.12 * n, 0.12 * n)]
        # the default side; the other side only when the label's whole box is clear there (a guide that stops at the
        # axis; 2027 6월 y=2); else the default side slid off the obstacle (a line through the tick: 2027 6월 x=-2, -1)
        out = [(sides[0][0], sides[0][1](0)), (sides[1][0], sides[1][1](0), 'box')]
        for nm, f in sides:
            out += [('%s, 옆으로 %+.1fpt' % (nm, s), f(s)) for s in slides]
        return out

    def o_cands(i):
        inf = info[i]; wi, hi = inf['wi'], inf['hi']; top = inf['tl'][1]
        X, Y = ax_pt['X'], ax_pt['Y']
        r_ = X + hw + STYLE['o_alt_right']; l_ = X - hw - STYLE['o_alt_left'] - wi; a_ = Y - hw - STYLE['o_alt_above'] - hi
        return [('원점 오른쪽 아래', (r_, top)), ('원점 왼쪽 위', (l_, a_)), ('원점 오른쪽 위', (r_, a_))]

    def point_cands(i):
        mt = meta[i]; inf = info[i]; px, py = mt['point']; d0 = mt['dir']
        order = sorted(DIR_ANG, key=lambda d: (min(abs(DIR_ANG[d] - DIR_ANG[d0]) % 360, 360 - abs(DIR_ANG[d] - DIR_ANG[d0]) % 360),
                                               NAME_FREQ.index(d)))
        out = []
        for extra in (0, 1, 2, 3):
            for d in order:
                if extra == 0 and d == d0: continue
                g = (STYLE['label_gap'][d] if mt['dotted'] else STYLE['vertex_gap']) + extra
                gd = g / math.sqrt(2) if len(d) == 2 else g
                left = gd if 'e' in d else -gd - inf['wi'] if 'w' in d else -inf['wi'] / 2
                top = -gd - inf['hi'] if 'n' in d else gd if 's' in d else -inf['hi'] / 2
                out.append(('점의 %s%s' % (DIR_KO[d], '' if not extra else ', %dpt 더 떨어져' % extra), (px + left, py + top), d, g))
        return out

    def generic_cands(i):
        x0, y0 = info[i]['tl']
        n = int(GENERIC_R / GENERIC_STEP)
        g = [(dx * GENERIC_STEP, dy * GENERIC_STEP) for dx in range(-n, n + 1) for dy in range(-n, n + 1)
             if 0 < dx * dx + dy * dy <= n * n]
        g.sort(key=lambda q: (q[0] ** 2 + q[1] ** 2, q[1], q[0]))   # nearest first; ties: up, then left
        return [('가까운 빈자리', (x0 + a, y0 + c)) for a, c in g]

    # curve names: KICE sets a curve's name beside an END of that curve (49 of 55), STYLE curve_name_*
    pts_of = {key: np.concatenate([dense(p) for p in polys]) for key, polys in strokes_pt.items()}
    T = STYLE['curve_name_gap'] + STYLE['line_w'] / 2           # label ink box -> curve centre line

    def box_of(i, tl):
        return (tl[0], tl[1], tl[0] + info[i]['wi'], tl[1] + info[i]['hi'])

    def ambiguous(i, tl):
        """some other line is less than twice as far from the name as its own curve: a reader could take the name
        for that line's (KICE's names sit clearly by their own curve)"""
        own = meta[i]['curve']; b = box_of(i, tl)
        d_own = min(box_dist(b, pts_of[k_]) for k_ in own)
        return any(box_dist(b, p_) < 2 * d_own for k_, p_ in pts_of.items() if k_ not in own)

    def curve_cands(i):
        """beside each end of the label's curve (the end nearer the DSL place first), the DSL's side of the curve
        first, KICE's gap from the curve; then slid back along the curve 0.5pt at a time, up to GENERIC_R.
        An end running straight up or down (x=k, nearly vertical) first gets the place beyond it, centred (KICE x=k)."""
        inf = info[i]; wi, hi = inf['wi'], inf['hi']
        cx0, cy0 = inf['tl'][0] + wi / 2, inf['tl'][1] + hi / 2
        ends = []
        for k_ in meta[i]['curve']:
            for p in strokes_pt[k_]:
                if len(p) < 2 or p[0] == p[-1]: continue
                for q in (dense(p), dense(p[::-1])):
                    seg = np.hypot(*np.diff(q, axis=0).T).cumsum()
                    back = q[min(len(q) - 1, 1 + int(np.searchsorted(seg, 4.0)))]
                    t = q[0] - back; t = t / max(1e-9, math.hypot(*t))
                    ends.append((math.hypot(q[0][0] - cx0, q[0][1] - cy0), q[0], t, q, seg))
        ends.sort(key=lambda e: e[0])
        out = []
        for rank, (_, E, t, q, seg) in enumerate(ends):
            ex, ey = E
            steep = abs(t[1]) >= 0.64                          # steeper than 40 deg: beside it (KICE y=mx+2, 2025 6월)
            if steep:
                nm = '위쪽 끝' if t[1] < 0 else '아래쪽 끝'
                sides = ['오른쪽', '왼쪽'] if cx0 >= ex else ['왼쪽', '오른쪽']
            else:
                nm = '오른쪽 끝' if t[0] > 0 else '왼쪽 끝'
                sides = ['위', '아래'] if cy0 <= ey else ['아래', '위']
            if abs(t[0]) < 0.05:                              # vertical: beyond the end, centred on the line
                y0 = ey + T if t[1] > 0 else ey - T - hi
                out.append((0, rank, -1, '곡선 %s %s 너머' % (meta[i]['func'], nm), (ex - wi / 2, y0)))
            # s > 0 slides the name back along the curve; s < 0 lifts it past the end, up to its own height (width
            # for a flat end): KICE's latest names sit level with the end, older ones up to a full height past it
            back = np.arange(0, GENERIC_R + 1e-9, GENERIC_STEP)
            past = -np.arange(GENERIC_STEP, (hi if steep else wi / 2) + 1e-9, GENERIC_STEP)
            for s in sorted(np.concatenate([back, past]), key=lambda v: (abs(v), v < 0)):
                # only the curve within reach of this end (arc length), not its far branch (a parabola's other arm)
                loc = q[:1 + int(np.searchsorted(seg, max(0, s) + wi + hi + 2 * T))]
                for si, side in enumerate(sides):
                    if steep:
                        y0 = ey - STYLE['curve_name_top'] + s if t[1] < 0 else ey + STYLE['curve_name_top'] - s - hi
                        dv = np.maximum(np.maximum(y0 - loc[:, 1], loc[:, 1] - y0 - hi), 0)
                        near = loc[dv < T]
                        if not len(near): continue
                        r_ = np.sqrt(T * T - dv[dv < T] ** 2)
                        x0 = (near[:, 0] + r_).max() if side == '오른쪽' else (near[:, 0] - r_).min() - wi
                    else:
                        x1 = ex + STYLE['curve_name_far'] - s if t[0] > 0 else ex - STYLE['curve_name_far'] + s + wi
                        x0 = x1 - wi
                        dh = np.maximum(np.maximum(x0 - loc[:, 0], loc[:, 0] - x1), 0)
                        near = loc[dh < T]
                        if not len(near): continue
                        r_ = np.sqrt(T * T - dh[dh < T] ** 2)
                        y0 = (near[:, 1] + r_).max() if side == '아래' else (near[:, 1] - r_).min() - hi
                    # KICE's names touch the end region (box -> end median 2.8pt): not one pushed far off by the curve
                    if box_dist((x0, y0, x0 + wi, y0 + hi), np.array([E])) > abs(s) + 2 * T: continue
                    out.append((abs(s), rank, si, '곡선 %s %s %s%s' % (meta[i]['func'], nm, side, '' if not s else
                                ', 끝에서 %.1fpt %s' % (abs(s), '안쪽' if s > 0 else '바깥')), (x0, y0)))
        # by slide, then end, side; a spot sticking out of the figure (the page grows) counts as 2T more slide
        pw, ph = (field.shape[1] - 2) / LZ - 2 * LPAD, (field.shape[0] - 2) / LZ - 2 * LPAD
        inside = lambda c: 1 <= c[4][0] and c[4][0] + wi <= pw - 1 and 1 <= c[4][1] and c[4][1] + hi <= ph - 1
        out.sort(key=lambda c: (c[0] + (0 if inside(c) else 2 * T),) + c[1:3])
        # a name the DSL set beside its curve that only grazes a line (KICE's glyphs are wider than the raw SVG's) first
        # tries spots within NUDGE_R of its place: KICE too sets a few names mid-curve (6 of 55; 2026 수능 7)
        near = [c for c in generic_cands(i) if math.hypot(c[1][0] - inf['tl'][0], c[1][1] - inf['tl'][1]) <= NUDGE_R]
        return [('제자리 가까이', c[1]) for c in near] + [c[3:] for c in out]

    order = []
    for i, mt in enumerate(meta):
        c = mt['cls']
        if c in ('xname', 'yname'): continue                    # KICE's fixed places
        a = axis_of(i)
        if a: mt['axis'] = a
        rank = 0 if c == 'O' else 1 if a else 2 if c == 'point' else 3
        # within a class, labels that touch a stroke or dot move first; a label that only meets another label then
        # often finds it gone (e.g. the 3 on BC keeps its gap once the sqrt 3 standing on BC has moved)
        lv = {q for q in field.g if isinstance(q, tuple) and q[0] == 'lab'}
        if c == 'O': lv |= {q for q in field.g if isinstance(q, tuple) and q[0] == 'axes'}
        if c == 'point' and mt.get('dot') is not None: lv.add(mt['dot'])
        order.append((rank, check(i, info[i]['tl'], LTOUCH, lv)[0], i))
    ends_of = [set() for _ in jobs]
    for _, _, i in sorted(order):
        mt, inf = meta[i], info[i]
        leave = set()
        if mt['cls'] == 'O': leave = {q for q in field.g if isinstance(q, tuple) and q[0] == 'axes'}
        if mt['cls'] == 'point' and mt.get('dot') is not None: leave = {mt['dot']}
        ok, ends = check(i, inf['tl'], LTOUCH, leave)
        curve = mt.get('curve') and not mt.get('axis')
        why = '닿음' if not ok else '다른 선에 더 가까움' if curve and ambiguous(i, inf['tl']) else None
        if why is None:
            ends_of[i] = ends; continue
        if mt['cls'] == 'O': cands = o_cands(i)
        elif mt.get('axis'): cands = tick_cands(i, mt['axis'])
        elif mt['cls'] == 'point': cands = point_cands(i)
        elif curve: cands = curve_cands(i)
        else: cands = generic_cands(i)
        pick = None
        for clr in (LCLEAR, LTOUCH):
            for c in cands:
                ok, ends = check(i, c[1], clr, leave, box=c[-1] == 'box')
                if ok and not (curve and ambiguous(i, c[1])): pick = c; break
            if pick: break
        if pick is None:
            if config.get('KDKICE_FIELD'):                 # debugging: the obstacles (gray) and this label (black)
                from PIL import Image
                im = np.where(field.cnt > 0, 160, 255).astype(np.uint8)
                iy, ix = field.pix(*inf['tl']); hh, ww = inf['m8'].shape
                im[iy:iy + hh, ix:ix + ww][inf['m8']] = 0
                Image.fromarray(im).save(config.need('KDKICE_FIELD'))
            if curve:
                die('곡선 이름 %s (DSL %s행)을(를) 곡선 %s의 끝에 붙일 평가원식 빈자리가 없음(끝에서 %gpt 안이 모두 선·점·라벨에 '
                    '닿거나 다른 선에 더 가까움): DSL에서 곡선 범위(xMin·xMax)나 다른 라벨을 옮길 것'
                    % (jobs[i][0], uline(mt.get('line', '?')), mt['func'], GENERIC_R))
            die('라벨 %s (DSL %s행)이(가) 선·점·다른 라벨에 닿는데 평가원식 빈자리가 없음: DSL에서 자리를 넓히거나 옮길 것'
                % (jobs[i][0], uline(mt.get('line', '?'))))
        nx, ny = pick[1]; ox_, oy_ = inf['tl']
        tex, x, y, size, anc, kind = jobs[i]
        jobs[i] = (tex, x + nx - ox_, y + ny - oy_, size, anc, kind)
        inf['tl'] = (nx, ny)
        iy, ix = field.pix(nx, ny)
        field.add_mask(('lab', i), inf['m8'], iy, ix)
        ends_of[i] = ends
        if mt['cls'] == 'point' and len(pick) > 2 and mt.get('names_i') is not None:
            mt['names'][mt['names_i']].update(dir=pick[2], gap=pick[3])
        sys.stderr.write('kdkice: 라벨 옮김 %s (DSL %s행): %s → %s (%+.1f, %+.1f pt)\n'
                         % (tex, uline(mt.get('line', '?')), why, pick[0], nx - ox_, ny - oy_))
    return jobs, ends_of


# ----------------------------------------------------------------------------------------------------------- main
def main(dsl_p, out_p, width_mm=78.0):
    dsl = open(dsl_p, encoding='utf-8').read()
    labs, axes = read_dsl(dsl)
    dirs = read_directives(dsl)
    try:
        def label_box(src, latex):                          # the brace gap follows the label as we set it
            b = ink(src if latex else text_src(src, False), LABEL_PT)[0]
            return (b[2] - b[0]) * 300 / 72, (b[3] - b[1]) * 300 / 72
        R = render.render(dsl, float(width_mm), label_box)
    except kdsl.DSLError as ex:
        die(str(ex))
    root, page, sc = R['root'], R['page'], R['scene']
    vb = [0.0, 0.0, float(page.W), float(page.H)]
    k = length_pt(root.get('width')) / vb[2]              # pt per SVG unit
    ox, oy = vb[0], vb[1]
    P = lambda x, y: ((x - ox) * k, (y - oy) * k)          # SVG units -> page pt

    # 1. what was drawn: shapes and hatch patterns
    shapes, defs = [], {}
    for e in list(root):
        t = tag(e)
        if t in SHAPES: shapes.append(e)
        elif t == 'defs':
            for p in e.iter():
                if p.get('id'): defs[p.get('id')] = p

    orig_circ = [(float(e.get('cx', 0)), float(e.get('cy', 0)), float(e.get('r', 0))) for e in shapes if tag(e) == 'circle']
    orig_circ_el = [(id(e), float(e.get('cx', 0)), float(e.get('cy', 0)), float(e.get('r', 0))) for e in shapes if tag(e) == 'circle']

    # 2. axes: the @axes path (KICEDraw's one stroke without stroke-opacity, all axis-parallel), its two
    # arrowheads (small polygons whose tip sits on that axis at its end) and the names it wrote. Nothing else is an axis.
    ax = None
    if axes is not None:
        for e in shapes:
            if tag(e) != 'path' or e.get('stroke-opacity') is not None or e.get('stroke') in (None, 'none'): continue
            polys = flatten(e.get('d', ''))
            segs = [(p[0], p[-1]) for p in polys if len(p) == 2]
            if len(segs) != len(polys) or not segs: continue
            hs = [s for s in segs if abs(s[0][1] - s[1][1]) < 1e-6]; vs = [s for s in segs if abs(s[0][0] - s[1][0]) < 1e-6]
            if len(hs) + len(vs) != len(segs) or not hs or not vs: continue
            h = max(hs, key=lambda s: abs(s[1][0] - s[0][0])); v = max(vs, key=lambda s: abs(s[1][1] - s[0][1]))
            ax = dict(el=e, y=h[0][1], x=v[0][0], xend=max(h[0][0], h[1][0]), ytop=min(v[0][1], v[1][1]), heads=[], hsegs=hs, vsegs=vs,
                      hmain=h, vmain=v)
            break
        if ax is None: die('DSL has @axes but the SVG has no axes path')
        ax['xtip'], ax['ytip'] = (ax['xend'], ax['y']), (ax['x'], ax['ytop'])
        if axes['showArrows']:
            tol = 0.3 / k
            for e in shapes:
                if tag(e) != 'polygon': continue
                v = nums(e.get('points')); pts = list(zip(v[::2], v[1::2]))
                if len(pts) < 3: continue
                xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                if (max(xs) - min(xs)) * k > 8 or (max(ys) - min(ys)) * k > 8: continue
                cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
                tip = max(pts, key=lambda q: (q[0] - cx) ** 2 + (q[1] - cy) ** 2)
                if abs(tip[1] - ax['y']) < tol and ax['xend'] - tol <= tip[0] <= ax['xend'] + 8 / k and cx < tip[0]:
                    ax['xtip'] = tip; ax['heads'].append((e, (1, 0)))
                elif abs(tip[0] - ax['x']) < tol and ax['ytop'] - 8 / k <= tip[1] <= ax['ytop'] + tol and cy > tip[1]:
                    ax['ytip'] = tip; ax['heads'].append((e, (0, -1)))
            if sorted(d for _, d in ax['heads']) != [(0, -1), (1, 0)]:
                die('found %d axis arrowheads, expected one per axis' % len(ax['heads']))

    # 3-5. labels: where each belongs is known from the scene (no text boxes to pair, no point probe)
    ms = STYLE['math_size']
    jobs, meta, names = [], [], []
    unq = lambda s: s.strip()[1:-1] if re.fullmatch(r'\s*\$.*\$\s*', s) else s.strip()
    if ax is not None and axes['showLabels']:
        axy, axx = P(0, ax['y'])[1], P(ax['x'], 0)[0]
        tex = unq(axes['xLabel']); b = ink(tex, ms)[0]
        jobs.append((tex, P(*ax['xtip'])[0] + X_RIGHT_FROM_TIP - b[2], axy + X_BOTTOM_BELOW_AXIS - b[3], ms, 'start', 'axis'))
        meta.append(dict(cls='xname'))
        tex = unq(axes['yLabel']); b = ink(tex, ms)[0]
        jobs.append((tex, axx + Y_RIGHT_FROM_AXIS - b[2], P(*ax['ytip'])[1] + Y_TOP_BELOW_TIP - b[1], ms, 'start', 'axis'))
        meta.append(dict(cls='yname'))
        o = unq(axes['originLabel'])
        tex = r'\mathrm{%s}' % o if re.fullmatch(r'[A-Z]', o) else o
        b0 = ink(tex, ms)[0]; osz = ms * O_INK_H / (b0[3] - b0[1]); b = ink(tex, osz)[0]
        jobs.append((tex, axx + O_RIGHT_FROM_AXIS - b[2], axy + O_TOP_BELOW_AXIS - b[1], osz, 'start', 'axis'))
        meta.append(dict(cls='O', line=axes['line']))
    if ax is not None and axes['showTickLabels'] and sc.axes.get('tickStep'):
        for tx_, ty_, s_, anc_, bl_ in render.tick_labels(sc, page):
            x_, y_ = P(tx_, ty_)
            jobs.append(place_text(s_, dict(x=x_, y=y_, anchor=anc_, baseline=bl_), 'tick')); meta.append(dict(cls='tick', line=axes['line']))
    ann = {aid: (ctor, a_) for aid, ctor, a_ in sc.annotations}
    for l in labs:
        if not l['visible']: continue
        ctor, a_ = ann[l['id']]
        if ctor == 'Text':
            u, v = page.to(float(a_.get('x')), float(a_.get('y')))
            x, y = P(u, v)
            if l['latex']:                                   # the ink centred on the text's point, both ways
                b = ink(l['src'], LABEL_PT)[0]
                jobs.append((l['src'], x - (b[0] + b[2]) / 2, y - (b[1] + b[3]) / 2, LABEL_PT, 'start', 'label'))
                meta.append(dict(cls='text', line=l['line']))
            else:
                jobs.append(place_text(text_src(l['src'], False), dict(x=x, y=y, anchor='middle', baseline='central'), 'label'))
                meta.append(dict(cls='plain', line=l['line'], color=dsl_rgb(l.get('color'))))
            continue
        if ctor == 'AngleAnnotation':
            x, y = P(*render.angle_label_at(sc, a_, page))
            tex = l['src'] if l['latex'] else text_src(l['src'], False)
            b = ink(tex, LABEL_PT)[0]
            jobs.append((tex, x - (b[0] + b[2]) / 2, y - (b[1] + b[3]) / 2, LABEL_PT, 'start', 'label'))
            meta.append(dict(cls='other', line=l['line']))
            continue
        if l['target'] not in R['points']:
            try:
                uv = render.segment_label_at(sc, a_, page)
            except render.DSLError as ex:
                die('DSL %s' % ex)
            x, y = P(*uv)                                    # a length on a segment: ink centred where KICEDraw centres its box
            tex = l['src'] if l['latex'] else text_src(l['src'], False)
            b = ink(tex, LABEL_PT)[0]
            jobs.append((tex, x - (b[0] + b[2]) / 2, y - (b[1] + b[3]) / 2, LABEL_PT, 'start', 'label'))
            meta.append(dict(cls='other', line=l['line']))
            continue
        tex = l['src'] if l['latex'] else text_src(l['src'], False); b = ink(tex, LABEL_PT)[0]
        d = DIRS.get(l['pos'])
        if d is None: die('DSL line %d: labelPosition %r (give a direction)' % (uline(l['line']), l['pos']))
        px, py = P(*R['points'][l['target']])
        dotted = any(r_ * k < 3 and math.hypot(P(cx_, cy_)[0] - px, P(cx_, cy_)[1] - py) < 0.3 for cx_, cy_, r_ in orig_circ)
        g = STYLE['label_gap'][d] if dotted else STYLE['vertex_gap']
        gd = g / math.sqrt(2) if len(d) == 2 else g
        wi, hi = b[2] - b[0], b[3] - b[1]
        left = gd if 'e' in d else -gd - wi if 'w' in d else -wi / 2
        top = -gd - hi if 'n' in d else gd if 's' in d else -hi / 2
        jobs.append((tex, px + left - b[0], py + top - b[1], LABEL_PT, 'start', 'label'))
        names.append(dict(tex=tex, dir=d, dotted=dotted, gap=g, point=(round(px, 3), round(py, 3))))
        dot = [id_ for id_, cx_, cy_, r_ in orig_circ_el if r_ * k < 3 and math.hypot(P(cx_, cy_)[0] - px, P(cx_, cy_)[1] - py) < 0.3]
        meta.append(dict(cls='point', line=l['line'], point=(px, py), dir=d, dotted=dotted, dot=dot[0] if dot else None,
                         names=names, names_i=len(names) - 1))

    # 6. formulas eqtype cannot draw stop the figure: listed in the cache's failures.jsonl, never drawn
    if not hasattr(eqtype, 'unknown_commands'): die('eqtype.unknown_commands is missing')
    log = [dict(tex=j[0], unknown=eqtype.unknown_commands(j[0], j[3])) for j in jobs]
    log = [e for e in log if e['unknown']]
    if log:
        with open(os.path.join(paths.cache_dir(), 'failures.jsonl'), 'a', encoding='utf-8') as f:
            for e in log:
                f.write(json.dumps(dict(e, when=time.strftime('%Y-%m-%d %H:%M'), dsl=os.path.abspath(dsl_p)), ensure_ascii=False) + '\n')
        die('우리 수식 엔진이 모르는 명령 %s → failures.jsonl에 적음' % '; '.join('%s in %s' % (e['unknown'], e['tex']) for e in log))

    # 7. lines: every stroked shape. Axes and dashed lines thin, everything else KICE's figure line.
    # Dashes: KICE has two patterns. Plane figures and graphs: guide dashes (STYLE dash). Space figures: every dashed
    # line is a hidden edge (STYLE dash_hidden; 2023 6월~2027 9월: the 36 dashed lines of space figures, solids,
    # spheres and solids over graphs alike, have dashes 1.92~2.64, 31 of them 2.04; the 32 of plane figures 1.32~1.68,
    # 17 of them 1.56). A figure is a
    # space figure when it is marked '# kdkice: space' (kdsl refuses the 3-D constructors Point3D, Scene3D and
    # SpherePlane, so a solid is drawn from hand-projected 2-D points). Unmarked, its dashes are guide dashes.
    space = bool(re.search(r'(?m)^[^#\n]*\b(?:Point3D|Scene3D|SpherePlane)\s*\(', dsl))
    space = space or dirs['space']                         # '# kdkice: space': hand-projected solid (hidden edges get dash_hidden)
    aux, line = STYLE['aux_w'] / k, STYLE['line_w'] / k
    heads = {id(e) for e, _ in (ax['heads'] if ax else [])}
    strokes, vheads = [], []
    # raw KICEDraw widths: a vector drawn thinner than the figure's usual solid line (e.g. 3-D axes as Vector with
    # lineWidth 1.2) is an axis: thin shaft, axis head (KICE 2026 수능 solid figure). Others get KICE's vector head.
    raw_w = {id(e): float(e.get('stroke-width', 1)) for e in shapes
             if e.get('stroke') not in (None, 'none', 'transparent') and e.get('stroke-dasharray') in (None, 'none')}
    # the reference stroke = KICEDraw's default line (0.202 mm = 0.573 pt), NOT the median of this figure: a figure drawn mostly
    # with lineWidth=1.2 (3-D axes, thin equators) flipped the median and made every stroke 'normal' (2023 9월 29번)
    med_w = 0.5729 / k if raw_w else 0
    thin_vec = set()
    for e in shapes:                                        # vector heads first (their shafts are styled below)
        if id(e) in heads or tag(e) != 'polygon' or e.get('fill', 'black') == 'none': continue
        vh = vector_head(e, shapes, k)
        if vh:                                              # a vector's head: KICE's outline, its own direction
            isaxis = raw_w.get(id(vh[3]), med_w) < 0.85 * med_w
            if isaxis: thin_vec.add(id(vh[3]))
            vheads.append((vh[0], vh[1], vh[2], not isaxis))
    for e in shapes:
        t = tag(e)
        if id(e) in heads: continue
        stroke, fill = e.get('stroke'), e.get('fill', 'none' if t == 'line' else 'black')
        if t == 'polygon' and fill != 'none':
            continue                                        # vector heads above; any other polygon stays as drawn
        if t == 'circle' and float(e.get('r', 0)) * k < 3:
            if color_rgb(fill) == (0, 0, 0):                # filled point: KICE's dot
                e.set('r', '%.4f' % ((dirs['dot'] or DOT_D) / 2 / k))
            elif (fill == 'none' or color_rgb(fill) == (255, 255, 255)) and stroke not in (None, 'none', 'transparent'):
                e.set('r', '%.4f' % (ODOT_R / k))           # hollow point: KICE's ring, white inside (lines stop at
                e.set('stroke-width', '%.4f' % (ODOT_W / k))  # the ring; KICEDraw leaves it unfilled)
                e.set('fill', '#ffffff')
            continue
        if fill.startswith('url('):
            hatch(root, e, defs, aux)
        elif fill != 'none' and t != 'rect':
            g = color_rgb(fill)
            if g and g[0] == g[1] == g[2] and 200 <= g[0] < 255:   # light gray shading -> KICE gray 0.85 (217)
                e.set('fill', '#%02x%02x%02x' % ((round(255 * STYLE['fill']),) * 3))
        if stroke in (None, 'none', 'transparent') or t == 'rect': continue
        if t == 'path' and (ax is None or e is not ax['el']) and e.get('stroke-dasharray') in (None, 'none'):
            pd = predashed(e.get('d', ''))
            if pd:                                          # KICEDraw cuts dashes into pieces: one line + a dash pattern
                e.set('d', 'M ' + ' L '.join('%.3f %.3f' % q for q in pd[0])); e.set('stroke-dasharray', '%.4f %.4f' % pd[1:])
        dash = e.get('stroke-dasharray')
        dashed = dash not in (None, 'none')
        # an emphasised solid stroke (DSL lineWidth well above the figure's usual solid line) keeps KICE's heavy width
        plain = not dashed and id(e) in raw_w and not (ax is not None and e is ax['el']) and id(e) not in thin_vec
        heavy = plain and med_w > 0 and raw_w[id(e)] >= 1.3 * med_w
        # thin: a ball figure ('# kdkice: thin') or a stroke the DSL drew clearly thinner than its figure's usual line
        thin = plain and not heavy and (dirs['thin'] or (med_w > 0 and raw_w[id(e)] <= 0.8 * med_w))
        dash_w = STYLE['dash_w_paper'].get(dirs['paper'], STYLE['aux_w']) / k
        e.set('stroke-width', '%.4f' % (STYLE['heavy_w'] / k if heavy else
                                        STYLE['thin_w'] / k if thin else
                                        dash_w if dashed else
                                        aux if ((ax is not None and e is ax['el']) or id(e) in thin_vec) else line))
        if dashed:
            dv = nums(dash)
            if not (dv and dv[0] <= 0.5 * (dv[1] if len(dv) > 1 else dv[0])):   # dotted stays dotted
                e.set('stroke-dasharray', '%.4f %.4f' % tuple(d / k for d in (dirs['dash'] or STYLE['dash_hidden' if space else 'dash'])))
        strokes.append(e)
    allheads = [(e, d, ax['xtip'] if d == (1, 0) else ax['ytip'], False) for e, d in (ax['heads'] if ax else [])] + \
               vheads
    if ax is not None and ax['heads']:                      # KICE's axis line reaches the tip (KICEDraw stops it short)
        segs_ = []
        for sg in ax['hsegs'] + ax['vsegs']:                # the two axis lines run on to their tips; ticks stay
            (x1_, y1_), (x2_, y2_) = sg
            if sg is ax['hmain']: x1_, x2_ = min(x1_, x2_), ax['xtip'][0]
            elif sg is ax['vmain']: y1_, y2_ = max(y1_, y2_), ax['ytip'][1]
            segs_.append('M %.4f %.4f L %.4f %.4f' % (x1_, y1_, x2_, y2_))
        ax['el'].set('d', ' '.join(segs_))
    for e, (ux, uy), tip, isvec in allheads:
        n_ = math.hypot(ux, uy); bx_, by_ = -ux / n_, -uy / n_   # tip -> back, along the axis / the vector
        W_, H_, N_, A_ = (VEC_WING, VEC_HALF, VEC_NOTCH, 0) if isvec else (ARROW_WING, ARROW_HALF, ARROW_NOTCH, ARROW_APEX)
        q = [(A_, 0), (W_, H_), (N_, 0), (W_, -H_)]
        e.set('points', ' '.join('%.4f,%.4f' % (tip[0] + (a * bx_ - c * by_) / k, tip[1] + (a * by_ + c * bx_) / k) for a, c in q))

    # 7b. labels off the lines: every stroke, dot, arrowhead and label ink on a 1/8 pt grid; a label
    # that touches one moves to KICE's first free place (place_labels). Done before the page grows (pre-growth pt).
    field = Field(vb[2] * k, vb[3] * k)
    strokes_pt, ends_pt = {}, {}
    for e in strokes:
        polys = [[P(*q) for q in p_] for p_ in element_polylines(e)]
        key = ('axes', 0) if (ax is not None and e is ax['el']) else id(e)
        field.add_polys(key, polys, float(e.get('stroke-width', 0)) * k)
        if key != ('axes', 0):
            ends_pt[key] = [q for p_ in polys if p_ and p_[0] != p_[-1] for q in (p_[0], p_[-1])]
            if e.get('stroke-dasharray') in (None, 'none') and polys: strokes_pt[key] = polys   # solid lines: curves
    for e in shapes:
        t_ = tag(e)
        if t_ == 'circle' and float(e.get('r', 0)) * k < 3:      # dots, filled and hollow
            sw_ = float(e.get('stroke-width', 0)) * k if e.get('stroke') not in (None, 'none', 'transparent') else 0
            field.add_disc(id(e), *P(float(e.get('cx', 0)), float(e.get('cy', 0))), float(e.get('r', 0)) * k + sw_ / 2)
        elif t_ == 'polygon' and e.get('fill', 'black') != 'none':
            g_ = color_rgb(e.get('fill', 'black'))
            if g_ is None or max(g_) < 128:                      # arrowheads, black shapes; gray shading is no obstacle
                v_ = nums(e.get('points')); field.add_polygon((('axes', id(e)) if id(e) in heads else id(e)), [P(*q) for q in zip(v_[::2], v_[1::2])])
    ax_pt = None
    if ax is not None:
        ax_pt = dict(X=P(ax['x'], 0)[0], Y=P(0, ax['y'])[1], xl=P(min(ax['hmain'][0][0], ax['hmain'][1][0]), 0)[0], xr=P(*ax['xtip'])[0],
                     yt=P(*ax['ytip'])[1], yb=P(0, max(ax['vmain'][0][1], ax['vmain'][1][1]))[1])
    frame = None
    fm = re.search(r'(?m)^@frame:(.*)$', dsl)
    if fm and ax is not None:
        fv = [kv(fm.group(1), q) for q in ('x', 'y', 'width', 'height')]
        if all(v_ is not None for v_ in fv):
            fx, fy, fw, fh = map(float, fv)
            sx, sy = vb[2] / fw, vb[3] / fh                   # SVG units per DSL unit (KICEDraw maps @frame onto the viewBox)
            if abs(ax['x'] - (vb[0] + (0 - fx) * sx)) < 0.02 * vb[2] and abs(ax['y'] - (vb[1] + (fy + fh) * sy)) < 0.02 * vb[3]:
                frame = (ax_pt['X'], ax_pt['Y'], sx * k, sy * k)
    funcs, consts = read_functions(dsl)
    if fm and funcs and strokes_pt:                          # curve names: the curve each one names
        fv = [kv(fm.group(1), q) for q in ('x', 'y', 'width', 'height')]
        if all(v_ is not None for v_ in fv):
            fx, fy, fw, fh = map(float, fv)
            sxk, syk = vb[2] / fw * k, vb[3] / fh * k         # pt per DSL unit
            curve_owners(jobs, meta, funcs, consts, strokes_pt,
                         lambda q: (q[:, 0] / sxk + fx, fy + fh - q[:, 1] / syk))
    jobs, ends_of = place_labels(jobs, meta, field, strokes_pt, ends_pt, ax_pt, None, frame)
    if config.get('KDKICE_NAMES'):                      # testing: where the point names went
        json.dump(names, open(config.need('KDKICE_NAMES'), 'w'), ensure_ascii=False)

    # label ink rectangles on the page; labels that collide are reported
    rects = []
    for tex, x, y, size, anc, kind in jobs:
        b = ink(tex, size)[0]; w = eqtype.layout(tex, size).w
        dx = {'start': 0, 'middle': -w / 2, 'end': -w}[anc]
        rects.append((x + dx + b[0], y + b[1], x + dx + b[2], y + b[3]))
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            a, c = rects[i], rects[j]
            if min(a[2], c[2]) - max(a[0], c[0]) > 0.3 and min(a[3], c[3]) - max(a[1], c[1]) > 0.3:
                sys.stderr.write('kdkice: warning: labels %s and %s overlap\n' % (jobs[i][0], jobs[j][0]))
    if config.get('KDKICE_JOBS'):                       # debugging: where each label is drawn
        for j_ in jobs: sys.stderr.write('job %r x=%.2f y=%.2f size=%.2f anchor=%s %s\n' % j_)
    # grow the page when a label (KICE's glyphs can be wider than the raw SVG's) would be cut off
    if rects:
        pw, ph, m = vb[2] * k, vb[3] * k, 1.0
        gl, gt = max(0, m - min(r[0] for r in rects)), max(0, m - min(r[1] for r in rects))
        gr, gb = max(0, max(r[2] for r in rects) + m - pw), max(0, max(r[3] for r in rects) + m - ph)
        if gl or gt or gr or gb:
            sys.stderr.write('kdkice: page grown %.1f %.1f %.1f %.1f pt for labels\n' % (gl, gt, gr, gb))
            vb = [vb[0] - gl / k, vb[1] - gt / k, vb[2] + (gl + gr) / k, vb[3] + (gt + gb) / k]
            root.set('viewBox', ' '.join('%.4f' % v for v in vb))
            root.set('width', '%.4fpt' % (vb[2] * k)); root.set('height', '%.4fpt' % (vb[3] * k))
            for r in shapes:
                if tag(r) == 'rect' and color_rgb(r.get('fill')) == (255, 255, 255):
                    for a, v in zip(('x', 'y', 'width', 'height'), vb): r.set(a, '%.4f' % v)
            jobs = [(tex, x + gl, y + gt, s, a, kd) for tex, x, y, s, a, kd in jobs]
            rects = [(a + gl, b + gt, c + gl, d + gt) for a, b, c, d in rects]
            ox, oy = vb[0], vb[1]
    if config.get('KDKICE_LABELS'):                     # testing: final label ink boxes (page pt) and classes
        json.dump([dict(tex=j_[0], cls=m_['cls'], rect=[round(v, 3) for v in r_]) for j_, m_, r_ in zip(jobs, meta, rects)],
                  open(config.need('KDKICE_LABELS'), 'w'), ensure_ascii=False)

    # 8. knock-out: a stroke that runs into a label's ink stops KNOCK pt from it (the label ink grown by a
    # KNOCK disc). Only strokes that come within TOUCH pt of the ink are cut; other strokes, shading, dots, arrowheads
    # and labels are never touched. MuPDF's SVG ignores clipPath and mask, so the cut is made in the geometry.
    z = 8                                                   # cut grid: 1/8 pt (the ink mask's own grid)
    to_pt = lambda u, v: ((u - ox) * k, (v - oy) * k)
    for li, ((tex, x, y, size, anc, kind), r) in enumerate(zip(jobs, rects)):
        m8 = ink(tex, size)[1]
        H_, W_ = m8.shape
        touch = []
        for e in strokes:
            sw = float(e.get('stroke-width', 0)) * k
            reach = TOUCH + sw / 2
            polys = element_polylines(e)
            hit = False
            for poly in polys:
                for (ax_, ay_), (bx_, by_) in zip(poly, poly[1:]):
                    (px0, py0), (px1, py1) = to_pt(ax_, ay_), to_pt(bx_, by_)
                    if max(px0, px1) < r[0] - reach or min(px0, px1) > r[2] + reach or \
                       max(py0, py1) < r[1] - reach or min(py0, py1) > r[3] + reach: continue
                    n = max(2, int(math.hypot(px1 - px0, py1 - py0) * 8) + 1)
                    t = np.linspace(0, 1, n)
                    qx, qy = px0 + (px1 - px0) * t, py0 + (py1 - py0) * t
                    R = int(math.ceil(reach * 8))
                    for dy in range(-R, R + 1):
                        dxm = int(math.sqrt(max(0, R * R - dy * dy)))
                        iy = np.floor((qy - r[1]) * 8).astype(int) + dy
                        for dx in (-dxm, 0, dxm):
                            ix = np.floor((qx - r[0]) * 8).astype(int) + dx
                            ok = (iy >= 0) & (iy < H_) & (ix >= 0) & (ix < W_)
                            if ok.any() and m8[iy[ok], ix[ok]].any(): hit = True; break
                        if hit: break
                    if hit: break
                if hit: break
            if hit or id(e) in ends_of[li]: touch.append(e)     # placement found it ends at this label
        if not touch: continue
        # the cut region: label ink grown by a KNOCK disc, as row strips (pt)
        lm = m8
        Rk = int(math.floor(KNOCK * z))
        big = np.zeros((lm.shape[0] + 2 * Rk, lm.shape[1] + 2 * Rk), bool)
        cs = np.pad(lm, ((0, 0), (1, 0))).astype(np.int32).cumsum(1)
        for dy in range(-Rk, Rk + 1):
            w = int(math.floor(math.sqrt(max(0, KNOCK * KNOCK * z * z - dy * dy))))
            lo = np.clip(np.arange(lm.shape[1] + 2 * Rk) - Rk - w, 0, lm.shape[1])
            hi = np.clip(np.arange(lm.shape[1] + 2 * Rk) - Rk + w + 1, 0, lm.shape[1])
            row = (cs[:, hi] - cs[:, lo]) > 0
            big[Rk + dy:Rk + dy + lm.shape[0]] |= row
        strips = []
        for yy in range(big.shape[0]):
            d = np.diff(np.concatenate(([0], big[yy].view(np.int8), [0])))
            for a0, a1 in zip(np.where(d == 1)[0], np.where(d == -1)[0]):
                X0, X1 = r[0] + (a0 - Rk) / z, r[0] + (a1 - Rk) / z
                Y0, Y1 = r[1] + (yy - Rk) / z, r[1] + (yy - Rk + 1) / z
                strips.append((X0 / k + ox, Y0 / k + oy, X1 / k + ox, Y1 / k + oy))
        def inside(q):
            return any(a0 <= q[0] <= a1 and b0 <= q[1] <= b1 for a0, b0, a1, b1 in strips)
        for e in touch:
            polys = element_polylines(e)
            cut = clip_out(polys, strips)
            if len(cut) == len(polys) and all(len(a) == len(b) and a[0] == b[0] and a[-1] == b[-1] for a, b in zip(cut, polys)):
                continue
            # KICE stops a line that ENDS at a label (x=2 under 'x=2'); it never runs a line under a label and never
            # breaks one in the middle (168 figures: 0 lines under labels, 1,074 near passes 2.2pt apart). A stroke
            # that passes through keeps whole and the label is reported, to be moved in the DSL.
            if not any(p_ and (inside(p_[0]) or inside(p_[-1])) for p_ in polys):
                sys.stderr.write('kdkice: 경고: 라벨 %s 이(가) 선 위에 걸침(평가원 그림엔 없음): DSL에서 라벨을 옮길 것\n' % tex)
                WARN_OVERLAP.append(tex)
                continue
            for a in ('cx', 'cy', 'r', 'rx', 'ry', 'x1', 'y1', 'x2', 'y2', 'points', 'x', 'y', 'width', 'height'):
                e.attrib.pop(a, None)
            e.tag = '{%s}path' % SVGNS
            e.set('d', ' '.join('M ' + ' L '.join('%.3f %.3f' % q for q in p) for p in cut) or 'M 0 0')
            e.set('fill', 'none')

    # dashes are cut into pieces here: MuPDF's SVG reader ignores stroke-dasharray (it drew every dashed line solid)
    for e in strokes:
        dv = nums(e.get('stroke-dasharray')) if e.get('stroke-dasharray') not in (None, 'none') else []
        if not dv: continue
        if len(dv) % 2: dv = dv * 2
        if sum(dv) <= 0: continue
        out = []
        for poly in element_polylines(e):
            i, left, on, cur = 0, dv[0], True, [poly[0]] if poly else None
            for (ax_, ay_), (bx_, by_) in zip(poly, poly[1:]):
                L = math.hypot(bx_ - ax_, by_ - ay_); t = 0.0
                while L - t > 1e-9:
                    step = min(left, L - t); t += step; left -= step
                    q = (ax_ + (bx_ - ax_) * t / L, ay_ + (by_ - ay_) * t / L)
                    if on: cur.append(q)
                    if left <= 1e-9:
                        if on and len(cur) > 1: out.append(cur)
                        on = not on; i = (i + 1) % len(dv); left = dv[i]; cur = [q]
            if on and cur and len(cur) > 1: out.append(cur)
        for a in ('cx', 'cy', 'r', 'rx', 'ry', 'x1', 'y1', 'x2', 'y2', 'points', 'x', 'y', 'width', 'height', 'stroke-dasharray'):
            e.attrib.pop(a, None)
        e.tag = '{%s}path' % SVGNS
        e.set('d', ' '.join('M ' + ' L '.join('%.3f %.3f' % q for q in p) for p in out) or 'M 0 0')
        e.set('fill', 'none')
        e.set('data-dash', ' '.join('%.4f' % v for v in dv[:2]))   # the pattern, for tests (style_check)

    # 8b. shaded balls ('# kdkice: ball X Y R'): concentric filled circles, gray centre -> rim, drawn UNDER every stroke
    # (MuPDF's SVG reader has no gradients). The frame of the DSL spans the raw viewBox exactly.
    if dirs['balls']:
        fr = frame_of_dsl(dsl)
        if fr is None: die('"# kdkice: ball" needs an @frame line')
        sc = vb[2] / fr[2]
        if abs(sc - vb[3] / fr[3]) > 2e-3 * sc: die('@frame does not match the SVG viewBox aspect')
        at = 0
        while at < len(root) and tag(root[at]) == 'rect': at += 1      # KICEDraw's white background rect comes first
        for b in dirs['balls']:
            cx, cy, R = ox + (b['x'] - fr[0]) * sc, oy + (fr[1] + fr[3] - b['y']) * sc, b['r'] * sc
            n = 32
            if b['light'] == 'ul':
                # lit from the upper left (measured 2023 9월 29번: highlight 246, lower-right rim 203..207): shrinking circles whose
                # centres drift toward the highlight at (-0.45R, -0.45R), as mathfig.i_sphere draws small balls
                for i in range(n + 1):
                    t = i / n
                    g = int(round(b['rim'] + (b['center'] - b['rim']) * t ** 0.8))
                    c = ET.Element('{%s}circle' % SVGNS, {'cx': '%.4f' % (cx - 0.45 * R * t), 'cy': '%.4f' % (cy - 0.45 * R * t),
                                                          'r': '%.4f' % max(0.01, R * (1 - 0.92 * t)),
                                                          'fill': '#%02x%02x%02x' % (g, g, g), 'stroke': 'none'})
                    root.insert(at, c); at += 1
                continue
            for i in range(n, 0, -1):
                t = i / n
                g = int(round(b['center'] + (b['rim'] - b['center']) * t))
                c = ET.Element('{%s}circle' % SVGNS, {'cx': '%.4f' % cx, 'cy': '%.4f' % cy, 'r': '%.4f' % (R * t),
                                                      'fill': '#%02x%02x%02x' % (g, g, g), 'stroke': 'none'})
                root.insert(at, c); at += 1

    # 9. render the geometry, then the labels with KICE glyphs
    svg = ET.tostring(root, encoding='unicode')
    if config.get('KDKICE_GEOM'):                       # debugging: the restyled geometry before labels
        open(config.need('KDKICE_GEOM'), 'w', encoding='utf-8').write(svg)
    page = pymupdf.open('pdf', pymupdf.open(stream=svg.encode(), filetype='svg').convert_to_pdf())[0]
    for i, (tex, x, y, size, anc, kind) in enumerate(jobs):
        rgb = meta[i].get('color') if i < len(meta) else None
        eqtype.draw(page, tex, x, y, size, anchor=anc, color=tuple(v / 255 for v in rgb) if rgb else (0, 0, 0))
    if out_p.endswith('.pdf'):
        page.parent.save(out_p)
    else:
        open(out_p, 'w', encoding='utf-8').write(page.get_svg_image(text_as_path=True))


if __name__ == '__main__':
    try:
        main(*sys.argv[1:4])
    except Stop as ex:
        sys.stderr.write('kdkice: 멈춤: %s\n' % ex)
        sys.exit(2)
