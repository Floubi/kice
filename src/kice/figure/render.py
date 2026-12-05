"""Draw a solved kdsl scene as a plain SVG tree in 300-dpi pixel units, the input kdkice restyles.

Units: the SVG viewBox is the print width at 300 dpi. A DSL "px" (line widths, point sizes, angle-mark radii,
pattern spacing) is 0.2 mm of print, whatever the print width. The @frame is fitted into the page with one scale
and centred. Labels are not drawn here: render() returns where each one belongs and kdkice sets them.
"""
import math, re
import xml.etree.ElementTree as ET
import numpy as np

from kice.figure import kdsl
from kice.figure.kdsl import Point, Line, Circle, Arc, Curve, Polygon, DSLError

SVGNS = 'http://www.w3.org/2000/svg'
DPI = 300.0
PX_MM = 0.2                    # one DSL px of line width / point size, in mm of print
AUTO_MARGIN = 20               # no @frame: px of margin on the side that limits the scale (measured at 60-120 mm, any aspect)
MARK_R = 0.9                   # point marker radius per pointSize (px)
RING_W = 0.405                 # hollow marker ring width per pointSize (px)
AUTO_FREE, AUTO_ON_PATH = 2.5, 2.0   # marker size of a free point / a point on a path when pointSize is omitted
END_MARK_R, END_MARK_MIN, END_RING = 1.2, 3.5, 0.45   # startMark/endMark radius = max(3.5 units, 1.2 x lineWidth px; lineWidth 1.5 if unset), ring 0.45 x radius (measured at 60-120 mm)
ANGLE_ARC = 3 / 7 * 25.4 / 96 / 0.2   # angle arc radius per DSL radius, in DSL px (= 3/7 CSS px, measured 0.56696)
ANGLE_RIGHT = 0.6 * ANGLE_ARC          # right-angle mark side per DSL radius (measured 0.34018)
ANGLE_AUTO_RIGHT = 0.5                 # an angle this close to 90 degrees gets the corner mark anyway (89.5 yes, 89.45 no)
ANGLE_LABEL_OFFSET = 15                # default labelOffset: the label centre sits at ANGLE_ARC*(radius+offset) on the bisector
ANGLE_LABEL_SHIFT = 3.2067             # ... then this many DSL px right and up, whatever the angle or print width
ANGLE_OPACITY = 0.85
KINK_SPLIT, KINK_TOL = (0.5431, 0.4633), 0.3   # extra graph samples, see refine_kinks
FILL_OPACITY, FILL_LUM = 0.3, 121   # FillRegion defaults: fillOpacity, and the luminance used when fillColor is unset (measured)
GRAPH_CLIP = 200               # function graphs are cut this many viewBox units outside the page (measured)
AXIS_HEAD = 21.088             # axis arrowhead length in viewBox units, whatever the lineWidth; same shape as VEC_HEAD
# Vector head, in fractions of its length L (back from the tip, sideways); the shaft stops L/2 before the tip.
# L = max(10, 7 + 4/3 * stroke) viewBox units, the stroke taken at lineWidth 1.5 when none is given (measured).
VEC_HEAD = [(15 / 28, 3 / 28), (0.0, 0.0), (15 / 28, -3 / 28), (1.0, -9 / 28), (22 / 28, 0.0), (1.0, 8 / 28)]   # the last wing is 8/28: KICEDraw's head is lopsided
VEC_LEN = (10.0, 7.0, 4 / 3)
VEC_LW_DEFAULT = 1.5
HATCH_PX = 1 / 1.2             # hatch spacing per DSL patternSpacing (px)
POINT_CTORS = {'FreePoint', 'MidPoint', 'Division', 'Intersect', 'PointOnPath', 'Projection', 'RotatePoint',
               'TranslatePoint', 'DilatePoint', 'ReflectPoint', 'VectorOffset', 'DirectionalOffset', 'Centroid',
               'Circumcenter', 'Incenter', 'Orthocenter', 'ArcEnd', 'FuncTangent', 'FuncParallelTangent', 'Tangent',
               'ParallelTangent', 'QuadTangent', 'QuadParallelTangent', 'PolyTangent', 'PolyParallelTangent'}


def hexcol(v, default='#000000'):
    if v in (None, ''): return default
    n = int(str(v), 0)
    return '#%06x' % (n & 0xffffff)


class Page:
    def __init__(self, frame, width_mm, margin=0, fit=None):
        """frame sets the page aspect; fit (default: frame) is the box scaled into it with margin px on the
        limiting side and centred"""
        self.W = round(width_mm / 25.4 * DPI)
        self.px = self.W / width_mm * PX_MM
        fx, fy, fw, fh = frame
        self.H = int(math.floor(self.W * fh / fw + 0.5))       # halves round up (KICEDraw: 460.5 -> 461)
        self.fit = bx, by, bw, bh = fit or frame
        m = margin * self.px
        self.s = min((self.W - 2 * m) / bw, (self.H - 2 * m) / bh)
        if self.s <= 0:
            # intentional difference 13 in README.md: KICEDraw then draws the whole figure as one dot in the middle of the page
            raise DSLError('the figure is too flat for an automatic page (%d units high, margins %.0f): give @frame'
                           % (self.H, 2 * m))
        self.ox, self.oy = (self.W - self.s * bw) / 2, (self.H - self.s * bh) / 2
        self.frame, self.width_mm = frame, width_mm
        self.diag = math.hypot(self.W, self.H) / self.s       # DSL length that always crosses the whole page

    probe = False

    def span_x(self, pad):
        """DSL x range of the page widened by pad viewBox units on each side"""
        bx = self.fit[0]
        return bx + (-pad - self.ox) / self.s, bx + (self.W + pad - self.ox) / self.s

    def span_y(self, pad):
        by, bh = self.fit[1], self.fit[3]
        return by + bh - (self.H + pad - self.oy) / self.s, by + bh - (-pad - self.oy) / self.s

    def to(self, x, y):
        bx, by, bw, bh = self.fit
        return self.ox + self.s * (x - bx), self.oy + self.s * (by + bh - y)

    def to_arr(self, xy):
        bx, by, bw, bh = self.fit
        return np.stack([self.ox + self.s * (xy[0] - bx), self.oy + self.s * (by + bh - xy[1])], 1)


def default_frame(sc, width_mm, geoms):
    """no @frame: the content box (axes ranges, every point and finite path); the page keeps its aspect and the
    content gets AUTO_MARGIN px on the limiting side"""
    xs, ys = [], []
    if sc.axes:
        xs += [float(sc.axes['xMin']), float(sc.axes['xMax'])]; ys += [float(sc.axes['yMin']), float(sc.axes['yMax'])]
    for g in geoms:
        if g is not None and len(g):
            xs += [float(g[:, 0].min()), float(g[:, 0].max())]; ys += [float(g[:, 1].min()), float(g[:, 1].max())]
    if not xs: raise DSLError('no @frame and nothing to draw')
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    return (x0, y0, max(x1 - x0, 1e-6), max(y1 - y0, 1e-6))


def frame_outline(o, page):
    """what an object adds to the content box of a figure without @frame. A circle counts as the regular 10-gon
    inscribed in it with a corner at 0 degrees: x +-r, y +-0.951r (measured against fixed points at r = 1, 2, 3)"""
    if isinstance(o, Circle):
        a = np.arange(10) * (2 * np.pi / 10)
        return np.stack([o.c[0] + o.r * np.cos(a), o.c[1] + o.r * np.sin(a)], 1)
    if isinstance(o, Curve):
        # likewise a curve counts as 10 equal parameter steps (a function graph too; measured on a figure without @frame: page 1027, not 1048)
        with np.errstate(all='ignore'):
            q = o.xy(np.linspace(0, 1, 11)).T
        return q[np.isfinite(q).all(1)]
    return sample(o, page)


# ------------------------------------------------------------------------------------------------ path outlines
def sample(o, page, kind_t=None):
    """DSL-unit polyline (n x 2) of a drawable path; None for points / nothing"""
    if isinstance(o, Line):
        d = o.q - o.p
        L = float(np.hypot(*d))
        if L == 0: return None
        if o.kind == 'segment': ts = np.array([0.0, 1.0])
        elif o.kind == 'ray': ts = np.array([0.0, page.diag / L])
        else: ts = np.array([-page.diag / L, page.diag / L])
        return o.p[None, :] + ts[:, None] * d[None, :]
    if isinstance(o, Circle):
        a = np.linspace(0, 2 * np.pi, 721)
        return np.stack([o.c[0] + o.r * np.cos(a), o.c[1] + o.r * np.sin(a)], 1)
    if isinstance(o, Arc):
        n = max(16, int(abs(o.sweep) / (np.pi / 360)) + 1)
        a = o.a0 + np.linspace(0, 1, n) * o.sweep
        return np.stack([o.c[0] + o.r * np.cos(a), o.c[1] + o.r * np.sin(a)], 1)
    if isinstance(o, Curve):
        if o.func is not None:
            return graph_samples(o.func, page)
        u = np.linspace(0, 1, 1201)
        with np.errstate(all='ignore'):
            q = o.xy(u).T
        return q
    if isinstance(o, Polygon):
        return np.array(o.pts + [o.pts[0]])
    return None


def graph_samples(func, page):
    """y = f(x) as KICEDraw draws it (measured): x is first cut to the page plus GRAPH_CLIP units on each side, that
    stretch gets round(print length / 2) equal steps (at least 64), and the polyline is cut where it leaves the same
    box above or below, with the crossing point put in by linear interpolation (NaN rows separate the pieces)"""
    f, x0, x1 = func
    lo, hi = page.span_x(GRAPH_CLIP) if not page.probe else (-np.inf, np.inf)
    a, b = (max(x0, lo), min(x1, hi)) if x0 <= x1 else (min(x0, hi), max(x1, lo))
    if (b - a) * (x1 - x0) <= 0: return None
    n = max(64, int(math.floor(abs(b - a) * page.s / 2 + 0.5))) + 1
    xs = np.linspace(a, b, n)
    with np.errstate(all='ignore'):
        ys = np.asarray(f(xs), float) * np.ones_like(xs)
    if page.probe: return np.stack([xs, ys], 1)
    xs, ys = refine_kinks(f, xs, ys, page.s)
    y0, y1 = page.span_y(GRAPH_CLIP)
    out, prev = [], None
    for x, y in zip(xs, ys):
        cur = (x, y) if np.isfinite(y) else None
        inside = cur is not None and y0 <= y <= y1
        if prev is not None and cur is not None:
            pin = y0 <= prev[1] <= y1
            if pin != inside:                          # crossing: put the boundary point in
                yb = y1 if (y > y1 or prev[1] > y1) else y0
                t = (yb - prev[1]) / (y - prev[1])
                out.append((prev[0] + t * (x - prev[0]), yb))
                if not inside: out.append((np.nan, np.nan))
        if inside: out.append(cur)
        elif cur is None and out and np.isfinite(out[-1][0]): out.append((np.nan, np.nan))
        prev = cur
    return np.array(out, float) if out else None


def refine_kinks(f, xs, ys, scale):
    """KICEDraw's extra samples (measured): in each step it tries the point KINK_SPLIT[0] of the
    way along and keeps it when it lies more than KINK_TOL viewBox units off the chord; a kept point splits the step
    and each half is tried once more at KINK_SPLIT[1]. Nothing deeper."""
    def ev(x):
        with np.errstate(all='ignore'):
            return float(np.asarray(f(np.array([x])), float).ravel()[0])

    def off(x0, y0, x1, y1, x, y):
        dx, dy = (x1 - x0) * scale, (y1 - y0) * scale
        L = math.hypot(dx, dy)
        return abs(dx * (y - y0) * scale - dy * (x - x0) * scale) / L if L else 0.0

    def split(x0, y0, x1, y1, depth):
        if depth == len(KINK_SPLIT) or not (np.isfinite(y0) and np.isfinite(y1)): return []
        x = x0 + KINK_SPLIT[depth] * (x1 - x0); y = ev(x)
        if not np.isfinite(y) or off(x0, y0, x1, y1, x, y) <= KINK_TOL: return []
        return split(x0, y0, x, y, depth + 1) + [(x, y)] + split(x, y, x1, y1, depth + 1)

    ox, oy = [xs[0]], [ys[0]]
    for i in range(1, len(xs)):
        for x, y in split(xs[i - 1], ys[i - 1], xs[i], ys[i], 0):
            ox.append(x); oy.append(y)
        ox.append(xs[i]); oy.append(ys[i])
    return np.array(ox), np.array(oy)


def split_finite(q):
    """polyline with NaN / inf samples -> finite runs"""
    ok = np.isfinite(q).all(1)
    runs, cur = [], []
    for i, good in enumerate(ok):
        if good: cur.append(q[i])
        elif cur: runs.append(np.array(cur)); cur = []
    if cur: runs.append(np.array(cur))
    return [r for r in runs if len(r) > 1]


def path_d(polys):
    return ' '.join('M ' + ' L '.join('%.4f %.4f' % (x, y) for x, y in p) for p in polys if len(p) > 1)


# ------------------------------------------------------------------------------------------------ fill faces
def face_at(seed, polys, graph=None, notes=None):
    """the closed face of the arrangement of `polys` (page units) that holds `seed` -> [outer ring, hole rings...]
    (each n x 2) or None.
    Segments are split at every crossing; the face is walked from the first edge a ray to +x meets, always taking
    the next edge clockwise from the way back (so the face stays on the left). `graph` = arrangement(polys), reusable
    across seeds (a figure with 22 fills on one set of curves built it 22 times)."""
    pos, adj = graph if graph is not None else arrangement(polys)
    if pos is None: return None
    return _walk(seed, pos, adj, notes)


def arrangement(polys):
    """polylines -> (node positions, adjacency) with every crossing a node"""
    segs = []
    for p in polys:
        p = np.asarray(p, float)
        for a, b in zip(p[:-1], p[1:]):
            if np.hypot(*(b - a)) > 1e-9: segs.append((a, b))
    if not segs: return None, None
    A = np.array([s[0] for s in segs]); B = np.array([s[1] for s in segs]); D = B - A
    n = len(segs)
    cuts = [[0.0, 1.0] for _ in range(n)]
    lo, hi = np.minimum(A, B) - 1e-6, np.maximum(A, B) + 1e-6
    order = np.argsort(lo[:, 0]); los = lo[order, 0]
    for i in range(n):
        # only segments whose boxes overlap this one's can cross it
        cand = order[:np.searchsorted(los, hi[i, 0], 'right')]
        j = cand[(cand > i) & (hi[cand, 0] >= lo[i, 0]) & (lo[cand, 1] <= hi[i, 1]) & (hi[cand, 1] >= lo[i, 1])]
        if not len(j): continue
        den = D[i, 0] * D[j, 1] - D[i, 1] * D[j, 0]
        w = A[j] - A[i]
        ok = np.abs(den) > 1e-12
        t = np.where(ok, (w[:, 0] * D[j, 1] - w[:, 1] * D[j, 0]) / np.where(ok, den, 1), -1)
        u = np.where(ok, (w[:, 0] * D[i, 1] - w[:, 1] * D[i, 0]) / np.where(ok, den, 1), -1)
        hit = ok & (t >= -1e-9) & (t <= 1 + 1e-9) & (u >= -1e-9) & (u <= 1 + 1e-9)
        for jj, tt, uu in zip(j[hit], t[hit], u[hit]):
            cuts[i].append(min(1.0, max(0.0, float(tt)))); cuts[jj].append(min(1.0, max(0.0, float(uu))))
    key = lambda q: (round(q[0] * 1e4), round(q[1] * 1e4))
    nodes, pos, adj = {}, [], {}
    def node(q):
        # one node per place: a point a hair across a rounding edge must find its twin in the next cell
        k = key(q)
        for dk in ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            kk = (k[0] + dk[0], k[1] + dk[1])
            if kk in nodes and abs(pos[nodes[kk]][0] - q[0]) < 2e-4 and abs(pos[nodes[kk]][1] - q[1]) < 2e-4:
                return nodes[kk]
        nodes[k] = len(pos); pos.append(np.array(q, float)); adj[nodes[k]] = set()
        return nodes[k]
    for i in range(n):
        ts = sorted(set(round(t, 12) for t in cuts[i]))
        ids = [node(A[i] + t * D[i]) for t in ts]
        for a, b in zip(ids, ids[1:]):
            if a != b: adj[a].add(b); adj[b].add(a)
    # dangling strokes bound nothing: KICEDraw's face and hole rings leave them out (measured), so prune them here
    leaves = [k for k in adj if len(adj[k]) < 2]
    while leaves:
        k = leaves.pop()
        for w in adj.pop(k, ()):
            adj[w].discard(k)
            if len(adj[w]) == 1: leaves.append(w)
    for k in [k for k in adj if not adj[k]]: del adj[k]
    if not adj: return None, None
    return np.array(pos), adj


def _walk(seed, pos, adj, notes=None):
    """-> list of rings (n x 2): the outer boundary of the face holding `seed`, then the outer boundary of every
    component lying loose inside that face (its holes; KICEDraw fills face minus holes with evenodd, measured)"""
    outer = _outer_ring(seed, pos, adj)
    if outer is None: return None
    ring = pos[outer]
    key = frozenset(outer)
    seen, holes = set(outer), []
    for start in adj:
        if start in seen: continue
        comp, stack = {start}, [start]                   # one connected component
        while stack:
            for w in adj[stack.pop()]:
                if w not in comp: comp.add(w); stack.append(w)
        seen |= comp
        p = min(comp, key=lambda k: (pos[k, 0], pos[k, 1]))
        if not _inside(pos[p], ring): continue
        # a component inside a hole of this face is not a hole of it: the face just left of it must be this face
        q = _outer_ring(pos[p] - (1e-3, 0), pos, adj)
        if q is None or frozenset(q) != key: continue
        h = _hull_walk(p, pos, adj)
        if h is not None and len(h) > 2: holes.append(pos[h])
        # intentional difference 12 in README.md: KICEDraw adds every inner face of a hole as well, so with evenodd a hole that
        # holds two or more faces gets painted over; we keep it a hole. Noted, for black-box comparison with the KICEDraw command line.
        if sum(len(adj[k]) for k in comp) // 2 - len(comp) + 1 > 1:
            if notes is not None: notes.append('hole-faces')
            if KD_HOLE_FACES: holes += [pos[f] for f in _inner_faces(comp, pos, adj)]
    return [ring] + holes


KD_HOLE_FACES = False   # test only: draw a hole's inner faces too, as KICEDraw does (to check intentional difference 12 in README.md is the only one)


def _inner_faces(comp, pos, adj):
    """every bounded face of one component (node rings)"""
    ang = lambda u, v: math.atan2(-(pos[v, 1] - pos[u, 1]), pos[v, 0] - pos[u, 0])
    used, out = set(), []
    for a in comp:
        for b in adj[a]:
            if (a, b) in used: continue
            ring, u, v = [a], a, b
            used.add((a, b))
            while (u, v) != (a, b) or len(ring) == 1:
                ring.append(v)
                back = ang(v, u)
                _, w = min((((back - ang(v, x)) % (2 * math.pi)) or 2 * math.pi, x) for x in adj[v])
                u, v = v, w
                if (u, v) in used: break
                used.add((u, v))
            poly = pos[ring[:-1]]
            area = 0.5 * np.sum(poly[:, 0] * np.roll(poly[:, 1], -1) - np.roll(poly[:, 0], -1) * poly[:, 1])
            if area < -1e-9: out.append(ring[:-1])
    return out


def _inside(q, poly):
    x, y = poly[:, 0], poly[:, 1]
    x2, y2 = np.roll(x, -1), np.roll(y, -1)
    c = (y > q[1]) != (y2 > q[1])
    xs = x + (q[1] - y) * (x2 - x) / np.where(c, y2 - y, 1)
    return bool(np.count_nonzero(c & (xs > q[0])) % 2)


def _hull_walk(p, pos, adj):
    """outer boundary of p's component seen from outside, p its leftmost node: arrive at p from the left and keep the
    outside on the left"""
    ang = lambda u, v: math.atan2(-(pos[v, 1] - pos[u, 1]), pos[v, 0] - pos[u, 0])
    back = math.pi
    w = min(adj[p], key=lambda w: ((back - ang(p, w)) % (2 * math.pi)) or 2 * math.pi)
    start, ring, u, v = (p, w), [p], p, w
    for _ in range(4 * len(pos) + 10):
        ring.append(v)
        back = ang(v, u)
        _, w = min((((back - ang(v, x)) % (2 * math.pi)) or 2 * math.pi, x) for x in adj[v])
        u, v = v, w
        if (u, v) == start: return ring[:-1]
    return None


def _outer_ring(seed, pos, adj):
    # edges to the right of the seed on the horizontal line through it, nearest first. A loop walked from an edge of a
    # component lying inside the face (a hole) comes out with the wrong orientation, and one walked from an edge seen
    # through such a component encloses a face that misses the seed; then the next crossing further out is tried,
    # until the face's own outer boundary is met.
    hits = []
    for a in adj:
        for b in adj[a]:
            if a > b: continue
            (x1, y1), (x2, y2) = pos[a], pos[b]
            if (y1 > seed[1]) == (y2 > seed[1]): continue
            x = x1 + (seed[1] - y1) * (x2 - x1) / (y2 - y1)
            if x > seed[0]: hits.append((x, a, b))
    ang = lambda u, v: math.atan2(-(pos[v, 1] - pos[u, 1]), pos[v, 0] - pos[u, 0])    # math angle (y up)
    for _, a, b in sorted(hits):
        # page y runs down: "left of a->b" in page coordinates means the seed must be on the side where cross < 0
        cr = (pos[b, 0] - pos[a, 0]) * (seed[1] - pos[a, 1]) - (pos[b, 1] - pos[a, 1]) * (seed[0] - pos[a, 0])
        if cr > 0: a, b = b, a
        start, ring = (a, b), [a]
        u, v = a, b
        for _ in range(4 * len(pos) + 10):
            ring.append(v)
            back = ang(v, u)
            # next edge clockwise from the way back: smallest positive clockwise turn from `back`
            cand = [(((back - ang(v, w)) % (2 * math.pi)) or 2 * math.pi, w) for w in adj[v]]
            _, w = min(cand)
            u, v = v, w
            if (u, v) == start: break
        else:
            continue
        poly = pos[ring[:-1]]
        area = 0.5 * np.sum(poly[:, 0] * np.roll(poly[:, 1], -1) - np.roll(poly[:, 0], -1) * poly[:, 1])
        # y down: a bounded face walked with the face on its left has negative signed area here
        if area < -1e-9 and _inside(seed, poly): return ring[:-1]
    return None


# ------------------------------------------------------------------------------------------------ the scene
class Style:
    def __init__(self):
        self.visible = True; self.lw = 1.0; self.dash = None; self.opacity = 1.0; self.color = '#000000'
        self.size = None; self.shape = 'circle'; self.pcolor = None; self.guide = False; self.graph = None
        self.lw_set = None


def merge_style(st, a):
    v = a.get('visible')
    if v is not None: st.visible = v.strip() != 'false'
    if a.get('lineWidth') is not None: st.lw = st.lw_set = float(a.get('lineWidth'))
    if a.get('lineDash') is not None:
        d = [float(x) for x in re.findall(r'[-+\d.eE]+', a.get('lineDash'))]
        st.dash = d or None
    if a.get('opacity') is not None: st.opacity = float(a.get('opacity'))
    # lineColor and pointColor are ignored: KICE figures print in black (measured: every stroke and point comes out #000000)
    if a.get('pointSize') is not None: st.size = float(a.get('pointSize'))
    if a.get('pointShape') is not None: st.shape = a.get('pointShape').strip().strip('"')
    if a.get('isGuide') is not None: st.guide = a.get('isGuide').strip() == 'true'
    if (a.get('useGraphRange') or '').strip() == 'true':
        st.graph = tuple(float(a.get(k)) if a.get(k) is not None else None for k in ('graphXMin', 'graphXMax', 'graphYMin', 'graphYMax'))
    return st


def endpoints_of(sc):
    """ids of points that end something drawn: segment and vector ends, polygon corners, a ray's origin, an arc's
    start and end (measured; a line's points, circle centres and through-points keep their marker).
    KICEDraw gives them no auto marker"""
    out = set()
    ids = lambda s: re.findall(r'[A-Za-z_]\w*', s or '')
    for oid in sc.order:
        c, a = sc.ctor[oid], sc.args[oid]
        if c in ('Segment', 'Vector'):
            out.update(ids(' '.join(a.pos)))
        elif c == 'Polygon':
            for p in a.pos: out.update(ids(p))
        elif c == 'Ray' and a.pos:
            out.update(ids(a.pos[0].split('->')[0]))
        elif c == 'Arc':
            out.update(ids(a.get('start')) + ids(a.get('end')))
    return out


def render(text, width_mm, label_box=None):
    """label_box(src, latex) -> (w, h) viewBox units of a label as it will be set (for the brace gap; None = a
    rough text estimate).
    -> dict(root=SVG element tree, page=Page, points={id: (u, v) page units}, markers={id: (u, v, r)}, scene)"""
    sc = kdsl.solve(text)
    styles = {oid: merge_style(Style(), sc.args[oid]) for oid in sc.order}   # styles may sit on the object itself
    for aid, ctor, a in sc.annotations:
        if ctor == 'Annotation':
            if not a.pos: raise a.err('needs the object id')
            tgt = a.pos[0].strip()
            if tgt not in styles: raise a.err('unknown object %r' % tgt)
            merge_style(styles[tgt], a)
            if a.get('label') is not None and a.get('labelPosition') in (None, '"auto"') and sc.ctor[tgt] in POINT_CTORS:
                raise a.err('a point label needs labelPosition (auto is not supported)')
    margin, fit = 0, None
    if sc.frame is None:
        # no @frame (measured): the page aspect comes from the content box with circles as inscribed 10-gons, but the
        # scale and centring from the real content box (circles +-r), with AUTO_MARGIN px on the limiting side
        probe = _probe_page(sc, width_mm)
        finite = [o for o in sc.obj.values() if o is not None and not isinstance(o, Point) and not (isinstance(o, Line) and o.kind != 'segment')]
        pts = [o.p[None, :] for o in sc.obj.values() if isinstance(o, Point)]
        ok = lambda gs: [g for g in gs if g is not None and np.isfinite(g).all()]
        sc.frame = default_frame(sc, width_mm, ok(frame_outline(o, probe) for o in finite) + pts)
        fit = default_frame(sc, width_mm, ok(sample(o, probe) for o in finite) + pts)
        margin = AUTO_MARGIN
    page = Page(sc.frame, width_mm, margin, fit)
    px = page.px
    root = ET.Element('{%s}svg' % SVGNS, {'width': '%gmm' % width_mm, 'height': '%.4fmm' % (page.H / DPI * 25.4),
                                          'viewBox': '0 0 %d %d' % (page.W, page.H)})
    ET.SubElement(root, '{%s}rect' % SVGNS, {'x': '0', 'y': '0', 'width': str(page.W), 'height': str(page.H), 'fill': '#ffffff'})
    drawn = {}                                         # id -> page-unit polylines of what was drawn
    for oid in sc.order:
        o = sc.obj.get(oid)
        if o is None or isinstance(o, Point) or not styles[oid].visible: continue
        q = sample(o, page)
        if q is None: continue
        q = clip_graph(q, styles[oid].graph)
        drawn[oid] = [page.to_arr(r.T) for r in split_finite(q)]

    # fills first (under everything)
    defs = None
    graphs = {}                                        # boundary ids (None = everything drawn) -> arrangement
    notes = []                                         # intentional differences met (for black-box comparison with the KICEDraw command line)
    for aid, ctor, a in sc.annotations:
        if ctor != 'FillRegion' or (a.get('visible') or 'true').strip() == 'false': continue
        seed = page.to(float(a.get('seedX')), float(a.get('seedY')))
        if a.get('boundaries') is not None:
            ids = a.get('boundaries').strip().strip('"').split()
            for b in ids:
                if b not in sc.ctor: raise a.err('boundary %r is not an object' % b)
            polys = [p for b in ids if not styles[b].guide for p in boundary_polys(b, sc, styles, page, drawn)]
        else:
            polys = [p for b in drawn if not styles[b].guide for p in drawn[b]]
            if sc.axes and axes_visible(sc): polys += axes_polys(sc, page)
            polys.append(np.array([[0, 0], [page.W, 0], [page.W, page.H], [0, page.H], [0, 0]], float))  # open faces end at the page
        gk = tuple(ids) if a.get('boundaries') is not None else None
        if gk not in graphs: graphs[gk] = arrangement(polys)
        rings = face_at(seed, polys, graphs[gk], notes)
        if rings is None: continue
        # KICE prints in grey: the fill becomes the grey of the colour's luminance (Rec. 709) laid over white at
        # fillOpacity, drawn opaque (all measured)
        op = float(a.get('fillOpacity') or FILL_OPACITY)
        cs = (a.get('fillColor') or '').strip().strip('"')
        if not cs: lum = FILL_LUM
        elif re.fullmatch(r'\d+', cs):
            col = int(cs); lum = 0.2126 * ((col >> 16) & 255) + 0.7152 * ((col >> 8) & 255) + 0.0722 * (col & 255)
        else: raise a.err('fillColor must be a decimal integer (0xRRGGBB written out in decimal, e.g. 13421772)')
        grey = int(math.floor(255 - (255 - lum) * op + 0.5))
        d = ' '.join('M ' + ' L '.join('%.4f %.4f' % tuple(q) for q in ring) + ' Z' for ring in rings)
        if (a.get('pattern') or '').strip().strip('"') == 'hatch':
            if defs is None: defs = ET.Element('{%s}defs' % SVGNS); root.insert(1, defs)
            sp = float(a.get('patternSpacing') or 6) * HATCH_PX * px
            ang = float(a.get('patternAngle') or 45)
            pat = ET.SubElement(defs, '{%s}pattern' % SVGNS, {'id': 'hatch-%s' % aid, 'patternUnits': 'userSpaceOnUse',
                                'width': '%.4f' % (sp), 'height': '%.4f' % (sp), 'patternTransform': 'rotate(%g)' % ang})
            ET.SubElement(pat, '{%s}line' % SVGNS, {'x1': '0', 'y1': '0', 'x2': '0', 'y2': '%.4f' % (sp), 'stroke': '#000000',
                          'stroke-width': '%.4f' % (0.5 * px), 'stroke-opacity': '1'})
            ET.SubElement(root, '{%s}path' % SVGNS, {'d': d, 'fill': 'url(#hatch-%s)' % aid, 'fill-rule': 'evenodd', 'stroke': 'none'})
        else:
            c = '#%02x%02x%02x' % (grey, grey, grey)
            ET.SubElement(root, '{%s}path' % SVGNS, {'d': d, 'fill': c, 'fill-opacity': '1', 'fill-rule': 'evenodd', 'stroke': 'none'})

    if sc.axes: draw_axes(root, sc, page)

    ends = endpoints_of(sc)
    points, markers = {}, {}
    for oid in sc.draw_order:
        o, st, c = sc.obj.get(oid), styles[oid], sc.ctor[oid]
        if o is None: continue
        if isinstance(o, Point):
            u, v = page.to(*o.p); points[oid] = (u, v)
            if not st.visible: continue
            size = st.size
            if size is None:
                size = 0 if oid in ends else AUTO_FREE if c == 'FreePoint' else AUTO_ON_PATH if c == 'PointOnPath' else 0
            if size > 0:
                markers[oid] = (u, v, MARK_R * size * px)
                marker(root, u, v, size, st, px)
            continue
        if oid not in drawn or st.guide: continue        # guides are construction only: never drawn
        # measured on every shape: a given lineWidth draws at 2/3 of it, none at 1 (DSL px)
        att = {'fill': 'none', 'stroke': st.color, 'stroke-opacity': '%g' % st.opacity,
               'stroke-width': '%.4f' % ((st.lw_set * 2 / 3 if st.lw_set is not None else 1) * px)}
        pat = [x * px * 2 / 3 for x in st.dash] if st.dash else None   # dashes in the same 2/3 unit, any lineWidth
        line_d = lambda runs: ' '.join(predash(r_, pat) for r_ in runs if len(r_) > 1) if pat else path_d(runs)
        if isinstance(o, Circle) and st.graph is None:
            cu, cv = page.to(*o.c)
            if pat:
                ET.SubElement(root, '{%s}path' % SVGNS, dict({'d': circle_dash(cu, cv, o.r * page.s, pat)}, **att))
            else:
                ET.SubElement(root, '{%s}circle' % SVGNS, dict({'cx': '%.4f' % (cu), 'cy': '%.4f' % (cv), 'r': '%.4f' % (o.r * page.s)}, **att))
        elif isinstance(o, Arc) and st.graph is None and abs(o.sweep) < 2 * math.pi - 1e-9:
            # KICEDraw writes an arc as one SVG arc command, dashed or not (a dashed one keeps stroke-dasharray;
            # measured: large-arc 1 only past 180 degrees, sweep flag 0 for counterclockwise)
            (u0, v0), (u1, v1) = page.to(*o.at(0)), page.to(*o.at(1))
            r = o.r * page.s
            d = 'M %.4f %.4f A %.4f %.4f 0 %d %d %.4f %.4f' % (u0, v0, r, r, abs(o.sweep) > math.pi + 1e-9, o.sweep < 0, u1, v1)
            if pat: att['stroke-dasharray'] = ' '.join('%.4f' % x for x in pat)
            ET.SubElement(root, '{%s}path' % SVGNS, dict({'d': d}, **att))
        elif c == 'Vector':
            (pu, pv), (qu, qv) = page.to(*o.p), page.to(*o.q)
            L = math.hypot(qu - pu, qv - pv)
            if L == 0: continue
            ux, uy = (qu - pu) / L, (qv - pv) / L
            hl = max(VEC_LEN[0], VEC_LEN[1] + VEC_LEN[2] * (st.lw_set or VEC_LW_DEFAULT) * px)
            sh = hl / 2
            ET.SubElement(root, '{%s}path' % SVGNS, dict({'d': line_d([np.array([[pu, pv], [qu - ux * sh, qv - uy * sh]])])}, **att))
            pts = ['%.4f,%.4f' % (qu - ux * b * hl - uy * sd * hl, qv - uy * b * hl + ux * sd * hl) for b, sd in VEC_HEAD]
            ET.SubElement(root, '{%s}polygon' % SVGNS, {'points': ' '.join(pts), 'fill': st.color, 'fill-opacity': '%g' % st.opacity, 'stroke': 'none'})
        elif isinstance(o, Polygon):                         # KICEDraw draws a polygon edge by edge
            first = True
            for run in drawn[oid]:
                for p0, p1 in zip(run[:-1], run[1:]):
                    e = ET.SubElement(root, '{%s}path' % SVGNS, dict({'d': line_d([np.array([p0, p1])])}, **att))
                    # intentional difference 8 in README.md: KICEDraw styles only the first edge; we style them all
                    if not first: notes.append(('polygon-edge', e))
                    first = False
        else:
            ET.SubElement(root, '{%s}path' % SVGNS, dict({'d': line_d(drawn[oid])}, **att))
        a = sc.args[oid]
        for key, at_end in (('startMark', False), ('endMark', True)):
            mk = (a.get(key) or '').strip().strip('"')
            if mk in ('', 'none'): continue
            if mk not in ('open', 'closed'): raise a.err('%s must be open, closed or none' % key)
            if isinstance(o, Curve) and o.func is not None:   # a graph's mark sits on its true end, even off the page
                fx = o.func[2] if at_end else o.func[1]
                with np.errstate(all='ignore'):
                    q = page.to(fx, float(np.asarray(o.func[0](np.array([fx])), float).ravel()[0]))
            else:
                runs = drawn[oid]
                q = runs[-1][-1] if at_end else runs[0][0]
            st = styles[oid]
            r = max(END_MARK_MIN, END_MARK_R * (st.lw_set if st.lw_set is not None else 1.5) * px)
            at = {'cx': '%.4f' % q[0], 'cy': '%.4f' % q[1], 'r': '%.4f' % r}
            if mk == 'open':
                at.update({'fill': '#ffffff', 'stroke': '#000000', 'stroke-width': '%.4f' % (END_RING * r), 'stroke-opacity': '%g' % st.opacity})
            else:
                at.update({'fill': '#000000', 'fill-opacity': '%g' % st.opacity})
            ET.SubElement(root, '{%s}circle' % SVGNS, at)
            markers['%s.%s' % (oid, key)] = (q[0], q[1], r)

    for aid, ctor, a in sc.annotations:
        if ctor == 'AngleAnnotation' and (a.get('visible') or 'true').strip() != 'false':
            angle_mark(root, sc, a, page)
        elif ctor == 'SegmentStyle':
            raise a.err('SegmentStyle is not supported yet')
        elif ctor == 'Annotation' and a.get('label') is not None and sc.ctor.get(a.pos[0].strip()) not in POINT_CTORS \
                and (a.get('visible') or 'true').strip() != 'false':
            length_brace(root, sc, a, page, label_box)
    return dict(root=root, page=page, points=points, markers=markers, scene=sc, styles=styles, notes=notes)


TICK_HALF_MM = 0.79375         # tick mark half length (2.25 pt)
TICK_GAP_MM = 1.38906          # tick number off the axis: 7/12 of the 6.75 pt tick font
SEG_LABEL = 3 / 14 * DPI / 96   # labelOffset -> viewBox units off the segment (3 CSS px per 14; any width, any frame)
SEG_ANCHOR = {'start': (0.25, 0.75), 'middle': (0.5, 1.0), 'end': (0.75, 0.75)}   # labelAnchor -> (t along, share of the offset)


BRACE_STEPS = 64           # the brace is a parabola over the whole segment, drawn as 64 straight steps
BRACE_PAD = 6.0            # viewBox units the label box grows by on every side where the brace is left out (measured: 6.0 is the one value fitting all 69 cases)
BRACE_DASH = 4.0           # dash and gap, viewBox units, stroke 1 unit, at any width


def length_brace(root, sc, a, page, label_box):
    """KICEDraw draws a dashed curve from end to end of a labelled segment, bulging to the label's side as far as the
    middle label sits (labelOffset), and leaves it out where the label is (black-box measurements of the KICEDraw command line)"""
    cu, cv = segment_label_at(sc, a, page)
    o = sc.obj[a.pos[0].strip()]
    side = a.get('labelSide').strip().strip('"')
    (pu, pv), (qu, qv) = page.to(*o.p), page.to(*o.q)
    L = math.hypot(qu - pu, qv - pv)
    nu, nv = -(qv - pv) / L, (qu - pu) / L
    if side == 'left': nu, nv = -nu, -nv
    h = float(a.get('labelOffset') or 0) * SEG_LABEL
    src = a.get('label').strip().strip('"')
    latex = src.startswith('$') or (a.get('isLatex') or '').strip() == 'true'
    if label_box is not None:
        w, hh = label_box(src.strip('$'), latex)
    else:
        fs = 12 * DPI / 96
        w, hh = 0.6 * fs * len(src.strip('$')), 1.2 * fs
    bw, bh = w / 2 + BRACE_PAD, hh / 2 + BRACE_PAD
    runs, cur = [], []
    for k in range(BRACE_STEPS + 1):
        t = k / BRACE_STEPS; b = 4 * t * (1 - t) * h
        u, v = pu + t * (qu - pu) + nu * b, pv + t * (qv - pv) + nv * b
        if abs(u - cu) < bw and abs(v - cv) < bh:
            if len(cur) > 1: runs.append(cur)
            cur = []
        else:
            cur.append((u, v))
    if len(cur) > 1: runs.append(cur)
    for run in runs:
        d = predash(run, (BRACE_DASH, BRACE_DASH))
        if d: ET.SubElement(root, '{%s}path' % SVGNS, {'d': d, 'fill': 'none', 'stroke': '#000000', 'stroke-opacity': '1', 'stroke-width': '1'})


def predash(run, pat):
    """a polyline cut into dashes as subpaths, starting with a dash; KICEDraw writes every dashed line this way
    (pat = on, off, on, off ... in viewBox units)"""
    out, draw, sub, i = [], True, [tuple(run[0])], 0
    left = pat[0]
    for (x0, y0), (x1, y1) in zip(run, run[1:]):
        seg = math.hypot(x1 - x0, y1 - y0); at = 0.0
        while seg - at >= left:                        # a dash ending right on a sample point ends there (no zero step)
            at += left
            p = (x0 + (x1 - x0) * at / seg, y0 + (y1 - y0) * at / seg)
            if draw: sub.append(p); out.append(sub)
            else: sub = [p]
            draw = not draw; i += 1; left = pat[i % len(pat)]
        left -= seg - at
        if draw: sub.append((x1, y1))
    if draw and len(sub) > 1: out.append(sub)
    return ' '.join('M ' + ' L '.join('%.4f %.4f' % tuple(p) for p in sb) for sb in out)


def circle_dash(cu, cv, r, pat):
    """a dashed circle as arc commands, from 0 degrees the way SVG angles run (clockwise on the page), as KICEDraw;
    a dash is drawn only if it and the gap after it both fit before 360 degrees (measured at 9 radii)"""
    out, th, i, full = [], 0.0, 0, 2 * math.pi
    while th < full - 1e-12:
        dth = min(pat[i % len(pat)] / r, full - th)
        if i % 2 == 0 and th + (pat[i % len(pat)] + pat[(i + 1) % len(pat)]) / r <= full + 1e-9:
            a0, a1 = th, th + dth
            out.append('M %.4f %.4f A %.4f %.4f 0 %d 1 %.4f %.4f' % (cu + r * math.cos(a0), cv + r * math.sin(a0), r, r,
                                                                     1 if dth > math.pi else 0, cu + r * math.cos(a1), cv + r * math.sin(a1)))
        th += dth; i += 1
    return ' '.join(out)


def segment_label_at(sc, a, page):
    """label of a segment-like object: labelAnchor, labelSide and labelOffset all needed (KICEDraw draws none
    otherwise) -> page point where the label's box is centred"""
    tgt = a.pos[0].strip()
    o = sc.obj.get(tgt)
    if not isinstance(o, Line) or o.kind != 'segment' and sc.ctor.get(tgt) != 'Vector':
        raise a.err('a label on %s (not a point or segment) is not supported; put it in a Text' % tgt)
    anc = (a.get('labelAnchor') or '').strip().strip('"')
    side = (a.get('labelSide') or '').strip().strip('"')
    if anc not in SEG_ANCHOR or side not in ('left', 'right'):
        raise a.err('a segment label needs labelAnchor (start, middle, end) and labelSide (left, right)')
    t, share = SEG_ANCHOR[anc]
    (pu, pv), (qu, qv) = page.to(*o.p), page.to(*o.q)
    L = math.hypot(qu - pu, qv - pv)
    if L == 0: raise a.err('the segment %s has no length' % tgt)
    nu, nv = -(qv - pv) / L, (qu - pu) / L                 # page y runs down: this normal is on the right of p -> q
    if side == 'left': nu, nv = -nu, -nv
    d = float(a.get('labelOffset') or 0) * SEG_LABEL * share
    return pu + t * (qu - pu) + nu * d, pv + t * (qv - pv) + nv * d


def _probe_page(sc, width_mm):
    """a provisional page for sampling before the frame is known (no @frame): any frame with the right scale order"""
    p = Page((-10.0, -10.0, 20.0, 20.0), width_mm); p.probe = True     # no clipping to this made-up page
    return p


def clip_graph(q, box):
    if box is None: return q
    x0, x1, y0, y1 = box
    if len(q) == 2:                                    # a straight line: cut it at the box (Liang-Barsky)
        a, d = q[0], q[1] - q[0]
        lo, hi = 0.0, 1.0
        for k, v0, v1 in ((0, x0, x1), (1, y0, y1)):
            if abs(d[k]) < 1e-15:
                if (v0 is not None and a[k] < v0) or (v1 is not None and a[k] > v1): return q[:0]
                continue
            for v, lower in ((v0, True), (v1, False)):
                if v is None: continue
                t = (v - a[k]) / d[k]
                if (d[k] > 0) == lower: lo = max(lo, t)
                else: hi = min(hi, t)
        return q[:0] if lo >= hi else np.array([a + lo * d, a + hi * d])
    q = q.copy()
    bad = np.zeros(len(q), bool)
    if x0 is not None: bad |= q[:, 0] < x0
    if x1 is not None: bad |= q[:, 0] > x1
    if y0 is not None: bad |= q[:, 1] < y0
    if y1 is not None: bad |= q[:, 1] > y1
    q[bad] = np.nan
    return q


def marker(root, u, v, size, st, px):
    r = MARK_R * size * px
    col = st.pcolor or '#000000'
    if st.shape == 'hollow':
        ET.SubElement(root, '{%s}circle' % SVGNS, {'cx': '%.4f' % (u), 'cy': '%.4f' % (v), 'r': '%.4f' % (r), 'fill': 'none',
                      'stroke': col, 'stroke-width': '%.4f' % (RING_W * size * px), 'stroke-opacity': '1'})
    elif st.shape == 'circle':
        ET.SubElement(root, '{%s}circle' % SVGNS, {'cx': '%.4f' % (u), 'cy': '%.4f' % (v), 'r': '%.4f' % (r), 'fill': col, 'fill-opacity': '1',
                      'stroke': col, 'stroke-opacity': '1', 'stroke-width': '0'})
    else:
        raise DSLError('pointShape %r is not supported (circle, hollow)' % st.shape)


def boundary_polys(b, sc, styles, page, drawn):
    if b in drawn: return drawn[b]
    o = sc.obj.get(b)
    q = sample(o, page) if o is not None else None
    return [page.to_arr(r.T) for r in split_finite(q)] if q is not None else []


def axes_visible(sc):
    return True


def axes_polys(sc, page):
    ax = sc.axes
    x0, x1, y0, y1 = (float(ax[k]) for k in ('xMin', 'xMax', 'yMin', 'yMax'))
    return [np.array([page.to(x0, 0), page.to(x1, 0)]), np.array([page.to(0, y0), page.to(0, y1)])]


def draw_axes(root, sc, page):
    ax = sc.axes
    x0, x1, y0, y1 = (float(ax[k]) for k in ('xMin', 'xMax', 'yMin', 'yMax'))
    arrows = ax.get('showArrows', 'true') != 'false'
    hl = AXIS_HEAD; stop = hl / 2
    (a0, b0), (a1, b1) = page.to(x0, 0), page.to(x1, 0)
    (c0, d0), (c1, d1) = page.to(0, y0), page.to(0, y1)
    xe, ye = (a1 - stop, d1 + stop) if arrows else (a1, d1)
    d = 'M %.4f %.4f L %.4f %.4f M %.4f %.4f L %.4f %.4f' % (a0, b0, xe, b1, c0, d0, c1, ye)
    if ax.get('tickStep'):
        st = float(ax['tickStep']); t = TICK_HALF_MM * page.px / PX_MM
        for k in tick_range(x0, x1, st):
            u, v = page.to(k * st, 0); d += ' M %.4f %.4f L %.4f %.4f' % (u, v - t, u, v + t)
        for k in tick_range(y0, y1, st):
            u, v = page.to(0, k * st); d += ' M %.4f %.4f L %.4f %.4f' % (u - t, v, u + t, v)
    lw = (float(ax['lineWidth']) * 2 / 3 if ax.get('lineWidth') else 1.0) * page.px   # a given lineWidth counts 2/3 here
    ET.SubElement(root, '{%s}path' % SVGNS, {'d': d, 'fill': 'none', 'stroke': hexcol(ax.get('color')), 'stroke-width': '%.4f' % (lw)})
    if arrows:
        for (tu, tv), (ux, uy) in (((a1, b1), (1, 0)), ((c1, d1), (0, -1))):
            pts = [(tu - ux * b * hl - uy * sd * hl, tv - uy * b * hl + ux * sd * hl) for b, sd in VEC_HEAD]
            ET.SubElement(root, '{%s}polygon' % SVGNS, {'points': ' '.join('%.4f,%.4f' % q for q in pts), 'fill': hexcol(ax.get('color'))})


def angle_mark(root, sc, a, page):
    """AngleAnnotation(A, V, B): an arc (or a right-angle corner) at V spanning the minor angle between rays VA and VB"""
    if len(a.pos) == 3 and not a.get('vertex'):
        P = [sc.obj.get(n.strip()) for n in a.pos]
        if any(p is None or not isinstance(p, Point) for p in P): return
        A, V, B = (p.p for p in P)
    else:
        raise a.err('AngleAnnotation with lines is not supported yet; give three points')
    px = page.px
    R = float(a.get('radius') or 30)
    kind = (a.get('markKind') or '"none"').strip().strip('"')
    op = float(a.get('opacity') or ANGLE_OPACITY)
    lw = (float(a.get('lineWidth')) * 2 / 3 if a.get('lineWidth') is not None else 1) * px   # as for the axes (measured)
    (vu, vv) = page.to(*V)
    au = np.array(page.to(*A)) - (vu, vv); bu = np.array(page.to(*B)) - (vu, vv)
    au /= np.hypot(*au); bu /= np.hypot(*bu)
    att = {'fill': 'none', 'stroke': '#000000', 'stroke-opacity': '%g' % op, 'stroke-width': '%.4f' % (lw)}
    sw = math.degrees(math.atan2(au[0] * bu[1] - au[1] * bu[0], au @ bu))
    if kind == 'right' or (kind in ('none', '') and abs(abs(sw) - 90) <= ANGLE_AUTO_RIGHT):
        r = ANGLE_RIGHT * R * px
        p1 = (vu + au[0] * r, vv + au[1] * r); p3 = (vu + bu[0] * r, vv + bu[1] * r)
        p2 = (p1[0] + bu[0] * r, p1[1] + bu[1] * r)
        ET.SubElement(root, '{%s}path' % SVGNS, dict({'d': 'M %.4f %.4f L %.4f %.4f L %.4f %.4f' % (p1 + p2 + p3)}, **att))
        return
    if kind not in ('none', ''):
        raise a.err('markKind %r is not supported (right, none)' % kind)
    r = ANGLE_ARC * R * px
    t0 = math.atan2(au[1], au[0]); t1 = math.atan2(bu[1], bu[0])
    sw = (t1 - t0 + math.pi) % (2 * math.pi) - math.pi                 # the minor angle, either way round
    # an SVG arc command, as KICEDraw writes it (kdkice flattens it the same way for both)
    p0 = (vu + r * math.cos(t0), vv + r * math.sin(t0)); p1 = (vu + r * math.cos(t0 + sw), vv + r * math.sin(t0 + sw))
    d = 'M %.4f %.4f A %.4f %.4f 0 0 %d %.4f %.4f' % (p0 + (r, r, 1 if sw > 0 else 0) + p1)
    ET.SubElement(root, '{%s}path' % SVGNS, dict({'d': d}, **att))


def angle_label_at(sc, a, page):
    """where KICEDraw centres an angle label (page units): on the bisector of the angle mark, outside its arc"""
    P = [sc.obj.get(n.strip()) for n in a.pos]
    A, V, B = (p.p for p in P)
    (vu, vv) = page.to(*V)
    au = np.array(page.to(*A)) - (vu, vv); bu = np.array(page.to(*B)) - (vu, vv)
    au /= np.hypot(*au); bu /= np.hypot(*bu)
    m = au + bu; m /= np.hypot(*m)
    R = float(a.get('radius') or 30)
    off = a.get('labelOffset')
    r = ANGLE_ARC * (R + (float(off) if off is not None else ANGLE_LABEL_OFFSET)) * page.px
    sh = ANGLE_LABEL_SHIFT * page.px
    return vu + m[0] * r + sh, vv + m[1] * r - sh


def tick_labels(sc, page):
    """tick numbers of @axes tickStep / showTickLabels -> [(u, v, text, anchor, baseline)] page units"""
    ax = sc.axes
    st = float(ax['tickStep'])
    x0, x1, y0, y1 = (float(ax[k]) for k in ('xMin', 'xMax', 'yMin', 'yMax'))
    out, g = [], TICK_GAP_MM * page.px / PX_MM
    fmt = lambda v: '%g' % v
    for k in tick_range(x0, x1, st):
        u, v = page.to(k * st, 0); out.append((u, v + g, fmt(k * st), 'middle', 'hanging'))
    for k in tick_range(y0, y1, st):
        u, v = page.to(0, k * st); out.append((u - g, v, fmt(k * st), 'end', 'middle'))
    return out


def tick_range(lo, hi, st):
    """tick multiples from lo up to, not at, hi (the arrow end); 0 left out (measured: xMin=-3, xMax=3 -> -3..2)"""
    return [k for k in range(math.ceil(lo / st - 1e-9), math.floor(hi / st + 1e-9) + 1) if k != 0 and k * st < hi - 1e-9 * st]
