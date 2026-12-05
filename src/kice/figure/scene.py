"""Vector figure engine: renders hand-written JSON scenes into PDF pages as pure vector content.

Design: a scene is compiled into one raw PDF content stream on a temporary page whose size is the
scene canvas (1 scene unit = 1 pt, y flipped once with `cm` so the stream works in y-down scene
coordinates). Group transforms are `cm` operators and clips are `re W n` inside `q ... Q`, so
nesting is exact. Arcs, circles and ellipses become cubic Beziers. Text is real text: TrueType
fonts are embedded with page.insert_font (Type0 / Identity-H, ToUnicode included) and glyph ids are
written directly. The temporary page is then placed with page.show_pdf_page, which wraps it in a
Form XObject (still vector, clipped to the canvas, uniformly scaled and centred into the rect).

CLI:  python -m kice.figure.scene render|compare|check|pdf ...
"""
import argparse, json, math, re, sys

import pymupdf

from kice import fonts
FONT_FILES = {
    "sans": fonts.path("gr"),
    "sans-bold": fonts.path("g"),
    "serif": fonts.path("r"),
    "serif-bold": fonts.path("ub"),
    "display": fonts.path("h"),
    # the real KICE sans faces (converted from HFT; they sit 0.05em low, see RAISE)
    "kice-sans": fonts.path("jg"),
    "kice-sans-bold": fonts.path("tg"),
    "round-hand": fonts.path("gaegu"),      # rounded hand lettering (memo cards), OFL
    "hy-postcard": fonts.path("po"),        # HY엽서M (memo cards)
    # math labels in figures (KICE's equation font is a Times design; Liberation Serif has Times' metrics)
    "math-it": fonts.path("li"),
    "math-rm": fonts.path("lr"),
    # KICE's own equation font (Hancom's HYHWPEQ.TTF)
    "kice-eq": fonts.path("eq"),
    # glyphs the equation font (HYHWPEQ) lacks: Hangul inside formulas, and math symbols such as in/subset/pm
    "kice-text": fonts.path("sm"),
    "lm-math": fonts.path("lm"),
}
RAISE = {"kice-sans": 0.05, "kice-sans-bold": 0.05}   # baseline correction in em
FALLBACK = {"sans": "UnDotum.ttf", "sans-bold": "UnDotum.ttf", "display": "UnDotum.ttf",
            "serif": "UnBatang.ttf", "serif-bold": "UnBatang.ttf",
            "kice-sans": "UnDotum.ttf", "kice-sans-bold": "UnDotum.ttf", "round-hand": "UnDotum.ttf", "hy-postcard": "UnDotum.ttf",
            "math-it": "UnBatang.ttf", "math-rm": "UnBatang.ttf", "kice-eq": "UnBatang.ttf", "kice-text": "UnBatang.ttf",
            "lm-math": "UnBatang.ttf"}

COMMON = {"type", "fill", "stroke", "sw", "dash", "opacity", "join", "cap"}
KEYS = {
    "rect": {"x", "y", "w", "h", "r"},
    "line": {"x1", "y1", "x2", "y2"},
    "polyline": {"points"},
    "polygon": {"points"},
    "circle": {"cx", "cy", "r"},
    "ellipse": {"cx", "cy", "rx", "ry", "rot"},
    "path": {"d", "evenodd"},
    "text": {"x", "y", "s", "lines", "lh", "size", "font", "anchor", "sx", "track", "fit", "rot"},
    "group": {"translate", "scale", "rotate", "clip", "items"},
    "use": {"use", "translate", "scale", "rotate", "clip"},
}
JOINS = {"miter": 0, "round": 1, "bevel": 2}
CAPS = {"butt": 0, "round": 1, "square": 2}
KAPPA = 0.5522847498


class SceneError(Exception):
    pass


# ------------------------------------------------------------------ loading
def loads_relaxed(text):
    """JSON with // and /* */ comments and trailing commas. Newlines are kept so that
    json error line numbers still match the file."""
    out, i, n, in_str = [], 0, len(text), False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1]); i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True; out.append(c)
        elif text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
            continue
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append("\n" * text.count("\n", i, j)); i = j
            continue
        elif c == ",":
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j < n and text[j] in "]}":  # trailing comma: drop it
                i += 1
                continue
            out.append(c)
        else:
            out.append(c)
        i += 1
    try:
        return json.loads("".join(out))
    except json.JSONDecodeError as e:
        raise SceneError(f"scene is not valid JSON: {e.msg} at line {e.lineno} column {e.colno}")


def load_scene(src):
    if isinstance(src, dict):
        return src
    with open(src, encoding="utf-8") as f:
        return loads_relaxed(f.read())


# ------------------------------------------------------------ path geometry
NUM = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
NARGS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}


def arc_to_cubics(x1, y1, rx, ry, phi_deg, large, sweep, x2, y2):
    """SVG endpoint arc -> list of ('C', ...) cubic segments (SVG spec F.6.5/F.6.6).
    In y-down coordinates sweep=1 runs clockwise on screen."""
    if (x1, y1) == (x2, y2):
        return []
    rx, ry = abs(rx), abs(ry)
    if rx == 0 or ry == 0:
        return [("L", x2, y2)]
    phi = math.radians(phi_deg)
    co, si = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    xp, yp = co * dx + si * dy, -si * dx + co * dy
    lam = xp * xp / (rx * rx) + yp * yp / (ry * ry)
    if lam > 1:  # radii too small to reach the end point: scale them up
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num = rx * rx * ry * ry - rx * rx * yp * yp - ry * ry * xp * xp
    den = rx * rx * yp * yp + ry * ry * xp * xp
    k = math.sqrt(max(0.0, num / den))
    if large == sweep:
        k = -k
    cxp, cyp = k * rx * yp / ry, -k * ry * xp / rx
    cx, cy = co * cxp - si * cyp + (x1 + x2) / 2, si * cxp + co * cyp + (y1 + y2) / 2

    def ang(ux, uy, vx, vy):
        return math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
    ux, uy = (xp - cxp) / rx, (yp - cyp) / ry
    t1 = ang(1, 0, ux, uy)
    dt = ang(ux, uy, (-xp - cxp) / rx, (-yp - cyp) / ry)
    if not sweep and dt > 0:
        dt -= 2 * math.pi
    elif sweep and dt < 0:
        dt += 2 * math.pi
    nseg = max(1, math.ceil(abs(dt) / (math.pi / 2) - 1e-9))
    d = dt / nseg
    t = 4 / 3 * math.tan(d / 4)

    def P(u, v):  # unit circle -> rotated ellipse
        return (cx + rx * u * co - ry * v * si, cy + rx * u * si + ry * v * co)
    segs = []
    for i in range(nseg):
        a0, a1 = t1 + i * d, t1 + (i + 1) * d
        c0, s0, c1, s1 = math.cos(a0), math.sin(a0), math.cos(a1), math.sin(a1)
        segs.append(("C", *P(c0 - t * s0, s0 + t * c0), *P(c1 + t * s1, s1 - t * c1), *P(c1, s1)))
    segs[-1] = segs[-1][:5] + (x2, y2)  # land exactly on the end point
    return segs


def parse_path(d):
    """SVG path string -> list of absolute ('M',x,y) ('L',x,y) ('C',x1,y1,x2,y2,x,y) ('Z',)."""
    if not isinstance(d, str):
        raise SceneError(f"'d' must be an SVG path string, got {d!r}")
    pos, n = 0, len(d)

    def skip():
        nonlocal pos
        while pos < n and d[pos] in " \t\r\n,":
            pos += 1

    def where():
        return f"at character {pos} ({d[max(0, pos - 8):pos + 8]!r})"

    def number():
        nonlocal pos
        skip()
        m = NUM.match(d, pos)
        if not m:
            raise SceneError(f"path: expected a number {where()}")
        pos = m.end()
        return float(m.group())

    def flag():
        nonlocal pos
        skip()
        if pos < n and d[pos] in "01":
            pos += 1
            return int(d[pos - 1])
        raise SceneError(f"path: arc flag must be 0 or 1 {where()}")

    out, cmd = [], None
    cx = cy = sx = sy = 0.0
    prev_c = prev_q = None  # reflected control points for S / T
    open_sub = False  # a drawing command after Z needs an implicit moveto
    while True:
        skip()
        if pos >= n:
            break
        ch = d[pos]
        if ch.isalpha():
            if ch.upper() not in NARGS:
                raise SceneError(f"path: unknown command {ch!r} {where()}")
            cmd = ch
            pos += 1
        elif cmd is None:
            raise SceneError(f"path must start with M or m, {where()}")
        elif cmd in "Zz":
            raise SceneError(f"path: number after Z {where()}")
        if cmd is None or (not out and cmd not in "Mm"):
            raise SceneError(f"path must start with M or m, {where()}")
        C, rel = cmd.upper(), cmd.islower()
        ox, oy = (cx, cy) if rel else (0.0, 0.0)
        if C == "Z":
            out.append(("Z",))
            cx, cy, open_sub = sx, sy, True
            prev_c = prev_q = None
            continue
        if C != "M" and open_sub:
            out.append(("M", cx, cy))
        open_sub = False
        if C == "A":
            a = [number(), number(), number(), flag(), flag(), number() + ox, number() + oy]
        else:
            a = [number() for _ in range(NARGS[C])]
            if C == "H":
                a = [a[0] + ox, cy]
            elif C == "V":
                a = [cx, a[0] + oy]
            else:
                a = [v + (ox if i % 2 == 0 else oy) for i, v in enumerate(a)]
        nc = nq = None
        if C == "M":
            out.append(("M", *a))
            sx, sy = a
            cmd = "l" if rel else "L"  # extra pairs after M are linetos
        elif C in "LHV":
            out.append(("L", *a))
        elif C == "C":
            out.append(("C", *a)); nc = a[2:4]
        elif C == "S":
            c1 = (2 * cx - prev_c[0], 2 * cy - prev_c[1]) if prev_c else (cx, cy)
            out.append(("C", *c1, *a)); nc = a[0:2]
        elif C in "QT":
            if C == "Q":
                q = a[0:2]
            else:
                q = (2 * cx - prev_q[0], 2 * cy - prev_q[1]) if prev_q else (cx, cy)
            x, y = a[-2:]
            out.append(("C", cx + 2 / 3 * (q[0] - cx), cy + 2 / 3 * (q[1] - cy),
                        x + 2 / 3 * (q[0] - x), y + 2 / 3 * (q[1] - y), x, y))
            nq = q
        elif C == "A":
            out += arc_to_cubics(cx, cy, *a)
        cx, cy = a[-2], a[-1]
        prev_c, prev_q = nc, nq
    return out


def ellipse_segs(cx, cy, rx, ry, rot=0.0):
    co, si = math.cos(math.radians(rot)), math.sin(math.radians(rot))

    def P(u, v):
        return (cx + rx * u * co - ry * v * si, cy + rx * u * si + ry * v * co)
    k = KAPPA
    quads = [((1, k), (k, 1), (0, 1)), ((-k, 1), (-1, k), (-1, 0)),
             ((-1, -k), (-k, -1), (0, -1)), ((k, -1), (1, -k), (1, 0))]
    return [("M", *P(1, 0))] + [("C", *P(*a), *P(*b), *P(*c)) for a, b, c in quads] + [("Z",)]


def rect_segs(x, y, w, h, r=0.0):
    if w < 0:
        x, w = x + w, -w
    if h < 0:
        y, h = y + h, -h
    r = max(0.0, min(r, w / 2, h / 2))
    if r == 0:
        return [("M", x, y), ("L", x + w, y), ("L", x + w, y + h), ("L", x, y + h), ("Z",)]
    s = [("M", x + r, y), ("L", x + w - r, y)]
    s += arc_to_cubics(x + w - r, y, r, r, 0, 0, 1, x + w, y + r) + [("L", x + w, y + h - r)]
    s += arc_to_cubics(x + w, y + h - r, r, r, 0, 0, 1, x + w - r, y + h) + [("L", x + r, y + h)]
    s += arc_to_cubics(x + r, y + h, r, r, 0, 0, 1, x, y + h - r) + [("L", x, y + r)]
    s += arc_to_cubics(x, y + r, r, r, 0, 0, 1, x + r, y) + [("Z",)]
    return s


# --------------------------------------------------------------- matrices
def mat_mul(a, b):
    """Apply a, then b (PDF row-vector convention, as `a cm` issued after `b cm`)."""
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3],
            a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


def mat_apply(m, x, y):
    return (m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5])


def rot_mat(deg, tx=0.0, ty=0.0):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return (c, s, -s, c, tx, ty)


IDENT = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


# ------------------------------------------------------------------ fonts
_fonts = {}


def font(path):
    if path not in _fonts:
        _fonts[path] = pymupdf.Font(fontfile=path)
    return _fonts[path]


def font_chain(key):
    chain = [FONT_FILES[key], fonts.paths.free_font(FALLBACK[key])]
    for p in list(FONT_FILES.values()) + [fonts.paths.free_font("UnDotum.ttf"), fonts.paths.free_font("UnBatang.ttf")]:
        if p not in chain:
            chain.append(p)
    return chain


def shape_text(s, key):
    """-> runs [(fontpath, [gid...])], total advance in em, missing chars."""
    runs, adv, missing = [], 0.0, []
    chain = font_chain(key)
    for ch in s:
        # the Sinmyeong sans faces draw [ ] as tortoise-shell brackets; take square ones from the fallback
        for p in (chain[1:] if key in RAISE and ch in '[]' else chain):
            gid = font(p).has_glyph(ord(ch))
            if gid:
                break
        else:
            p, gid = chain[0], 0
            missing.append(ch)
        adv += font(p).glyph_advance(ord(ch)) if gid else 0.5
        if runs and runs[-1][0] == p:
            runs[-1][1].append(gid)
        else:
            runs.append((p, [gid]))
    return runs, adv, missing


# --------------------------------------------------------------- compiler
def fmt(v):
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


class Compiler:
    def __init__(self, scene):
        self.ops, self.fonts, self.alphas, self.problems = [], {}, {}, []
        if not isinstance(scene, dict):
            raise SceneError("scene must be a JSON object with 'size' and 'items'")
        for k in scene:
            if k not in ("size", "items", "defs"):
                self.warn("scene", None, f"unknown top-level key {k!r} (allowed: size, items, defs)")
        size = scene.get("size")
        if not (isinstance(size, list) and len(size) == 2 and all(_isnum(v) and v > 0 for v in size)):
            raise SceneError(f"scene 'size' must be [W, H] with positive numbers (canvas size in scene units), got {size!r}")
        self.W, self.H = map(float, size)
        self.defs = scene.get("defs") or {}
        if not isinstance(self.defs, dict):
            raise SceneError("'defs' must be an object {name: [items]}")
        items = scene.get("items")
        if not isinstance(items, list):
            raise SceneError("scene 'items' must be a list")
        style = {"fill": None, "stroke": 0, "sw": 1, "dash": None, "join": "miter", "cap": "butt"}
        self.walk(items, "items", IDENT, style, 1.0, 0)

    # problems --------------------------------------------------------
    def _add(self, level, path, item, msg):
        self.problems.append((level, f"{path}{_label(item)}: {msg}"))

    def warn(self, path, item, msg):
        self._add("warning", path, item, msg)

    def errors(self):
        return [m for lv, m in self.problems if lv == "error"]

    # walking ---------------------------------------------------------
    def walk(self, items, path, M, style, alpha, depth):
        for i, it in enumerate(items):
            p = f"{path}[{i}]"
            mark = len(self.ops)
            try:
                self.item(it, p, M, style, alpha, depth)
            except SceneError as e:
                del self.ops[mark:]  # drop a half-emitted item so q/Q stay balanced
                self._add("error", p, it, f"{e} (item skipped)")

    def item(self, it, p, M, style, alpha, depth):
        if not isinstance(it, dict):
            raise SceneError(f"item must be an object, got {it!r}")
        kind = it.get("type", "use" if "use" in it else None)
        if kind not in KEYS:
            raise SceneError(f"unknown or missing 'type' {kind!r} (kinds: {', '.join(KEYS)})")
        allowed = KEYS[kind] | COMMON
        for k in it:
            if k not in allowed:
                self.warn(p, it, f"unknown key {k!r} ignored (allowed: {', '.join(sorted(allowed))})")
        op = _num(it, "opacity", 1.0)
        if not 0 <= op <= 1:
            raise SceneError(f"'opacity' must be 0..1, got {op}")
        alpha *= op
        if kind in ("group", "use"):
            return self.group(it, p, kind, M, style, alpha, depth)
        if kind == "text":
            return self.text(it, p, M, alpha)
        st = dict(style)
        for k in ("fill", "stroke", "sw", "dash", "join", "cap"):
            if k in it:
                st[k] = it[k]
        segs, closed = self.geometry(it, kind)
        if not any(s[0] in "LC" for s in segs):
            self.warn(p, it, "empty shape (no visible segment), nothing drawn")
            return
        pts = [mat_apply(M, s[i], s[i + 1]) for s in segs for i in range(1, len(s), 2)]
        if self.outside(pts):
            self.warn(p, it, f"entirely outside the {fmt(self.W)}x{fmt(self.H)} canvas (bbox {_bbox_str(pts)})")
        fill = None if kind == "line" else _color(st["fill"], "fill")
        stroke = _color(st["stroke"], "stroke")
        if fill is None and stroke is None:
            self.warn(p, it, "fill and stroke are both null, nothing drawn")
            return
        o = ["q"] + self.gs(alpha)
        if fill:
            o.append(fill + (" g" if " " not in fill else " rg"))
        if stroke:
            o.append(stroke + (" G" if " " not in stroke else " RG"))
            o += self.stroke_style(st)
        for s in segs:
            o.append({"M": "{} {} m", "L": "{} {} l", "C": "{} {} {} {} {} {} c", "Z": "h"}[s[0]]
                     .format(*map(fmt, s[1:])))
        if closed and segs[-1][0] != "Z":
            o.append("h")
        eo = "*" if it.get("evenodd") else ""
        o.append(("B" + eo) if fill and stroke else ("f" + eo) if fill else "S")
        self.ops += o + ["Q"]

    def geometry(self, it, kind):
        if kind == "rect":
            r = _num(it, "r", 0.0)
            return rect_segs(_num(it, "x"), _num(it, "y"), _num(it, "w"), _num(it, "h"), r), True
        if kind == "line":
            return [("M", _num(it, "x1"), _num(it, "y1")), ("L", _num(it, "x2"), _num(it, "y2"))], False
        if kind in ("polyline", "polygon"):
            pts = it.get("points")
            if not (isinstance(pts, list) and all(isinstance(q, list) and len(q) == 2 and all(map(_isnum, q)) for q in pts)):
                raise SceneError(f"'points' must be a list of [x, y] pairs, got {str(pts)[:60]}")
            segs = [("M", *pts[0])] + [("L", *q) for q in pts[1:]] if pts else []
            return segs, kind == "polygon"
        if kind == "circle":
            r = _num(it, "r")
            return (ellipse_segs(_num(it, "cx"), _num(it, "cy"), r, r) if r > 0 else []), True
        if kind == "ellipse":
            rx, ry = _num(it, "rx"), _num(it, "ry")
            if rx <= 0 or ry <= 0:
                return [], True
            return ellipse_segs(_num(it, "cx"), _num(it, "cy"), rx, ry, _num(it, "rot", 0.0)), True
        if "d" not in it:
            raise SceneError("path needs 'd' (an SVG path string)")
        return parse_path(it["d"]), False

    def stroke_style(self, st):
        sw = st["sw"]
        if not _isnum(sw) or sw < 0:
            raise SceneError(f"'sw' must be a number >= 0, got {sw!r}")
        o = [f"{fmt(sw)} w"]
        if st["join"] not in JOINS:
            raise SceneError(f"'join' must be one of {list(JOINS)}, got {st['join']!r}")
        if st["cap"] not in CAPS:
            raise SceneError(f"'cap' must be one of {list(CAPS)}, got {st['cap']!r}")
        o += [f"{JOINS[st['join']]} j", f"{CAPS[st['cap']]} J"]
        dash = st["dash"]
        if dash is not None:
            if not (isinstance(dash, list) and dash and all(_isnum(v) and v >= 0 for v in dash) and sum(dash) > 0):
                raise SceneError(f"'dash' must be a list of lengths like [4, 2], got {dash!r}")
            o.append(f"[{' '.join(map(fmt, dash))}] 0 d")
        return o

    def gs(self, alpha):
        if alpha >= 1:
            return []
        name = self.alphas.setdefault(round(alpha, 3), f"A{len(self.alphas)}")
        return [f"/{name} gs"]

    def outside(self, pts):
        xs, ys = [q[0] for q in pts], [q[1] for q in pts]
        return max(xs) < 0 or min(xs) > self.W or max(ys) < 0 or min(ys) > self.H

    def group(self, it, p, kind, M, style, alpha, depth):
        if depth > 20:
            raise SceneError("groups/uses nested more than 20 deep (a def that uses itself?)")
        if kind == "use":
            name = it["use"]
            if name not in self.defs:
                raise SceneError(f"'use' refers to {name!r} which is not in defs (defs: {', '.join(self.defs) or 'none'})")
            items = self.defs[name]
            if not isinstance(items, list):
                raise SceneError(f"defs[{name!r}] must be a list of items")
            child_path = f"defs[{name!r}]"
        else:
            items = it.get("items")
            if not isinstance(items, list):
                raise SceneError("group needs 'items' (a list)")
            child_path = p + ".items"
        N = IDENT
        t = it.get("translate", [0, 0])
        if not (isinstance(t, list) and len(t) == 2 and all(map(_isnum, t))):
            raise SceneError(f"'translate' must be [dx, dy], got {t!r}")
        sc = it.get("scale", 1)
        sc = [sc, sc] if _isnum(sc) else sc
        if not (isinstance(sc, list) and len(sc) == 2 and all(map(_isnum, sc))):
            raise SceneError(f"'scale' must be a number or [sx, sy], got {it.get('scale')!r}")
        rot = _num(it, "rotate", 0.0)
        # point transform: scale, then rotate, then translate (SVG "translate rotate scale")
        N = mat_mul((sc[0], 0, 0, sc[1], 0, 0), rot_mat(rot, *t))
        st = dict(style)
        for k in ("fill", "stroke", "sw", "dash", "join", "cap"):
            if k in it:
                st[k] = it[k]
        o = ["q", " ".join(map(fmt, N)) + " cm"]
        if "clip" in it:
            c = it["clip"]
            if not (isinstance(c, list) and len(c) == 4 and all(map(_isnum, c)) and c[2] > 0 and c[3] > 0):
                raise SceneError(f"'clip' must be [x, y, w, h] with w, h > 0 (group-local units), got {c!r}")
            o.append(f"{' '.join(map(fmt, c))} re W n")
        self.ops += o
        self.walk(items, child_path if kind == "group" else f"{p}->{child_path}", mat_mul(N, M), st, alpha, depth + 1)
        self.ops.append("Q")

    def text(self, it, p, M, alpha):
        if "s" in it and "lines" in it:
            raise SceneError("give either 's' or 'lines', not both")
        lines = [it["s"]] if "s" in it else it.get("lines")
        if not (isinstance(lines, list) and lines and all(isinstance(s, str) for s in lines)):
            raise SceneError("text needs 's' (a string) or 'lines' (a list of strings)")
        x, y, size = _num(it, "x"), _num(it, "y"), _num(it, "size")
        if size <= 0:
            raise SceneError(f"'size' must be > 0, got {size}")
        key = it.get("font", "sans")
        if key not in FONT_FILES:
            raise SceneError(f"unknown font {key!r} (fonts: {', '.join(FONT_FILES)})")
        anchor = it.get("anchor", "start")
        if anchor not in ("start", "middle", "end"):
            raise SceneError(f"'anchor' must be start, middle or end, got {anchor!r}")
        sx0, track, rot = _num(it, "sx", 0.95), _num(it, "track", 0.0), _num(it, "rot", 0.0)
        lh = _num(it, "lh", 1.3 * size)
        fit = _num(it, "fit", None) if "fit" in it else None
        if sx0 <= 0 or (fit is not None and fit <= 0):
            raise SceneError("'sx' and 'fit' must be > 0")
        fill = _color(it.get("fill", 0), "fill")
        stroke = _color(it.get("stroke"), "stroke")
        f0 = font(FONT_FILES[key])
        o = ["q"] + self.gs(alpha) + [" ".join(map(fmt, rot_mat(rot, x, y))) + " cm"]
        if fill:
            o.append(fill + (" g" if " " not in fill else " rg"))
        if stroke:
            o += [stroke + (" G" if " " not in stroke else " RG"), f"{fmt(_num(it, 'sw', 1.0))} w"]
        o += ["BT", f"{2 if fill and stroke else 1 if stroke else 0} Tr", f"{fmt(track)} Tc"]
        T = mat_mul(rot_mat(rot, x, y), M)
        corners = []
        for li, s in enumerate(lines):
            if not s.strip():
                if len(lines) == 1:
                    self.warn(p, it, "empty text")
                continue
            runs, adv, missing = shape_text(s, key)
            if missing:
                self.warn(p, it, f"glyphs missing from every font: {''.join(sorted(set(missing)))!r} (drawn as boxes)")
            nat = adv + track * (len(s) - 1)  # natural width in em at sx=1
            sx = sx0
            if fit is not None and nat * size * sx > fit:
                sx = fit / (nat * size)
                if sx < 0.9 * sx0:
                    self.warn(p, it, f"line {li} is {fmt(nat * size * sx0)} wide at sx={fmt(sx0)} but fit is "
                                     f"{fmt(fit)}; squeezed to sx={sx:.2f}. Check 'size' or 'fit'.")
            w = nat * size * sx
            dx = {"start": 0.0, "middle": -w / 2, "end": -w}[anchor]
            dy = li * lh - RAISE.get(key, 0.0) * size
            o.append(f"{fmt(size * sx)} 0 0 {fmt(-size)} {fmt(dx)} {fmt(dy)} Tm")
            for fp, gids in runs:
                name = self.fonts.setdefault(fp, f"F{len(self.fonts)}")
                o.append(f"/{name} 1 Tf <{''.join('%04x' % g for g in gids)}> Tj")
            top, bot = dy - f0.ascender * size, dy - f0.descender * size
            corners += [mat_apply(T, a, b) for a in (dx, dx + w) for b in (top, bot)]
        o += ["ET", "Q"]
        if corners:
            xs, ys = [c[0] for c in corners], [c[1] for c in corners]
            if self.outside(corners):
                self.warn(p, it, f"text entirely outside the canvas (bbox {_bbox_str(corners)})")
            elif min(xs) < -0.5 or min(ys) < -0.5 or max(xs) > self.W + 0.5 or max(ys) > self.H + 0.5:
                self.warn(p, it, f"text runs outside the {fmt(self.W)}x{fmt(self.H)} canvas (bbox {_bbox_str(corners)})")
        self.ops += o


def _isnum(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _num(it, k, default=...):
    if k not in it:
        if default is ...:
            raise SceneError(f"missing required number {k!r}")
        return default
    v = it[k]
    if not _isnum(v):
        raise SceneError(f"{k!r} must be a number, got {v!r}")
    return float(v)


def _color(c, what):
    """-> PDF color operands ('0.5' gray or 'r g b') or None."""
    if c is None:
        return None
    if _isnum(c) and 0 <= c <= 1:
        return fmt(c)
    if isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c):
        return " ".join(fmt(int(c[i:i + 2], 16) / 255) for i in (1, 3, 5))
    raise SceneError(f"{what!r} must be null, a gray number 0..1 (0=black, 1=white) or '#rrggbb', got {c!r}")


def _label(it):
    if not isinstance(it, dict):
        return ""
    kind = it.get("type", "use" if "use" in it else "?")
    if kind == "text":
        s = it.get("s") if "s" in it else " / ".join(it.get("lines") or []) if isinstance(it.get("lines"), list) else ""
        return f" (text {str(s)[:24]!r})"
    if kind == "use":
        return f" (use {it.get('use')!r})"
    return f" ({kind})"


def _bbox_str(pts):
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    return f"x {min(xs):.0f}..{max(xs):.0f}, y {min(ys):.0f}..{max(ys):.0f}"


# ------------------------------------------------------------------ output
def check(scene):
    """-> list of (level, message). Never raises for scene problems."""
    try:
        return Compiler(load_scene(scene)).problems
    except SceneError as e:
        return [("error", str(e))]


def scene_pdf(scene):
    """Compile a scene into a one-page PDF document (page size = canvas, 1 unit = 1 pt)."""
    comp = Compiler(load_scene(scene))
    if comp.errors():
        raise SceneError("scene has errors:\n  " + "\n  ".join(comp.errors()))
    doc = pymupdf.open()
    page = doc.new_page(width=comp.W, height=comp.H)
    fonts = {name: page.insert_font(fontname=name, fontfile=fp) for fp, name in comp.fonts.items()}
    res = "<<"
    if fonts:
        res += "/Font <<" + "".join(f"/{n} {x} 0 R" for n, x in fonts.items()) + ">>"
    if comp.alphas:
        res += "/ExtGState <<" + "".join(f"/{n} <</ca {fmt(a)} /CA {fmt(a)}>>" for a, n in comp.alphas.items()) + ">>"
    doc.xref_set_key(page.xref, "Resources", res + ">>")
    stream = f"q 1 0 0 -1 0 {fmt(comp.H)} cm\n" + "\n".join(comp.ops) + "\nQ\n"
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, stream.encode("latin-1"))
    doc.xref_set_key(page.xref, "Contents", f"{xref} 0 R")
    if fonts:
        doc.subset_fonts()
    return pymupdf.open("pdf", doc.tobytes(garbage=3, deflate=True))


def draw(page, scene, rect):
    """Draw scene as vector content into rect on page, aspect kept, centred."""
    page.show_pdf_page(pymupdf.Rect(rect), scene_pdf(scene), 0, keep_proportion=True)


def render_pixmap(scene, scale):
    scene = load_scene(scene)
    W, H = scene["size"]
    doc = pymupdf.open()
    page = doc.new_page(width=W, height=H)
    draw(page, scene, page.rect)
    return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)


def compare(scene, source_png, out_png):
    import numpy as np
    from PIL import Image
    src = Image.open(source_png).convert("L")
    scene = load_scene(scene)
    W, H = scene["size"]
    if abs(src.width / src.height - W / H) > 0.01:
        print(f"warning: source is {src.width}x{src.height} but scene size is {W}x{H}; "
              "scene 'size' aspect does not match the source image", file=sys.stderr)
    pix = render_pixmap(scene, src.width / W)
    ren = Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("L").resize(src.size)
    a, r = np.asarray(src, dtype=np.int16), np.asarray(ren, dtype=np.int16)
    # edges of the render: local max - min over a 3x3 window
    pad = np.pad(r, 1, mode="edge")
    win = np.stack([pad[i:i + r.shape[0], j:j + r.shape[1]] for i in range(3) for j in range(3)])
    edge = (win.max(0) - win.min(0)) > 60
    over = np.repeat((155 + a * 100 // 255)[..., None], 3, axis=2).astype(np.uint8)
    over[edge] = (230, 0, 0)
    gap = 12
    out = Image.new("RGB", (src.width * 3 + gap * 2, src.height), "white")
    out.paste(src.convert("RGB"), (0, 0))
    out.paste(ren.convert("RGB"), (src.width + gap, 0))
    out.paste(Image.fromarray(over), (2 * (src.width + gap), 0))
    out.save(out_png)


def write_pdf(scene, out, width_pt):
    scene = load_scene(scene)
    W, H = scene["size"]
    doc = pymupdf.open()
    page = doc.new_page(width=width_pt, height=width_pt * H / W)
    draw(page, scene, page.rect)
    doc.save(out, garbage=3, deflate=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description="vector figure engine for kice JSON scenes")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("render", help="render scene to PNG")
    a.add_argument("scene"); a.add_argument("out"); a.add_argument("--scale", type=float, default=3)
    a = sub.add_parser("compare", help="source | render | render edges in red over source")
    a.add_argument("scene"); a.add_argument("source"); a.add_argument("out")
    a = sub.add_parser("check", help="validate scene, list every problem")
    a.add_argument("scene")
    a = sub.add_parser("pdf", help="write scene as a one-page vector PDF")
    a.add_argument("scene"); a.add_argument("out"); a.add_argument("--width-pt", type=float, default=300)
    args = ap.parse_args(argv)

    probs = check(args.scene)
    for lv, msg in probs:
        print(f"{lv}: {msg}", file=sys.stdout if args.cmd == "check" else sys.stderr)
    nerr = sum(lv == "error" for lv, _ in probs)
    if args.cmd == "check":
        print(f"{nerr} errors, {len(probs) - nerr} warnings" if probs else "OK: no problems")
        return 1 if nerr else 0
    if nerr:
        print(f"not drawn: {nerr} errors (see above)", file=sys.stderr)
        return 1
    if args.cmd == "render":
        render_pixmap(args.scene, args.scale).save(args.out)
    elif args.cmd == "compare":
        compare(args.scene, args.source, args.out)
    else:
        write_pdf(args.scene, args.out, args.width_pt)
    print(f"wrote {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
