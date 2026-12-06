"""KICE 영어 layout: eng2tr line files -> an 8-page A3 paper in KICE's English form.

usage: STYLE=kice-eng python -m kice.layout.eng TRDIR OUT.pdf
  TRDIR: a paper's tr/ folder (eng2tr: OUT/common/tr); pictures are cropped from TRDIR/../pages/Pnn.png.
  SRC_PAGES=1 (default): every question, set header and passage part starts in the page and column the line file
  names (source placement). SRC_PAGES=0: rules only (pages from KICE's fixed question plan, columns by fit).
  REPORT=file.json: where each question number and set header was set (kice measure eng reads it).

The line breaks are KICE's own (one TR line = one printed line); AUTO_BREAK=2 makes them by rule instead
(kice.layout.engbreak). What the layout decides is vertical: the space
between rows by their kinds (values/eng.py, measured on KICE 2022~2025), the column's English line pitch (KICE's
default for the question, squeezed in 1/30 steps when a column overflows) and the space between questions, which
KICE makes equal down a column so that its last line sits on the foot."""
import os, re, sys, json
import pymupdf
from kice import config
from kice.layout import styles
if styles.STYLE_ID != 'kice-eng':
    raise SystemExit('kice.layout.eng needs STYLE=kice-eng')
from kice.layout import typeset as T, engtr
from kice.values import eng as V

SRC = config.get('SRC_PAGES', '1') != '0'
REPORT = config.get('REPORT')
ROWS = config.get('REPORT_ROWS', '0') == '1'      # REPORT also lists every row's position (measuring aid)
COLS = V.COLS

# ---------------------------------------------------------------- faces and text runs

MARKS = re.compile(r'(\{\{BLANK [\d.]+\}\}|\\\*|\\_|\*\*|~~|~\*|!!|@@|\^\^|__|\[\[|\]\]|\$\^\{[^}]*\}\$|\$_\{[^}]*\}\$|\t)')
HANGUL = re.compile(r'[ᄀ-ᇿ㄰-㆏가-힣]')


def cells(text):
    """TR text -> [(ch, style)]; style: dict(b bold, i italic, a Arial Black, n notice face, g sans, u underline,
    f word frame, sup); blanks come as ('BLANK', w), a tab as ('\t', None)"""
    st = dict(b=False, i=False, a=False, n=False, g=False, u=False, f=False)
    out = []
    for part in MARKS.split(text):
        if not part:
            continue
        if part.startswith('{{BLANK'):
            out.append(('BLANK', dict(st, w=float(part[8:-2]))))
        elif part in ('\\*', '\\_'):
            out.append((part[1], dict(st)))
        elif part == '**':
            st['b'] = not st['b']
        elif part == '~~':
            st['i'] = not st['i']
        elif part == '~*':
            st['b'] = st['i'] = not (st['b'] and st['i'])
        elif part == '!!':
            st['a'] = not st['a']
        elif part == '@@':
            st['n'] = not st['n']
        elif part == '^^':
            st['g'] = not st['g']
        elif part == '__':
            st['u'] = not st['u']
        elif part in ('[[', ']]'):
            st['f'] = part == '[['
        elif part == '\t':
            out.append(('\t', None))
        elif re.fullmatch(r'\$[\^_]\{[^}]*\}\$', part):
            for ch in part[3:-2]:
                out.append((ch, dict(st, sup=part[1])))
        else:
            for ch in part:
                out.append((ch, dict(st)))
    return out


def face(ch, s, kind):
    """(font key, size, glyph_style role or None) for one character of a row kind"""
    o = ord(ch)
    hangul = HANGUL.match(ch) is not None
    foot = kind == 'foot'
    if s.get('n'):
        return ('sg', V.SIZE['notice'], None)
    if kind in ('hdr', 'hdr2'):
        return ('g', V.SIZE['hdr'] if (hangul or ch in '～~') else V.SIZE['hdr_digit'], 'g' if ch not in '[]' else 'xt')
    if s.get('a'):
        return ('ab' if 'ab' in T.FONTS else 'lsb', V.SIZE['arial'], None)
    if ch in '①②③④⑤' or (o >= 0x2460 and o <= 0x24ff) or (o >= 0x3260 and o <= 0x327f):
        return ('r', V.SIZE['ko'], 'r')
    if hangul or 0x3000 <= o <= 0x30ff or 0xff00 <= o <= 0xffef and ch not in '～':
        if s.get('g'):
            return ('g', V.SIZE['ko'], 'g')
        return ('r', V.SIZE['foot_ko'] if foot else V.SIZE['ko'], 'b' if s.get('b') else 'r')
    if ch in '―→∙·◯☓○×' or o >= 0x2190 and o < 0x2460 or 0x25a0 <= o <= 0x27bf:
        return ('r', V.SIZE['ko'], 'r')
    size = V.SIZE['foot'] if foot else V.SIZE['label'] if kind == 'label' else V.SIZE['en']
    if s.get('sup'):
        size *= 0.65
    key = {(False, False): 'lr', (True, False): 'lb', (False, True): 'li', (True, True): 'lj'}[(s.get('b', False), s.get('i', False))]
    return (key, size, None)


def advance(ch, s, kind):
    key, size, role = face(ch, s, kind)
    if role is not None:
        if HANGUL.match(ch):
            return V.HAN_ADV * size / V.SIZE['ko']
        f, xs, *_ = T.glyph_style(ch, role)
        return T.FONTS[f].glyph_advance(ord(ch)) * size * T.SX * xs if T._has(f, ch) else size * 0.5
    f = T.FONTS[key]
    return f.glyph_advance(ord(ch)) * size if f.has_glyph(ord(ch)) else size * 0.5


def space_w(kind, korean):
    return V.SPACE_KO if korean else (V.SPACE_FOOT if kind == 'foot' else V.SPACE_EN)


# ---------------------------------------------------------------- the paper's rows

class Paper:
    def __init__(self, trdir):
        T.GOLD = trdir
        self.rows = engtr.load(trdir)
        engtr.flex(self.rows)
        units, cur = [], None
        for r in self.rows:
            if cur is None or r.get('flex') or r.get('set_start'):
                cur = []
                units.append(cur)
            cur.append(r)
        self.units = units


def is_start(r):
    return r.get('flex')


def gap_between(a, via, b, pitch):
    """baseline (or picture edge) of a to b's first baseline, with the markers between them. KICE squeezes a
    column as a whole: every space in it shrinks with the English pitch."""
    s = pitch / V.PITCH
    if a['kind'] == 'lpara' and b['kind'] == 'en' and not via:
        return pitch
    if a['kind'] == b['kind'] and not via and a['kind'] in V.SAME:
        return pitch if a['kind'] == 'en' else V.SAME[a['kind']] * s
    key = f"{a['kind']}/{'+'.join(via)}/{b['kind']}"
    if key in V.GAP:
        return V.GAP[key] * s
    key2 = f"{a['kind']}//{b['kind']}"
    extra = sum(V.VIA.get(v, 0.0) for v in via)
    if key2 in V.GAP:
        return (V.GAP[key2] + extra) * s
    return (V.GAP_DEFAULT + extra) * s


def row_h(r):
    """extra height of a row below its first baseline (a picture's height, a table row's further lines)"""
    if r['kind'] == 'img':
        return r['h'] * min(1.0, 1.0)
    if r['kind'] == 'row':
        return (r['lines'] - 1) * V.ROW_LINE
    return 0.0


def stack(rows, pitch):
    """rows of one column -> (positions relative to the first row's baseline, list of (index, natural gap) at unit
    starts). Each position: y of the row's first baseline (a picture: its top)."""
    pos, starts = [], []
    y, prev, via = 0.0, None, []
    for i, r in enumerate(rows):
        if r['kind'] in ('boxtop', 'boxend', 'tabletop', 'tableend', 'colbreak'):
            if r['kind'] != 'colbreak':
                via.append(r['kind'])
            pos.append(None)
            continue
        if r['kind'] == 'gap':
            y += r['h'] * pitch / V.PITCH
            pos.append(None)
            continue
        if prev is not None:
            d = gap_between(prev, via, r, pitch)
            if is_start(r):
                starts.append((i, V.FLEX_EXTRA.get(f"{prev['kind']}/{r['kind']}", 0.0)))
                d = 0.0                   # the shared space is added by the column (fill)
            y += d + (row_h(prev) if prev['kind'] != 'img' else prev['h'])
        pos.append(y)
        prev, via = r, []
    return pos, starts, prev


def bottom_of(rows, pos):
    """the last row's bottom reference: its last baseline (a picture: its bottom)"""
    for r, p in zip(reversed(rows), reversed(pos)):
        if p is not None:
            return r, p + (r['h'] if r['kind'] == 'img' else row_h(r))
    return None, 0.0


def column_top(rows, page):
    first = next(r for r in rows if r['kind'] not in ('boxtop', 'tabletop', 'colbreak', 'gap'))
    if page == 0:
        return V.TOP1.get(first['kind'], V.TOP1['num'])
    return V.TOP.get(first['kind'], V.TOP['num'])


def fill(rows, page, col, last_page):
    """place one column: KICE's default pitch for its questions, squeezed in steps while the shared space between
    questions would fall under its least; returns (pitch, top, gap, positions)"""
    qs = [r['q'] for r in rows if r.get('q')]
    p0 = min(V.P_DEFAULT.get(q, V.PITCH) for q in qs) if qs else V.PITCH
    top = column_top(rows, page)
    foot = V.FOOT_LAST if last_page and col == 1 else V.FOOT
    k = round((1 - p0 / V.PITCH) * 30)
    while True:
        p = V.PITCH * (1 - k / 30)
        pos, starts, _ = stack(rows, p)
        last, b = bottom_of(rows, pos)
        tail = V.TAIL.get(last['kind'], 0.0) if last else 0.0
        n = len(starts)
        room = foot - tail - top - b - sum(e for _, e in starts)
        g = room / n if n else 0.0
        if (n and g >= V.G_MIN) or (not n and room >= 0) or k >= V.STEP_MAX:
            break
        k += 1
    if not n:
        g = 0.0
    out, add, ext = [], 0.0, dict(starts)
    for i, (r, y) in enumerate(zip(rows, pos)):
        if i in ext:
            add += g + ext[i]
        out.append(None if y is None else top + y + add)
    return p, top, g, out


# ---------------------------------------------------------------- columns: source places or rules

def columns_src(paper):
    cols = {}
    for r in paper.rows:
        cols.setdefault(r['src'], []).append(r)
    return cols


def columns_rules(paper):
    """pages from KICE's question plan (the same in all 17 papers 2022~2027); a page splits between two units (a
    question, a set header with its passage, a passage part from its label). Of the splits where both columns fit
    (at least G_MIN between questions, no more than STEP_RULES steps of squeeze), KICE's is the one whose two
    columns get the closest shared space; if none fits, the one squeezed least"""
    pages = {}
    for u in paper.units:
        q = next((r['q'] for r in u if r.get('q')), None)
        pages.setdefault(V.PAGE_OF_Q.get(q, 7), []).append(u)
    cols = {}
    for pg, us in sorted(pages.items()):
        # split points: unit starts, and a passage label row ('(B)') inside a unit
        flat = [r for u in us for r in u]
        cands = [i for i, r in enumerate(flat) if i and (r.get('set_start') or is_start(r) or r['kind'] == 'label')]
        best, fits, least = None, [], []
        for i in cands:
            left = [r for r in flat[:i] if r['kind'] != 'colbreak']
            p, top, g, pos = fill(left, pg, 0, pg == 7)
            starts = stack(left, p)[1]
            ok = (g >= V.G_MIN or not starts) and p >= V.PITCH * (1 - V.STEP_RULES / 30) - 1e-6
            right = [r for r in flat[i:] if r['kind'] != 'colbreak']
            if right:
                p2, top2, g2, pos2 = fill(right, pg, 1, pg == 7)
                least.append((-min(p, p2), i))
                if ok:
                    ok = (g2 >= V.G_MIN or not stack(right, p2)[1]) and p2 >= V.PITCH * (1 - V.STEP_RULES / 30) - 1e-6
            last, b = bottom_of(left, [x - top if x is not None else None for x in pos])
            if not starts and top + b > V.FOOT:
                ok = False
            if ok:
                best = i
                if starts and right and stack(right, p2)[1]:
                    fits.append((abs(g - g2), -i, i))
        if fits:
            best = min(fits)[2]
        elif best is None and least:
            best = min(least)[1]
        if best is None:
            best = cands[0] if cands else len(flat)
        cols[(pg, 0)] = [r for r in flat[:best] if r['kind'] != 'colbreak']
        cols[(pg, 1)] = [r for r in flat[best:] if r['kind'] != 'colbreak']
    return cols


# ---------------------------------------------------------------- drawing

class Eng:
    def __init__(self, paper):
        self.paper = paper
        self.cv = T.Canvas()
        self.cv.total = 8
        self.cv.form = '홀수형' if config.get('EXAM_SESSION', '수능') == '수능' else ''   # 6월·9월 papers have no form box
        self.choices3 = False
        self.report = dict(questions=[], headers=[], notices=[], columns=[])

    def run(self, out):
        cols = columns_src(self.paper) if SRC else columns_rules(self.paper)
        last = max(p for p, c in cols) if cols else 0
        for pg in range(last + 1):
            self.cv.new_page()
            if pg == last:
                self.cv.closing_box(None)
            for c in (0, 1):
                rows = cols.get((pg, c), [])
                if not rows:
                    continue
                p, top, g, pos = fill(rows, pg, c, pg == last)
                self.report['columns'].append(dict(page=pg + 1, col=c, pitch=round(p, 3), gap=round(g, 2)))
                self.draw_col(rows, pos, pg, c, p)
        self.cv.flush()
        self.cv.doc.subset_fonts()          # keep only the glyphs used, as typeset does
        self.cv.doc.save(out, garbage=3, deflate=True)
        if REPORT:
            json.dump(self.report, open(REPORT, 'w'), ensure_ascii=False, indent=1)

    def frame(self, x0, a, b, top, bot):
        sh = self.cv.page.new_shape()
        sh.draw_rect(T.fitz.Rect(x0 + a, top, x0 + b, bot))
        sh.finish(width=V.BOX_RULE); sh.commit()

    def draw_col(self, rows, pos, pg, c, pitch):
        x0, x1 = COLS[c]
        box, table, notice, self.choices3 = None, None, None, False
        for i, (r, y) in enumerate(zip(rows, pos)):
            k = r['kind']
            # the listening notices sit in a frame (the line files mark only the closing one as a box)
            if k == 'notice' and y is not None:
                if notice is None:
                    notice = [y, y]
                    self.report['notices'].append(dict(q=r['q'], page=pg + 1, col=c, base=round(y, 2)))
                notice[1] = y
            elif notice is not None and k not in ('boxend',):
                self.frame(x0, *V.NOTICE_X, notice[0] - V.NOTICE_PAD_TOP, notice[1] + V.NOTICE_PAD_BOT)
                notice = None
            if k == 'boxtop':
                nxt = next((j for j in range(i + 1, len(rows)) if pos[j] is not None), None)
                box = dict(top=None if nxt is None else pos[nxt] - V.BOX_PAD_TOP, notice=nxt is not None and rows[nxt]['kind'] == 'notice', last=None)
                continue
            if k == 'boxend':
                if box and box['last'] is not None and not box['notice']:
                    self.frame(x0, *V.BOX_X, box['top'], box['last'] + V.BOX_PAD_BOT)
                box = None
                continue
            if k == 'tabletop':
                table = dict(xs=r['xs'], rows=[], size=r['size'])
                continue
            if k == 'tableend':
                if table:
                    self.draw_table(table, x0)
                table = None
                continue
            if y is None:
                continue
            if box is not None:
                box['last'] = y + (r['h'] if k == 'img' else row_h(r))
            if ROWS:
                self.report.setdefault('rows', []).append([r['q'], k, pg + 1, c, round(y, 2)])
            if r.get('q_start'):
                self.report['questions'].append(dict(num=r['q'], page=pg + 1, col=c, first_base=round(y, 2)))
            if k == 'hdr':
                self.report['headers'].append(dict(q=r['q'], page=pg + 1, col=c, base=round(y, 2)))
            if k == 'img':
                self.draw_img(r, x0, y)
            elif k == 'row':
                table['rows'].append((r, y))
            else:
                self.draw_text(r, x0, x1, y, inbox=box is not None and not box['notice'])
        if notice is not None:
            self.frame(x0, *V.NOTICE_X, notice[0] - V.NOTICE_PAD_TOP, notice[1] + V.NOTICE_PAD_BOT)

    def draw_img(self, r, x0, y):
        try:
            png, pw, ph, w = T.picture(r['raw'][6:-2].replace(' float', ''))
        except Exception as e:      # a missing page picture: leave the room empty
            print('eng: picture', r['raw'], e, file=sys.stderr)
            return
        sx0 = r['box'][0] - COLS[0 if r['box'][0] < 421 else 1][0]
        self.cv.page.insert_image(T.fitz.Rect(x0 + sx0, y, x0 + sx0 + r['w'], y + r['h']), stream=png)

    def draw_table(self, t, x0):
        if not t['rows']:
            return
        xs = [float(v.lstrip('g')) for v in t['xs'].split('/')[0].split(',') if v]
        top = t['rows'][0][1] - V.ROW_TOP
        bot = t['rows'][-1][1] + row_h(t['rows'][-1][0]) + V.ROW_BOT
        hb = t['rows'][1][1] - V.ROW_TOP if len(t['rows']) > 1 else bot
        sh = self.cv.page.new_shape()           # the heading row on grey, under the rules
        sh.draw_rect(pymupdf.Rect(x0 + xs[0], top, x0 + xs[-1], hb))
        sh.finish(color=None, fill=(V.TABLE_FILL,) * 3, width=0); sh.commit()
        sh = self.cv.page.new_shape()           # top, under the heading and bottom: thick
        for y in sorted({top, hb, bot}):
            sh.draw_line((x0 + xs[0], y), (x0 + xs[-1], y))
        sh.finish(width=V.TABLE_RULE); sh.commit()
        sh = self.cv.page.new_shape()           # between body rows and between columns: thin
        for r, y in t['rows'][2:]:
            sh.draw_line((x0 + xs[0], y - V.ROW_TOP), (x0 + xs[-1], y - V.ROW_TOP))
        for x in xs[1:-1]:
            sh.draw_line((x0 + x, top), (x0 + x, bot))
        sh.finish(width=V.BOX_RULE); sh.commit()
        for r, y in t['rows']:
            text = r['text']
            mark = ''
            if '\t' in text:
                mark, text = text.split('\t', 1)
            for j, ch in enumerate(mark):
                self.put(x0 + V.TEXT_X, y + j * V.ROW_LINE, ch, {}, 'ko')
            nl = max(c.count('⏎') + 1 for c in text.split('‖'))
            for ci, cell in enumerate(text.split('‖')):
                if ci + 1 >= len(xs):
                    break
                a, b = x0 + xs[ci], x0 + xs[ci + 1]
                dy = (nl - 1 - cell.count('⏎')) * V.ROW_LINE / 2      # fewer lines than the row: centred
                for li, part in enumerate(cell.split('⏎')):
                    cs = cells(part)
                    w = sum(advance(ch, s, 'en') if ch != ' ' else V.SPACE_EN for ch, s in cs if s is not None and ch != 'BLANK')
                    x = (a + b) / 2 - w / 2
                    for ch, s in cs:
                        if s is None or ch == 'BLANK':
                            continue
                        if ch != ' ':
                            self.put(x, y + dy + li * V.ROW_LINE, ch, s, 'en')
                        x += advance(ch, s, 'en') if ch != ' ' else V.SPACE_EN

    def put(self, x, y, ch, s, kind):
        key, size, role = face(ch, s, kind)
        if s.get('sup') == '^':
            y -= size * 0.6
        if role is not None:
            self.cv.text(x, y, ch, role, size / T.SX if role in ('r', 'b') and kind not in ('hdr', 'hdr2') else size,
                         sx=T.SX if role in ('r', 'b') and kind not in ('hdr', 'hdr2') else 1.0)
        elif key == 'sg':
            self.cv.text(x, y, ch, key, size, sx=1.0, st=(1, 1, 0, 0.05, 0))
        else:
            self.cv.text(x, y, ch, key, size, sx=1.0, st=(1, 1, 0, 0, 0))

    def draw_text(self, r, x0, x1, y, inbox):
        k = r['kind']
        text = r['text']
        cs = cells(text)
        korean = any(HANGUL.match(ch) for ch, s in cs if s is not None)
        left = x0 + V.TEXT_X
        right = x1
        if r.get('frame'):
            left, right = x0 + V.FRAME_X[0], x0 + V.FRAME_X[1]
        elif inbox:
            left += V.BOX_IN
            right -= V.BOX_IN_R
        if k == 'notice':
            left = x0 + V.NOTICE_X[0] + V.NOTICE_TEXT
            right = x0 + V.NOTICE_X[1] - V.NOTICE_TEXT
        if k in ('hdr', 'hdr2'):
            left = x0 + (0 if k == 'hdr' else V.HDR2_X)
        if k == 'num':
            m = re.match(r'(\d+\.)\s*', plain_start(text))
            num = m.group(1) if m else ''
            x = x0
            for ch in num:
                self.cv.text(x, y, ch, 'b', V.SIZE['num'] / T.SX, sx=T.SX)
                x += T.FONTS[T.glyph_style(ch, 'b')[0]].glyph_advance(ord(ch)) * V.SIZE['num']
            cs = cells(strip_num(text))
            left = x0 + V.NUM_TEXT[2 if len(num) > 2 else 1]
        try:
            ind = float(r.get('ind', '0'))
        except ValueError:
            ind = 0.0
        if k != 'num':
            left += ind * V.IND
        # choices set in a row: tab stops
        if k == 'choice':
            self.draw_choices(cs, left, right, y, korean)
            return
        words = self.measure(cs, k, korean)
        nat = sum(w for _, w, _ in words)
        x = left
        if r.get('ind') == 'R' or k == 'foot':
            x = right - nat
        elif r.get('ind') == 'C' or k == 'label':
            x = (x0 + V.TEXT_X + x1) / 2 - nat / 2
        nsp = sum(1 for c, w, s in words if c == ' ')
        nch = sum(1 for c, w, s in words if c not in (' ', '\t'))
        extra = track = 0.0
        if x + nat > right + 0.01 and nch:
            track = (right - x - nat) / nch          # KICE squeezes an overfull line letter by letter
        elif not r.get('end') and k in ('en', 'lpara', 'stem', 'ko', 'num', 'notice') and nsp:
            extra = (right - x - nat) / nsp
        for ch, w, s in words:
            if ch == ' ':
                x += w + extra
                continue
            if ch == 'BLANK':
                self.rule(x, x + w, y + V.BLANK_DY, V.UNDER_W)
                x += w
                continue
            if ch == '\t':
                continue
            self.put(x, y, ch, s, k)
            if s.get('u'):
                self.rule(x, x + w + track, y + V.UNDER_DY, V.UNDER_W)
            x += w + track

    def measure(self, cs, k, korean):
        out = []
        for ch, s in cs:
            if s is None:
                out.append(('\t', V.TAB, {}))
            elif ch == 'BLANK':
                out.append(('BLANK', s['w'], s))
            elif ch == ' ':
                out.append((' ', space_w(k, korean), s))
            else:
                out.append((ch, advance(ch, s, k), s))
        return out

    def draw_choices(self, cs, left, right, y, korean):
        groups, cur = [], None
        for ch, s in cs:
            if ch in '①②③④⑤':
                cur = [(ch, s)]
                groups.append(cur)
            elif cur is not None:
                cur.append((ch, s))
        n = len(groups)
        stops = V.CHOICE_STOPS_AFTER3 if n == 2 and self.choices3 else V.CHOICE_STOPS.get(n, [j * (right - left) / max(n, 1) for j in range(n)])
        self.choices3 = n == 3
        for gi, gcs in enumerate(groups):
            x = left + stops[gi]
            while gcs and gcs[-1][0] == ' ':
                gcs = gcs[:-1]
            words = self.measure(gcs, 'choice', korean)
            body = [(ch, w) for j, (ch, w, s) in enumerate(words) if j and not (j == 1 and ch == ' ') and ch != '\t']
            nat = V.CHOICE_GAP + sum(w for _, w in body)
            nch = sum(1 for ch, _ in body if ch not in (' ', 'BLANK'))
            limit = left + stops[gi + 1] if gi + 1 < n else right
            track = (limit - x - nat) / nch if x + nat > limit + 0.01 and nch else 0.0   # overfull: letter by letter
            for j, (ch, w, s) in enumerate(words):
                if j == 0:
                    self.put(x, y, ch, s, 'choice')
                    x += V.CHOICE_GAP
                    continue
                if j == 1 and ch == ' ':
                    continue
                if ch == ' ':
                    x += w
                    continue
                if ch in ('BLANK',):
                    self.rule(x, x + w, y + V.BLANK_DY, V.UNDER_W)
                    x += w
                    continue
                if ch == '\t':
                    continue
                self.put(x, y, ch, s, 'choice')
                if s.get('u'):
                    self.rule(x, x + w + track, y + V.UNDER_DY, V.UNDER_W)
                x += w + track

    def rule(self, a, b, y, w):
        if self.cv.dry:
            return
        sh = self.cv.page.new_shape()
        sh.draw_line((a, y), (b, y)); sh.finish(width=w); sh.commit()


def plain_start(t):
    return engtr.plain(t)


def strip_num(t):
    return re.sub(r'^(\*\*)?\d+\.(\*\*)?\s*', '', t)


def main(argv):
    if len(argv) != 2:
        sys.exit(__doc__)
    Eng(Paper(argv[0])).run(argv[1])


if __name__ == '__main__':
    main(sys.argv[1:])
