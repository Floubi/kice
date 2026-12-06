"""KICE math paper -> our TR files per section, with KICE's own line breaks, figures (crops at KICE's printed width)
and boxes (<보기> / condition frames), so the engine can set exactly KICE's content.
usage: python -m kice.convert.kice2tr PDF OUTDIR   -> OUTDIR/{common,e1,e2,e3}/tr/*.lines.txt + OUTDIR/{..}/pages/Pnn.png
Sections: questions 1-22 on pages 1-8, then each elective 23-30 (4 pages each); from 2028학년도 one section, common,
with questions 1-30 on every page."""
import os, re, sys, json, collections
from kice import config   # every environment switch is listed in kice/config.py
import pymupdf as f
from kice.convert import kiceeq as KP
KP.INV.setdefault(0x2033, "''")
KP.STRUCT_U = {KP.BAR, KP.ARROW, KP.RADIC, KP.SIGMA, KP.INTEG} | KP.BRACE_PARTS
pdf, out = sys.argv[1], sys.argv[2]
COLS = ((87.0, 421.0), (436.0, 760.0)); DPI = 200; K = DPI / 72
if KP.OLD: COLS = ((86.0, 421.0), (434.0, 760.0))     # 2010 6·9월: right-column numbers at x 435.8
FULL = 405.4 - 87.9 - 11.2               # question picture width the engine scales by (xr - xl - 11.2)
doc = f.open(pdf)
n = min(len(doc), 20)                    # some files carry 홀수형 and 짝수형 back to back (2026 수능: 40 pages)
sections = [('common', range(0, 8))] + [(f'e{i + 1}', range(8 + 4 * i, 12 + 4 * i)) for i in range((n - 8) // 4)]
if KP.one_booklet(doc):                 # 2028학년도 on: questions 1-30 in one section (provisional)
    sections = [('common', KP.one_booklet(doc))]
# older papers (2010~2021: 30 questions, 가형/나형, 2-page electives 26~30 in 2010~2011 가형): KTR_SECTIONS='name:first-last,...'
# (0-based pages, worked out from the question numbers); unset = the 2022~ layout above
if config.get('KTR_SECTIONS'):
    sections = [(s.split(':')[0], range(int(s.split(':')[1].split('-')[0]), int(s.split(':')[1].split('-')[1]) + 1))
                for s in config.need('KTR_SECTIONS').split(',')]
meta = {}
TRACE = config.get('KTR_TRACE')        # checker: which PDF glyphs each TR line was made from (output unchanged)
trace = {}


def _src(gs):
    out = []
    for g in gs:
        if getattr(g, 'u', 0) == -2: out += [(chr(c[0]), c[1], c[2]) for c in g.chars if c[0] != 32]
        else: out.append((chr(g.u), g.x, g.y))
    return out


def rebuild_cases(pg, forms):
    """kiceeq cuts a cases brace into its piece glyphs (empty '\\begin{cases}\\end{cases}' formulas) and mixes the rows
    into one run: rebuild '\\begin{cases} row \\\\ row \\end{cases}' from the glyphs right of each brace, a row per
    baseline, split into value & condition at the widest gap over 12pt."""
    runs = KP.segment(pg)
    allg = [g for r in runs for g in r]
    tops = [g for g in allg if g.u == 0xE078]
    if not tops:
        return forms
    pix = pg.get_pixmap(matrix=f.Matrix(4.0, 4.0), colorspace=f.csGRAY)
    out = list(forms)
    for t in tops:
        bots = [g for g in allg if g.u == 0xE07A and abs(g.x - t.x) < 1 and g.y > t.y]
        if not bots: continue
        b = min(bots, key=lambda g: g.y)
        # only where kiceeq failed: an empty cases at this brace; a formula that already holds this cases is right
        here = lambda fm: fm['bbox'][0] - 2 <= t.x <= fm['bbox'][2] + 2 and fm['bbox'][1] - 20 <= t.y <= fm['bbox'][3] + 20
        if any(here(fm) and '\\begin{cases}' in fm['latex'] and not re.search(r'\\begin\{cases\}\s*\\end\{cases\}', fm['latex']) for fm in out):
            continue
        y0, y1 = t.y - 14, b.y + 6
        colx = 421.0 if t.x < 421 else 760.0
        rowg = [g for g in allg if t.x + 3 < g.x < colx and y0 <= g.y <= y1 and g.u not in (0xE078, 0xE079, 0xE07A, 0xE07B)]
        if not rowg: continue
        # row baselines from each row's first glyphs (just right of the brace): fraction parts later in a row are
        # body-size too and would make rows of their own
        lead = min(g.x for g in rowg)
        body = sorted({round(g.y, 0) for g in rowg if g.s >= 10.5 and g.x < lead + 12})
        bases = []
        for y in body:
            if not bases or y - bases[-1] > 8: bases.append(y)
        rows = {y: [] for y in bases}
        for g in rowg:
            rows[min(bases, key=lambda y: abs(y - g.y))].append(g)
        texs = []
        for y in bases:
            gs = sorted(rows[y], key=lambda g: g.x)
            gaps = [(gs[i + 1].x - (gs[i].x1 if hasattr(gs[i], 'x1') else gs[i].x + 0.6 * gs[i].s), i) for i in range(len(gs) - 1)]
            cut = max(gaps, default=(0, None))
            parts = [gs[:cut[1] + 1], gs[cut[1] + 1:]] if cut[0] > 12 else [gs]
            try:
                cells = [KP.tex_row(p_, pix, 4.0).strip() for p_ in parts]
                # the condition's parentheses are text-font glyphs, not formula glyphs: put them back
                if len(cells) == 2 and cells[1] and not cells[1].startswith('('): cells[1] = '(' + cells[1] + ')'
                texs.append(' & '.join(cells))
            except Exception:
                texs.append('')
        xs = [g.x for g in rowg] + [t.x]
        box = [min(xs), y0, max(g.x + g.s * 0.6 for g in rowg), y1]
        out = [fm for fm in out if not (fm['bbox'][0] >= t.x - 1 and fm['bbox'][2] <= box[2] + 2 and fm['bbox'][1] >= y0 - 4 and fm['bbox'][3] <= y1 + 8)]
        mid = [g for g in allg if g.u == 0xE079 and abs(g.x - t.x) < 1]
        midy = mid[0].y if mid else (t.y + b.y) / 2
        out.append(dict(latex='\\begin{cases}' + ' \\\\ '.join(texs) + '\\end{cases}', bbox=box,
                        glyphs=[(0, t.x, midy + 0.5, 11.04)], size=11.04, rebuilt=True,
                        src=_src(rowg + [t, b] + mid + [g for g in allg if g.u == 0xE07B and abs(g.x - t.x) < 1 and t.y < g.y < b.y])))
    return out
# HyhwpEQ code -> LaTeX for plain table cells (digits, letters, brackets, relations)
EQINV = {**{0xE034 + i: c for i, c in enumerate('1234567890')}, **{0xE000 + i: c for i, c in enumerate('ABCDEFGHIJKLMNOPQRSTUVWXYZ')},
         **{0xE0E5 + i: c for i, c in enumerate('abcdefghi')}, 0xE0EF: 'k', 0xE0F0: 'l', 0xE0F1: 'm', 0xE0F2: 'n', 0xE0F4: 'p',
         0xE0F5: 'q', 0xE0F6: 'r', 0xE0F7: 's', 0xE0F8: 't', 0xE0F9: 'u', 0xE0FA: 'v', 0xE0FB: 'w', 0xE0FC: 'x', 0xE0FD: 'y',
         0xE0FE: 'z', 0xE053: '.', 0xE052: ',', 0xE044: '(', 0xE045: ')', 0xE046: '-', 0xE047: '=', 0xE048: '+',
         0x2264: '\\le ', 0x2265: '\\ge ', 0xE055: '<', 0xE056: '>'}


def paren_conditions(fm):
    """KICE sets a cases condition's parentheses in the text font, so the formula layer has 'x\\le 2' where the page
    shows '(x\\le 2)': put them back (the bare text parentheses are dropped where the items are read)."""
    m = re.search(r'\\begin\{cases\}(.*)\\end\{cases\}', fm['latex'], re.S)
    if not m: return fm
    rows = []
    for row in m.group(1).split('\\\\'):
        if row.count('&') == 1:
            v, c = row.split('&'); c = c.strip()
            if c and not c.startswith('('): c = '(' + c + ')'
            row = v + '&' + c
        rows.append(row)
    fm = dict(fm, paren=True); fm['latex'] = fm['latex'][:m.start(1)] + '\\\\'.join(rows) + fm['latex'][m.end(1):]
    return fm


def split_lines(run):
    """kiceeq's segment() joins formula objects drawn one after another with no text between, even on two lines
    (2022_수능 21: '(다) Σa_n=-14' over 'a_1+a_3+...' below the frame; 2026_수능 20: a display going on to '= (다)' on
    the next line, written as '==' in one formula): cut a run where its body-size glyphs leave a gap of over 18pt
    between two rows that no fraction bar spans (a denominator sits under its bar)"""
    if any(g.u in KP.BRACE_PARTS for g in run): return [run]
    plain = [g for g in run if isinstance(g, KP.G) and not isinstance(g, KP.T) and g.u not in KP.STRUCT_U]
    if not plain: return [run]
    base = KP._base(plain)
    ys = sorted({round(g.y, 1) for g in plain if abs(g.s - base) < 0.06 * base})
    bars = [g for g in run if isinstance(g, KP.G) and g.u == KP.BAR]
    cuts = []
    for a, b in zip(ys, ys[1:]):
        if b - a > 18:
            low = [g for g in run if abs(g.y - b) < 1.0]
            # older papers: a limit's small 'n->inf' under lim / sigma sits level with a denominator ('lim x_n/n^2'):
            # judge the lower row by its body-size glyphs
            if KP.OLD: low = [g for g in low if g in plain and abs(g.s - base) < 0.06 * base] or low
            lx = min(g.x for g in low)
            if not any(a - 2 < g.y - 6.74 < b and g.x0 - 2 < lx < g.x1 + 2 for g in bars):
                cuts.append((a + b) / 2)
    if not cuts: return [run]
    parts = [[] for _ in range(len(cuts) + 1)]
    for g in run:
        # a glyph goes with the row its own baseline is nearest (scripts and limits stay within their row's gap)
        y = g.y - 6.74 if g.u == KP.BAR else g.y
        parts[sum(1 for c in cuts if y > c)].append(g)
    return [p for p in parts if p]


def tall_brackets(run):
    """a square bracket stretched over a fraction is drawn in pieces (2023_수능 9 '[-π/6, b]': top E100 / E102, extension
    E101 / E105, bottom E103 / E104; E101 is also the '|' glyph): one '[' / ']' glyph (E049 / E04A) on the row's baseline,
    which eqtype sizes to its content"""
    out = list(run)
    for top, ext, bot, code in ((0xE100, 0xE101, 0xE103, 0xE049), (0xE102, 0xE105, 0xE104, 0xE04A)):
        for t in [g for g in out if g.u == top]:
            bs = [g for g in out if g.u == bot and abs(g.x - t.x) < 0.5 and 0 < g.y - t.y < 40]
            if not bs: continue
            b = min(bs, key=lambda g: g.y)
            parts = [t, b] + [g for g in out if g.u == ext and abs(g.x - t.x) < 0.5 and t.y < g.y < b.y]
            body = [g for g in out if g not in parts and isinstance(g, KP.G) and abs(g.s - t.s) < 0.06 * t.s and t.y - 2 < g.y < b.y + 2]
            ys = sorted(round(g.y, 1) for g in body)
            y = max(set(ys), key=ys.count) if ys else (t.y + b.y) / 2
            out = [g for g in out if g not in parts] + [KP.G(code, t.x, y, t.s, (t.x0, t.y0, t.x1, b.y1))]
    return out


def blank_boxes(pg):
    """KICE's proof blanks: a small frame round a label '(가)' (a rectangle path, or four 0.36 lines drawn twice in
    2026_수능 20) -> [(x0, y0, x1, y1, label chars)], label chars = the text-font chars inside (overprinted copies
    included) as (code, x, y, size, bbox)"""
    rs, hs, vs = [], set(), set()
    for d in pg.get_drawings():
        r = d['rect']
        if d.get('color') is None: continue
        if 15 < r.width < 90 and 9 < r.height < 20 and 150 < r.y0 < 1070: rs.append((r.x0, r.y0, r.x1, r.y1))
        if r.height < 1 and 15 < r.width < 90: hs.add((round(r.x0, 1), round(r.x1, 1), round(r.y0, 1)))
        if r.width < 1 and 9 < r.height < 20: vs.add((round(r.x0, 1), round(r.y0, 1), round(r.y1, 1)))
    for a in sorted(hs):
        for b in sorted(hs):
            if abs(a[0] - b[0]) < 0.6 and abs(a[1] - b[1]) < 0.6 and 9 < b[2] - a[2] < 20 and \
                    any(abs(v[0] - a[0]) < 0.6 and abs(v[1] - a[2]) < 0.6 and abs(v[2] - b[2]) < 0.6 for v in vs) and \
                    any(abs(v[0] - a[1]) < 0.6 and abs(v[1] - a[2]) < 0.6 and abs(v[2] - b[2]) < 0.6 for v in vs):
                rs.append((a[0], a[2], a[1], b[2]))
    out = []
    chars = [(c[0], c[2][0], c[2][1], sp['size'], c[3]) for sp in pg.get_texttrace() if 'HyhwpEQ' not in sp['font'] for c in sp['chars']]
    for r in rs:
        if any(abs(o[0] - r[0]) < 1 and abs(o[1] - r[1]) < 1 for o in out): continue
        lab = [c for c in chars if r[0] - 0.5 <= c[1] <= r[2] + 0.5 and r[1] <= c[2] <= r[3] + 1 and c[0] != 32]
        if any(KP.HANG(c[0]) for c in lab): out.append(tuple(r) + (lab,))
    return out


def label_once(lab):
    """a blank's label chars without KICE's overprinted copies, left to right"""
    keep = []
    for c in sorted(lab, key=lambda c: c[1]):
        if not any(k[0] == c[0] and abs(k[1] - c[1]) < 3.6 and abs(k[2] - c[2]) < 3.0 for k in keep): keep.append(c)
    return keep


def in_box(b, x, y):
    return b[0] - 0.5 <= x <= b[2] + 0.5 and b[1] <= y <= b[3] + 1


def formulas(pg, consumed, boxes=()):
    """KP.formulas with runs cut at line changes (split_lines) and blanks in boxes written \\boxed{(가)}; otherwise
    the same"""
    pix = pg.get_pixmap(matrix=f.Matrix(4.0, 4.0), colorspace=f.csGRAY)
    out = []
    runs = [p for r in KP.segment(pg, consumed) for p in split_lines(r)]
    runs = [tall_brackets(r) for r in runs]
    # a double prime set in a text font (2026_9월 e2 28 f″: HaansoftBatang U+2033) is taken in as a single prime 0x2032
    dbl = {(round(c[2][0], 1), round(c[2][1], 1)) for sp in pg.get_texttrace() if 'HyhwpEQ' not in sp['font'] for c in sp['chars'] if c[0] == 0x2033}
    for r in runs:
        for g in r:
            if g.u == 0x2032 and (round(g.x, 1), round(g.y, 1)) in dbl: g.u = 0x2033
    # a blank as a denominator (2026_9월 20: 'BC = 1/[(나)] × AD'): the fraction rule is a drawn line, not a bar
    # glyph, and the label's text span cut the formula in two: put a bar glyph on the rule, the label under it and
    # the formula part after the fraction into one run
    taken = {(round(x, 1), round(y, 1)) for x, y in consumed}
    rules = [d['rect'] for d in pg.get_drawings() if d['rect'].height < 1 and 8 < d['rect'].width < 120 and d.get('color') is not None]
    for b in boxes:
        lab = [c for c in b[4] if (round(c[1], 1), round(c[2], 1)) not in taken]
        if not lab: continue
        rl = [r for r in rules if r.x0 - 1 <= b[0] and b[2] <= r.x1 + 1 and 0 < b[1] - r.y0 < 6 and r.width > b[2] - b[0] - 2
              and not (abs(r.x0 - b[0]) < 1 and abs(r.x1 - b[2]) < 1)]
        if not rl: continue
        r = rl[0]
        num = [run for run in runs if any(r.x0 - 1 <= g.x <= r.x1 and r.y0 - 14 < g.y < r.y0 for g in run)]
        if len(num) != 1: continue
        run = num[0]
        run.append(KP.G(KP.BAR, r.x0, r.y0 + 6.74, 11.04, (r.x0, r.y0 - 1, r.x1, r.y0 + 1)))
        run.extend(KP._textglyphs(label_once(lab), 11.04))
        consumed.extend((c[1], c[2]) for c in b[4])
        after = [o for o in runs if o is not run and r.x1 - 1 <= min(g.x for g in o) <= r.x1 + 15 and any(abs(g.y - r.y0 - 3.5) < 3 for g in o)]
        if after:
            run.extend(after[0]); runs.remove(after[0])
    for run in runs:
        try:
            t = KP.tex_row(run, pix, 4.0)
        except Exception as e:
            t = '!ERR ' + repr(e)
        # a label the formula took in ('B((가), -sin a)') sitting in a blank's box: KICE's boxed blank
        for X in sorted({ch for g in run if isinstance(g, KP.T) for ch in g.t if KP.HANG(ord(ch))
                         and any(in_box(b, g.x, g.y) for b in boxes)}):
            t = t.replace('(\\text{' + X + '})', '\\boxed{(' + X + ')}')
        x0 = min(g.x0 for g in run); y0 = min(g.y0 for g in run); x1 = max(g.x1 for g in run); y1 = max(g.y1 for g in run)
        sz = sorted(g.s for g in run if not isinstance(g, KP.T))
        gl = []
        for g in run:
            if isinstance(g, KP.T):
                gl += [(c[0], round(c[1], 2), round(c[2], 2), round(c[3], 2)) for c in g.chars if c[0] != 32]
            else:
                gl.append((g.u, round(g.x, 2), round(g.y, 2), round(g.s, 2)))
        out.append(dict(latex=t.strip(), bbox=(x0, y0, x1, y1), size=max(set(sz), key=sz.count), n=len(run), glyphs=gl))
    return out
def gapped(a, b):
    """two text spans KICE set a word space apart without a space char (the spans are placed: '(나)' '모든', 'ㄴ.'
    '함수', '①' 'ㄱ', '∙' '카드를', '않은' '학생만'): a gap over 2pt from the first's last glyph box to the second's
    origin (a word space leaves 3.4~5.9, the bullet 2.6; glyphs of one word 0~0.5)"""
    return a[3] == 't' and b[3] == 't' and b[1] - a[4] > 2.0 and not b[2][:1].isspace()


def merge(rs, gap=4):
    rs = [list(r) for r in rs]; ch = True
    while ch:
        ch = False
        for i in range(len(rs)):
            for j in range(i + 1, len(rs)):
                a, b = rs[i], rs[j]
                if a[0] - gap <= b[2] and b[0] - gap <= a[2] and a[1] - gap <= b[3] and b[1] - gap <= a[3]:
                    rs[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]; del rs[j]; ch = True; break
            if ch: break
    return rs
for sec, pages in sections:
    od = f'{out}/{sec}'; os.makedirs(od + '/tr', exist_ok=True); os.makedirs(od + '/pages', exist_ok=True)
    qs, cur = {}, None
    setq = None                                 # older papers: question a set header '[a~b]' opened
    pos = {}
    for pn in pages:
        pg = doc[pn]; pname = f'P{pn + 1:02d}'
        pg.get_pixmap(dpi=DPI).save(f'{od}/pages/{pname}.png')
        # text-font pieces kiceeq took into formulas (cases conditions' words and parentheses, blanks' labels '(가)',
        # words inside a formula's parentheses): dropped from the text so they are not set twice
        cons = []
        boxes = blank_boxes(pg)
        forms = [paren_conditions(fm) for fm in rebuild_cases(pg, formulas(pg, cons, boxes))]
        consumed = {(round(x, 1), round(y, 1)) for x, y in cons}
        taken = lambda c: any((round(c['origin'][0], 1) + dx, round(c['origin'][1], 1) + dy) in consumed
                              for dx in (-0.1, 0, 0.1) for dy in (-0.1, 0, 0.1))
        imgs =merge([i['bbox'] for i in pg.get_image_info() if i['bbox'][1] > 150 and i['bbox'][3] < 1075 and i['bbox'][2] - i['bbox'][0] > 20
                      and i['bbox'][3] - i['bbox'][1] > 20])      # under 20pt tall: a symbol drawn inside a text line
        rects = []
        for d in pg.get_drawings():
            r = d['rect']
            if r.width > 150 and r.height > 22 and 150 < r.y0 < 1070 and d.get('color') is not None:
                rects.append([r.x0, r.y0, r.x1, r.y1])
        # KICE math frames (conditions (가)(나), <보기>) are four separate 0.36 lines: pair the long horizontals
        # whose ends meet verticals into rectangles
        hs, vs = [], []
        for dd in pg.get_drawings():
            r = dd['rect']
            if r.height < 1 and r.width > 40 and 150 < r.y0 < 1070: hs.append((round(r.x0, 1), round(r.x1, 1), round(r.y0, 1)))
            if r.width < 1 and r.height > 22 and 150 < r.y0 < 1070: vs.append((round(r.x0, 1), round(r.y0, 1), round(r.y1, 1)))
        hs, vs = sorted(set(hs), key=lambda h: (h[2], h[0])), sorted(set(vs))
        # a <보기> frame's top rule is drawn in two pieces, broken for its title (2022~2027: 12 frames): join pieces
        # on one height whose gap holds the title
        tit = [(l['bbox'], ''.join(sp['text'] for sp in l['spans'])) for b in pg.get_text('dict')['blocks'] for l in b.get('lines', [])]
        jh = []
        for h in hs:
            if jh and abs(jh[-1][2] - h[2]) < 0.5 and 0 < h[0] - jh[-1][1] < 80 and any(
                    '보' in t and jh[-1][1] - 2 <= bb[0] and bb[2] <= h[0] + 2 and abs((bb[1] + bb[3]) / 2 - h[2]) < 8 for bb, t in tit):
                jh[-1] = (jh[-1][0], h[1], h[2])
            else:
                jh.append(h)
        hs = [h for h in jh if h[1] - h[0] > 150]
        for i_, a_ in enumerate(hs):
            for b_ in hs[i_ + 1:]:
                if abs(a_[0] - b_[0]) < 1.5 and abs(a_[1] - b_[1]) < 1.5 and b_[2] - a_[2] > 22:
                    left = any(abs(v[0] - a_[0]) < 1.5 and abs(v[1] - a_[2]) < 1.5 and abs(v[2] - b_[2]) < 1.5 for v in vs)
                    right = any(abs(v[0] - a_[1]) < 1.5 and abs(v[1] - a_[2]) < 1.5 and abs(v[2] - b_[2]) < 1.5 for v in vs)
                    if left and right:
                        rects.append([a_[0], a_[2], a_[1], b_[2]]); break
        rects = merge(rects, 1)
        # question data tables (확률분포 / 교차표: 2022_6월 e1 24, 2022_9월 e1 29 (two), 2023_9월 e1 27): a frame found above
        # whose inside holds rules of its own width and verticals running its full height -> a grid, not a <<BOX>>
        mtabs = []
        for r in rects:
            ihs = sorted({h[2] for h in hs if abs(h[0] - r[0]) < 1.5 and abs(h[1] - r[2]) < 1.5 and r[1] + 1 < h[2] < r[3] - 1})
            ivs = sorted({v[0] for v in vs if r[0] + 2 < v[0] < r[2] - 2 and abs(v[1] - r[1]) < 1.5 and abs(v[2] - r[3]) < 1.5})
            if ihs and ivs:
                mtabs.append((r, [r[1]] + ihs + [r[3]], [r[0]] + ivs + [r[2]]))
        if config.get('MTAB_DEBUG'):
            for r, ys_, xs_ in mtabs: print('MTAB', pdf.split('/')[-1][:8], pn + 1, [round(v, 1) for v in r], ys_, xs_, file=sys.stderr)
        # small grids floated right of the text (표준정규분포표): >= 4 equal horizontal rules 60..160 wide, 15..20 apart
        tgrids = []
        hl = sorted({(round(dd['rect'].x0, 1), round(dd['rect'].x1, 1), round(dd['rect'].y0, 1)) for dd in pg.get_drawings()
                     if dd['rect'].height < 1 and 60 < dd['rect'].width < 160 and 150 < dd['rect'].y0 < 1070})
        byx = collections.defaultdict(list)
        for x0_, x1_, y_ in hl: byx[(round(x0_), round(x1_))].append(y_)
        for (gx0, gx1), gys in byx.items():
            gys = sorted(set(gys))
            if len(gys) >= 4 and all(15 < b_ - a_ < 20 for a_, b_ in zip(gys, gys[1:])):
                gvs = sorted({round(dd['rect'].x0, 1) for dd in pg.get_drawings() if dd['rect'].width < 1
                              and abs(dd['rect'].y0 - gys[0]) < 1 and gx0 - 1 <= dd['rect'].x0 <= gx1 + 1})
                tgrids.append((gx0, gx1, gys, gvs))
            elif KP.OLD and len(gys) == 3 and 14 < gys[1] - gys[0] < 24 and gys[2] - gys[1] > 30:
                # older papers (2010 6·9월): the table has rules only under its head and at the bottom; rows from the
                # baselines of the glyphs between the second and last rule
                gvs = sorted({round(dd['rect'].x0, 1) for dd in pg.get_drawings() if dd['rect'].width < 1
                              and abs(dd['rect'].y0 - gys[0]) < 1 and abs(dd['rect'].y1 - gys[2]) < 1 and gx0 - 1 <= dd['rect'].x0 <= gx1 + 1})
                if len(gvs) < 2: continue
                bl = sorted({round(c[2][1], 1) for sp in pg.get_texttrace() for c in sp['chars']
                             if gx0 < c[2][0] < gx1 and gys[1] < c[2][1] < gys[2] and c[0] != 32 and sp['size'] > 9})
                rows_y = []
                for y_ in bl:
                    if rows_y and y_ - rows_y[-1][-1] < 6: rows_y[-1].append(y_)
                    else: rows_y.append([y_])
                if len(rows_y) < 2: continue
                mids = [(a_[-1] + b_[0]) / 2 - 4 for a_, b_ in zip(rows_y, rows_y[1:])]
                tgrids.append((gx0, gx1, gys[:2] + mids + gys[2:], gvs))
        for x0, x1 in COLS:
            items = []
            inbox = collections.defaultdict(list)       # blank box -> its label's text chars (not taken by a formula)
            for b in pg.get_text('rawdict')['blocks']:
                for l in b.get('lines', []):
                    for s in l['spans']:
                        if 'HyhwpEQ' in s['font'] or not s['chars']: continue
                        if KP.OLD:      # formula letters in the text font are read as formula glyphs (kiceeq.old_eq_mask)
                            m_ = KP.old_eq_mask(s['font'], [ord(c['c']) for c in s['chars']])
                            if any(m_):
                                s = dict(s, chars=[c for c, e in zip(s['chars'], m_) if not e])
                                if not ''.join(c['c'] for c in s['chars']).strip(): continue
                        if consumed:
                            s = dict(s, chars=[c for c in s['chars'] if not taken(c)])
                            if not s['chars']: continue
                        bk = [(c, next((i for i, b_ in enumerate(boxes) if in_box(b_, *c['origin'])), None)) for c in s['chars']]
                        if any(i is not None for c, i in bk) and x0 <= s['chars'][0]['origin'][0] < x1:
                            for c, i in bk:
                                if i is not None: inbox[i].append(c)
                            s = dict(s, chars=[c for c, i in bk if i is None])
                            if not s['chars']: continue
                        c0 = s['chars'][0]
                        if not (x0 <= c0['origin'][0] < x1) or not (150 < c0['origin'][1] < 1070): continue
                        # a word space KICE placed without a space char inside one span ('①ㄱ', 5.4pt): write it
                        t = ''.join((' ' if k and c['origin'][0] - s['chars'][k - 1]['bbox'][2] > 2.0 and c['c'].strip()
                                     and s['chars'][k - 1]['c'].strip() else '') + c['c'] for k, c in enumerate(s['chars']))
                        if not t.strip() or t.strip() in ('홀수형', '′', '수학 영역'): continue
                        if any(r[0] - 2 <= c0['origin'][0] <= r[2] + 2 and r[1] - 2 <= c0['origin'][1] <= r[3] + 2 for r in imgs): continue
                        if re.fullmatch(r'[()\s]+', t) and any(fm.get('paren') and fm['bbox'][0] <= c0['origin'][0] <= fm['bbox'][2] + 40
                                                               and fm['bbox'][1] <= c0['origin'][1] <= fm['bbox'][3] for fm in forms):
                            for fm in forms:
                                if fm.get('paren') and fm['bbox'][0] <= c0['origin'][0] <= fm['bbox'][2] + 40 and fm['bbox'][1] <= c0['origin'][1] <= fm['bbox'][3]:
                                    fm.setdefault('psrc', []).extend((c['c'], c['origin'][0], c['origin'][1]) for c in s['chars']); break
                            continue
                        items.append((c0['origin'][1], c0['origin'][0], t, 't', s['chars'][-1]['bbox'][2],
                                      [(c['c'], c['origin'][0], c['origin'][1], 't') for c in s['chars']]))
            # a blank's label in a box, set in the text: KICE's boxed blank, one formula item '$\\boxed{(가)}$'
            for i, cs in inbox.items():
                lab = label_once([(ord(c['c']), c['origin'][0], c['origin'][1], 0, c['bbox']) for c in cs if c['c'].strip()])
                items.append((lab[0][2], lab[0][1], '$\\boxed{' + ''.join(chr(c[0]) for c in lab) + '}$', 'f', max(c[4][2] for c in lab),
                              [(c['c'], c['origin'][0], c['origin'][1]) for c in cs], 'box'))
            for fm in forms:
                bx = fm['bbox']
                # a stretched bar / radical glyph's box reaches far above its line (an overline 'AB' on a page's
                # first line: box top 147 for a baseline at 175): judge a formula's place by its glyph origins
                top = bx[1] if bx[1] > 150 else min([g[2] for g in fm['glyphs']] or [bx[1]])
                if not (x0 <= bx[0] < x1) or not (150 < top < 1070): continue
                if any(r[0] - 2 <= bx[0] and bx[2] <= r[2] + 2 and r[1] - 2 <= bx[1] and bx[3] <= r[3] + 2 for r in imgs): continue
                # vertical span from the glyph baselines (a fraction bar glyph is drawn at ~146pt and its box
                # covers half a column), body glyphs 10.5~13.5pt ('lim' is set at 13.2)
                gy = [g[2] for g in fm['glyphs'] if g[3] < 40] or [bx[3]]
                tb = [it[0] for it in items if it[3] == 't' and min(gy) - 12 <= it[0] <= max(gy) + 4]
                body = [g for g in fm['glyphs'] if 10.5 <= g[3] <= 13.5]
                # the formula's own baseline is its leftmost body-size glyph ('l' of lim, 'f' of f(x)); a fraction's
                # parts are body-size too but never first. Snap it to the text line it sits on.
                # the text line most of its body-size glyphs sit on (within 1.5pt); else its leftmost body glyph's line
                votes = {y: sum(1 for g in body if abs(g[2] - y) < 1.5) for y in tb}
                if votes and max(votes.values()) > 0:
                    base = max(votes, key=votes.get)
                else:
                    # a fraction-only formula (choices '3/8'): its bar (E06D) runs 2.7pt under the text baseline
                    bars = [g for g in fm['glyphs'] if g[0] == 0xE06D]
                    own = bars[0][2] - 2.7 if bars else (min(body, key=lambda g: g[1])[2] if body else (bx[1] + bx[3]) / 2 + 3)
                    base = min(tb, key=lambda y: abs(y - own)) if tb and min(abs(y - own) for y in tb) < 4 else own
                items.append((base, bx[0], '$' + fm['latex'].strip() + '$', 'f', bx[2],
                              (fm.get('src') or [(chr(g[0]), g[1], g[2]) for g in fm['glyphs'] if g[0] > 0]) + fm.get('psrc', [])))
            ev = []                                     # (y, order, kind, payload)
            for r in imgs:
                if x0 <= r[0] < x1:
                    w = (r[2] - r[0]) / FULL
                    ev.append((r[1], 1, 'img', f'<<IMG {pname} {int(r[0] * K)},{int(r[1] * K)},{int(r[2] * K)},{int(r[3] * K)} w={w:.3f}>>'))
            bogi = []                                   # (rect, text left edge) of <보기> frames in this column
            for r in rects:
                inside = [it for it in items if r[0] <= it[1] <= r[2] and r[1] <= it[0] <= r[3]]
                # the paper's closing notice box ('* 확인 사항', '답안지'): the engine draws its own. Not any box with
                # '확인' (2024_수능 e1 28: '확인한 수가 1이면' in a frame of the question was dropped whole)
                if any(re.search(r'확인\s*사항|답안지', it[2]) for it in inside):
                    items = [it for it in items if it not in inside]
                    continue
                if x0 - 2 <= r[0] < x1:
                    title = any('보' in it[2] and abs(it[0] - r[1]) < 8 for it in items)
                    ev.append((r[1] - 0.5, 0, 'box', '<<BOX 보기>>' if title else '<<BOX>>')); ev.append((r[3] + 0.5, 2, 'end', '<<END>>'))
                    if title: items = [it for it in items if not (abs(it[0] - r[1]) < 8 and it[2].strip() and re.fullmatch(r'\s*<?\s*(보\s*기|보|기)?\s*>?\s*', it[2]))]
                    if title:
                        xs_ = [it[1] for it in items if r[0] <= it[1] <= r[2] and r[1] + 8 <= it[0] <= r[3]]
                        if xs_: bogi.append((r, min(xs_)))
            for gx0, gx1, gys, gvs in tgrids:
                if not (x0 <= gx0 < x1): continue
                inside = [it for it in items if gx0 <= it[1] <= gx1 and gys[0] <= it[0] <= gys[-1]]
                if not inside: continue
                items = [it for it in items if it not in inside]
                # cells from the glyphs themselves: the formula rebuild runs across the cell rules
                chars = [(c['origin'][0], c['origin'][1], c['c'], 'HyhwpEQ' in sp['font'])
                         for b in pg.get_text('rawdict')['blocks'] for l in b.get('lines', []) for sp in l['spans'] for c in sp['chars']
                         if gx0 < c['origin'][0] < gx1 and gys[0] < c['origin'][1] < gys[-1] and c['c'].strip()]
                rows_ = []
                for ri in range(len(gys) - 1):
                    cells_ = []
                    for ci in range(max(1, len(gvs) - 1)):
                        cx0, cx1 = (gvs[ci], gvs[ci + 1]) if len(gvs) > 1 else (gx0, gx1)
                        cc = sorted((ch for ch in chars if gys[ri] < ch[1] < gys[ri + 1] and cx0 < ch[0] < cx1), key=lambda t: t[0])
                        tex = ''.join(EQINV.get(ord(ch[2]), ch[2]) if ch[3] else ch[2] for ch in cc)
                        # older papers: 'P(0≤Z≤z)' mixes text-font P ( ) ≤ with formula glyphs -> one formula
                        old_eq = KP.OLD and cc and any(ch[3] for ch in cc) and all(ch[3] or ch[2].isascii() or ch[2] in '≤≥≦≧' for ch in cc)
                        if old_eq: tex = ''.join(EQINV.get(ord(ch[2]), {'≤': '\\le ', '≥': '\\ge ', '≦': '\\leqq ', '≧': '\\geqq '}.get(ch[2], ch[2])) for ch in cc)
                        cells_.append(f'${tex}$' if cc and (all(ch[3] for ch in cc) or old_eq) else tex)
                    rows_.append('‖'.join(cells_))
                    if TRACE: trace.setdefault(('rt', id(rows_)), []).append([(ch[2], ch[0], ch[1]) for ch in chars if gys[ri] < ch[1] < gys[ri + 1]])
                hb = min(ch[1] for ch in chars) if chars else min(it[0] for it in inside)     # header baseline
                ev.append((hb - 2.8 + 4.0, 2, 'rtable', rows_))
                if TRACE: trace[('rt', id(rows_))] = (trace.get(('rt', id(rows_)), []), pn)     # right after the line it sits beside
            # question tables: cells from the items (text spans + kiceeq formulas, which are cut at the cell rules) by
            # baseline row and x column; the cell lines, the caption and the frame stay in pos.json (KICE's own lines)
            # but are not set as text: '<<TABLE caption>>' + '1|cell‖cell¶' rows + '<<END>>'
            tspan = []
            for r, ys_, xs_ in mtabs:
                if not (x0 - 2 <= r[0] < x1): continue
                def joined(its):
                    its = sorted(its, key=lambda t: t[1]); txt = ''
                    for k, it in enumerate(its):
                        if txt and (it[3] == 'f' or its[k - 1][3] == 'f') and not txt.endswith(' ') and not re.match(r'^[,.)]', it[2]): txt += ' '
                        elif txt and gapped(its[k - 1], it) and not txt.endswith(' '): txt += ' '
                        txt += it[2]
                    return re.sub(r'\s+', ' ', txt).strip()
                rows_ = []
                for ri in range(len(ys_) - 1):
                    rows_.append('‖'.join(joined([it for it in items if ys_[ri] < it[0] < ys_[ri + 1] and xs_[ci] - 1 < it[1] < xs_[ci + 1]])
                                          for ci in range(len(xs_) - 1)))
                cap = [it for it in items if r[1] - 12 < it[0] < r[1] and r[0] <= it[1] <= r[2] and '단위' in it[2]]
                cap = [it for it in items if cap and abs(it[0] - cap[0][0]) < 1.5 and r[0] <= it[1] <= r[2] + 2]   # '(' '단위' ':' '명' ')' spans
                ctext = re.sub(r'\(\s*단위\s*:\s*', '(단위: ', joined(cap)) if cap else ''
                tspan.append((min([it[0] for it in cap] + [r[1]]) - 1, r[3] + 1))
                if TRACE:
                    trace[('mt', pn, r[0], r[1])] = [[g for it in cap for g in it[5]]] + [[g for it in items if ys_[ri] < it[0] < ys_[ri + 1]
                                                       and xs_[0] - 1 < it[1] < xs_[-1] for g in it[5]] for ri in range(len(ys_) - 1)]
                ev.append((r[1] - 0.5, 0, 'mtable', (ctext, rows_) + ((trace[('mt', pn, r[0], r[1])], pn) if TRACE else ())))
            # a blank between two formula pieces ('R_2 = [(가)] × BD', '-( [(나)] )'): KICE's box sits in the formula
            # (the engine spaces it as such: 0.148 em after '=', 0.268 after '+'), so write one formula
            OPEND = re.compile(r'(=|\+|-|:|\(|\\times|\\le|\\ge|<|>|\\ne|\\cdot)\s*\$$')
            OPSTART = re.compile(r'^\$\s*(\\times|\+|-|=|\)|\\cdot|:|<|>|\\le|\\ge)')
            for b_ in [it for it in items if len(it) > 6]:
                if b_ not in items: continue
                fs = [it for it in items if it[3] == 'f' and len(it) < 7 and abs(it[0] - b_[0]) < 2]
                a_ = [it for it in fs if -3 <= b_[1] - it[4] < 12 and OPEND.search(it[2])]
                nb = b_
                if a_:
                    a_ = a_[0]; items.remove(a_); items.remove(nb)
                    nb = (a_[0], a_[1], a_[2][:-1] + nb[2][1:], 'f', nb[4], a_[5] + nb[5], 'box'); items.append(nb)
                c_ = [it for it in fs if it in items and -3 <= it[1] - nb[4] < 12 and OPSTART.search(it[2])]
                if c_:
                    c_ = c_[0]; items.remove(c_); items.remove(nb)
                    nb = (nb[0], nb[1], nb[2][:-1] + c_[2][1:], 'f', c_[4], nb[5] + c_[5], 'box'); items.append(nb)
            items.sort(key=lambda t: (t[0], t[1]))
            lines = []
            for it in items:
                if lines and abs(it[0] - lines[-1][0]) < 6.5: lines[-1][1].append(it)
                else: lines.append([it[0], [it]])
            for y, its in lines:
                its.sort(key=lambda t: t[1])
                txt = ''
                for k, it in enumerate(its):
                    piece = it[2]
                    if txt and (it[3] == 'f' or its[k - 1][3] == 'f') and not txt.endswith(' ') and not re.match(r'^[,.)]', piece): txt += ' '
                    elif txt and gapped(its[k - 1], it) and not txt.endswith(' '): txt += ' '
                    txt += piece
                txt = re.sub(r'\s+', ' ', txt).strip()
                if re.fullmatch(r'(5\s*지선다형|단\s*답\s*형)', txt): continue
                ind = 0 if (its[0][1] - x0 < 12 or re.match(r'^[①②③④⑤]', txt)) else 1
                # inside a <보기> frame the items ㄱ. ㄴ. ㄷ. start at the frame's text edge (no indent; KICE 36 of 36),
                # their wrapped lines hang further in
                inb = False
                for r, bx_ in bogi:
                    if r[0] <= its[0][1] <= r[2] and r[1] <= y <= r[3]:
                        ind = 0 if its[0][1] - bx_ < 3 else 1; inb = True
                # a line ending well before the column's text edge is broken by hand (box lines, lines beside a
                # floated table): it must not be justified
                short = max(it[4] for it in its) < (405.4 if x0 < 421 else 754.1) - 25
                ev.append((y, 1, 'line', (ind, txt, short, inb, [g for it in its for g in it[5]], pn)))
            ev.sort(key=lambda e: (e[0], e[1]))
            for y, _, kind, pl in ev:
                if kind == 'line':
                    m = re.match(r'^(\d{1,2})\.\s*', pl[1])
                    # older papers' two-question sets: '[13~14] 그림과 같이 ... 13번과 14번의 두 물음에 답하시오.' heads
                    # the first question's file (it stood at the end of the question before)
                    ms = KP.OLD and re.match(r'^\[\s*(\d{1,2})\s*[~～∼-]\s*(\d{1,2})\s*\]', pl[1])
                    if ms and 0 < int(ms.group(1)) <= 30:
                        cur = int(ms.group(1)); qs[cur] = []; setq = cur
                    elif m and 0 < int(m.group(1)) <= 30:
                        cur = int(m.group(1))
                        if not (KP.OLD and setq == cur): qs[cur] = []
                        pl = (0, f'{cur}. ' + pl[1][m.end():]) + tuple(pl[2:])
                if cur is None: continue
                if not (kind in ('line', 'box', 'end') and any(lo <= y <= hi for lo, hi in tspan)):
                    qs[cur].append((kind, pl))
                if kind in ('rtable', 'mtable'): continue        # floats / grids: no line of its own to compare
                pos.setdefault(cur, []).append((kind, pl[1] if kind == 'line' else pl, pn - pages[0], 0 if x0 < 400 else 1, round(y, 2)))
    for q, ev in sorted(qs.items()):
        body = []
        tq = []                                  # trace: (TR line, its PDF glyphs, page)
        for k, (kind, pl) in enumerate(ev):
            if kind == 'rtable':
                rg, rp = trace.get(('rt', id(pl)), ([], 0)) if TRACE else ([], 0)
                tq += [(f'0|{r_}¶', rg[i] if i < len(rg) else [], rp) for i, r_ in enumerate(pl)]
                body += ['<<RTABLE>>'] + [f'0|{r_}¶' for r_ in pl] + ['<<END>>']; continue
            if kind == 'mtable':
                if TRACE: tq += [(f'<<TABLE {pl[0]}>>', pl[2][0], pl[3])] + [(f'1|{r_}¶', pl[2][i + 1], pl[3]) for i, r_ in enumerate(pl[1])]
                body += [f'<<TABLE {pl[0]}>>' if pl[0] else '<<TABLE>>'] + [f'1|{r_}¶' for r_ in pl[1]] + ['<<END>>']; continue
            if kind != 'line': body.append(pl); continue
            ind, t = pl[0], pl[1]
            nxt = next((e for e in ev[k + 1:]), None)
            # a <보기> item's wrapped line (indent 1 after the item's 0) continues the item
            hang = len(pl) > 3 and pl[3] and nxt is not None and nxt[0] == "line" and len(nxt[1]) > 3 and nxt[1][3] and ind == 0 and nxt[1][0] == 1
            end = '¶' if (pl[2] or nxt is None or nxt[0] != 'line' or re.match(r'^[①②③④⑤]', nxt[1][1]) or (nxt[1][0] != ind and not hang)
                          or re.search(r'[.?\]]$', t)) else ''
            body.append(f'{ind}|{t}{end}')
            tq.append((body[-1], pl[4], pl[5]))
        trace[f'{sec}/{q}'] = tq
        open(f'{od}/tr/Q{q:02d}_01.lines.txt', 'w', encoding='utf-8').write(
            'PAGE: ?\nHEADER: NONE\nTOPCUT: no\nBOTTOMCUT: no\nPASSAGE:\n<<SAME x>>\nQUESTION:\n' + '\n'.join(body) + '\nBRACKETS:\n(none)\nDIFFS:\n(none)\n')
    json.dump({str(k): v for k, v in pos.items()}, open(f'{od}/pos.json', 'w'), ensure_ascii=False)
    meta[sec] = sorted(qs)
if TRACE:
    json.dump({k: v for k, v in trace.items() if isinstance(k, str)}, open(TRACE, 'w'), ensure_ascii=False)
print(json.dumps(meta))
