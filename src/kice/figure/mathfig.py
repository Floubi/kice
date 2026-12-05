"""mathfig: exam math figures (graphs, plane and solid geometry) described by meaning, drawn in KICE style.

A spec says WHAT is drawn: "the curve y = x^3 - 3x on [-2, 2]", "D divides AB in 1:2", "right angle at B",
"the solid ABCD seen from azimuth 30". The positions are computed here (constructions, projection), so the
same spec always gives the same figure and nobody has to trace coordinates. The output is a kice.figure.scene
scene (pure vector, real text), drawn with KICE's measured line weights and label faces.

    python -m kice.figure.mathfig render spec.json out.png [--scale 4]
    python -m kice.figure.mathfig pdf    spec.json out.pdf
    python -m kice.figure.mathfig scene  spec.json scene.json   # the kice.figure.scene scene it compiles to
    From Python: mathfig.compile_spec(spec) -> kice.figure.scene scene dict

Spec (JSON, // comments allowed):
{
  "size": [244, 179],                       // print size in pt
  "mode": "graph" | "plane" | "space",
  "window": {"x": [-4, 4], "y": [-2, 6]},   // graph: the world box shown (else fitted to the points)
  "view": {"azim": 30, "elev": 20},         // space: camera (orthographic); or {"oblique": 45, "depth": 0.5}
  "funcs": {"f": "x**3 - 3*x"},             // numpy expressions in x (sin, cos, exp, log, sqrt, abs, pi, e)
  "points": {"A": [0, 0], "B": [4, 0], "D": "div(A, B, 1, 2)", "H": "foot(C, A, B)"},
  "items": [ {"axes": {}}, {"curve": "f", "x": [-2, 2]}, {"seg": "AB"}, {"label": "A", "pos": "sw"}, ... ]
}
Point expressions (evaluated in order, names = earlier points): mid(P,Q), div(P,Q,m,n) (internal m:n),
ext(P,Q,m,n), inter(P,Q,R,S) (line PQ x line RS), foot(P,A,B), rot(P,C,deg), polar(C,r,deg), on(f,x)
(the point (x, f(x))), circum(A,B,C), incenter(A,B,C), centroid(A,B,C), vec arithmetic (A + 0.5*(B-A)).
Items (style keys anywhere: "w" pt, "dash": [on, off] pt, "fill": gray 0..1, "stroke": gray):
  {"axes": {"x": "x", "y": "y", "origin": "O", "arrow": true}}
  {"curve": "f" | "<expr>", "x": [a, b]}           {"param": ["cos(t)", "sin(t)"], "t": [0, 6.2832]}
  {"seg": "AB"}  {"line": "AB"} (to the window)  {"ray": "AB"}  {"poly": "ABC", "fill": 0.85}
  {"circle": "O", "r": 3} | {"circle": "ABC"} (through three points)   {"arc": "O", "r": 1, "from": 0, "to": 90}
  {"ellipse": "O", "rx": 4, "ry": 2}               {"vline": "A"} / {"hline": "A"}: dashed drop to the axis
  {"right": "ABC"} (mark at B)   {"angle": "ABC", "r": 5.93 pt}   {"dot": "G"} / {"dot": "G", "open": true}   {"fillbetween": ["f", "g"], "x": [a, b]}
  {"label": "A", "at": "A", "pos": "ne"|"n"|...|[dx, dy] pt}  (ink box STYLE label_gap / vertex_gap from the point)  {"math": "y=x^{2}+3", "at": [x, y], "anchor": "start"}
  {"sphere": "O", "r": 1}  (space: shaded ball)     {"seg": "AB", "hidden": true} (space: dashed hidden edge)
"""
import json, re, math, os, re, sys

import numpy as np

from kice.figure import scene as figure  # noqa: E402
from kice.eq import eqtype  # noqa: E402

U = 10.0                     # scene units per pt
# KICE style values: where papers disagree, the latest paper that has a sample wins. kdkice.py reads the same dict.
from kice.values.figure import STYLE  # noqa: E402  KICE figure values with their provenance (kice/values/figure.py)
_INK = {}


def _ink_of(scene_items, w, h):
    """ink box (pt) of scene items drawn around (w/3, h/2) pt on a w x h pt page, relative to that point"""
    pix = figure.render_pixmap({'size': [w * U, h * U], 'items': scene_items}, 8 / U)
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[..., 0] < 128
    ys, xs = np.nonzero(a)
    if not len(xs):
        raise ValueError('label draws no ink')
    return (xs.min() / 8 - w / 3, ys.min() / 8 - h / 2, (xs.max() + 1) / 8 - w / 3, (ys.max() + 1) / 8 - h / 2)


def math_ink(src, size):
    """ink box (x0, y0, x1, y1) pt of an eqtype formula set at baseline (0, 0), anchor start, y down"""
    key = ('m', src, round(size, 3))
    if key not in _INK:
        w, h = 3 * size + len(src) * size, 4 * size
        items, _ = eqtype.scene_items(src, w / 3 * U, h / 2 * U, size, 'start', U)
        _INK[key] = _ink_of(items, w, h)
    return _INK[key]


def text_ink(s, size, font):
    """ink box (pt) of a kice.figure.scene text item at baseline (0, 0), anchor start"""
    key = ('t', s, round(size, 3), font)
    if key not in _INK:
        w, h = 3 * size + len(s) * size, 4 * size
        _INK[key] = _ink_of([dict(type='text', x=w / 3 * U, y=h / 2 * U, s=s, size=size * U, font=font, anchor='start', sx=1.0)], w, h)
    return _INK[key]


def kice_head(tip, direction, L, half, notch, apex=0.0):
    """KICE arrowhead outline (apex, wing, notch, wing) in the units of tip, pointing along direction; tip is the end
    of the shaft, the apex sits apex behind it, wings and notch are measured from tip"""
    d = np.asarray(direction, float)
    d = d / np.linalg.norm(d)
    n = np.array([-d[1], d[0]])
    tip = np.asarray(tip, float)
    return [(tip - d * apex).tolist(), (tip - d * L + n * half).tolist(), (tip - d * notch).tolist(), (tip - d * L - n * half).tolist()]


SAFE = {k: getattr(np, k) for k in ('sin', 'cos', 'tan', 'exp', 'log', 'sqrt', 'abs', 'pi', 'e', 'arcsin',
                                       'arccos', 'arctan', 'sinh', 'cosh', 'tanh', 'floor')}
SAFE.update(ln=np.log, log2=np.log2, log10=np.log10)


# ----------------------------------------------------------------- constructions
def _p(v):
    return np.asarray(v, float)


def mid(P, Q):
    return (_p(P) + _p(Q)) / 2


def div(P, Q, m, n):
    return (n * _p(P) + m * _p(Q)) / (m + n)


def ext(P, Q, m, n):
    return (-n * _p(P) + m * _p(Q)) / (m - n)


def inter(P, Q, R, S):
    P, Q, R, S = map(_p, (P, Q, R, S))
    d1, d2 = Q - P, S - R
    A = np.array([[d1[0], -d2[0]], [d1[1], -d2[1]]])
    t = np.linalg.solve(A, (R - P)[:2])[0]
    return P + t * d1


def foot(P, A, B):
    P, A, B = map(_p, (P, A, B))
    d = B - A
    return A + d * np.dot(P - A, d) / np.dot(d, d)


def rot(P, C, deg):
    P, C = _p(P), _p(C)
    a = math.radians(deg)
    v = P - C
    return C + np.array([v[0] * math.cos(a) - v[1] * math.sin(a), v[0] * math.sin(a) + v[1] * math.cos(a)])


def polar(C, r, deg):
    a = math.radians(deg)
    return _p(C) + r * np.array([math.cos(a), math.sin(a)])


def circum(A, B, C):
    A, B, C = map(_p, (A, B, C))
    d = 2 * (A[0] * (B[1] - C[1]) + B[0] * (C[1] - A[1]) + C[0] * (A[1] - B[1]))
    ux = ((A @ A) * (B[1] - C[1]) + (B @ B) * (C[1] - A[1]) + (C @ C) * (A[1] - B[1])) / d
    uy = ((A @ A) * (C[0] - B[0]) + (B @ B) * (A[0] - C[0]) + (C @ C) * (B[0] - A[0])) / d
    return np.array([ux, uy])


def incenter(A, B, C):
    A, B, C = map(_p, (A, B, C))
    a, b, c = np.linalg.norm(B - C), np.linalg.norm(C - A), np.linalg.norm(A - B)
    return (a * A + b * B + c * C) / (a + b + c)


def centroid(A, B, C):
    return (_p(A) + _p(B) + _p(C)) / 3


def dist(P, Q):
    return float(np.linalg.norm(_p(P) - _p(Q)))


def ang(A, B, C):
    """angle ABC in degrees"""
    u, v = _p(A) - _p(B), _p(C) - _p(B)
    return math.degrees(math.acos(np.clip(np.dot(u, v) / np.linalg.norm(u) / np.linalg.norm(v), -1, 1)))


def lc(P, Q, O, r):
    """where line PQ meets the circle (centre O, radius r, or a point on it): the crossing farthest along P->Q"""
    P, Q, O = map(_p, (P, Q, O))
    r = r if np.isscalar(r) else dist(O, r)
    d = (Q - P) / np.linalg.norm(Q - P)
    b = np.dot(d, P - O)
    disc = b * b - (np.dot(P - O, P - O) - r * r)
    t = -b + math.sqrt(max(0.0, disc))
    return P + t * d


def cc(O1, r1, O2, r2, side=1):
    """crossing of two circles; side=+1/-1 picks the one left/right of O1->O2"""
    O1, O2 = _p(O1), _p(O2)
    d = dist(O1, O2)
    a = (r1 * r1 - r2 * r2 + d * d) / (2 * d)
    h = math.sqrt(max(0.0, r1 * r1 - a * a))
    u = (O2 - O1) / d
    return O1 + a * u + side * h * np.array([-u[1], u[0]])


class Fig:
    def __init__(self, spec):
        self.s = spec
        self.mode = spec.get('mode', 'graph')
        self.W, self.H = spec['size']
        self.st = dict(STYLE, **spec.get('style', {}))
        self.funcs = {}
        for k, e in spec.get('funcs', {}).items():
            self.funcs[k] = self._fn(e)
        self.P3 = {}                       # space: 3-D points
        self.P = {}                        # world 2-D (after projection)
        env = dict(SAFE, mid=mid, div=div, ext=ext, inter=inter, foot=foot, rot=rot, polar=polar, circum=circum,
                   incenter=incenter, centroid=centroid, dist=dist, ang=ang, lc=lc, cc=cc, on=lambda f, x: np.array([x, self._f(f)(x)]), np=np)
        for k, v in spec.get('points', {}).items():
            val = _p(eval(v, {'__builtins__': {}}, dict(env, **self.P3, **self.P)) if isinstance(v, str) else v)
            if self.mode == 'space':
                self.P3[k] = val
            else:
                self.P[k] = val
        if self.mode == 'space':
            self.P = {k: self.proj(v) for k, v in self.P3.items()}
        self._fit()
        self.items = []

    # -------------------------------------------------------------- geometry helpers
    def _fn(self, e):
        code = compile(e, '<fn>', 'eval')
        return lambda x: eval(code, {'__builtins__': {}}, dict(SAFE, x=x))

    def _f(self, f):
        return self.funcs[f] if f in self.funcs else self._fn(f)

    def proj(self, v):
        vw = self.s.get('view', {})
        if 'matrix' in vw:                 # any parallel projection: screen = M @ (x, y, z), M 2x3 (fitted to a figure)
            M = np.asarray(vw['matrix'], float).reshape(2, 3)
            return M @ np.asarray(v, float)
        if 'oblique' in vw:                # cabinet/cavalier: depth axis drawn at an angle, foreshortened
            a, k = math.radians(vw['oblique']), vw.get('depth', 0.5)
            return np.array([v[0] + k * v[1] * math.cos(a), v[2] + k * v[1] * math.sin(a)])
        az, el = math.radians(vw.get('azim', 30)), math.radians(vw.get('elev', 20))
        x = v[0] * math.cos(az) - v[1] * math.sin(az)
        y = v[0] * math.sin(az) + v[1] * math.cos(az)
        return np.array([x, v[2] * math.cos(el) - y * math.sin(el)])

    def _fit(self):
        win = self.s.get('window')
        if win:
            (x0, x1), (y0, y1) = win['x'], win['y']
        else:
            pts = np.array(list(self.P.values())) if self.P else np.array([[0, 0], [1, 1]])
            x0, y0 = pts.min(0)
            x1, y1 = pts.max(0)
            for it in self.s.get('items', []):          # circles reach past their centre
                if 'circle' in it and 'r' in it and it['circle'] in self.P:
                    c, r = self.P[it['circle']], it['r']
                    x0, x1, y0, y1 = min(x0, c[0] - r), max(x1, c[0] + r), min(y0, c[1] - r), max(y1, c[1] + r)
        m = self.st['margin'] if not win else self.s.get('margin', 0.0)   # a given window is the whole picture
        if self.mode == 'graph' and not self.s.get('equal', False):
            self.kx = (self.W - 2 * m) / (x1 - x0)
            self.ky = (self.H - 2 * m) / (y1 - y0)
        else:
            k = min((self.W - 2 * m) / max(1e-9, x1 - x0), (self.H - 2 * m) / max(1e-9, y1 - y0))
            self.kx = self.ky = k
            if self.s.get('aspect'):           # KICE sometimes scales a placed figure non-uniformly
                self.kx = k * self.s['aspect']
        # centre the world box on the page
        self.ox = (self.W - (x1 - x0) * self.kx) / 2 - x0 * self.kx
        self.oy = (self.H - (y1 - y0) * self.ky) / 2 + y1 * self.ky
        self.win = (x0, x1, y0, y1)

    def pt(self, v):
        """world -> scene units"""
        return [(self.ox + v[0] * self.kx) * U, (self.oy - v[1] * self.ky) * U]

    def get(self, name):
        return self.P[name] if isinstance(name, str) else (self.proj(_p(name)) if self.mode == 'space' and len(name) == 3 else _p(name))

    def names(self, s):
        """'ABC' or 'A,B1,C' -> point names"""
        if ',' in s:
            return [t.strip() for t in s.split(',')]
        out, i = [], 0
        while i < len(s):
            j = i + 1
            while j < len(s) and (s[j].isdigit() or s[j] in "'_"):
                j += 1
            out.append(s[i:j])
            i = j
        return out

    # -------------------------------------------------------------- drawing helpers
    def stroke(self, it, w):
        if it.get('hidden'):
            w = self.st['aux_w']     # KICE hidden edges are thin dashes (2027 9월 3-4px, like the axes)
        d = {'stroke': it.get('stroke', 0), 'sw': it.get('w', w) * U, 'cap': 'round', 'join': 'round'}
        if it.get('dash') or it.get('hidden'):
            dflt = self.st['dash_hidden'] if it.get('hidden') else self.st['dash']   # KICE: two dash patterns
            d['dash'] = [x * U for x in (it['dash'] if isinstance(it.get('dash'), list) else dflt)]
            d['cap'] = 'butt'
        return d

    def add(self, d):
        self.items.append(d)

    def polyline(self, pts, it, w, closed=False, fill=None):
        d = dict(type='polygon' if closed else 'polyline', points=[self.pt(p) for p in pts], **self.stroke(it, w))
        if fill is not None:
            d['fill'] = fill
        if it.get('nostroke'):
            d['stroke'] = None
        self.add(d)

    def arrow(self, tip, direction, vector=False):
        """filled KICE arrowhead at tip (scene units), pointing along direction (scene); vector=True: the larger
        head KICE puts on vectors"""
        p = ('vec_arrow', 'vec_half', 'vec_notch') if vector else ('arrow', 'arrow_half', 'arrow_notch', 'arrow_apex')
        self.add(dict(type='polygon', points=kice_head(tip, direction, *(self.st[k] * U for k in p)), fill=0, stroke=None))

    def text(self, s, at, size, font, anchor='start', dy=0.0):
        self.add(dict(type='text', x=at[0], y=at[1] + dy, s=s, size=size * U, font=font, anchor=anchor, sx=1.0))

    # -------------------------------------------------------------- math labels
    def math(self, src, at, size, anchor='start'):
        """A formula set exactly as KICE's equation editor sets it (HyhwpEQ glyphs, measured
        spacing, script sizes and fraction geometry). at = baseline start in scene units, size in pt."""
        items, _ = eqtype.scene_items(src, at[0], at[1], size, anchor, U)
        self.items += items

    # -------------------------------------------------------------- items
    def build(self):
        for it in self.s.get('items', []):
            k = next(iter(it))
            getattr(self, 'i_' + k)(it)
        return {'size': [self.W * U, self.H * U], 'items': self.items}

    def i_axes(self, it):
        a = it['axes']
        x0, x1, y0, y1 = self.win
        w = dict(w=self.st['axis_w'])
        p0, p1 = self.pt([x0, 0]), self.pt([a.get('xright', x1), 0])
        q0, q1 = self.pt([0, y0]), self.pt([0, a.get('ytop', y1)])
        xa, ya = a.get('xaxis', True), a.get('yaxis', True)      # a figure may show one axis only
        if xa:
            self.add(dict(type='line', x1=p0[0], y1=p0[1], x2=p1[0], y2=p1[1], **self.stroke(w, 0)))
        if ya:
            self.add(dict(type='line', x1=q0[0], y1=q0[1], x2=q1[0], y2=q1[1], **self.stroke(w, 0)))
        if a.get('arrow', True):
            if xa:
                self.arrow(p1, [1, 0])
            if ya:
                self.arrow(q1, [0, -1])
        st, ms = self.st, self.st['math_size']
        # KICE axis names by ink (STYLE): x below the arrow tip, y left of the y tip, O below-left of the origin
        if xa and a.get('x', 'x'):
            b = math_ink(a.get('x', 'x'), ms)
            self.math(a.get('x', 'x'), [p1[0] + (st['x_right_from_tip'] - b[2]) * U,
                                        p1[1] + (st['x_bottom_below_axis'] - b[3]) * U], ms, 'start')
        if ya and a.get('y', 'y'):
            b = math_ink(a.get('y', 'y'), ms)
            self.math(a.get('y', 'y'), [q1[0] + (st['y_right_from_axis'] - b[2]) * U,
                                        q1[1] + (st['y_top_below_tip'] - b[1]) * U], ms, 'start')
        if xa and ya and a.get('origin', 'O'):
            o = self.pt([0, 0])
            src = a.get('origin', 'O')
            src = r'\mathrm{%s}' % src if re.fullmatch('[A-Z]', src) else src
            b0 = math_ink(src, ms)
            osz = ms * st['o_ink_h'] / (b0[3] - b0[1])
            b = math_ink(src, osz)
            self.math(src, [o[0] + (st['o_right_from_axis'] - b[2]) * U, o[1] + (st['o_top_below_axis'] - b[1]) * U], osz, 'start')

    def _sample(self, fx, a, b, n=600):
        xs = np.linspace(a, b, n)
        with np.errstate(all='ignore'):
            ys = np.asarray(fx(xs), float) * np.ones_like(xs)
        x0, x1, y0, y1 = self.win
        pad = (y1 - y0) * 0.6
        runs, cur = [], []
        for x, y in zip(xs, ys):
            # break at gaps (outside the domain) and at asymptotes (far outside the window)
            if not np.isfinite(y) or y > y1 + pad or y < y0 - pad:
                if len(cur) > 1:
                    runs.append(cur)
                cur = []
                continue
            cur.append([x, y])
        if len(cur) > 1:
            runs.append(cur)
        return runs

    def _clip_runs(self, runs):
        """returns the runs unchanged: clipping is left to the scene canvas"""
        return runs

    def i_curve(self, it):
        fx = self._f(it['curve'])
        a, b = it.get('x', self.win[:2])
        for run in self._sample(fx, a, b):
            self.polyline(run, it, self.st['curve_w'])
        if it.get('label'):
            x = it.get('label_x', b)
            self.math(it['label'], self.pt([x, float(fx(np.array(x)))]) if not it.get('label_at') else self.pt(it['label_at']),
                      self.st['math_size'], it.get('anchor', 'start'))

    def i_param(self, it):
        fx, fy = self._fn(re.sub(r'\bt\b', 'x', it['param'][0])), self._fn(re.sub(r'\bt\b', 'x', it['param'][1]))
        ts = np.linspace(*it['t'], 600)
        self.polyline(list(zip(fx(ts), fy(ts))), it, self.st['curve_w'])

    def i_seg(self, it):
        ns = self.names(it['seg'])
        self.polyline([self.get(n) for n in ns], it, self.st['line_w'])

    def _extend(self, P, Q):
        x0, x1, y0, y1 = self.win
        d = Q - P
        ts = []
        for t in ((x0 - P[0]) / d[0] if d[0] else None, (x1 - P[0]) / d[0] if d[0] else None,
                  (y0 - P[1]) / d[1] if d[1] else None, (y1 - P[1]) / d[1] if d[1] else None):
            if t is not None:
                q = P + t * d
                if x0 - 1e-9 <= q[0] <= x1 + 1e-9 and y0 - 1e-9 <= q[1] <= y1 + 1e-9:
                    ts.append(t)
        return min(ts), max(ts)

    def i_line(self, it):
        P, Q = (self.get(n) for n in self.names(it['line']))
        t0, t1 = self._extend(P, Q)
        self.polyline([P + t0 * (Q - P), P + t1 * (Q - P)], it, self.st['line_w'])

    def i_ray(self, it):
        P, Q = (self.get(n) for n in self.names(it['ray']))
        _, t1 = self._extend(P, Q)
        self.polyline([P, P + t1 * (Q - P)], it, self.st['line_w'])

    def i_poly(self, it):
        pts = [self.get(n) for n in self.names(it['poly'])]
        self.polyline(pts, it, self.st['line_w'], closed=True, fill=it.get('fill'))

    def i_circle(self, it):
        if 'r' in it:
            c, r = self.get(it['circle']), it['r']
        else:
            A, B, C = (self.get(n) for n in self.names(it['circle']))
            c = circum(A, B, C)
            r = np.linalg.norm(A - c)
        ts = np.linspace(0, 2 * math.pi, 361)
        self.polyline([c + r * np.array([math.cos(t), math.sin(t)]) for t in ts], it, self.st['line_w'],
                      closed=True, fill=it.get('fill'))

    def i_arc(self, it):
        c, r = self.get(it['arc']), it['r']
        ts = np.radians(np.linspace(it['from'], it['to'], 181))
        self.polyline([c + r * np.array([math.cos(t), math.sin(t)]) for t in ts], it, self.st['line_w'])

    def i_ellipse(self, it):
        c = self.get(it['ellipse'])
        ts = np.linspace(0, 2 * math.pi, 361)
        self.polyline([c + np.array([it['rx'] * math.cos(t), it['ry'] * math.sin(t)]) for t in ts], it,
                      self.st['line_w'], closed=True, fill=it.get('fill'))

    def i_vline(self, it):
        P = self.get(it['vline'])
        self.polyline([P, [P[0], 0]], dict(it, dash=True), self.st['aux_w'])

    def i_hline(self, it):
        P = self.get(it['hline'])
        self.polyline([P, [0, P[1]]], dict(it, dash=True), self.st['aux_w'])

    def i_right(self, it):
        A, B, C = (np.array(self.pt(self.get(n))) for n in self.names(it['right']))
        s = self.st['right'] * U
        u, v = (A - B) / np.linalg.norm(A - B) * s, (C - B) / np.linalg.norm(C - B) * s
        self.add(dict(type='polyline', points=[(B + u).tolist(), (B + u + v).tolist(), (B + v).tolist()],
                      stroke=0, sw=self.st['aux_w'] * U, join='miter'))

    def i_angle(self, it):
        A, B, C = (np.array(self.pt(self.get(n))) for n in self.names(it['angle']))
        r = it.get('r', self.st['angle_r']) * U          # pt (STYLE angle_r, KICE 2027 9월)
        a0 = math.atan2(A[1] - B[1], A[0] - B[0])
        a1 = math.atan2(C[1] - B[1], C[0] - B[0])
        d = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        ts = np.linspace(a0, a0 + d, 40)
        self.add(dict(type='polyline', points=[[B[0] + r * math.cos(t), B[1] + r * math.sin(t)] for t in ts],
                      stroke=0, sw=self.st['aux_w'] * U))

    def i_dot(self, it):
        c = self.pt(self.get(it['dot']))
        if it.get('open'):          # hollow point: white disc, thin ring (KICE 2027 6월)
            self.add(dict(type='circle', cx=c[0], cy=c[1], r=it.get('r', self.st['odot_r']) * U, fill=1, stroke=0,
                          sw=self.st['odot_w'] * U))
        else:
            self.add(dict(type='circle', cx=c[0], cy=c[1], r=it.get('r', self.st['dot_r']) * U, fill=0, stroke=None))

    def i_fillbetween(self, it):
        f, g = (self._f(k) for k in it['fillbetween'])
        xs = np.linspace(*it['x'], 300)
        top = [[x, float(f(np.array(x)))] for x in xs]
        bot = [[x, float(g(np.array(x)))] for x in xs[::-1]]
        self.items.insert(0, dict(type='polygon', points=[self.pt(p) for p in top + bot],
                                  fill=it.get('fill', self.st['fill']), stroke=None))

    def i_label(self, it):
        P = self.get(it.get('at', it['label']))
        c = self.pt(P)
        ls = it.get('size', self.st['label_size'])
        pos = it.get('pos', 'ne')
        font = it.get('font', 'kice-eq')
        if isinstance(pos, list):
            dx, dy, anchor = pos[0] * U, pos[1] * U, 'middle'
        else:
            # KICE: the name's ink box sits STYLE label_gap pt from the point, in the named direction (diagonals:
            # the near corner at that distance)
            b = text_ink(it['label'], ls, font)
            dotted = any(i.get('dot') == it.get('at', it['label']) for i in self.s.get('items', []))
            g = it.get('gap', self.st['label_gap'][pos] if dotted else self.st['vertex_gap'])
            gd = g / math.sqrt(2) if len(pos) == 2 else g
            ex = 1 if 'e' in pos else -1 if 'w' in pos else 0
            ny = -1 if 'n' in pos else 1 if 's' in pos else 0
            left = gd if ex > 0 else -gd - (b[2] - b[0]) if ex < 0 else -(b[2] - b[0]) / 2
            top = -gd - (b[3] - b[1]) if ny < 0 else gd if ny > 0 else -(b[3] - b[1]) / 2
            dx, dy, anchor = (left - b[0]) * U, (top - b[1]) * U, 'start'
        # KICE point names are the equation font's upright capitals at the formula size (2026 수능 q14)
        self.add(dict(type='text', x=c[0] + dx, y=c[1] + dy, s=it['label'], size=ls * U, font=font,
                      anchor=anchor, sx=1.0))

    def i_math(self, it):
        at = self.pt(self.get(it['at'])) if isinstance(it['at'], str) or len(it['at']) != 2 or it.get('world', True) \
            else [it['at'][0] * U, it['at'][1] * U]
        self.math(it['math'], at, it.get('size', self.st['math_size']), it.get('anchor', 'start'))

    def i_sphere(self, it):
        """a shaded ball as KICE draws it (measured; see PROV ball_gray in values/figure.py): a centred radial
        gradient, gray 254 at the centre falling linearly to 218 at the rim (of 255), thin outline; lines are drawn over it"""
        c, r = self.get(it['sphere']), it['r']
        k = self.kx
        cc = self.pt(c)
        n = 32
        if it.get('light') == 'ul':
            # small balls (2026 수능 확통 상자 그림): highlight up-left, gray ~238 there to ~172 at the lower-right rim;
            # shrinking circles whose centres drift toward the highlight at (-0.45r, -0.45r)
            R = r * k * U
            for i in range(n + 1):
                t = i / n
                cx, cy = cc[0] - 0.45 * R * t, cc[1] - 0.45 * R * t
                g0, g1 = it.get('gray', [172, 238])          # rim (lower right), highlight
                g = g0 + (g1 - g0) * t ** 0.8
                self.add(dict(type='circle', cx=cx, cy=cy, r=max(0.01, R * (1 - 0.92 * t)), fill=g / 255, stroke=None))
        else:
            for i in range(n, 0, -1):
                t = i / n
                self.add(dict(type='circle', cx=cc[0], cy=cc[1], r=r * k * U * t, fill=(254 - 36 * t) / 255, stroke=None))
        self.add(dict(type='circle', cx=cc[0], cy=cc[1], r=r * k * U, stroke=0, sw=it.get('w', 0.45) * U))

    # -------------------------------------------------------------- space figures
    def _view(self):
        """unit vector toward the viewer for the current projection (rows of the linear map, crossed)"""
        vw = self.s.get('view', {})
        if 'matrix' in vw:
            M = np.asarray(vw['matrix'], float).reshape(2, 3)
            v = np.cross(M[0], M[1])          # sign: set "toward" in the spec if the hidden side comes out wrong
            v = v * vw.get('toward', 1)
            return v / np.linalg.norm(v)
        if 'oblique' in vw:
            a, k = math.radians(vw['oblique']), vw.get('depth', 0.5)
            r1, r2 = np.array([1, k * math.cos(a), 0]), np.array([0, k * math.sin(a), 1])
        else:
            az, el = math.radians(vw.get('azim', 30)), math.radians(vw.get('elev', 20))
            r1 = np.array([math.cos(az), -math.sin(az), 0])
            r2 = np.array([-math.sin(el) * math.sin(az), -math.sin(el) * math.cos(az), math.cos(el)])
            v = -np.cross(r1, r2)             # = (sin az cos el, cos az cos el, sin el): +y' comes forward
            return v / np.linalg.norm(v)
        v = np.cross(r1, r2)
        return v / np.linalg.norm(v)

    def i_solid(self, it):
        """convex polyhedron: faces = list of point-name strings; an edge is drawn solid when it borders a face
        turned toward the viewer, dashed (KICE hidden line) otherwise"""
        faces = [self.names(f) for f in it['solid']]
        cen = np.mean([self.P3[n] for f in faces for n in f], axis=0)
        view = self._view()
        front = []
        for f in faces:
            p = [self.P3[n] for n in f]
            nrm = np.cross(p[1] - p[0], p[2] - p[0])
            if np.dot(nrm, np.mean(p, axis=0) - cen) < 0:
                nrm = -nrm                    # outward
            front.append(np.dot(nrm, view) > 1e-9)
        edges = {}
        for f, fr in zip(faces, front):
            for a, b in zip(f, f[1:] + f[:1]):
                k = tuple(sorted((a, b)))
                edges[k] = edges.get(k, False) or fr
        for (a, b), vis in sorted(edges.items()):
            if (a, b) in {tuple(sorted(self.names(e))) for e in it.get('skip', [])}:
                continue
            self.polyline([self.P[a], self.P[b]], dict(it, hidden=not vis), self.st['line_w'])

    def _circle3(self, c, r, axis, n=360):
        axis = np.asarray(axis, float); axis /= np.linalg.norm(axis)
        u = np.cross(axis, [1, 0, 0] if abs(axis[0]) < 0.9 else [0, 1, 0]); u /= np.linalg.norm(u)
        v = np.cross(axis, u)
        ts = np.linspace(0, 2 * math.pi, n + 1)
        return [np.asarray(c, float) + r * (math.cos(t) * u + math.sin(t) * v) for t in ts]

    def _ring(self, pts3, it, behind_dir):
        """draw a 3-D closed curve: the part on the far side (dot with behind_dir < 0; behind_dir points to the viewer) dashed"""
        view = self._view()
        runs, cur, cur_h = [], [], None
        cen = np.mean(pts3, axis=0)
        for p in pts3:
            h = np.dot(p - cen, behind_dir) < -1e-9
            if cur_h is None or h == cur_h:
                cur.append(p)
            else:
                runs.append((cur_h, cur + [p])); cur = [p]
            cur_h = h
        runs.append((cur_h, cur))
        for h, run in runs:
            self.polyline([self.proj(p) for p in run], dict(it, hidden=h and not it.get('all_solid')), self.st['line_w'])

    def i_seg3(self, it):
        """3-D polyline from coordinates: "seg3": [[x,y,z], ...]"""
        self.polyline([self.proj(np.asarray(p, float)) for p in it['seg3']], it, it.get('w', self.st['line_w']))

    def i_arrow3(self, it):
        """KICE arrowhead at a 3-D tip pointing along a 3-D direction: "arrow3": [x,y,z], "dir": [dx,dy,dz]"""
        tip = np.asarray(it['arrow3'], float)
        a, b = np.array(self.pt(self.proj(tip))), np.array(self.pt(self.proj(tip - 0.01 * np.asarray(it['dir'], float))))
        self.arrow(a.tolist(), (a - b).tolist())

    def i_curve3(self, it):
        """3-D parametric curve: "curve3": [x(t), y(t), z(t)] expressions in t, "t": [a, b]"""
        fx, fy, fz = (self._fn(re.sub(r'\bt\b', 'x', e)) for e in it['curve3'])
        ts = np.linspace(*it['t'], 400)
        pts = [self.proj(np.array([float(fx(t)), float(fy(t)), float(fz(t))])) for t in ts]
        self.polyline(pts, it, it.get('w', self.st['curve_w']))

    def i_face(self, it):
        """filled 3-D polygon: "face": list of [x,y,z] or point names, "fill": gray 0..1, optional outline"""
        pts = [self.P3[p] if isinstance(p, str) else np.asarray(p, float) for p in it['face']]
        self.polyline([self.proj(p) for p in pts], dict(it, nostroke=not it.get('stroke_on')), self.st['line_w'], closed=True,
                      fill=it.get('fill', 0.85))

    def i_cylinder(self, it):
        """{"cylinder": [base centre xyz], "r":, "h":, "axis": [0,0,1]} or cone with "cone": true (apex at top)"""
        c0 = np.asarray(it['cylinder'], float)
        axis = np.asarray(it.get('axis', [0, 0, 1]), float); axis /= np.linalg.norm(axis)
        r, h = it['r'], it['h']
        c1 = c0 + h * axis
        view = self._view()
        # silhouette generators: directions in the base plane perpendicular to the view
        s = np.cross(axis, view)
        if np.linalg.norm(s) < 1e-9: s = np.array([1, 0, 0.0])
        s /= np.linalg.norm(s)
        toward = np.cross(s, axis)            # in-plane direction pointing to the viewer side
        if np.dot(toward, view) < 0: toward = -toward
        top_visible = np.dot(axis, view) > 0
        base = self._circle3(c0, r, axis)
        # the base ring: its back half hidden when we look from above; whole ring visible from below
        self._ring(base, dict(it, all_solid=not top_visible), toward)   # seen from above: back half of the base hidden
        if not it.get('cone'):
            top = self._circle3(c1, r, axis)
            self._ring(top, dict(it, all_solid=top_visible), toward)
            for sg in (1, -1):
                self.polyline([self.proj(c0 + sg * r * s), self.proj(c1 + sg * r * s)], it, self.st['line_w'])
        else:
            for sg in (1, -1):
                self.polyline([self.proj(c0 + sg * r * s), self.proj(c1)], it, self.st['line_w'])

    def i_hyperbola(self, it):
        """x^2/a^2 - y^2/b^2 = 1 (or "vertical": true for y^2/a^2 - x^2/b^2 = 1), centre "at", clipped to the window"""
        a, b = it['a'], it['b']
        cx, cy = it.get('at', [0, 0])
        x0, x1, y0, y1 = self.win
        T = math.asinh(max(abs(x0 - cx), abs(x1 - cx), abs(y0 - cy), abs(y1 - cy)) / min(a, b)) + 0.1
        ts = np.linspace(-T, T, 800)
        for sg in (1, -1):
            if it.get('vertical'):
                pts = np.stack([cx + b * np.sinh(ts), cy + sg * a * np.cosh(ts)], 1)
            else:
                pts = np.stack([cx + sg * a * np.cosh(ts), cy + b * np.sinh(ts)], 1)
            ok = (pts[:, 0] >= x0) & (pts[:, 0] <= x1) & (pts[:, 1] >= y0) & (pts[:, 1] <= y1)
            run = []
            for p, o in zip(pts, ok):
                if o: run.append(p)
                elif run:
                    self.polyline(run, it, self.st['curve_w']); run = []
            if run: self.polyline(run, it, self.st['curve_w'])


def compile_spec(spec):
    if isinstance(spec, str):
        spec = figure.load_scene(spec) if spec.endswith('.json') else json.loads(spec)
    return Fig(spec).build()


def main(argv):
    cmd, src, out = argv[1], argv[2], argv[3]
    scene = compile_spec(figure.load_scene(src))
    if cmd == 'scene':
        json.dump(scene, open(out, 'w'), indent=1)
    elif cmd == 'render':
        scale = float(argv[argv.index('--scale') + 1]) if '--scale' in argv else 4.0
        figure.render_pixmap(scene, scale / U).save(out)
    elif cmd == 'pdf':
        figure.write_pdf(scene, out, scene['size'][0] / U)
    errs = [e for e in figure.check(scene) if e[0] == 'error']
    if errs:
        print(errs[:10])


if __name__ == '__main__':
    main(sys.argv)
