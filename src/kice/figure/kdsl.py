"""Figure DSL reader and geometry solver.

Reads the ClassGeo-style figure language (one `id: Constructor(args)` per line, @-directives in the header,
an ---annotations--- section) and computes every point, line, circle and curve. Written from the public
description of the language and checked against observed output only; no other implementation's code is used.

Scope: plane figures of the common math subjects. Solid-geometry and conic-section constructors (the 기하
course) are refused with a clear error, as are numeric constraints. Vector is kept: it is only an arrow.

    sc = solve(text)            # -> Scene
    sc.obj['P']                 # Point / Line / Circle / Arc / Curve / Polygon / None (undefined, e.g. no intersection)
"""
import math, re
import numpy as np


class DSLError(Exception):
    pass


GEOMETRY_COURSE = {'Ellipse', 'Hyperbola', 'Conic5', 'ConicTangent', 'AsymptotePoint', 'Point3D', 'Scene3D',
                   'Sphere', 'Plane', 'Box', 'Cylinder', 'Line3D', 'SpherePlane', 'QuadraticFD', 'QuadFDTangent',
                   'QuadFDParallelTangent'}

# ------------------------------------------------------------------------------------------------ expressions
FUNCS = dict(sin=np.sin, cos=np.cos, tan=np.tan, asin=np.arcsin, acos=np.arccos, atan=np.arctan, arcsin=np.arcsin,
             arccos=np.arccos, arctan=np.arctan, sinh=np.sinh, cosh=np.cosh, tanh=np.tanh, exp=np.exp, ln=np.log,
             log=np.log, log10=np.log10, log2=np.log2, abs=np.abs, sqrt=np.sqrt, floor=np.floor, ceil=np.ceil,
             sign=np.sign)
CONSTS = dict(e=math.e, pi=math.pi)
_TOK = re.compile(r'\s*(?:(\d+\.?\d*(?:[eE][-+]?\d+)?|\.\d+(?:[eE][-+]?\d+)?)|([A-Za-z_]\w*)|(\*\*|[-+*/^(),]))')


def compile_expr(src, var, names):
    """'x^2/4-3' -> vectorised f(var). Names: the variable, FUNCS, e/pi and the given scalars. A product must be
    written with '*': '2x' is refused (raises DSLError), as is anything that is not arithmetic."""
    pos, out, prev = 0, [], None
    src = src.strip()
    while pos < len(src):
        m = _TOK.match(src, pos)
        if not m or m.end() == pos:
            raise DSLError('cannot read expression %r at %r' % (src, src[pos:pos + 8]))
        num, name, op = m.groups()
        pos = m.end()
        if num is not None:
            if prev in ('num', 'name', ')'): raise DSLError('expression %r: write products with * (%r)' % (src, num))
            out.append(num); prev = 'num'
        elif name is not None:
            if prev in ('num', 'name', ')'): raise DSLError('expression %r: write products with * (%r)' % (src, name))
            if name == var: out.append('_v')
            elif name in FUNCS: out.append('_f_' + name)
            elif name in names: out.append('_s_' + name)
            elif name in CONSTS: out.append('_c_' + name)
            else: raise DSLError('expression %r: unknown name %r (declare it with @const or @let)' % (src, name))
            prev = 'fn' if name in FUNCS else 'name'
        else:
            if op == '(' and prev in ('num', 'name', ')'): raise DSLError('expression %r: write products with *' % src)
            out.append('**' if op in ('^', '**') else op)
            prev = ')' if op == ')' else op
    code = ' '.join(out)
    try:
        c = compile(code, '<expr>', 'eval')
    except SyntaxError:
        raise DSLError('expression %r is not well formed' % src)
    env = {'__builtins__': {}}
    env.update({'_f_' + k: v for k, v in FUNCS.items()})
    env.update({'_c_' + k: v for k, v in CONSTS.items()})
    env.update({'_s_' + k: float(v) for k, v in names.items()})

    def f(v):
        a = np.asarray(v, float)
        with np.errstate(all='ignore'):
            r = eval(c, env, {'_v': a})
        return np.asarray(r, float) * np.ones_like(a)
    try:
        f(np.array([0.37]))
    except Exception as ex:
        raise DSLError('expression %r: %s' % (src, ex))
    return f


def scalar(src, names):
    """a constant expression -> float"""
    v = float(compile_expr(src, '\0', names)(np.array([0.0]))[0])
    if not math.isfinite(v): raise DSLError('%r is not a finite number' % src)
    return v


# ------------------------------------------------------------------------------------------------ objects
class Point:
    kind = 'point'
    def __init__(self, x, y): self.p = np.array([float(x), float(y)])
    def __repr__(self): return 'Point(%.6g, %.6g)' % tuple(self.p)


class Line:
    """kind: 'line' | 'segment' | 'ray'; through p and q (q - p gives the direction and the t scale)"""
    def __init__(self, p, q, kind, arrow=False):
        self.p, self.q, self.kind, self.arrow = np.asarray(p, float), np.asarray(q, float), kind, arrow
    def ok(self, t, eps=1e-9):
        return self.kind == 'line' or (t >= -eps and (self.kind == 'ray' or t <= 1 + eps))
    def at(self, t): return self.p + t * (self.q - self.p)


class Circle:
    kind = 'circle'
    def __init__(self, c, r): self.c, self.r = np.asarray(c, float), float(r)
    def at(self, t): return self.c + self.r * np.array([math.cos(2 * math.pi * t), math.sin(2 * math.pi * t)])


class Arc:
    """from angle a0 sweeping `sweep` radians (positive = counterclockwise)"""
    kind = 'arc'
    def __init__(self, c, r, a0, sweep): self.c, self.r, self.a0, self.sweep = np.asarray(c, float), float(r), a0, sweep
    def at(self, t):
        a = self.a0 + t * self.sweep
        return self.c + self.r * np.array([math.cos(a), math.sin(a)])
    def has(self, q, eps=1e-9):
        a = math.atan2(q[1] - self.c[1], q[0] - self.c[0])
        d = (a - self.a0) % (2 * math.pi) if self.sweep >= 0 else (self.a0 - a) % (2 * math.pi)
        return d <= abs(self.sweep) + eps or d >= 2 * math.pi - eps


class Curve:
    """a path given by u in [0, 1] -> (x, y) (vectorised). func: (f, xmin, xmax) when it is a graph y = f(x).
    poly: polynomial coefficients (highest first) of a Quadratic graph, whose tangents and line
    intersections are taken on the whole polynomial, not only the drawn stretch."""
    kind = 'curve'
    def __init__(self, xy, func=None, poly=None): self.xy, self.func, self.poly = xy, func, poly
    def at(self, t):
        q = self.xy(np.array([float(t)]))
        return q[:, 0]


class Polygon:
    kind = 'polygon'
    def __init__(self, pts): self.pts = [np.asarray(p, float) for p in pts]


def graph(f, x0, x1):
    def xy(u):
        x = x0 + np.asarray(u, float) * (x1 - x0)
        return np.vstack([x, f(x)])
    return Curve(xy, (f, x0, x1))


def param_curve(fx, fy, t0, t1):
    def xy(u):
        t = t0 + np.asarray(u, float) * (t1 - t0)
        return np.vstack([fx(t), fy(t)])
    return Curve(xy)


def mapped(src, M, b):
    """affine image x -> M x + b of a path"""
    M, b = np.asarray(M, float), np.asarray(b, float)
    if isinstance(src, Line): return Line(M @ src.p + b, M @ src.q + b, src.kind)
    return Curve(lambda u: M @ src_xy(src)(u) + b[:, None])


def src_xy(o):
    if isinstance(o, Curve): return o.xy
    if isinstance(o, Circle): return lambda u: o.c[:, None] + o.r * np.vstack([np.cos(2 * np.pi * u), np.sin(2 * np.pi * u)])
    if isinstance(o, Arc):
        return lambda u: o.c[:, None] + o.r * np.vstack([np.cos(o.a0 + u * o.sweep), np.sin(o.a0 + u * o.sweep)])
    if isinstance(o, Line): return lambda u: o.p[:, None] + np.asarray(u, float) * (o.q - o.p)[:, None]
    raise DSLError('not a path')


# ------------------------------------------------------------------------------------------------ numerics
def roots(h, a=0.0, b=1.0, n=4000):
    """zeros of a scalar function on [a, b]: sign changes on an n-step grid, refined by bisection; grid points that
    are exactly zero count too. Non-finite stretches never produce a zero."""
    u = np.linspace(a, b, n + 1)
    v = h(u)
    out = []
    for i in range(n + 1):
        if v[i] == 0: out.append(u[i])
    fin = np.isfinite(v)
    idx = np.nonzero(fin[:-1] & fin[1:] & (np.sign(v[:-1]) * np.sign(v[1:]) < 0))[0]
    for i in idx:
        lo, hi, flo = u[i], u[i + 1], v[i]
        for _ in range(80):
            mid = 0.5 * (lo + hi)
            fm = h(np.array([mid]))[0]
            if not math.isfinite(fm): break
            if fm == 0: lo = hi = mid; break
            if (fm > 0) == (flo > 0): lo, flo = mid, fm
            else: hi = mid
        out.append(0.5 * (lo + hi))
    out.sort()
    ded = []
    for r in out:
        if not ded or r - ded[-1] > 1e-9 * max(1.0, abs(b - a)): ded.append(r)
    return ded


def deriv(f, x, h=1e-5):
    x = np.asarray(x, float)
    return (-f(x + 2 * h) + 8 * f(x + h) - 8 * f(x - h) + f(x - 2 * h)) / (12 * h)


def by_xy(pts):
    return sorted(pts, key=lambda q: (round(float(q[0]), 7), float(q[1])))


def rot90(v): return np.array([-v[1], v[0]])


def unit(v):
    n = float(np.hypot(*v))
    if n < 1e-12: raise _Undefined()
    return v / n


class _Undefined(Exception):
    """the object exists but has no position for these inputs (no intersection, coincident points, ...)"""


# ------------------------------------------------------------------------------------------------ intersections
def _line_line(a, b):
    d1, d2 = a.q - a.p, b.q - b.p
    den = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(den) < 1e-12 * max(1.0, np.hypot(*d1) * np.hypot(*d2)): return []
    w = b.p - a.p
    s = (w[0] * d2[1] - w[1] * d2[0]) / den
    t = (w[0] * d1[1] - w[1] * d1[0]) / den
    return [a.at(s)] if a.ok(s) and b.ok(t) else []


def _line_circle(l, c, r):
    d = l.q - l.p
    f = l.p - c
    A, B, C = d @ d, 2 * f @ d, f @ f - r * r
    disc = B * B - 4 * A * C
    if disc < -1e-12 * max(1.0, B * B): return []
    disc = math.sqrt(max(disc, 0.0))
    ts = [(-B - disc) / (2 * A), (-B + disc) / (2 * A)] if disc > 0 else [-B / (2 * A)]
    return [(l.at(t)) for t in ts if l.ok(t)]


def _circle_circle(c1, r1, c2, r2):
    d = float(np.hypot(*(c2 - c1)))
    if d < 1e-12 or d > r1 + r2 + 1e-12 or d < abs(r1 - r2) - 1e-12: return []
    a = (r1 * r1 - r2 * r2 + d * d) / (2 * d)
    h = math.sqrt(max(r1 * r1 - a * a, 0.0))
    e = (c2 - c1) / d
    m = c1 + a * e
    return [m] if h < 1e-12 else [m + h * rot90(e), m - h * rot90(e)]


def _round(o):
    return (o.c, o.r) if isinstance(o, (Circle, Arc)) else None


def _keep(o, q):
    if isinstance(o, Arc): return o.has(q)
    return True


def _curve_vs(cu, o):
    """points where curve cu meets o (line / circle / arc)"""
    xy = cu.xy
    if isinstance(o, Line):
        d = o.q - o.p
        h = lambda u: d[0] * (xy(u)[1] - o.p[1]) - d[1] * (xy(u)[0] - o.p[0])
        out = []
        for u in roots(h):
            q = xy(np.array([u]))[:, 0]
            t = float((q - o.p) @ d / (d @ d))
            if o.ok(t): out.append(q)
        return out
    c, r = _round(o)
    h = lambda u: ((xy(u) - c[:, None]) ** 2).sum(0) - r * r
    return [q for q in (xy(np.array([u]))[:, 0] for u in roots(h)) if _keep(o, q)]


def _curve_curve(a, b):
    if a.func and b.func:
        f, x0, x1 = a.func
        g, y0, y1 = b.func
        lo, hi = max(x0, y0), min(x1, y1)
        if lo > hi: return []
        return [np.array([x, f(np.array([x]))[0]]) for x in roots(lambda x: f(x) - g(x), lo, hi)]
    if b.func and not a.func: a, b = b, a
    if a.func:                                   # graph vs parametric: y(u) - f(x(u)) where x(u) is in the domain
        f, x0, x1 = a.func
        def h(u):
            q = b.xy(u)
            v = q[1] - f(q[0])
            return np.where((q[0] >= x0 - 1e-12) & (q[0] <= x1 + 1e-12), v, np.nan)
        return [b.xy(np.array([u]))[:, 0] for u in roots(h)]
    # two parametric paths: polyline crossings refined by Newton steps
    n = 2000
    u = np.linspace(0, 1, n + 1)
    P, Q = a.xy(u).T, b.xy(u).T
    out = []
    for i in range(n):
        p0, p1 = P[i], P[i + 1]
        if not (np.isfinite(p0).all() and np.isfinite(p1).all()): continue
        lo, hi = np.minimum(p0, p1), np.maximum(p0, p1)
        cand = np.nonzero((np.minimum(Q[:-1, 0], Q[1:, 0]) <= hi[0]) & (np.maximum(Q[:-1, 0], Q[1:, 0]) >= lo[0]) &
                          (np.minimum(Q[:-1, 1], Q[1:, 1]) <= hi[1]) & (np.maximum(Q[:-1, 1], Q[1:, 1]) >= lo[1]))[0]
        for j in cand:
            hit = _line_line(Line(p0, p1, 'segment'), Line(Q[j], Q[j + 1], 'segment'))
            if not hit: continue
            s = i / n + float(np.hypot(*(hit[0] - p0)) / max(np.hypot(*(p1 - p0)), 1e-300)) / n
            t = j / n + float(np.hypot(*(hit[0] - Q[j])) / max(np.hypot(*(Q[j + 1] - Q[j])), 1e-300)) / n
            for _ in range(30):
                fa, fb = a.xy(np.array([s]))[:, 0], b.xy(np.array([t]))[:, 0]
                ra = (a.xy(np.array([s + 1e-7]))[:, 0] - a.xy(np.array([s - 1e-7]))[:, 0]) / 2e-7
                rb = (b.xy(np.array([t + 1e-7]))[:, 0] - b.xy(np.array([t - 1e-7]))[:, 0]) / 2e-7
                J = np.column_stack([ra, -rb])
                if abs(np.linalg.det(J)) < 1e-14: break
                ds = np.linalg.solve(J, fb - fa)
                s, t = s + ds[0], t + ds[1]
                if abs(ds).max() < 1e-14: break
            if 0 <= s <= 1 and 0 <= t <= 1: out.append(a.xy(np.array([s]))[:, 0])
    ded = []
    for q in out:
        if all(np.hypot(*(q - e)) > 1e-7 for e in ded): ded.append(q)
    return ded


def _poly_line(cu, l):
    d = l.q - l.p
    if abs(d[0]) < 1e-12:
        x = l.p[0]
        cand = [np.array([x, np.polyval(cu.poly, x)])]
    else:
        m = d[1] / d[0]
        c = cu.poly.copy()
        c[-1] -= l.p[1] - m * l.p[0]
        c[-2] -= m
        cand = [np.array([x, np.polyval(cu.poly, x)]) for x in real_roots(c)]
    out = []
    for q in cand:
        t = float((q - l.p) @ d / (d @ d))
        if l.ok(t): out.append(q)
    return out


def real_roots(c):
    c = np.trim_zeros(np.asarray(c, float), 'f')
    if len(c) < 2: return []
    r = np.roots(c)
    scale = max(1.0, float(np.abs(r).max()) if len(r) else 1.0)
    return sorted(float(z.real) for z in r if abs(z.imag) <= 1e-9 * scale)


def intersections(a, b):
    if isinstance(a, Polygon) or isinstance(b, Polygon):
        raise DSLError('a Polygon is not an intersection source here; intersect its sides (declare them as Segments)')
    order = (Line, Circle, Arc, Curve)
    if order.index(type(a)) > order.index(type(b)): a, b = b, a
    if isinstance(a, Line):
        if isinstance(b, Line): return _line_line(a, b)
        if isinstance(b, Curve): return _poly_line(b, a) if b.poly is not None else _curve_vs(b, a)
        return [q for q in _line_circle(a, b.c, b.r) if _keep(b, q)]
    if isinstance(a, (Circle, Arc)):
        if isinstance(b, Curve): return _curve_vs(b, a)
        return [q for q in _circle_circle(a.c, a.r, b.c, b.r) if _keep(a, q) and _keep(b, q)]
    return _curve_curve(a, b)


def tangent_dir(o, q):
    """unit tangent of path o at its point q, in the direction of increasing t"""
    if isinstance(o, Line): return unit(o.q - o.p)
    if isinstance(o, Circle): return unit(rot90(q - o.c))
    if isinstance(o, Arc): return unit(rot90(q - o.c)) * (1 if o.sweep >= 0 else -1)
    u = closest_u(o, q)
    a, b = o.xy(np.array([u - 1e-6, u + 1e-6])).T
    return unit(b - a)


def closest_u(cu, q, n=4000):
    u = np.linspace(0, 1, n + 1)
    P = cu.xy(u)
    d = (P[0] - q[0]) ** 2 + (P[1] - q[1]) ** 2
    d[~np.isfinite(d)] = np.inf
    i = int(np.argmin(d))
    if not math.isfinite(d[i]): raise _Undefined()
    lo, hi = u[max(i - 1, 0)], u[min(i + 1, n)]
    g = lambda s: float(((cu.xy(np.array([s]))[:, 0] - q) ** 2).sum())
    for _ in range(100):                       # golden-section on the bracket
        m1, m2 = lo + 0.382 * (hi - lo), hi - 0.382 * (hi - lo)
        if g(m1) < g(m2): hi = m2
        else: lo = m1
    return 0.5 * (lo + hi)


def closest_point(o, q):
    if isinstance(o, Line):
        d = o.q - o.p
        t = float((q - o.p) @ d / (d @ d))
        if o.kind != 'line': t = max(t, 0.0) if o.kind == 'ray' else min(max(t, 0.0), 1.0)
        return o.at(t)
    if isinstance(o, Circle): return o.c + o.r * unit(q - o.c)
    if isinstance(o, Arc):
        cand = o.c + o.r * unit(q - o.c)
        if o.has(cand): return cand
        ends = [o.at(0), o.at(1)]
        return min(ends, key=lambda e: np.hypot(*(e - q)))
    if isinstance(o, Curve): return o.xy(np.array([closest_u(o, q)]))[:, 0]
    raise DSLError('ClosestPointOnPath needs a path')


# ------------------------------------------------------------------------------------------------ parsing
def strip_comment(line):
    q = False
    for i, c in enumerate(line):
        if c == '"': q = not q
        elif c == '#' and not q: return line[:i]
    return line


def split_top(s, sep=','):
    out, depth, q, cur = [], 0, False, ''
    for c in s:
        if c == '"': q = not q
        if not q:
            if c in '([': depth += 1
            elif c in ')]': depth -= 1
        if c == sep and depth == 0 and not q:
            out.append(cur.strip()); cur = ''
        else:
            cur += c
    if cur.strip() or out: out.append(cur.strip())
    return out


STMT = re.compile(r'^([A-Za-z_]\w*)\s*:\s*([A-Za-z_]\w*)\s*([(\[])(.*)([)\]])\s*$')
INLINE = re.compile(r'^([A-Za-z_]\w*)\s*([(\[])(.*)([)\]])$')
ID = re.compile(r'^[A-Za-z_]\w*$')


class Args:
    def __init__(self, ctor, body, line):
        self.ctor, self.line = ctor, line
        self.pos, self.kw = [], {}
        for a in split_top(body):
            m = re.match(r'^([A-Za-z_]\w*)\s*=\s*(.*)$', a, re.S)
            if m and not a.startswith('"'): self.kw[m.group(1)] = m.group(2).strip()
            elif a: self.pos.append(a)
        self.used = set()

    def err(self, msg): return DSLError('line %d: %s: %s' % (self.line, self.ctor, msg))

    def need_pos(self, n):
        if len(self.pos) < n: raise self.err('needs %d positional argument(s), got %d' % (n, len(self.pos)))

    def get(self, k, default=None):
        self.used.add(k)
        return self.kw.get(k, default)


class Scene:
    def __init__(self):
        self.frame = None
        self.axes = None
        self.names = {}            # @let / @solve / @const scalars
        self.consts = {}
        self.obj = {}              # id -> object or None (undefined)
        self.ctor = {}             # id -> constructor name
        self.args = {}             # id -> Args
        self.annotations = []      # (id, ctor, Args) of the annotations section
        self.order = []


def _num(s, sc, what, a):
    s = s.strip()
    if re.fullmatch(r'[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?', s): return float(s)
    if re.fullmatch(r'[-+*/().\deE ]+', s):     # numbers only, e.g. what ${k}/${u} leaves; KICEDraw would read 1.71/1.023 as 1.71
        try: return float(scalar(s, {}))
        except DSLError: pass
    raise a.err('%s must be a number (write expressions as ${...}), got %r' % (what, s))


def _unq(s, a, what):
    s = s.strip()
    if not (len(s) >= 2 and s[0] == '"' and s[-1] == '"'): raise a.err('%s must be a quoted string' % what)
    return s[1:-1]


def substitute(line, names, n):
    def rep(m):
        try:
            return repr(scalar(m.group(1), names))
        except DSLError as ex:
            raise DSLError('line %d: ${%s}: %s' % (n, m.group(1), ex))
    return re.sub(r'\$\{([^}]*)\}', rep, line)


def parse_directive(sc, s, n):
    m = re.match(r'^@(\w+)\s*:?\s*(.*)$', s)
    key, rest = m.group(1), m.group(2).strip()
    if key == 'frame':
        kv = dict(re.findall(r'(\w+)\s*=\s*([-+\d.eE]+)', rest))
        try:
            sc.frame = tuple(float(kv[k]) for k in ('x', 'y', 'width', 'height'))
        except KeyError:
            raise DSLError('line %d: @frame needs x=, y=, width=, height=' % n)
        if sc.frame[2] <= 0 or sc.frame[3] <= 0: raise DSLError('line %d: @frame width/height must be > 0' % n)
    elif key == 'axes':
        a = Args('@axes', rest, n)
        sc.axes = {k: v.strip().strip('"') for k, v in a.kw.items()}
    elif key == 'let':
        for part in split_top(rest):
            m2 = re.match(r'^([A-Za-z_]\w*)\s*=\s*(.+)$', part)
            if not m2: raise DSLError('line %d: @let needs name = expression' % n)
            try:
                sc.names[m2.group(1)] = scalar(m2.group(2), sc.names)
            except DSLError as ex:
                raise DSLError('line %d: @let %s' % (n, ex))
    elif key == 'solve':
        m2 = re.match(r'^([A-Za-z_]\w*)\s*=\s*root\s*\((.*)\)\s*$', rest)
        if not m2 or ';' not in m2.group(2): raise DSLError('line %d: @solve needs h = root(lo, hi; residual)' % n)
        var = m2.group(1)
        rng, res = m2.group(2).split(';', 1)
        lohi = split_top(rng)
        if len(lohi) != 2: raise DSLError('line %d: @solve root(lo, hi; residual)' % n)
        try:
            lo, hi = scalar(lohi[0], sc.names), scalar(lohi[1], sc.names)
            f = compile_expr(res, var, sc.names)
        except DSLError as ex:
            raise DSLError('line %d: @solve %s' % (n, ex))
        flo, fhi = f(np.array([lo]))[0], f(np.array([hi]))[0]
        if not (math.isfinite(flo) and math.isfinite(fhi)) or flo * fhi > 0:
            raise DSLError('line %d: @solve: the residual does not change sign on [%g, %g]' % (n, lo, hi))
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            fm = f(np.array([mid]))[0]
            if fm == 0: lo = hi = mid; break
            if (fm > 0) == (flo > 0): lo, flo = mid, fm
            else: hi = mid
        sc.names[var] = 0.5 * (lo + hi)
    elif key == 'const':
        for part in split_top(re.sub(r'\[[^\]]*\]', '', rest)):
            m2 = re.match(r'^([A-Za-z_]\w*)\s*=\s*([-+]?[\d.]+(?:[eE][-+]?\d+)?)$', part.strip())
            if not m2: raise DSLError('line %d: @const needs name=number [range]' % n)
            sc.consts[m2.group(1)] = float(m2.group(2))
    # @version, @created, @modified, @mathRenderer, @viewport, @tool: not geometry


def parse(text):
    """-> Scene with header parsed and statements listed (not yet solved)"""
    sc = Scene()
    section = 'objects'
    stmts = []
    for n, raw in enumerate(text.splitlines(), 1):
        s = strip_comment(raw).strip()
        if not s: continue
        if s.startswith('---'):
            name = s.strip('-').strip()
            if name not in ('constraints', 'annotations'): raise DSLError('line %d: unknown section %r' % (n, s))
            section = name
            continue
        if s.startswith('@'):
            if section != 'objects': raise DSLError('line %d: @-lines belong in the header' % n)
            parse_directive(sc, s, n)
            continue
        s = substitute(s, dict(sc.names), n)
        if section == 'constraints':
            raise DSLError('line %d: numeric constraints are not supported; build the relation with a constructor' % n)
        m = STMT.match(s)
        if not m: raise DSLError('line %d: expected "id: Constructor(...)", got %r' % (n, s[:60]))
        oid, ctor, br, body, cl = m.groups()
        if (br, cl) not in (('(', ')'), ('[', ']')): raise DSLError('line %d: unbalanced brackets' % n)
        if ctor in GEOMETRY_COURSE:
            raise DSLError('line %d: %s belongs to the geometry course (solids, conics), which is not supported' % (n, ctor))
        a = Args(ctor, body, n)
        if section == 'annotations' or ctor in ('Annotation', 'AngleAnnotation', 'SegmentStyle', 'Text', 'FillRegion'):
            sc.annotations.append((oid, ctor, a))
            continue
        if oid in sc.ctor: raise DSLError('line %d: id %r declared twice' % (n, oid))
        sc.ctor[oid] = ctor
        sc.args[oid] = a
        sc.order.append(oid)
    return sc


# ------------------------------------------------------------------------------------------------ solving
class Solver:
    def __init__(self, sc):
        self.sc = sc
        self.names = dict(sc.names, **sc.consts)

    # --- references
    def ref(self, s, a, want=None):
        """an id or inline constructor -> object (raises _Undefined when it has no position)"""
        s = s.strip()
        if ID.match(s):
            if s not in self.sc.ctor: raise a.err('%r is not declared' % s)
            self.build_id(s)                  # KICEDraw accepts ids declared further down; also records the dependency
            o = self.sc.obj[s]
            if o is None: raise _Undefined()
        else:
            m = INLINE.match(s)
            if not m: raise a.err('cannot read %r' % s)
            ctor, br, body, cl = m.groups()
            if ctor == 'Axis':
                ax = body.strip()
                if ax not in ('x', 'y'): raise a.err('Axis(x) or Axis(y)')
                o = Line((0, 0), (1, 0) if ax == 'x' else (0, 1), 'line')
            elif ctor == 'Segment':
                raise a.err('an inline Segment(...) is not an intersection source; declare the segment first')
            else:
                if ctor in GEOMETRY_COURSE: raise a.err('%s belongs to the geometry course, not supported' % ctor)
                o = self.build(ctor, Args(ctor, body, a.line))
        if want and not isinstance(o, want):
            raise a.err('%r is not a %s' % (s, '/'.join(w.__name__ for w in (want if isinstance(want, tuple) else (want,)))))
        return o

    def pt(self, s, a): return self.ref(s, a, Point).p

    def chain(self, s, a, n=None):
        parts = [p.strip() for p in s.split('->')]
        if n and len(parts) != n: raise a.err('expected %d points joined by ->, got %r' % (n, s))
        return [self.pt(p, a) for p in parts]

    def word(self, s, w, a):
        """'P about O' -> ('P', 'O')"""
        m = re.match(r'^(.*?)\s+%s\s+(.*)$' % w, s.strip())
        if not m: raise a.err('expected "... %s ..." in %r' % (w, s))
        return m.group(1).strip(), m.group(2).strip()

    def num(self, a, k, default=None):
        v = a.get(k)
        if v is None:
            if default is None: raise a.err('needs %s=' % k)
            return default
        return _num(v, self.sc, k, a)

    def index(self, pts, a, clamp=True):
        """Intersect clamps an index past the end to the last point; tangent searches give no point instead"""
        k = int(self.num(a, 'index', 0))
        if not pts or (not clamp and not 0 <= k < len(pts)): raise _Undefined()
        return pts[min(max(k, 0), len(pts) - 1)]

    def curve_of(self, s, a):
        o = self.ref(s, a, Curve)
        if not o.func: raise a.err('%r is not a function graph' % s)
        return o.func

    # --- constructors
    def build(self, c, a):
        P = a.pos
        if c == 'FreePoint':
            a.need_pos(2)
            return Point(_num(P[0], self.sc, 'x', a), _num(P[1], self.sc, 'y', a))
        if c == 'MidPoint':
            a.need_pos(2)
            return Point(*(0.5 * (self.pt(P[0], a) + self.pt(P[1], a))))
        if c == 'Division':
            a.need_pos(2)
            A, B = self.pt(P[0], a), self.pt(P[1], a)
            m, n = self.num(a, 'm'), self.num(a, 'n')
            kind = (a.get('kind') or 'internal').strip('"')
            if kind == 'internal':
                if m + n == 0: raise a.err('m + n must not be 0')
                return Point(*((n * A + m * B) / (m + n)))
            if kind == 'external':
                if m == n: raise a.err('external division needs m != n')
                return Point(*((m * B - n * A) / (m - n)))
            raise a.err('kind must be internal or external')
        if c in ('Centroid', 'Orthocenter'):
            a.need_pos(3)
            A, B, C = (self.pt(p, a) for p in P[:3])
            if c == 'Centroid': return Point(*((A + B + C) / 3))
            hits = _line_line(Line(A, A + rot90(C - B), 'line'), Line(B, B + rot90(C - A), 'line'))
            if not hits: raise _Undefined()
            return Point(*hits[0])
        if c == 'RotatePoint':
            a.need_pos(1)
            p, o = self.word(P[0], 'about', a)
            p, o = self.pt(p, a), self.pt(o, a)
            th = math.radians(self.num(a, 'angle'))
            d = p - o
            return Point(o[0] + d[0] * math.cos(th) - d[1] * math.sin(th), o[1] + d[0] * math.sin(th) + d[1] * math.cos(th))
        if c == 'TranslatePoint':
            a.need_pos(1)
            p, v = self.word(P[0], 'by', a)
            U, V = self.chain(v, a, 2)
            return Point(*(self.pt(p, a) + V - U))
        if c == 'DilatePoint':
            a.need_pos(1)
            p, o = self.word(P[0], 'about', a)
            p, o = self.pt(p, a), self.pt(o, a)
            return Point(*(o + self.num(a, 'factor') * (p - o)))
        if c == 'ReflectPoint':
            a.need_pos(1)
            if re.search(r'\sacross\s', P[0]):
                p, ax = self.word(P[0], 'across', a)
                A, B = self.chain(ax, a, 2)
                q = self.pt(p, a)
                f = closest_point(Line(A, B, 'line'), q) if np.hypot(*(B - A)) > 1e-12 else None
                if f is None: raise _Undefined()
                return Point(*(2 * f - q))
            p, o = self.word(P[0], 'about', a)
            return Point(*(2 * self.pt(o, a) - self.pt(p, a)))
        if c == 'Projection':
            a.need_pos(1)
            p, tgt = self.word(P[0], 'onto', a)
            q = self.pt(p, a)
            if re.fullmatch(r'Axis\(\s*x\s*\)', tgt): return Point(q[0], 0)
            if re.fullmatch(r'Axis\(\s*y\s*\)', tgt): return Point(0, q[1])
            A, B = self.chain(tgt, a, 2)
            if np.hypot(*(B - A)) < 1e-12: raise _Undefined()
            return Point(*closest_point(Line(A, B, 'line'), q))
        if c == 'PointOnPath':
            a.need_pos(1)
            o = self.ref(P[0], a)
            t = self.num(a, 't')
            if isinstance(o, Polygon): raise a.err('a Polygon is not a path here; put the point on one of its sides')
            if isinstance(o, Point): raise a.err('%r is a point, not a path' % P[0])
            q = o.at(t)
            if not np.isfinite(q).all(): raise _Undefined()
            return Point(*q)
        if c == 'Intersect':
            a.need_pos(2)
            return Point(*self.index(by_xy(intersections(self.ref(P[0], a), self.ref(P[1], a))), a))
        if c == 'ArcEnd':
            O, R = self.pt(a.get('center') or '', a), self.pt(a.get('radiusPoint') or '', a)
            r = float(np.hypot(*(R - O)))
            th = self.num(a, 'angle')
            return Point(O[0] + r * math.cos(th), O[1] + r * math.sin(th))
        if c == 'ClosestPointOnPath':
            a.need_pos(1)
            p, path = self.word(P[0], 'on', a)
            o = self.ref(path, a)
            if isinstance(o, (Polygon, Point)): raise a.err('needs a path')
            return Point(*closest_point(o, self.pt(p, a)))
        if c == 'DirectionalOffset':
            a.need_pos(2)
            A, B = self.chain(P[1], a, 2)
            return Point(*(self.pt(P[0], a) + self.num(a, 'offset') * unit(B - A)))
        if c == 'VectorOffset':
            a.need_pos(1)
            v = np.array([self.num(a, 'ux'), self.num(a, 'uy')])
            return Point(*(self.pt(P[0], a) + self.num(a, 'offset') * unit(v)))
        if c == 'PathTangentOffset':
            a.need_pos(2)
            q, path = self.word(P[1], 'on', a)
            o = self.ref(path, a)
            return Point(*(self.pt(P[0], a) + self.num(a, 'offset') * tangent_dir(o, self.pt(q, a))))
        if c == 'TangentLine':
            a.need_pos(1)
            q, path = self.word(P[0], 'on', a)
            o = self.ref(path, a)
            q = self.pt(q, a)
            return Point(*(q + self.num(a, 'offset') * tangent_dir(o, q)))
        if c == 'Tangent':
            a.need_pos(2)
            p, o = self.pt(P[0], a), self.ref(P[1], a, Circle)
            d = float(np.hypot(*(p - o.c)))
            if d < o.r - 1e-12: raise _Undefined()
            base = math.atan2(p[1] - o.c[1], p[0] - o.c[0])
            al = math.acos(min(1.0, o.r / d))
            k = min(max(int(self.num(a, 'index', 0)), 0), 1)
            th = base - al if k == 0 else base + al
            return Point(o.c[0] + o.r * math.cos(th), o.c[1] + o.r * math.sin(th))
        if c == 'ParallelTangent':
            a.need_pos(2)
            A, B = self.chain(P[0], a, 2)
            o = self.ref(P[1], a, Circle)
            nrm = rot90(unit(B - A))
            k = min(max(int(self.num(a, 'index', 0)), 0), 1)
            return Point(*(o.c + (o.r if k == 0 else -o.r) * nrm))
        if c in ('FuncTangent', 'QuadTangent', 'PolyTangent'):
            a.need_pos(2)
            p = self.pt(P[0], a)
            f, x0, x1 = self.curve_of(P[1], a)
            cu = self.ref(P[1], a)
            if cu.poly is not None:                  # f + f'(px - x) - py, exactly
                dc = np.polyder(cu.poly)
                c = np.polyadd(np.polysub(cu.poly, np.polymul(dc, [1.0, 0.0])), dc * p[0])
                c[-1] -= p[1]
                xs = real_roots(c)
            else:
                g = lambda x: f(x) + deriv(f, x) * (p[0] - x) - p[1]
                xs = roots(g, x0, x1)[:20]
            return Point(*self.index([np.array([x, f(np.array([x]))[0]]) for x in xs], a, clamp=False))
        if c in ('FuncParallelTangent', 'QuadParallelTangent', 'PolyParallelTangent'):
            a.need_pos(2)
            A, B = self.chain(P[0], a, 2)
            f, x0, x1 = self.curve_of(P[1], a)
            d = B - A
            if abs(d[0]) < 1e-12: raise _Undefined()
            m = d[1] / d[0]
            cu = self.ref(P[1], a)
            if cu.poly is not None:
                c = np.polyder(cu.poly).copy(); c[-1] -= m
                xs = real_roots(c)
            else:
                xs = roots(lambda x: deriv(f, x) - m, x0, x1)[:20]
            return Point(*self.index([np.array([x, f(np.array([x]))[0]]) for x in xs], a, clamp=False))
        # ---- lines
        if c in ('Segment', 'Line', 'Ray', 'Vector'):      # Vector: a segment drawn with an arrowhead at its end
            a.need_pos(1)
            A, B = self.chain(P[0], a, 2)
            if c not in ('Segment', 'Vector') and np.hypot(*(B - A)) < 1e-12: raise _Undefined()
            return Line(A, B, 'segment' if c == 'Vector' else c.lower(), arrow=c == 'Vector')
        if c == 'AngleBisector':
            a.need_pos(3)
            A, V, B = (self.pt(p, a) for p in P[:3])
            u = unit(A - V) + unit(B - V)
            if np.hypot(*u) < 1e-12: u = rot90(unit(A - V))
            if (a.get('kind') or 'internal').strip('"') == 'external': u = rot90(u)
            return Line(V, V + u, 'line')
        if c in ('ParallelLine', 'PerpendicularLine'):
            a.need_pos(2)
            T = self.pt(P[0], a)
            A, B = self.chain(P[1], a, 2)
            d = unit(B - A)
            return Line(T, T + (d if c == 'ParallelLine' else rot90(d)), 'line')
        if c == 'Polygon':
            a.need_pos(1)
            pts = self.chain(P[0], a)
            if len(pts) < 3: raise a.err('needs at least 3 vertices')
            return Polygon(pts)
        # ---- circles
        if c == 'Circle':
            if a.get('center') is None: raise a.err('needs center=')
            O = self.pt(a.get('center'), a)
            if a.get('through') is not None: return Circle(O, float(np.hypot(*(self.pt(a.get('through'), a) - O))))
            r = self.num(a, 'radius')
            if r <= 0: raise a.err('radius must be > 0')
            return Circle(O, r)
        if c == 'Circumcircle':
            a.need_pos(3)
            A, B, C = (self.pt(p, a) for p in P[:3])
            hits = _line_line(Line(0.5 * (A + B), 0.5 * (A + B) + rot90(B - A), 'line'),
                              Line(0.5 * (B + C), 0.5 * (B + C) + rot90(C - B), 'line'))
            if not hits: raise _Undefined()
            return Circle(hits[0], float(np.hypot(*(A - hits[0]))))
        if c == 'Incircle':
            a.need_pos(3)
            L = [Line(*self.chain(p, a, 2), 'line') for p in P[:3]]
            V = []
            for i, j in ((1, 2), (2, 0), (0, 1)):
                h = _line_line(L[i], L[j])
                if not h: raise _Undefined()
                V.append(h[0])
            s = [float(np.hypot(*(V[(i + 1) % 3] - V[(i + 2) % 3]))) for i in range(3)]
            if sum(s) < 1e-12: raise _Undefined()
            I = (s[0] * V[0] + s[1] * V[1] + s[2] * V[2]) / sum(s)
            area = abs((V[1][0] - V[0][0]) * (V[2][1] - V[0][1]) - (V[2][0] - V[0][0]) * (V[1][1] - V[0][1])) / 2
            return Circle(I, 2 * area / sum(s))
        if c == 'Arc':
            O, A, B = (self.pt(a.get(k) or '', a) for k in ('center', 'start', 'end'))
            r = float(np.hypot(*(A - O)))
            if r < 1e-12: raise _Undefined()
            a0 = math.atan2(A[1] - O[1], A[0] - O[0])
            a1 = math.atan2(B[1] - O[1], B[0] - O[0])
            dr = (a.get('direction') or 'ccw').strip('"')
            if dr not in ('ccw', 'cw'): raise a.err('direction must be ccw or cw')
            sw = (a1 - a0) % (2 * math.pi)
            return Arc(O, r, a0, sw if dr == 'ccw' else sw - 2 * math.pi)
        # ---- graphs
        if c in ('Function', 'FunctionGraph'):
            a.need_pos(1)
            f = compile_expr(_unq(P[0], a, 'expression'), 'x', self.names)
            x0, x1 = self.num(a, 'xMin'), self.num(a, 'xMax')
            if x1 <= x0: raise a.err('xMax must be > xMin')
            for k in ('startMark', 'endMark'):
                v = a.get(k)
                if v is not None and v.strip('"') not in ('open', 'closed', 'none'): raise a.err('%s: open|closed|none' % k)
            return graph(f, x0, x1)
        if c in ('ParametricCurve', 'Parametric'):
            a.need_pos(2)
            fx = compile_expr(_unq(P[0], a, 'x(t)'), 't', self.names)
            fy = compile_expr(_unq(P[1], a, 'y(t)'), 't', self.names)
            t0, t1 = self.num(a, 'tMin'), self.num(a, 'tMax')
            if t1 <= t0: raise a.err('tMax must be > tMin')
            return param_curve(fx, fy, t0, t1)
        if c in ('Quadratic', 'Polynomial'):
            pts = [self.pt(p, a) for p in P]
            if c == 'Quadratic' and len(pts) != 3: raise a.err('needs 3 points')
            if len(pts) < 2: raise a.err('needs at least 2 points')
            xs = np.array([q[0] for q in pts]); ys = np.array([q[1] for q in pts])
            if len(set(np.round(xs, 12))) != len(xs): raise _Undefined()
            coef = np.linalg.solve(np.vander(xs), ys)
            f = lambda x, coef=coef: np.polyval(coef, np.asarray(x, float))
            pad = max(5.0, float(xs.max() - xs.min()) / 2)       # drawn stretch: observed rule
            g = graph(f, float(xs.min()) - pad, float(xs.max()) + pad)
            if c == 'Quadratic': g.poly = coef      # observed: Quadratic tangents/line hits use the whole parabola,
            return g                                # Polynomial ones only the drawn stretch
        if c in ('RotateCurve', 'TranslateCurve', 'DilateCurve', 'ReflectCurve'):
            a.need_pos(1)
            if c == 'TranslateCurve':
                s, v = self.word(P[0], 'by', a)
                U, V = self.chain(v, a, 2)
                return mapped(self.ref(s, a), np.eye(2), V - U)
            if c == 'ReflectCurve' and re.search(r'\sacross\s', P[0]):
                s, ax = self.word(P[0], 'across', a)
                A, B = self.chain(ax, a, 2)
                d = unit(B - A)
                M = 2 * np.outer(d, d) - np.eye(2)
                return mapped(self.ref(s, a), M, A - M @ A)
            s, o = self.word(P[0], 'about', a)
            O = self.pt(o, a)
            if c == 'RotateCurve':
                th = math.radians(self.num(a, 'angle'))
                M = np.array([[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]])
            elif c == 'DilateCurve':
                M = self.num(a, 'factor') * np.eye(2)
            else:
                M = -np.eye(2)
            return mapped(self.ref(s, a), M, O - M @ O)
        raise a.err('unknown constructor')

    def build_id(self, oid):
        stack = self.__dict__.setdefault('_stack', [])
        if stack: self.sc.deps[stack[-1]].add(oid)
        if oid in self.sc.obj: return
        if oid in stack: raise self.sc.args[oid].err('%r depends on itself' % oid)
        stack.append(oid)
        try:
            self.sc.obj[oid] = self.build(self.sc.ctor[oid], self.sc.args[oid])
        except _Undefined:
            self.sc.obj[oid] = None
        finally:
            stack.pop()

    def run(self):
        sc = self.sc
        sc.deps = {oid: set() for oid in sc.order}
        for oid in sc.order: self.build_id(oid)
        # KICEDraw resolves the file in passes: each pass takes, in file order, every statement whose ids are all
        # resolved by then; the rest wait for the next pass. Objects are drawn in that order (measured: a segment
        # whose end points are declared below it is drawn after everything else).
        sc.draw_order, done, todo = [], set(), list(sc.order)
        while todo:
            later = []
            for oid in todo:
                if sc.deps[oid] <= done: done.add(oid); sc.draw_order.append(oid)
                else: later.append(oid)
            if len(later) == len(todo): raise sc.args[later[0]].err('circular reference')
            todo = later
        return sc


def solve(text):
    return Solver(parse(text)).run()


if __name__ == '__main__':
    import sys, json
    sc = solve(open(sys.argv[1], encoding='utf-8').read())
    want = sys.argv[2:] or [k for k, v in sc.obj.items() if isinstance(v, Point)]
    print(json.dumps({k: (list(map(float, sc.obj[k].p)) if isinstance(sc.obj.get(k), Point) else None) for k in want}))
