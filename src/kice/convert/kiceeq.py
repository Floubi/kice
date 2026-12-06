"""Rebuild KICE math formulas (LaTeX) from the PDF text layer.

KICE papers are typeset by the Hancom equation editor with the font HyhwpEQ. The PDF keeps every glyph's code,
origin and size, so a formula's structure can be read back from geometry: smaller glyphs above/below the baseline
are scripts, the stretched bar glyph E06D is a fraction bar / overline / radical top, E06E is a vector arrow,
E067 is a sigma, E05B an integral, E05C a radical sign. The bar's horizontal stretch is not in the text layer, so
its length is read from the rendered page (a dark run on the bar's ink row).

    formulas(page, scale=4.0, consumed=None) -> [dict(latex, bbox, size, n, glyphs)]
The glyph code map is kice.eq.eqtype's, inverted."""
import sys, os, re
from kice import config   # every environment switch is listed in kice/config.py
from kice.eq import eqtype as E

INV = {}
for c, u in E.ITALIC.items(): INV[u] = c
for c, u in E.CAPS.items(): INV[u] = c
for c, u in E.DIGIT.items(): INV[u] = c
for c, u in E.SYM.items(): INV[u] = c
for n, u in E.CMD.items(): INV.setdefault(u, '\\' + n + ' ')
INV.update({0xE0E5 + i: c for i, c in enumerate('abcdefghi')})
INV.update({0xE0B2: '\\chi ', 0xE0BB: '\\ell ', 0xE10E: '\\varepsilon ', 0xE099: '\\Phi ', 0xE09A: 'X',
            0xE04D: '|', 0xE101: '|', 0x00B0: '^{\\circ}', 0x2103: '℃', 0x2218: '\\circ ', 0x00B7: '\\cdot ',
            0x22C5: '\\cdot ', 0x22EE: '\\vdots ', 0x25CB: '\\bigcirc ', 0x2299: '\\odot ', 0x2229: '\\cap ',
            0x222A: '\\cup ', 0x223C: '\\sim ', 0x2260: '\\ne ', 0x2261: '\\equiv ', 0x2264: '\\le ', 0x2265: '\\ge ',
            0x2192: '\\to ', 0x221E: '\\infty ', 0x2220: '\\angle ', 0x22A5: '\\perp ', 0x00D7: '\\times ',
            0xE043: '*', 0xE04F: ':', 0x2032: "'"})
INV.update({0xE04B: '\\{', 0xE04C: '\\}'})
INV[0x00B0] = '\\deg '        # a body-size degree sign (KICE 45°: U+00B0 at 11.04, not a small circle)
for u in range(0x41, 0x5B): INV.setdefault(u, chr(u))      # upright caps (C in nCr, P(A), ...)
for u in range(0x61, 0x7B): INV.setdefault(u, chr(u))      # upright lower case: function names
BAR, ARROW, SIGMA, INTEG, RADIC = 0xE06D, 0xE06E, 0xE067, 0xE05B, 0xE05C
BRACE_PARTS = {0xE078, 0xE079, 0xE07A, 0xE07B}
# Older papers (2010~2021, KTR_OLD=1; nothing below changes the 2022~ reading): point names and function names are
# set in the text font HaansoftBatang ('A', 'lim', 'ln', 'sin'), cases braces in its private-use glyphs, upright
# lower case in HyhwpEQ E01A~E033, and a few codes 2022~ papers never use ('!', 'j', a small degree circle, kappa).
OLD = bool(config.get('KTR_OLD'))


def one_booklet(doc):
    """2028학년도 on ('20XX학년도' in the page-1 head): one booklet of 30 questions (공통 + 확률과 통계, no electives) ->
    its pages (2028 예시문항: 12; a file with 홀수형 and 짝수형 back to back: its first half), else None. Provisional
    (잠정): from the 2028 sample paper."""
    m = re.search(r'(20\d\d)\s*학년도', doc[0].get_text())
    if not m or int(m.group(1)) < 2028:
        return None
    return range(0, len(doc) if len(doc) <= 20 else len(doc) // 2)
OLD_PUA = {0xF033C: 0xE078, 0xF081B: 0xE07B, 0xF0354: 0xE079, 0xF0344: 0xE07A}   # cases brace top / ext / middle / bottom
HAT = 0xE063                         # accent '^' over the next glyph (p-hat)
PAREN_PIECES = {0xE07C: ('(', 'top'), 0xE07D: ('(', 'ext'), 0xE07E: ('(', 'bot'), 0xE07F: (')', 'top'), 0xE080: (')', 'ext'), 0xE081: (')', 'bot')}
if OLD:
    INV.update({0xE07C: '(', 0xE07F: ')', 0xE07D: '', 0xE07E: '', 0xE080: '', 0xE081: ''})   # tall pieces: one paren each side
    INV.update({0xE03E: '!', 0xE0EE: 'j', 0xE0C8: '^{\\circ}', 0xE0A6: '\\kappa ', 0x2208: '\\in '})
    for _i in range(26): INV.setdefault(0xE000 + _i, chr(0x41 + _i))     # italic caps the 2022~ map lacks (U)


def _eqable(u):
    return 0x41 <= u <= 0x5A or 0x61 <= u <= 0x7A or 0x30 <= u <= 0x39 or u in (0xB0, 0x2208, 0x2032, 0x2033) or u in OLD_PUA


def old_eq_mask(font, codes):
    """older papers: which chars of a text-font span are formula glyphs. A HaansoftBatang span can run on from one
    formula's letters into a <보기> label and the next formula's letters ('CP', 'ㄴ', 'AC'): cut it into stretches of
    formula-able chars (spaces go with the stretch they sit in) and other chars; a stretch of primes alone stays text"""
    if not OLD or not font.replace(' ', '').startswith('HaansoftBatang'): return [False] * len(codes)
    out, i = [False] * len(codes), 0
    while i < len(codes):
        if codes[i] == 32 or not _eqable(codes[i]): i += 1; continue
        j = i
        while j < len(codes) and (codes[j] == 32 or _eqable(codes[j])): j += 1
        if any(codes[k] not in (0x2032, 0x2033, 32) for k in range(i, j)):
            for k in range(i, j): out[k] = codes[k] != 32
        i = j
    return out


def _old_spans(spans):
    """older papers: a HaansoftBatang span split at the edges of its formula stretches (old_eq_mask)"""
    for sp in spans:
        m = old_eq_mask(sp['font'], [c[0] for c in sp['chars']]) if OLD else None
        if not m or not any(m) or all(m[k] or sp['chars'][k][0] == 32 for k in range(len(m))):
            yield sp; continue
        cur, kind = [], None
        for c, f_ in zip(sp['chars'], m):
            k_ = f_ or (c[0] == 32 and kind)
            if cur and k_ != kind:
                yield dict(sp, chars=cur); cur = []
            kind = k_; cur.append(c)
        if cur: yield dict(sp, chars=cur)


def old_code(u):
    """older papers: a glyph code as the 2022~ papers would carry it"""
    if 0xE01A <= u <= 0xE033: return 0x61 + u - 0xE01A      # upright lower case (log, cos)
    return OLD_PUA.get(u, u)


def oldeq_span(font, codes):
    """older papers: a text-font span (piece) that is part of a formula (HaansoftBatang letters, digits, degree,
    element-of, brace pieces; a prime after a letter, 'F′'); primes alone keep the text-font prime rule"""
    m = old_eq_mask(font, codes)
    return any(m) and all(m[k] or codes[k] == 32 for k in range(len(codes)))


class G:
    __slots__ = ('u', 'x', 'y', 's', 'x0', 'y0', 'x1', 'y1', 'w')

    def __init__(self, u, x, y, s, bb):
        self.u, self.x, self.y, self.s = u, x, y, s
        self.x0, self.y0, self.x1, self.y1 = bb
        self.w = E.ADV.get(u, 0.5) * s

    def __repr__(self):
        return f'{self.u:04X}@{self.x:.1f},{self.y:.1f}/{self.s:.1f}'


def bar_len(pix, scale, g, xmax=None):
    """(ink y, length) of a stretched bar/arrow glyph. A bar (E06D) is stretched by its text matrix and the text
    layer's glyph box carries that stretch (box width = length, 798 of 857 against the page's ink; the rest are ink
    runs merging into a neighbour), so its length is the box width and only the ink row is read from the page: the
    row just above the origin (KICE: 6.74pt above at body size, less in scripts) whose dark run from the origin is
    that long. Arrows (E06E) are not stretched in the text layer: their length is the dark run on the page."""
    if g.u == BAR:
        L = max(g.x1 - g.x0, 0.3)
        if pix is None:
            return g.y - 6.74, L
        W, n, s = pix.width, pix.n, pix.samples
        x = int((g.x + 0.3) * scale); xl = int((g.x - 1.0) * scale)
        best = None
        for yy in range(max(0, int((g.y - 9.0) * scale)), min(pix.height, int((g.y + 0.5) * scale))):
            row = yy * pix.stride
            if xl >= 0 and s[row + xl * n] < 140:
                continue
            k = x
            while k < W and s[row + k * n] < 140:
                k += 1
            d = abs((k - x) / scale + 0.3 - L)
            if d < max(1.0, 0.15 * L) and (best is None or d < best[0] - 1e-6 or (abs(d - best[0]) < 0.3 and abs(yy / scale - g.y + 6.74) < abs(best[1] - g.y + 6.74))):
                best = (d, yy / scale)
        return (best[1] if best else g.y - 6.74), L
    if pix is None:
        return g.y - 0.4 * g.s, g.w
    W, n, s = pix.width, pix.n, pix.samples
    x = int((g.x + 0.3) * scale)
    xl = int((g.x - 1.0) * scale)
    lim = int((xmax + 1.5 + 0.45 * 11) * scale) if xmax else W   # bars overhang their parts ~0.3 em
    best = (0, g.y - 0.4 * g.s)
    for yy in range(max(0, int((g.y - 1.1 * g.s) * scale)), min(pix.height, int(g.y * scale) + 2)):
        row = yy * pix.stride
        if xl >= 0 and s[row + xl * n] < 140:
            continue
        k = x
        while k < W and s[row + k * n] < 140:
            k += 1
        if k > lim:
            continue
        if k - x > best[0]:
            best = (k - x, yy / scale)
    L = best[0] / scale + 0.3
    return best[1], max(L, 0.4 * g.w)


class T(G):
    """text-font words inside a cases condition ('a_n 이 홀수인 경우'): u = -2, t = the words, chars = their glyphs"""
    __slots__ = ('t', 'chars')

    def __init__(self, t, chars):
        self.u, self.t, self.chars = -2, t, chars
        self.x, self.y, self.s = chars[0][1], chars[0][2], chars[0][3]
        self.x0, self.x1 = min(c[4][0] for c in chars), max(c[4][2] for c in chars)
        self.y0, self.y1 = min(c[4][1] for c in chars), max(c[4][3] for c in chars)
        self.w = self.x1 - self.x0

    def __repr__(self):
        return f'T({self.t})@{self.x:.1f},{self.y:.1f}'


def _has_brace(run):
    return any(g.u in BRACE_PARTS for g in run)


HANG = lambda u: 0xAC00 <= u <= 0xD7A3
OPEN, CLOSE = 0xE044, 0xE045


def _textglyphs(chars, s_eq=None):
    """text-font chars taken into a formula -> glyphs: Hangul words become T, text parentheses become formula
    parentheses (E044/E045; the engine has no text-font parenthesis), other symbols are dropped from the words"""
    out, chunk = [], []
    def flush():
        words = [k for k in chunk if k[0] != 32]
        if words:
            cs = chunk[chunk.index(words[0]):chunk.index(words[-1]) + 1]
            out.append(T(''.join(chr(k[0]) for k in cs), cs))
        chunk.clear()
    for c in chars:
        if c[0] in (0x28, 0x29):
            flush()
            out.append(G(OPEN if c[0] == 0x28 else CLOSE, c[1], c[2], s_eq or c[3], c[4]))
        elif HANG(c[0]) or (c[0] == 32 and chunk):
            if chunk and c[1] - chunk[-1][4][2] > 0.6 * c[3]:
                flush()
            chunk.append(c)
        else:
            flush()
            if c[0] != 32:
                out.append(T(chr(c[0]), [c]))
    flush()
    return out


def segment(page, consumed=None):
    """HyhwpEQ glyph runs that belong to one equation object: consecutive eq spans in drawing order, cut by any
    other font's span and by line changes. Text-font pieces that belong to the formula are taken in (consumed: a
    list that receives their origins, so the caller can drop them from the text):
      - a blank's label inside a formula, '(가)' in text parentheses or '가' between the formula's own parentheses
        (proof questions: 'B((가), -sin a)', '\\frac{(가)}{2}'); KICE overprints some of them in the text font a second
        time, those copies are consumed too
      - a cases brace (pieces E078/E079/E07A/E07B, each drawn on its own) gets one run with its rows, the 'f(x)=' left
        of it and the text-font words and parentheses of its conditions ('(a_n 이 홀수인 경우)')"""
    runs, cur, pend = [], [], []
    tchars = []
    # table rules: a formula never crosses one (a probability table's row 'P(Y=y)  a+1/20  b ...' is drawn as
    # one span of formula glyphs, 2022 9월 29). A table has 3+ rules over the same rows; a blank's frame around
    # '(가)' has two and stays inside its formula
    vr = {(round(d['rect'].x0, 1), round(d['rect'].y0), round(d['rect'].y1)) for d in page.get_drawings() if d['rect'].width < 1 and d['rect'].height > 8}
    vrules = [(x, y0, y1) for x, y0, y1 in vr if sum(1 for _, a, b in vr if abs(a - y0) <= 1 and abs(b - y1) <= 1) >= 3]
    crosses = lambda a, b: any(min(a.x, b.x) < xv < max(a.x, b.x) and y0 < a.y < y1 and y0 < b.y < y1 for xv, y0, y1 in vrules)
    label = re.compile(r'\(?[가-힣]\)?')
    for sp in (_old_spans(page.get_texttrace()) if OLD else page.get_texttrace()):
        eqlike = OLD and oldeq_span(sp['font'], [c[0] for c in sp['chars']])
        if 'HyhwpEQ' not in sp['font'] and not eqlike:
            chs = [(c[0], c[2][0], c[2][1], sp['size'], c[3]) for c in sp['chars']]
            pr = [c for c in chs if c[0] != 32]
            if cur and pr and all(c[0] in (0x2032, 0x2033, 0x27) for c in pr):
                # a prime set in a text font right after a formula glyph (2023 수능: HaansoftBatang U+2032)
                last = cur[-1]
                for c in pr:
                    if abs(c[2] - last.y) < 1.5 * last.s and c[1] - last.x1 < 1.0 * last.s:
                        cur.append(G(0x2032, c[1], c[2], last.s, c[4]))
                        if consumed is not None: consumed.append((c[1], c[2]))
                continue
            if pend and not pr:
                pend.extend(chs); continue
            if cur and pr:
                # a blank's label: '(', '가', ')' may come as separate spans; hold them until the next formula glyph
                ref = pend[-1] if pend else None
                lastg = cur[-1]
                ly, lx = (ref[2], ref[4][2]) if ref else (lastg.y, lastg.x1)
                near = abs(pr[0][2] - ly) < 0.5 * 11 and -1.0 < pr[0][1] - lx < 1.5 * 11
                cand = ''.join(chr(c[0]) for c in pend if c[0] != 32) + ''.join(chr(c[0]) for c in pr)
                # words inside the formula's own open parenthesis: '(A의 넓이)-(B의 넓이)' (2024 6월, 2026 6월)
                inpar = sum((g.u == OPEN) - (g.u == CLOSE) for g in cur if abs(g.y - pr[0][2]) < 0.5 * 11) > 0
                if near and (re.fullmatch(r'\(?[가-힣]?\)?', cand) or inpar and re.fullmatch(r'[가-힣][가-힣 ]*', cand)):
                    pend.extend(chs); continue
            if pend:
                tchars.extend(pend); pend = []
            tchars.extend(chs)
            if pr:
                if cur: runs.append(cur)
                cur = []
            continue
        if pend:
            c0 = sp['chars'][0] if sp['chars'] else None
            cand = ''.join(chr(c[0]) for c in pend if c[0] != 32)
            ok = c0 is not None and abs(c0[2][1] - pend[-1][2]) < 0.5 * 11 and -1.0 < c0[2][0] - pend[-1][4][2] < 1.5 * 11 and \
                (re.fullmatch(r'\([가-힣]\)', cand) or (re.fullmatch(r'[가-힣]', cand) and cur[-1].u == OPEN and c0[0] == CLOSE)
                 or re.fullmatch(r'[가-힣][가-힣 ]*', cand) and c0[0] == CLOSE
                 and sum((g.u == OPEN) - (g.u == CLOSE) for g in cur if abs(g.y - pend[0][2]) < 0.5 * 11) > 0)
            if ok:
                cur.extend(_textglyphs(pend, cur[-1].s))
                if consumed is not None: consumed.extend((c[1], c[2]) for c in pend)
            else:
                tchars.extend(pend)
                runs.append(cur); cur = []
            pend = []
        for c in sp['chars']:
            if OLD and c[0] == 32: continue
            g = G(old_code(c[0]) if OLD else c[0], c[2][0], c[2][1], sp['size'], c[3])
            # KICE overprints some formulas (same glyph drawn twice at the same spot): keep one
            if any(h.u == g.u and abs(h.x - g.x) < 0.3 and abs(h.y - g.y) < 0.3 and abs(h.s - g.s) < 0.1 for h in cur[-40:]):
                continue
            if cur:
                # the reference size: a stretched bar's 'size' (up to 100) is its stretch, not a glyph size
                plain = [h for h in cur if h.u != BAR and h.u not in BRACE_PARTS] or cur
                ref = max(plain, key=lambda h: h.s)
                rs = min(ref.s, 14.0) if ref.u == BAR or ref.u in BRACE_PARTS else ref.s
                # far away on the page: a new object
                if abs(g.y - ref.y) > 2.5 * rs or g.x < min(h.x0 for h in cur) - 3 * rs or g.x > max(h.x1 for h in cur) + 2.5 * rs \
                        or crosses(cur[-1], g) and not any(isinstance(h, T) for h in cur[-3:]):
                    runs.append(cur); cur = []
            cur.append(g)
    tchars.extend(pend)
    if cur: runs.append(cur)
    if OLD: runs = _old_join_parens(runs)
    # words drawn after the formula they sit in ('(A의 넓이)-(B의 넓이)=6', 2024 6월: the formula's glyphs come
    # first, so the words' gap cut it): rejoin runs on one line where the first leaves a parenthesis open, the next
    # closes it and only Hangul words lie between
    i = 0
    while i + 1 < len(runs):
        a, b = runs[i], runs[i + 1]
        al = max(a, key=lambda h: h.x1 if h.u != BAR else h.x); bf = min(b, key=lambda h: h.x)
        y = al.y
        line = lambda r: [g for g in r if abs(g.y - y) < 0.5 * 11 and g.u != BAR]
        opened = sum((g.u == OPEN) - (g.u == CLOSE) for g in line(a)) > 0
        mid = sorted((c for c in tchars if abs(c[2] - y) < 2.5 and al.x1 - 0.5 < c[1] < bf.x), key=lambda c: c[1])
        if opened and bf.u == CLOSE and abs(bf.y - y) < 1.0 and mid and all(HANG(c[0]) or c[0] == 32 for c in mid) \
                and mid[0][1] - al.x1 < 1.5 * 11 and bf.x - mid[-1][4][2] < 1.5 * 11:
            a.extend(_textglyphs(mid)); a.extend(b); del runs[i + 1]
            tchars = [c for c in tchars if c not in mid]
            if consumed is not None: consumed.extend((c[1], c[2]) for c in mid)
            continue
        i += 1
    # overprinted formula pieces: KICE draws a blank-proof formula a second time, a little off (2022 수능 p5: '+',
    # '2' again 0.8pt lower), which leaves one-glyph runs that copy glyphs of a larger run
    twin = lambda g, r: any(h.u == g.u and abs(h.x - g.x) < 1.5 and abs(h.y - g.y) < 1.5 for h in r)
    runs = [r for r in runs if not (len(r) <= 4 and not any(isinstance(g, T) for g in r) and any(
        o is not r and len(o) > len(r) and all(twin(g, o) for g in r) for o in runs))]
    # overprinted text copies of labels already taken in
    labs = [h for r in runs for h in r if isinstance(h, T)]
    if labs:
        keep = []
        for c in tchars:
            dup = any(abs(c[1] - h.x) < 3.5 and abs(c[2] - h.y) < 3.0 for h in labs if HANG(c[0]) and c[0] == ord(h.t[0])) or \
                  (c[0] in (0x28, 0x29) and any(abs(c[2] - h.y) < 3.0 and -14 < c[1] - h.x < 14 for h in labs))
            if dup:
                if consumed is not None: consumed.append((c[1], c[2]))
            else:
                keep.append(c)
        tchars = keep
    # brace pieces drawn as runs of their own (2022 9월, 2023 6월, 2024 9월: one-glyph runs): one brace run
    for i, run in enumerate(runs):
        if not run or not _has_brace(run): continue
        bx = [g.x for g in run if g.u in BRACE_PARTS][0]
        for j in range(i + 1, len(runs)):
            other = runs[j]
            if other and any(g.u in BRACE_PARTS and abs(g.x - bx) < 1.5 for g in other):
                # the same brace: no piece twice (two cases one under the other share x), and near in height
                have = {g.u for g in run if g.u in (0xE078, 0xE079, 0xE07A)}
                new = [g for g in other if g.u in (0xE078, 0xE079, 0xE07A)]
                ys = [g.y for g in run if g.u in BRACE_PARTS]
                if any(g.u in have for g in new) or len({g.u for g in new}) < len(new): continue
                if not all(min(ys) - 130 < g.y < max(ys) + 130 for g in other if g.u in BRACE_PARTS): continue
                run.extend(other); runs[j] = []
    # piecewise rows drawn as separate runs after the brace (2023 수능 p8): pull runs that sit inside a brace's
    # height, to its right, into the brace's run; and the 'a_{n+1}=' just left of it
    W = page.rect.width
    for i, run in enumerate(runs):
        if not run: continue
        br = [g for g in run if g.u in BRACE_PARTS]
        if not br: continue
        bx0, bx, ytop, ybot = min(g.x0 for g in br), max(g.x1 for g in br), min(g.y0 for g in br), max(g.y1 for g in br)
        for j, other in enumerate(runs):
            if j == i or not other: continue
            right = max(g.x1 for g in run)
            colr = W / 2 if bx < W / 2 else W
            inside_brace = all(ytop - 2 <= g.y <= ybot + 2 and bx - 2 <= g.x < colr for g in other)
            same_row = any(abs(o.y - g.y) < 0.4 * g.s for o in other for g in run if g.u not in BRACE_PARTS)
            if inside_brace and min(g.x for g in other) <= right + (25 if same_row else 4) * 11:
                run.extend(other); runs[j] = []
        for j, other in enumerate(runs):
            if j == i or not other or _has_brace(other): continue
            ox1 = max(g.x1 for g in other)
            if ox1 <= bx0 + 1 and bx0 - ox1 < 2.5 * 11 and all(ytop - 2 <= g.y <= ybot + 2 for g in other if g.u != BAR):
                run.extend(other); runs[j] = []
        # the conditions' text-font words: on each row's line (a base-size glyph right of the brace sits on it),
        # every text char right of the brace up to the line's last closing parenthesis (text or formula)
        xr = W / 2 if bx < W / 2 else W
        rowy = sorted({round(g.y, 1) for g in run if g.u not in BRACE_PARTS and g.u != BAR and g.x > bx - 1 and g.s > 9})
        reg = [c for c in tchars if bx - 1 < c[1] < xr and any(abs(c[2] - y) < 2.5 for y in rowy)]
        lines = []
        for c in sorted(reg, key=lambda c: c[2]):
            if lines and abs(c[2] - lines[-1][0][2]) < 2.0: lines[-1].append(c)
            else: lines.append([c])
        taken = []
        for ln in lines:
            ln.sort(key=lambda c: c[1])
            y = ln[0][2]
            closes = [c[1] for c in ln if c[0] == 0x29] + [g.x for g in run if g.u == CLOSE and abs(g.y - y) < 2.5]
            if not closes: continue
            take = [c for c in ln if c[1] <= max(closes) + 0.5]
            if not any(HANG(c[0]) or c[0] in (0x28, 0x29) for c in take): continue
            taken += take
            run.extend(_textglyphs(take, 11.04))
        if taken:
            tchars = [c for c in tchars if c not in taken]
            if consumed is not None: consumed.extend((c[1], c[2]) for c in taken)
    return _stray_limits(_drawn_bars(page, [r for r in runs if r]))


def _stray_limits(runs):
    """an integral's limit drawn long after its sign (2027 수능 미적분 30: the lower limit pi/2 of the second integral
    in '..+\\int_{pi/2}^{pi} f(x)cos x dx=alpha' comes after the rest of the line's text) is a run of its own, all
    small glyphs (and bars), in the limit column of the sign: x from 0.15 to 1.2 sign sizes right of the sign, height
    within the sign's. Join it to the sign's run, where _int_limits takes it"""
    if OLD: return runs
    for run in list(runs):
        small = [g for g in run if isinstance(g, G) and not isinstance(g, T) and g.u != BAR]
        if not small or len(small) < len(run) - sum(1 for g in run if g.u == BAR) or max(g.s for g in small) > 0.85 * 11:
            continue
        x0 = min(g.x0 for g in run)
        host = [r for r in runs if r is not run and any(
            g.u == INTEG and g.x + 0.15 * g.s <= x0 <= g.x + 1.2 * g.s
            and all(g.y - g.s <= h.y <= g.y + 0.6 * g.s for h in run) for g in r)]
        if len(host) != 1: continue
        host[0].extend(run)
        runs = [r for r in runs if r is not run]
    return runs


def _drawn_bars(page, runs):
    """a fraction bar too long for the stretched bar glyph is drawn as a thin filled rectangle (2027 수능 20: a 216pt
    bar under '{x_2^2-...}-{x_1^2-...}' in the proof box), so the numerator and denominator come as separate runs with
    no bar: join the runs that sit right over and right under such a rectangle and give them a bar glyph at its place
    (baseline 6.74pt under the ink, as bar_len reads it)"""
    if OLD: return runs
    struct = {BAR, ARROW, RADIC, SIGMA, INTEG} | BRACE_PARTS
    for d in page.get_drawings():
        r = d['rect']
        if not (r.height < 1.0 and r.width > 20 and d.get('fill') is not None): continue
        if any(g.u == BAR and abs(g.x - r.x0) < 2 and abs(g.y - 6.74 - r.y0) < 2 for run in runs for g in run): continue
        body = lambda run, lo, hi: any(isinstance(g, G) and not isinstance(g, T) and g.u not in struct
                                       and r.x0 - 1 <= g.x0 and g.x1 <= r.x1 + 1 and lo < g.y - r.y0 < hi for g in run)
        up = [run for run in runs if body(run, -1.5 * 11, 0)]
        dn = [run for run in runs if body(run, 0, 1.7 * 11)]
        if not up or not dn: continue
        sz = [g.s for run in up + dn for g in run if isinstance(g, G) and g.u not in struct]
        s = max(set(sz), key=sz.count)
        merged = [g for run in up + dn for g in run] + [G(BAR, r.x0, r.y0 + 6.74, s, (r.x0, r.y0, r.x1, r.y1))]
        runs = [run for run in runs if not any(run is u for u in up + dn)] + [merged]
    return runs


class Node:
    """a parsed structure standing in a row like one glyph"""
    __slots__ = ('x0', 'x1', 'y', 's', 'tex', 'kind')

    def __init__(self, x0, x1, y, s, tex, kind='atom'):
        self.x0, self.x1, self.y, self.s, self.tex, self.kind = x0, x1, y, s, tex, kind

    @property
    def x(self):
        return self.x0

    def __repr__(self):
        return f'N({self.tex})@{self.x0:.1f},{self.y:.1f}/{self.s:.1f}'


def _claim(pool, pred):
    got = [g for g in pool if pred(g)]
    for g in got:
        pool.remove(g)
    return got


def _isg(h, *codes):
    return isinstance(h, G) and (not codes or h.u in codes)


LIMLET = (0x6C, 0x69, 0x6D)
FUNCNAMES = ('sin', 'cos', 'tan', 'sec', 'csc', 'cot', 'log', 'ln', 'lim', 'max', 'min')
RM = '\x01'


def _upright(m):
    """a run of upright lower-case glyphs: function names ('cos' + italic t = 'cost' before), else \\mathrm"""
    w = m.group(0).replace(RM, '')
    out, i = '', 0
    while i < len(w):
        for fn in sorted(FUNCNAMES, key=len, reverse=True):
            if w.startswith(fn, i):
                out += '\\' + fn + ' '; i += len(fn); break
        else:
            j = i
            while j < len(w) and not any(w.startswith(fn, j) for fn in FUNCNAMES): j += 1
            out += '\\mathrm{' + w[i:j] + '}'; i = j
    return out


def _base(items):
    gl = [g for g in items if isinstance(g, G) and g.u not in (BAR, ARROW, SIGMA, INTEG, RADIC) and g.u not in BRACE_PARTS]
    if not gl:
        return max(h.s for h in items if not _isg(h, BAR)) if any(not _isg(h, BAR) for h in items) else items[0].s
    # 'lim' is set at 13.2 against 11.04: it must not make the body glyphs look like scripts
    non = [g.s for g in gl if g.u not in LIMLET]
    return max(non) if non else max(g.s for g in gl)


def _int_limits(pool, base, pix, scale):
    """an integral's limits: the small glyphs (and bars) in the column right after the sign, split into upper and
    lower at the widest vertical gap (they interleave in x: '-3' under, '2' over). Claimed before the bars, or the
    lower limit's fraction bar takes the upper limit's denominator."""
    for g in sorted([h for h in pool if _isg(h, INTEG)], key=lambda h: h.x):
        cand = sorted([h for h in pool if h is not g and not _isg(h, BAR) and h.x >= g.x + 0.15 * g.s], key=lambda h: h.x)
        col, right = [], None
        for h in cand:
            if h.s < 0.85 * base and (right is None and h.x <= g.x + 1.2 * g.s or right is not None and h.x0 <= right + 0.6 * base):
                col.append(h); right = max(right or 0, h.x1)
            else:
                break
        if not col:
            continue
        left = min(h.x0 for h in col)
        lo_y, hi_y = min(h.y for h in col) - 0.9 * base, max(h.y for h in col) + 0.9 * base
        col += [h for h in pool if _isg(h, BAR) and h.x >= left - 2.0 and h.x1 <= right + 1.5 and lo_y <= h.y <= hi_y]
        v = lambda h: h.y - 4.5 if _isg(h, BAR) else h.y - 0.3 * h.s
        vs = sorted(col, key=v)
        gaps = [(v(b) - v(a), k) for k, (a, b) in enumerate(zip(vs, vs[1:]))]
        mid = g.y - 0.35 * g.s
        if gaps and max(gaps)[0] > 0.25 * base:
            k = max(gaps)[1]; hi, lo = vs[:k + 1], vs[k + 1:]
        elif sum(v(h) for h in vs) / len(vs) < mid:
            hi, lo = vs, []
        else:
            hi, lo = [], vs
        for h in col: pool.remove(h)
        pool.remove(g)
        nxt = [h for h in pool if h.x > right and abs(h.s - base) < 0.06 * base and abs(h.y - (g.y - 0.14 * g.s)) < 0.4 * base]
        y = min(nxt, key=lambda h: h.x).y if nxt else g.y - 0.14 * g.s
        t = '\\int ' + ('_{' + tex_row(lo, pix, scale) + '}' if lo else '') + ('^{' + tex_row(hi, pix, scale) + '}' if hi else '')
        pool.append(Node(g.x, right, y, base, t))


def _old_join_parens(runs):
    """older papers: a matrix's parentheses come as spans of their own ('(' ')' drawn before the entries, or tall
    pieces E07C~E081), so parentheses and entries end up in separate runs: join into one run every run with a glyph
    between such a parenthesis pair (height: the pieces' span, or +-20pt round a lone '(')"""
    PAR = {OPEN, CLOSE} | set(PAREN_PIECES)
    lone = lambda r: all(isinstance(g, G) and g.u in PAR for g in r)
    changed = True
    while changed:
        changed = False
        gl = [(g, i) for i, r in enumerate(runs) for g in r if isinstance(g, G)]
        for o, i in gl:
            pc = PAREN_PIECES.get(o.u)
            if pc == ('(', 'top'):
                cl = [(g, j) for g, j in gl if PAREN_PIECES.get(g.u) == (')', 'top') and abs(g.y - o.y) < 1 and g.x > o.x]
                bots = [g for g, j in gl if PAREN_PIECES.get(g.u) == ('(', 'bot') and abs(g.x - o.x) < 1 and o.y < g.y < o.y + 120]
                ytop, ybot = o.y0 - 2, (min(bots, key=lambda g: g.y).y1 + 2) if bots else o.y + 40
            elif o.u == OPEN and (lone(runs[i]) or not any(isinstance(g, G) and g.u == CLOSE and abs(g.y - o.y) < 1 and g.x > o.x for g in runs[i])):
                cl = [(g, j) for g, j in gl if g.u == CLOSE and abs(g.y - o.y) < 1 and g.x > o.x]
                ytop, ybot = o.y - 20, o.y + 18
            else:
                continue
            if not cl: continue
            c, j = min(cl, key=lambda t: t[0].x)
            x0, x1 = o.x0 - 0.5, c.x1 + 0.5
            mem = {i, j}
            for k, r in enumerate(runs):
                for g in r:
                    cx = (g.x0 + g.x1) / 2 if not (isinstance(g, G) and g.u == BAR) else g.x + 0.5
                    if x0 <= cx <= x1 and ytop <= g.y <= ybot: mem.add(k); break
            if len(mem) > 1:
                k0 = min(mem)
                for k in sorted(mem - {k0}):
                    runs[k0].extend(runs[k]); runs[k] = []
                runs = [r for r in runs if r]; changed = True; break
    return runs


_TALL = set()       # ids of parentheses rebuilt from tall pieces


def _old_pre(pool, base):
    """older papers: tall parentheses drawn in pieces (E07C~E081) -> one '(' / ')' glyph over their height; a hat
    accent E063 + the glyph under it -> \\hat{..}"""
    for side, code in (('(', OPEN), (')', CLOSE)):
        for t in [g for g in pool if isinstance(g, G) and PAREN_PIECES.get(g.u) == (side, 'top')]:
            bs = [g for g in pool if isinstance(g, G) and PAREN_PIECES.get(g.u) == (side, 'bot') and abs(g.x - t.x) < 1.0 and g.y > t.y]
            if not bs: continue
            b = min(bs, key=lambda g: g.y)
            parts = [t, b] + [g for g in pool if isinstance(g, G) and PAREN_PIECES.get(g.u) == (side, 'ext') and abs(g.x - t.x) < 1.0 and t.y < g.y < b.y]
            for g in parts: pool.remove(g)
            n = G(code, t.x, (t.y0 + b.y1) / 2 + 0.35 * t.s, t.s, (t.x0, t.y0, t.x1, b.y1))
            _TALL.add(id(n))
            pool.append(n)
    _hats(pool)


def _hats(pool):
    """a hat accent E063 + the glyph under it -> \\hat{..} (older papers; 2028 예시 6 표본비율 p-hat, 확률과 통계 in the
    common booklet; 2022~2027 papers have none)"""
    for h in [g for g in pool if isinstance(g, G) and g.u == HAT]:
        under = [g for g in pool if isinstance(g, G) and g is not h and g.u != HAT and abs(g.x - h.x) < 0.45 * h.s and abs(g.y - h.y) < 0.5 * h.s]
        if not under: continue
        u = min(under, key=lambda g: abs(g.x - h.x))
        pool.remove(h); pool.remove(u)
        pool.append(Node(u.x0, u.x1, u.y, u.s, '\\hat{' + INV.get(u.u, chr(u.u)).strip() + '}'))


def _old_matrix(pool, base, pix, scale):
    """older papers (행렬, 2005~2016): '(' ... ')' around glyphs on two or more rows -> one Node
    '\\begin{pmatrix} a & b \\\\ c & d \\end{pmatrix}'. Run on the raw glyphs, before fractions are built (a fraction in
    one row must not take the row below as its denominator). Rows: glyphs' ink intervals [y - 0.7 size, y] merged where
    they touch, a bar spanning its fraction [y - 12, y + 6]; the parentheses' origin lies below the first row (a plain
    '(' sits on its row). Columns: gaps over 0.3 em in the x projection of all rows."""
    def span(h):
        if not _isg(h, BAR): return (h.y - 0.7 * h.s, h.y)
        if any(_isg(r, RADIC) and abs(r.x1 - h.x) < 2.5 for r in pool): return (h.y - 2, h.y + 8)    # radical top: body under it
        return (h.y - 12, h.y + 5)                                                                  # fraction bar: parts over / under
    for o in sorted([g for g in pool if isinstance(g, G) and g.u == OPEN], key=lambda g: g.x):
        if o not in pool: continue
        cs = sorted([g for g in pool if isinstance(g, G) and g.u == CLOSE and g.x > o.x and abs(g.y - o.y) < 1.0], key=lambda g: g.x)
        for c in cs:
            reach = 1.6 * base + max(0, (o.y1 - o.y0) - 1.2 * base)
            inside = [h for h in pool if h is not o and h is not c and o.x < (h.x0 + h.x1) / 2 < c.x + 0.5 and abs(h.y - o.y) < reach]
            if not inside: break
            if any(_isg(h, OPEN, CLOSE) and abs(h.y - o.y) < 1.0 for h in inside): break
            iv = sorted((span(h) + (h,) for h in inside), key=lambda t: t[0])
            rows = []
            for a_, b_, h in iv:
                if rows and a_ <= rows[-1][1] + 1.0:
                    rows[-1][1] = max(rows[-1][1], b_); rows[-1][2].append(h)
                else:
                    rows.append([a_, b_, [h]])
            rows = [r for r in rows if any(_isg(h, BAR) or h.s >= 0.9 * base for h in r[2])] if len(rows) > 1 else rows
            if len(rows) < 2: break
            if not (rows[0][1] + 2 < o.y < rows[-1][1] + 0.6 * base): break
            if sum(len(r[2]) for r in rows) != len(inside): break     # a stray small glyph between rows: not a matrix
            # a plain '(' sits on a row's baseline (the denominator's '(x' under a numerator); a matrix's stretched
            # parentheses have their origin ~2.9pt above the last row (17 of 17 in 2010~2015 papers)
            if id(o) not in _TALL and any(abs(o.y - r[1]) < 1.5 for r in rows): break
            pts = sorted(((h.x0, h.x1) if not _isg(h, BAR) else (h.x0, h.x1)) for h in inside)
            cuts, right = [], None
            for a_, b_ in pts:
                if right is not None and a_ - right > 0.3 * base: cuts.append((right + a_) / 2)
                right = b_ if right is None else max(right, b_)
            texs = []
            for r in rows:
                cells = [[] for _ in range(len(cuts) + 1)]
                for h in r[2]:
                    cells[sum(1 for k in cuts if (h.x0 + h.x1) / 2 > k)].append(h)
                texs.append(' & '.join(tex_row(cl, pix, scale) for cl in cells))
            for h in inside + [o, c]: pool.remove(h)
            pool.append(Node(o.x0, c.x1, o.y - 3.5, base, '\\begin{pmatrix}' + ' \\\\ '.join(texs) + '\\end{pmatrix}'))
            break


def tex_row(gs, pix, scale):
    """glyphs (and Nodes) of one formula row -> LaTeX"""
    if not gs:
        return ''
    pool = list(gs)
    base = _base(pool)
    if OLD:
        _old_pre(pool, base)
        _old_matrix(pool, base, pix, scale)
    else:
        _hats(pool)
    _int_limits(pool, base, pix, scale)
    glyphs = [g for g in pool if isinstance(g, G)]
    xmax = max([g.x1 for g in glyphs if g.u not in (BAR, ARROW)] + [g.x1 for g in pool if not isinstance(g, G)] or [None])
    # 1. bars, longest first (an outer fraction holds the inner ones)
    binfo = {}
    for g in glyphs:
        if g.u == BAR:
            binfo[id(g)] = bar_len(pix, scale, g, xmax)
    vy = lambda h: binfo[id(h)][0] if _isg(h, BAR) and id(h) in binfo else h.y
    bars = sorted([g for g in glyphs if g.u == BAR], key=lambda g: -binfo[id(g)][1])
    for g in bars:
        if g not in pool:
            continue
        yi, L = binfo[id(g)]
        pool.remove(g)
        x0, x1 = g.x - 0.3, g.x + L + 0.3
        inside = lambda h, x0=x0, x1=x1: h.x0 >= x0 - 0.8 and h.x1 <= x1 + 1.0
        rad = [h for h in pool if _isg(h, RADIC) and abs(h.x1 - g.x) < 2.5 and h.y > yi]
        if rad:
            r = min(rad, key=lambda h: abs(h.x1 - g.x)); pool.remove(r)
            body = _claim(pool, lambda h: inside(h) and vy(h) > yi and h.y <= r.y + 0.5 * r.s)
            # an n-th root's index: a small glyph over the radical's hook
            idx = _claim(pool, lambda h: isinstance(h, G) and h.u not in (BAR, ARROW) and h.s < 0.8 * r.s and h.x >= r.x - 1.5
                         and h.x1 <= r.x + 0.75 * r.s and h.y < r.y - 0.25 * r.s and r.y - h.y < 1.0 * r.s)
            bs = [h for h in body if not _isg(h, BAR)]
            ms = max((h.s for h in bs), default=r.s)
            ys = [round(h.y, 1) for h in bs if isinstance(h, G) and abs(h.s - ms) < 0.06 * ms]
            y = max(set(ys), key=ys.count) if ys else r.y
            t = '\\sqrt' + ('[' + tex_row(idx, pix, scale) + ']' if idx else '') + '{' + tex_row(body, pix, scale) + '}'
            pool.append(Node(min([r.x] + [h.x0 for h in idx]), x1, y, ms, t)); continue
        isarrow = lambda h: _isg(h, ARROW)
        others = [h for h in pool if _isg(h, BAR) and not inside(h)]

        def blocked(h, above):
            # another bar (not one of this bar's parts) lies between h and this bar over h: h belongs to that one
            return any(b.x - 0.5 <= (h.x0 + h.x1) / 2 <= b.x1 + 0.5 and (h.y < vy(b) < yi if above else yi < vy(b) < h.y)
                       for b in others)
        up = [h for h in pool if inside(h) and not isarrow(h) and vy(h) < yi + 0.2 and yi - vy(h) < 1.5 * base and not blocked(h, True)]
        dn = [h for h in pool if inside(h) and not isarrow(h) and vy(h) > yi and vy(h) - yi < 1.7 * base and not blocked(h, False)]
        # a nested fraction's parts reach further: take what lies over / under the bars already claimed
        for grp, above in ((up, True), (dn, False)):
            k = 0
            while k < len(grp):
                b = grp[k]; k += 1
                if not _isg(b, BAR): continue
                by = vy(b)
                for h in pool:
                    if h in up or h in dn or not inside(h) or isarrow(h): continue
                    if (above and by - 1.5 * base < vy(h) < by + 0.2) or (not above and by < vy(h) < by + 1.7 * base):
                        grp.append(h)
        if up and dn:
            for h in up + dn: pool.remove(h)
            ps = max(h.s for h in up + dn if not _isg(h, BAR)) if any(not _isg(h, BAR) for h in up + dn) else base
            n = Node(g.x, g.x + L, yi + 0.3 * ps, ps, '\\frac{' + tex_row(up, pix, scale) + '}{' + tex_row(dn, pix, scale) + '}')
            pool.append(n); continue
        if dn:
            for h in dn: pool.remove(h)
            ps = max(h.s for h in dn)
            # an arrowhead glyph at the bar's right end on the same height = a vector (shaft + head, 2022~2024 papers)
            head = [h for h in pool if isinstance(h, G) and h.u == ARROW and abs(h.y - g.y) < 0.6 * h.s
                    and g.x + L - 1.2 * h.s <= h.x <= g.x + L + 0.5 * h.s]
            cmd = '\\overline'
            if head:
                pool.remove(head[0]); cmd = '\\overrightarrow'
            n = Node(g.x, g.x + L, max(h.y for h in dn), ps, cmd + '{' + tex_row(dn, pix, scale) + '}')
            pool.append(n); continue
        pool.append(Node(g.x, g.x + L, yi + 0.3 * base, base, '-'))
    # 2. vector arrows
    for g in [h for h in pool if isinstance(h, G) and h.u == ARROW]:
        if g not in pool: continue
        pool.remove(g)
        yi, L = bar_len(pix, scale, g, xmax)
        x0, x1 = g.x - 0.5, g.x + L + 0.5
        body = _claim(pool, lambda h: h.x0 >= x0 - 1 and h.x1 <= x1 + 1.5 and h.y > yi)
        if body:
            pool.append(Node(min(h.x0 for h in body), max(h.x1 for h in body), max(h.y for h in body), max(h.s for h in body),
                             '\\overrightarrow{' + tex_row(body, pix, scale) + '}'))
    # piecewise: a tall brace built from pieces (E078 top, E079 middle, E07A bottom, E07B extension); its rows already
    # hold their fractions as Nodes, so a row is the baseline of its base-size items
    br = [g for g in pool if isinstance(g, G) and g.u in BRACE_PARTS]
    if br:
        ytop, ybot = min(g.y0 for g in br), max(g.y1 for g in br)
        bl = min(h.x0 for h in br)
        left = [g for g in pool if g not in br and g.x1 <= bl + 0.5]
        right = [g for g in pool if g not in br and g not in left and ytop - 2 <= g.y <= ybot + 2]
        rest = [g for g in pool if g not in br and g not in left and g not in right]
        sz = sorted(g.s for g in right if not _isg(g, ARROW))
        rbase = max(set(sz), key=sz.count) if sz else 11.0
        ys = sorted(set(round(g.y) for g in right if abs(g.s - rbase) < 0.06 * rbase))
        rows = []
        for y in ys:
            if rows and y - rows[-1][-1] < 0.9 * rbase: rows[-1].append(y)
            else: rows.append([y])
        cents = [sum(r) / len(r) for r in rows]
        groups = [[] for _ in cents]
        for g in right:
            k = min(range(len(cents)), key=lambda i: abs(g.y - 0.15 * g.s * (g.s < 0.85 * rbase) - cents[i]))
            groups[k].append(g)
        cells, cutx = [], []
        for grp in groups:
            grp.sort(key=lambda g: g.x0)
            for a, b in zip(grp, grp[1:]):
                if b.x0 - a.x1 > 0.9 * rbase:
                    cutx.append(b.x0); break
        cx = min(cutx) if cutx else None
        for grp in groups:
            cut = None
            if cx is not None:
                cut = next((g for g in grp if g.x0 >= cx - 1.0), None)
                if cut is grp[0]: cut = None
            if cut is not None:
                i = grp.index(cut)
                cells.append(tex_row(grp[:i], pix, scale) + '&' + tex_row(grp[i:], pix, scale))
            else:
                cells.append(tex_row(grp, pix, scale))
        pre = tex_row(left, pix, scale) if left else ''
        return pre + '\\begin{cases}' + '\\\\'.join(cells) + '\\end{cases}' + (tex_row(rest, pix, scale) if rest else '')
    # 3. baseline: most common origin y of base-size plain glyphs
    # (plain glyphs first: brackets stretch about a lower origin, Nodes carry estimated baselines; '=' sits 0.5pt
    # above letters, so the baseline is the y with the most glyphs within 0.1 em)
    BRK = (OPEN, CLOSE, 0xE049, 0xE04A, 0xE04B, 0xE04C, 0xE101, 0xE04D)
    bs = [h for h in pool if isinstance(h, G) and abs(h.s - base) < 0.06 * base and h.u not in (SIGMA, INTEG, BAR) + BRK
          and h.u not in BRACE_PARTS] or [h for h in pool if abs(h.s - base) < 0.06 * base and not _isg(h, SIGMA, INTEG)] or pool
    yb = max((h.y for h in bs), key=lambda y: (sum(abs(o.y - y) < 0.1 * base for o in bs), -abs(y - sorted(o.y for o in bs)[len(bs) // 2])))
    seq = sorted(pool, key=lambda h: (h.x0 if not isinstance(h, G) else h.x, h.y))
    # 4. operators with limits under/over: sigma first, then 'lim' (a sum right after lim keeps its own k=1)
    for g in [h for h in seq if _isg(h, SIGMA)]:
        lims = [h for h in seq if h is not g and h.s < 0.85 * base and h.x0 >= g.x0 - 0.5 * base and h.x1 <= g.x1 + 0.5 * base
                and (h.y > g.y + 0.1 * base or h.y < g.y0 + 0.2 * base)]
        up = [h for h in lims if h.y < g.y0 + 0.2 * base]
        dn = [h for h in lims if h not in up]
        for h in lims: seq.remove(h)
        j = seq.index(g)
        seq[j] = Node(g.x, g.x1, yb, base, '\\sum' + ('_{' + tex_row(dn, pix, scale) + '}' if dn else '') +
                      ('^{' + tex_row(up, pix, scale) + '}' if up else '') + ' ')
    # 'lim': upright l, i, m on the baseline (set at 13.2 against 11.04; its h->0 sits underneath, interleaved in x)
    basel = sorted([h for h in seq if _isg(h, *LIMLET) and h.s >= 0.95 * base], key=lambda h: h.x)
    for k in range(len(basel) - 2):
        a, b_, c = basel[k:k + 3]
        if (a.u, b_.u, c.u) == LIMLET and all(h in seq for h in (a, b_, c)) and c.x - a.x < 1.6 * a.s \
                and abs(a.y - c.y) < 0.3 and abs(a.s - c.s) < 0.1:
            under = [h for h in seq if h not in (a, b_, c) and h.s < 0.85 * a.s and h.y > a.y + 0.4 * base
                     and h.x0 >= a.x0 - 0.8 * base and h.x1 <= c.x1 + 0.8 * base]
            for h in (a, b_, c) + tuple(under): seq.remove(h)
            seq.append(Node(a.x, c.x1, yb, base, '\\lim_{' + tex_row(under, pix, scale) + '}'))
    seq = sorted(seq, key=lambda h: (h.x0 if not isinstance(h, G) else h.x))
    # 5. scripts: a run of small items after an atom; its first-order items (the run's largest size) are over or
    # under the baseline, smaller ones are their own scripts and go with the first-order item before them
    out = ''
    j = 0

    def txt(h):
        if isinstance(h, T):
            return '\\text{' + h.t + '}'      # words, or a text-font comma in a condition (KICE U+002C)
        if isinstance(h, G):
            if h.u == INTEG: return '\\int '
            if 0x61 <= h.u <= 0x7A: return RM + chr(h.u)
            return INV.get(h.u, chr(h.u))
        return h.tex
    small = lambda h: h.s < 0.85 * base
    while j < len(seq):
        h = seq[j]
        if OLD and small(h) and isinstance(h, G) and h.y > yb + 0.08 * base and (not out or re.search(r'[(=+\-,]\s*$|\\times\s*$', out)):
            # older papers' combinations '{}_{n}C_{r}' (2010~2011 확률과 통계): small glyphs under the line before a
            # capital, nothing before them to be a script of -> a pre-subscript
            k = j
            while k < len(seq) and small(seq[k]): k += 1
            if k < len(seq) and isinstance(seq[k], G) and INV.get(seq[k].u, '') in ('C', 'P', 'H', 'Π'):
                out += '{}_{' + tex_row(seq[j:k], pix, scale) + '}'
                j = k
                continue
        if small(h) and out:
            run = [h]
            while j + 1 < len(seq) and small(seq[j + 1]):
                j += 1; run.append(seq[j])
            top = max(r.s for r in run)
            lvl = lambda r: 'sup' if r.y < yb - 0.1 * base else 'sub' if r.y > yb + 0.08 * base else 'mid'
            grp = {'sup': [], 'sub': [], 'mid': []}
            cur = None
            for r in run:
                if r.s >= 0.94 * top or cur is None:
                    cur = lvl(r)
                grp[cur].append(r)
            one = lambda rs: txt(rs[0]) if len(rs) == 1 and isinstance(rs[0], G) else tex_row(rs, pix, scale)
            if grp['mid']:
                out += one(grp['mid'])
            if grp['sub']:
                out += '_{' + one(grp['sub']) + '}'
                # KICE's sup starting where the sub ends (2027 수능 20 '36x_1^2': gap 0.00, 3 of 9 in 2022~; the other
                # 6 overlap the sub by 0.7~2.6pt) -> 'x_{1}{}^{2}', which eqtype sets after the sub
                if grp['sup'] and not OLD and all(isinstance(r, G) for r in grp['sub'] + grp['sup']) and \
                        min(r.x0 for r in grp['sup']) >= max(r.x1 for r in grp['sub']) - 0.3:
                    out += '{}'
            if grp['sup']:
                out += '^{' + one(grp['sup']) + '}'
        else:
            out += txt(h)
        j += 1
    out = re.sub('(?:' + RM + '[a-z])+', _upright, out)
    out = re.sub(r'\^\{([^{}]*)\}_\{([^{}]*)\}', r'_{\2}^{\1}', out)
    return out


def formulas(page, scale=4.0, consumed=None):
    """consumed: list that receives the origins of text-font characters taken into formulas (cases conditions)"""
    import pymupdf
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY)
    out = []
    for run in segment(page, consumed):
        try:
            t = tex_row(run, pix, scale)
        except Exception as e:
            t = '!ERR ' + repr(e)
        x0 = min(g.x0 for g in run); y0 = min(g.y0 for g in run); x1 = max(g.x1 for g in run); y1 = max(g.y1 for g in run)
        sz = sorted(g.s for g in run if not isinstance(g, T))
        gl = []
        for g in run:
            if isinstance(g, T):
                gl += [(c[0], round(c[1], 2), round(c[2], 2), round(c[3], 2)) for c in g.chars if c[0] != 32]
            else:
                gl.append((g.u, round(g.x, 2), round(g.y, 2), round(g.s, 2)))
        out.append(dict(latex=t.strip(), bbox=(x0, y0, x1, y1), size=max(set(sz), key=sz.count), n=len(run), glyphs=gl))
    return out


if __name__ == '__main__':
    import pymupdf
    d = pymupdf.open(sys.argv[1])
    for pno in map(int, sys.argv[2].split(',')):
        for fm in formulas(d[pno]):
            print(pno, f"{fm['bbox'][0]:.0f},{fm['bbox'][1]:.0f}", fm['latex'])
