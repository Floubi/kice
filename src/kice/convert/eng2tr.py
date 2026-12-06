"""KICE 영어 paper (PDF) -> line files (TR), the same format as kor2tr.

usage: python -m kice.convert.eng2tr PDF OUTDIR
  -> OUTDIR/common/tr/qNN.lines.txt, OUTDIR/common/pages/Pnn.png, OUTDIR/sections.json
  KTR_TRACE=trace.json: also write which PDF glyphs each TR line was made from (for engcheck).

kor2tr does the reading (glyphs, rules, frames, tables, pictures, line text); this module gives it the English
paper's roles and adds what the English paper has and 국어 has not:
  - one section, pages 1-8 (a 16-page 수능 file is 홀수형 then 짝수형: only the first 8 pages are read)
  - English faces: Times New Roman bold '**', italic '~~', bold italic '~*'; Arial Black (notice titles) '!!';
    the listening notices' 신그래픽 face '@@' (kor2tr treats that face as the elective title: furniture)
  - answer blanks: a thin rule under a gap in a text line, written '{{BLANK w}}' (w = the rule's width in pt)
  - lines before the first question (the listening notice on page 1) go to question 1's passage
"""
import sys, os, re, json
import pymupdf as fitz
from kice import config
from kice.convert import kor2tr as K

TRACE = config.get('KTR_TRACE')
PAGES = 8
BLANK0 = 0xF0000            # a blank's stand-in glyph: this code point + its width in 0.1pt
NOTICE_MAX = 12.0           # 신그래픽 below this size is the listening notice text; larger is the title


def role(fn, size=11.0):
    if '신그래픽' in fn:
        return 'N' if size < NOTICE_MAX else 'T'
    if 'Arial' in fn and 'Black' in fn:
        return 'A'
    if 'Times' in fn:
        b, i = 'Bold' in fn, 'Italic' in fn
        return 'J' if b and i else 'B' if b else 'I' if i else 'R'
    return K.role(fn)


WEIGHT = {'B': 1, 'G': 2, 'I': 3, 'J': 4, 'A': 5, 'N': 6}
WMARK = {1: '**', 2: '^^', 3: '~~', 4: '~*', 5: '!!', 6: '@@'}


def blank_glyphs(pg, pi, gs):
    """thin rules in a text line with nothing printed over them: answer blanks"""
    hs, vs, _ = _segments(pg)
    ends = [(x, y0, y1) for x, y0, y1, _ in vs]
    out = []
    for x0, y, x1, w in hs:
        if w > 0.8 or not 12 < x1 - x0 < 330 or y < K.TOP or y > K.BOT:
            continue
        if any(abs(x - x0) < 1.5 or abs(x - x1) < 1.5 for x, a, b in ends if a - 1.5 <= y <= b + 1.5):
            continue                    # a frame's side meets it
        over = [g for g in gs if not g['c'].isspace() and x0 - 0.5 < (g['x'] + g['x1']) / 2 < x1 + 0.5 and 0.4 < y - g['y'] < 5.5]
        if over:
            continue                    # an underline
        line = [g for g in gs if not g['c'].isspace() and abs(g['y'] - (y - 2.5)) < 3.0 and K.col_of(g['x']) == K.col_of(x0)
                and (g['x'] > x1 or g['x1'] < x0)]
        if not line:
            continue                    # not in a text line (a rule of a figure)
        base = sorted(g['y'] for g in line)[len(line) // 2]
        out.append(dict(c=chr(BLANK0 + int(round((x1 - x0) * 10))), x=x0, y=base, x1=x1, y0=base - 9, s=12.18, r='R',
                        f='blank', pi=pi))
    return out


_segments = K.segments


def segments(pg):
    """kor2tr's rules, and an open-sided grid (영어 10: top, header and bottom rules of one span, inner columns,
    no outer sides) closed by two virtual sides so kor2tr reads it as a table"""
    hs, vs, fills = _segments(pg)
    span = {}
    for x0, y, x1, w in hs:
        if x1 - x0 > 150:
            span.setdefault((round(x0), round(x1)), []).append(y)
    add = []
    for (a, b), ys in span.items():
        if len(ys) < 3:
            continue
        t, bot = min(ys), max(ys)
        inner = [v for v in vs if a + 3 < v[0] < b - 3 and v[1] > t - 2 and v[2] < bot + 2]
        sides = [v for v in vs if (abs(v[0] - a) < 2 or abs(v[0] - b) < 2) and v[1] < bot and v[2] > t]
        if inner and not sides:
            add += [(float(a), t, bot, 0.0), (float(b), t, bot, 0.0)]
    return hs, sorted(vs + add), fills


def glyphs(pg, pi):
    out, seen = [], set()
    for sp in pg.get_texttrace():
        fn = K.font_name(sp['font'])
        r = role(fn, sp['size'])
        for u, _, org, bb in sp['chars']:
            ch = chr(u)
            if ch == '​':
                continue
            k = (ch, round(org[0] / 0.3), round(org[1] / 0.3))
            if k in seen:
                continue
            seen.add(k)
            ch = ESC.get(ch, ch)                # printed '*' / '_': written '\\*' / '\\_' ('**', '__' are marks)
            out.append(dict(c=ch, x=org[0], y=org[1], x1=max(bb[2], org[0] + 0.1), y0=bb[1], s=sp['size'], r=r, f=fn, pi=pi))
    return out + blank_glyphs(pg, pi, out)


ESC = {'*': '\ue02a', '_': '\ue05f'}
UNESC = {v: k for k, v in ESC.items()}
BLANK = re.compile('[\U000F0000-\U000FFFFD]')


def unblank(t):
    t = re.sub('__(' + BLANK.pattern + ')__', r'\1', t)      # the blank's own rule is not an underline
    for k, v in ESC.items():
        t = t.replace(v, '\\' + k)
    return BLANK.sub(lambda m: '{{BLANK %.1f}}' % ((ord(m.group(0)) - BLANK0) / 10), t)


def convert(pdf, out):
    K.glyphs, K.segments, K.WEIGHT, K.WMARK, K.KEEP_Q_IND = glyphs, segments, WEIGHT, WMARK, True       # (this process only)
    doc = fitz.open(pdf)
    n = min(len(doc), PAGES)
    sec = dict(name='common', elective=None, pages=list(range(n)), closing='')
    od = f'{out}/common'
    os.makedirs(od + '/tr', exist_ok=True)
    os.makedirs(od + '/pages', exist_ok=True)
    for f_ in os.listdir(od + '/tr'):
        os.remove(f'{od}/tr/{f_}')
    sets, cur, q, pre = [], None, None, []
    for pi in sec['pages']:
        trees = K.page_items(doc, pi, pi == 0, pi == n - 1, f'{od}/pages/P{pi + 1:02d}.png')
        for ci, tree in enumerate(trees):
            cx0, cx1 = K.COLS[ci]
            first_in_col = True
            for node in tree:
                if node[0] == 'line':
                    l = node[1]
                    h = K.is_head(l, cx0)
                    num = K.is_num(l, cx0)
                    if h:
                        cur = dict(header=[l], passage=[], brackets=[], qs=[], a=int(h.group(1)), b=int(h.group(2)), page=pi, col=ci)
                        sets.append(cur)
                        q = None
                        first_in_col = False
                        continue
                    if cur is not None and q is None and cur['header'] and not cur['passage'] and \
                            l[0]['r'] == 'G' and l[0]['y'] - cur['header'][-1][0]['y'] < 21:
                        cur['header'].append(l)          # a header running over two lines
                        continue
                    if num is not None:
                        if cur is None or not (cur['a'] <= num <= cur['b']):
                            cur = dict(header=[], passage=pre, brackets=[], qs=[], a=num, b=num, page=pi, col=ci)
                            pre = []
                            sets.append(cur)
                        q = dict(num=num, items=[], page=pi, col=ci)
                        cur['qs'].append(q)
                if q is not None:
                    if first_in_col and q['items']:
                        q['items'].append(('COLBREAK', None, None))
                    q['items'].append((node, ci, pi))
                elif cur is not None:
                    if first_in_col and cur['passage']:
                        cur['passage'].append(('COLBREAK', None, None))
                    cur['passage'].append((node, ci, pi))
                else:
                    pre.append((node, ci, pi))          # the listening notice above question 1
                first_in_col = False
    trace = K.write_section(sets, od, sec, n)
    # blanks: written as {{BLANK w}} in the files and the trace (the stand-in glyph stays in the trace's glyph list)
    for fn in os.listdir(od + '/tr'):
        p = f'{od}/tr/{fn}'
        s = open(p, encoding='utf-8').read()
        if BLANK.search(s) or any(v in s for v in UNESC):
            open(p, 'w', encoding='utf-8').write(unblank(s))
    trace = {f'common/{k}': [[unblank(t), [g[:3] + [UNESC.get(g[3], g[3])] for g in gl]] for t, gl in v]
             for k, v in trace.items()}
    json.dump(dict(pdf=os.path.abspath(pdf), pages=n, sections=[sec], dropped=[dict(page=p + 1, bbox=[round(v, 1) for v in b])
              for p, b in K.DROPPED]), open(f'{out}/sections.json', 'w'), ensure_ascii=False, indent=1)
    if TRACE:
        json.dump(trace, open(TRACE, 'w'), ensure_ascii=False)


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    convert(sys.argv[1], sys.argv[2])
