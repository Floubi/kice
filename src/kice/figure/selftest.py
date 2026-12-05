"""Self test for the scene renderer. Run: python -m kice.figure.selftest"""
import math, os, sys, tempfile
from kice.figure import scene as F

FAILS = []


def check(cond, msg):
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def close(a, b, eps=1e-6):
    return len(a) == len(b) and all(abs(x - y) <= eps for x, y in zip(a, b))


def bez(seg, p0, t):
    _, x1, y1, x2, y2, x3, y3 = seg
    u = 1 - t
    return (u**3 * p0[0] + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t**3 * x3,
            u**3 * p0[1] + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t**3 * y3)


def sample(segs, start):
    """All sampled points of a list of ('C', ...) segments starting at start."""
    pts, p = [], start
    for s in segs:
        assert s[0] == 'C', s
        pts += [bez(s, p, i / 20) for i in range(21)]
        p = s[5:7]
    return pts


# ---------------------------------------------------------------- path parser
def test_parser():
    P = F.parse_path
    check(P("M10 20 L30 40") == [('M', 10, 20), ('L', 30, 40)], "absolute M L")
    check(P("M0 0 10 10 20 0") == [('M', 0, 0), ('L', 10, 10), ('L', 20, 0)], "implicit lineto after M")
    check(P("m10 20 l5 5 h10 v-5 z m5 5 l1 0") ==
          [('M', 10, 20), ('L', 15, 25), ('L', 25, 25), ('L', 25, 20), ('Z',), ('M', 15, 25), ('L', 16, 25)],
          "relative commands, z returns to subpath start")
    check(P("m1 1 2 2") == [('M', 1, 1), ('L', 3, 3)], "implicit relative lineto after m")
    check(P("M.5.5L1e1-5") == [('M', .5, .5), ('L', 10, -5)], "compact numbers .5.5 and 1e1-5")
    check(P("M0 0H7V3") == [('M', 0, 0), ('L', 7, 0), ('L', 7, 3)], "H V absolute")
    check(P("M0 0Q3 3 6 0") == [('M', 0, 0), ('C', 2, 2, 4, 2, 6, 0)], "Q converted to cubic")
    r = P("M0 0Q3 3 6 0T12 0")
    check(close(r[2][1:], (8, -2, 10, -2, 12, 0)), "T reflects previous Q control point")
    r = P("M0 0C0 5 5 5 5 0S10 -5 10 0")
    check(close(r[2][1:], (5, -5, 10, -5, 10, 0)), "S reflects previous C control point")
    r = P("M0 0L5 0S10 5 10 0")
    check(close(r[2][1:3], (5, 0)), "S without previous C uses current point")
    r = P("M0 0c1 1 2 2 3 0s2 -2 3 0")
    check(close(r[2][1:], (4, -2, 5, -2, 6, 0)), "relative c s")
    r = P("M0 0 a5 5 0 1010 0")
    check(r[-1][0] == 'C' and close(r[-1][5:7], (10, 0)), "compact arc flags '1010 0'")
    check(P("M0 0 A0 5 0 0 1 10 0") == [('M', 0, 0), ('L', 10, 0)], "zero radius arc is a line")
    check(P("M3 3 A5 5 0 0 1 3 3") == [('M', 3, 3)], "arc to the same point is dropped")
    check(len([s for s in P("M0 0L1 1ZM5 5L6 6Z") if s[0] == 'M']) == 2, "multiple subpaths")
    for bad in ("L1 1", "M0 0 L1", "M0 0 X1 1", "M0 0 A5 5 0 2 0 1 1"):
        try:
            P(bad)
            check(False, f"bad path {bad!r} rejected")
        except F.SceneError as e:
            check(True, f"bad path {bad!r} rejected: {e}")


# ------------------------------------------------------------ arc conversion
def test_arcs():
    A = F.arc_to_cubics
    # semicircle (0,0)->(10,0), sweep=1 is clockwise on screen (y down) -> passes over the top (y=-5)
    segs = A(0, 0, 5, 5, 0, 0, 1, 10, 0)
    pts = sample(segs, (0, 0))
    check(max(abs(math.hypot(x - 5, y) - 5) for x, y in pts) < 5e-3, "semicircle stays on radius 5")
    check(close(segs[-1][5:7], (10, 0), 1e-9), "arc ends exactly at end point")
    check(min(y for _, y in pts) < -4.99, "sweep=1 bulges to y<0 (clockwise on screen)")
    pts = sample(A(0, 0, 5, 5, 0, 0, 0, 10, 0), (0, 0))
    check(max(y for _, y in pts) > 4.99, "sweep=0 bulges to y>0")
    # radii too small are scaled up (SVG F.6.6)
    pts = sample(A(0, 0, 1, 1, 0, 0, 1, 10, 0), (0, 0))
    check(max(abs(math.hypot(x - 5, y) - 5) for x, y in pts) < 5e-3, "too-small radii scaled to fit")
    # large-arc selection: (0,0)->(5,5) radius 5 has centres (5,0) and (0,5)
    pts = sample(A(0, 0, 5, 5, 0, 1, 1, 5, 5), (0, 0))
    check(max(abs(math.hypot(x - 5, y) - 5) for x, y in pts) < 5e-3, "large=1 sweep=1 centre (5,0)")
    pts2 = sample(A(0, 0, 5, 5, 0, 0, 1, 5, 5), (0, 0))
    check(max(abs(math.hypot(x, y - 5) - 5) for x, y in pts2) < 5e-3, "large=0 sweep=1 centre (0,5)")
    check(len(pts) > len(pts2), "large arc uses more segments than small arc")
    # rotated ellipse: points satisfy the rotated ellipse equation
    phi = math.radians(30)
    cx, cy, rx, ry = 20, 10, 8, 3
    def on(t):
        return (cx + rx * math.cos(t) * math.cos(phi) - ry * math.sin(t) * math.sin(phi),
                cy + rx * math.cos(t) * math.sin(phi) + ry * math.sin(t) * math.cos(phi))
    p0, p1 = on(0.3), on(2.5)
    pts = sample(A(*p0, rx, ry, 30, 0, 1, *p1), p0)
    def err(x, y):
        dx, dy = x - cx, y - cy
        u = dx * math.cos(phi) + dy * math.sin(phi)
        v = -dx * math.sin(phi) + dy * math.cos(phi)
        return abs(math.hypot(u / rx, v / ry) - 1)
    check(max(err(x, y) for x, y in pts) < 2e-3, "rotated elliptical arc stays on its ellipse")


# ------------------------------------------------------------- render tests
import numpy as np
import pymupdf

MAIN = {
    "size": [400, 300],
    "defs": {"check": [
        {"type": "rect", "x": 0, "y": 0, "w": 16, "h": 16, "r": 2, "fill": 1, "sw": 1.2},
        {"type": "path", "d": "M3 8 l4 4 l7 -9", "fill": None, "sw": 2, "cap": "round", "join": "round"}]},
    "items": [
        {"type": "rect", "x": 5, "y": 5, "w": 260, "h": 140, "r": 12, "fill": 0.9, "sw": 2},
        {"type": "line", "x1": 10, "y1": 160, "x2": 260, "y2": 160, "dash": [6, 3], "sw": 1.5},
        {"type": "polyline", "points": [[10, 280], [40, 240], [70, 280], [100, 240]], "sw": 2, "join": "round"},
        {"type": "polygon", "points": [[110, 280], [140, 240], [170, 280]], "fill": "#808080"},
        {"type": "circle", "cx": 200, "cy": 255, "r": 22, "fill": 0.6},
        {"type": "ellipse", "cx": 250, "cy": 255, "rx": 22, "ry": 10, "rot": 30, "fill": 0.3, "opacity": 0.5},
        {"type": "path", "evenodd": True, "fill": 0.5,
         "d": "M280 200 h40 v40 h-40 Z M290 210 h20 v20 h-20 Z M330 200 q20 -20 40 0 t40 0 "
              "M330 240 c10 -20 20 -20 30 0 s20 20 30 0 M360 270 a15 10 20 1 1 30 0 A15 15 0 0 0 360 270 z"},
        {"type": "text", "x": 15, "y": 30, "s": "본문 고딕 Sans", "size": 16, "font": "sans"},
        {"type": "text", "x": 15, "y": 52, "s": "굵은 고딕", "size": 16, "font": "sans-bold"},
        {"type": "text", "x": 15, "y": 74, "s": "바탕 명조", "size": 16, "font": "serif"},
        {"type": "text", "x": 15, "y": 96, "s": "굵은 명조", "size": 16, "font": "serif-bold"},
        {"type": "text", "x": 15, "y": 125, "s": "제목 그래픽", "size": 20, "font": "display", "track": 0.05},
        {"type": "text", "x": 200, "y": 30, "s": "가운데", "size": 14, "anchor": "middle"},
        {"type": "text", "x": 255, "y": 52, "s": "오른쪽 끝", "size": 14, "anchor": "end"},
        {"type": "text", "x": 140, "y": 80, "s": "아주 긴 문장을 좁은 칸에 맞춤", "size": 14, "fit": 110},
        {"type": "text", "x": 140, "y": 100, "lines": ["여러 줄", "두째 줄"], "lh": 18, "size": 12, "rot": -8},
        {"type": "use", "use": "check", "translate": [170, 108]},
        {"type": "use", "use": "check", "translate": [200, 105], "scale": 1.5, "rotate": 10},
        # nested clip + rotate, alone in x 280..400, y 0..130
        {"type": "group", "clip": [300, 20, 80, 80], "items": [
            {"type": "group", "translate": [340, 60], "rotate": 30, "clip": [-30, -30, 60, 60], "items": [
                {"type": "rect", "x": -100, "y": -100, "w": 200, "h": 200, "fill": 0, "stroke": None}]}]},
    ],
}
EXPECTED_TEXT = ["본문 고딕 Sans", "굵은 고딕", "바탕 명조", "굵은 명조", "제목 그래픽", "가운데",
                 "오른쪽 끝", "아주 긴 문장을 좁은 칸에 맞춤", "여러 줄", "두째 줄"]


def gray(pix):
    a = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    return a[..., :3].mean(axis=2)


def single(item, size=(200, 200)):
    return {"size": list(size), "items": [item]}


def render_tests():
    probs = F.check(MAIN)  # the fit test line is squeezed on purpose; that warning is the only one
    check(len(probs) == 1 and probs[0][1].startswith("items[14] (text '아주 긴") and "squeezed" in probs[0][1],
          f"check(MAIN) reports only the deliberate fit squeeze {probs}")

    # vector only, text extractable
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=500)
    F.draw(page, MAIN, pymupdf.Rect(20, 20, 580, 480))
    pdf = pymupdf.open("pdf", doc.tobytes(garbage=3, deflate=True))
    images = [x for x in range(1, pdf.xref_length()) if "/Image" in (pdf.xref_get_key(x, "Subtype")[1] or "")]
    check(pdf[0].get_images(full=True) == [] and images == [], "PDF holds no image objects")
    text = pdf[0].get_text()
    missing = [s for s in EXPECTED_TEXT if s.replace(" ", "") not in text.replace(" ", "").replace("\n", "")]
    check(not missing, f"all strings extractable (missing: {missing})")

    # text geometry on the scene page itself (1 unit = 1 pt)
    sp = F.scene_pdf(MAIN)[0]
    spans = {s["text"]: s["bbox"] for b in sp.get_text("dict")["blocks"] for l in b.get("lines", []) for s in l["spans"]}
    b = spans.get("아주 긴 문장을 좁은 칸에 맞춤")
    check(b is not None and abs(b[0] - 140) < 0.5 and b[2] - b[0] <= 110.5, f"fit keeps text within 110 units {b}")
    b = spans.get("가운데")
    check(b is not None and abs((b[0] + b[2]) / 2 - 200) < 1, f"anchor middle centres on x=200 {b}")
    b = spans.get("오른쪽 끝")
    check(b is not None and abs(b[2] - 255) < 1, f"anchor end ends at x=255 {b}")
    b = spans.get("본문 고딕 Sans")
    w_sans = F.shape_text("본문 고딕 Sans", "sans")[1] * 16 * 0.95
    check(b is not None and abs((b[2] - b[0]) - w_sans) < 0.5, f"measured width matches PDF width {b} vs {w_sans:.2f}")

    # clipping: render scene at 2x, nothing outside the clipped group's clip
    g = gray(F.render_pixmap(MAIN, 2))
    region = g[0:260, 560:800]  # canvas x 280..400, y 0..130
    ys, xs = np.nonzero(region < 250)
    cx, cy = (xs + 560) / 2, ys / 2
    inside_a = (cx >= 299.5) & (cx <= 380.5) & (cy >= 19.5) & (cy <= 100.5)
    # rotated square of half-size 30 around (340,60), rotated 30 degrees
    u = (cx - 340) * math.cos(math.radians(30)) + (cy - 60) * math.sin(math.radians(30))
    v = -(cx - 340) * math.sin(math.radians(30)) + (cy - 60) * math.cos(math.radians(30))
    inside_b = (abs(u) <= 30.7) & (abs(v) <= 30.7)
    check(len(xs) > 0 and np.all(inside_a & inside_b), f"no ink outside nested rotated clip ({int((~(inside_a & inside_b)).sum())} stray px)")
    check(g[120, 680] < 10, "centre of clipped group is inked")
    # the other corner of A (outside rotated B) must be white: (302,22) in canvas
    check(g[44, 604] > 250, "clip A corner outside rotated clip B stays white")

    # circle three ways vs analytic disk
    scale = 2
    yy, xx = np.mgrid[0:400, 0:400]
    disk = (np.hypot((xx + 0.5) / scale - 100, (yy + 0.5) / scale - 100) <= 70)
    k = 70 * 0.5522847498
    variants = {
        "circle": {"type": "circle", "cx": 100, "cy": 100, "r": 70},
        "path A": {"type": "path", "d": "M30 100 A70 70 0 0 1 170 100 A70 70 0 0 1 30 100 Z"},
        "path a (relative, 3 arcs)": {"type": "path", "d": "m30 100 a70 70 0 0 1 140 0 a70 70 0 0 1 -70 70 a70 70 0 0 1 -70 -70z"},
        "path C": {"type": "path", "d": f"M170 100 C170 {100 + k} {100 + k} 170 100 170 C{100 - k} 170 30 {100 + k} 30 100 "
                                         f"C30 {100 - k} {100 - k} 30 100 30 C{100 + k} 30 170 {100 - k} 170 100 Z"},
    }
    masks = {}
    for name, it in variants.items():
        it = dict(it, fill=0, stroke=None)
        masks[name] = gray(F.render_pixmap(single(it), scale)) < 128
        bad = int((masks[name] ^ disk).sum())
        check(bad < 0.01 * disk.sum(), f"{name}: covers the analytic disk ({bad} px differ of {int(disk.sum())})")
    for name in list(variants)[1:]:
        d = int((masks[name] ^ masks["circle"]).sum())
        check(d < 0.003 * disk.sum(), f"{name} matches circle item ({d} px differ)")

    # scale invariance: same scene into a small rect and a big rect of a different aspect (centred)
    d1 = pymupdf.open(); p1 = d1.new_page(width=200, height=150); F.draw(p1, MAIN, p1.rect)
    d2 = pymupdf.open(); p2 = d2.new_page(width=800, height=700); F.draw(p2, MAIN, p2.rect)
    a = gray(p1.get_pixmap(matrix=pymupdf.Matrix(4, 4), alpha=False))
    b = gray(p2.get_pixmap(clip=pymupdf.Rect(0, 50, 800, 650), alpha=False))
    diff = np.abs(a - b)
    check(a.shape == b.shape and diff.mean() < 1.0 and (diff > 64).mean() < 0.002,
          f"scale invariance + centring: mean diff {diff.mean():.3f}, >64: {(diff > 64).mean() * 100:.3f}%")
    top = gray(p2.get_pixmap(clip=pymupdf.Rect(0, 0, 800, 48), alpha=False))
    check(top.min() > 250, "letterbox band above the centred figure is empty")

    # check() finds the problems an author makes
    bad = {"size": [100, 100], "items": [
        {"type": "rect", "x": 0, "y": 0, "w": 10, "h": 10, "colour": 0.5},
        {"type": "text", "x": 90, "y": 50, "s": "넘치는 긴 글자", "size": 12},
        {"type": "text", "x": 10, "y": 80, "s": "A\U0001F600", "size": 12},
        {"type": "text", "x": 10, "y": 30, "s": "아주 긴 문장입니다", "size": 12, "fit": 30},
        {"type": "path", "d": "M10 10"},
        {"type": "circle", "cx": 500, "cy": 500, "r": 5},
        {"type": "path", "d": "M0 0 L5"},
        {"type": "group", "items": [{"type": "star"}]},
        {"use": "nothing"},
    ]}
    msgs = [f"{lv}: {m}" for lv, m in F.check(bad)]
    print("     check() output on a bad scene:\n       " + "\n       ".join(msgs))
    want = ["items[0] (rect): unknown key 'colour'", "items[1] (text '넘치는 긴 글자'): text runs outside",
            "items[2] (text 'A\U0001F600'): glyphs missing", "items[3] (text '아주 긴 문장입니다'): line 0 is",
            "items[4] (path): empty shape", "items[5] (circle): entirely outside",
            "items[6] (path): path: expected a number", "items[7].items[0] (star): unknown or missing 'type'",
            "items[8] (use 'nothing'): 'use' refers to 'nothing'"]
    for w in want:
        check(any(w in m for m in msgs), f"check reports: {w}")
    try:
        F.draw(pymupdf.open().new_page(), bad, pymupdf.Rect(0, 0, 100, 100))
        check(False, "draw refuses a scene with errors")
    except F.SceneError:
        check(True, "draw refuses a scene with errors")

    # relaxed JSON
    s = F.loads_relaxed('{"size": [10, 10], // canvas\n "items": [{"type": "line", "x1": 0, "y1": 0, "x2": 9, "y2": 9, "s": "a//b",},],}')
    check(s["items"][0]["s"] == "a//b" and len(s["items"]) == 1, "relaxed JSON: comments, trailing commas, // inside strings")


if __name__ == '__main__':
    test_parser()
    test_arcs()
    render_tests()
    print(f"\n{'ALL PASS' if not FAILS else f'{len(FAILS)} FAILED'}")
    sys.exit(1 if FAILS else 0)
