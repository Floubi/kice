"""영어 line files (eng2tr) -> a flat stream of rows for the English layout (kice.layout.eng) and its measuring.

A row is one thing the layout stacks in a column: a text line (its kind decides its face and the space above it), a
picture, a frame's top or bottom, a table row. Every row knows its set and question, and the source column it was
printed in (the question's PAGE/COL, moved on by each <<COLBREAK>>)."""
import os, re, glob
from kice import config

CHOICE = re.compile(r'^[①②③④⑤]')
PLAIN = re.compile(r'\*\*|~~|~\*|!!|@@|\^\^|__|\[\[|\]\]')


def plain(t):
    """a TR text without its inline marks, escapes and blanks (what the reader sees)"""
    t = re.sub(r'\{\{BLANK [\d.]+\}\}', '_', t)
    t = PLAIN.sub('', t)
    return t.replace('\\*', '*').replace('\\_', '_').replace('¶', '')


def text_kind(t, ind, ctx):
    """kind of a text line: notice / choice / foot / label / lpara (a labelled part's first line) / en (English body) /
    ko (Korean text)"""
    p = plain(t).strip()
    if '@@' in t:
        return 'notice'
    if CHOICE.match(p):
        return 'choice'
    if p.startswith('*') and ind == 'R':
        return 'foot'
    if ind == 'C' and re.fullmatch(r'\([A-Z]\)', p):
        return 'label'
    if ind == '0' and re.match(r'\([A-E]\) ', p):
        return 'lpara'          # a passage part opening with its label: '(A) Similarly, …' (more space above)
    if re.search(r'[가-힣]', p) and not re.search(r'[A-Za-z]{3,}.*[A-Za-z]{3,}.*[A-Za-z]{3,}', p):
        return 'ko'
    return 'en'


def read(path):
    """one line file -> dict(num, page, col, hpage, hcol, header [lines], passage [raw], question [raw])"""
    L = open(path, encoding='utf-8').read().split('\n')
    d = dict(num=int(re.search(r'q(\d+)', os.path.basename(path)).group(1)), header=None, passage=[], question=[],
             hpage=None, hcol=None, same=False)
    part = None
    for ln in L:
        m = re.match(r'(PAGE|HPAGE): (\d+)/\d+$', ln)
        if m:
            d['page' if m.group(1) == 'PAGE' else 'hpage'] = int(m.group(2)) - 1
            continue
        m = re.match(r'(COL|HCOL): (\d)$', ln)
        if m:
            d['col' if m.group(1) == 'COL' else 'hcol'] = int(m.group(2))
            continue
        if ln.startswith('HEADER: '):
            h = ln[8:]
            d['header'] = None if h == 'NONE' else h.split('⏎')
            d['header_line'] = ln
            continue
        if ln in ('PASSAGE:', 'QUESTION:', 'BRACKETS:'):
            part = ln[:-1].lower()
            continue
        if ln.startswith(('TOPCUT:', 'BOTTOMCUT:')) or not ln:
            continue
        if ln == '<<SAME x>>':
            d['same'] = True
            continue
        if part in ('passage', 'question'):
            d[part].append(ln)
    return d


def rows_of(lines, ctx, q, src):
    """raw TR lines of a passage ('P') or question ('Q') -> rows. src = [page, col] (moved on by COLBREAK)"""
    out, depth, intable, first = [], 0, False, True
    # AUTO_BREAK=2: the lines are broken again by rule (kice.layout.engbreak). The passages of the [41~42] and
    # [43~45] sets are printed in a frame that the line files do not mark (KICE's lines end at 308.9, as in a box)
    frame = config.get('AUTO_BREAK', '0') == '2' and ctx == 'P' and q >= 41
    if config.get('AUTO_BREAK', '0') == '2':
        from kice.layout import engbreak
        lines = engbreak.rebreak(lines, ctx, q, frame)
    for ln in lines:
        if ln == '<<COLBREAK>>':
            src[1] += 1
            if src[1] == 2:
                src[0], src[1] = src[0] + 1, 0
            out.append(dict(kind='colbreak', q=q, src=tuple(src), raw=ln))
            continue
        if ln.startswith('<<IMG'):
            m = re.match(r'<<IMG P(\d+) (\d+),(\d+),(\d+),(\d+) w=([\d.]+)( float)?>>', ln)
            k = 72.0 / 200
            box = [int(m.group(i)) * k for i in range(2, 6)]
            out.append(dict(kind='img', q=q, src=tuple(src), raw=ln, page=int(m.group(1)) - 1, box=box,
                            h=box[3] - box[1], w=box[2] - box[0], inbox=depth > 0))
            continue
        if ln.startswith('<<BOX'):
            depth += 1
            out.append(dict(kind='boxtop', q=q, src=tuple(src), raw=ln, depth=depth))
            continue
        if ln.startswith('<<TABLE'):
            intable = True
            m = re.search(r'xs=([\d.,g/]+)', ln)
            s = re.search(r's=([\d.]+)', ln)
            out.append(dict(kind='tabletop', q=q, src=tuple(src), raw=ln, xs=m.group(1) if m else '', size=float(s.group(1)) if s else 12.2))
            continue
        if ln == '<<END>>':
            if intable:
                intable = False
                out.append(dict(kind='tableend', q=q, src=tuple(src), raw=ln))
            else:
                out.append(dict(kind='boxend', q=q, src=tuple(src), raw=ln, depth=depth))
                depth -= 1
            continue
        if ln.startswith('~'):
            out.append(dict(kind='gap', q=q, src=tuple(src), raw=ln, h=float(ln[1:].strip() or 0)))
            continue
        ind, t = ln.split('|', 1)
        end = t.endswith('¶')
        if intable:
            out.append(dict(kind='row', q=q, src=tuple(src), raw=ln, text=t.rstrip('¶'), ind=ind, end=True,
                            lines=max(c.count('⏎') + 1 for c in t.rstrip('¶').split('‖'))))
            continue
        k = text_kind(t, ind, ctx)
        if ctx == 'Q' and first:
            k = 'num'
        r = dict(kind=k, q=q, src=tuple(src), raw=ln, text=t.rstrip('¶'), ind=ind, end=end, inbox=depth > 0)
        if frame:
            r['frame'] = True
        first = False
        out.append(r)
    # the question's stem: the number line and the Korean lines of its paragraph (a line file may not end the
    # number line's paragraph where an indented English passage starts under it)
    # (a number line set straight into an English passage, 영어 31~34 under their set header, has no stem)
    if ctx == 'Q' and out and out[0]['kind'] == 'num' and re.search(r'[가-힣]', plain(out[0]['text'])):
        for r in out:
            if r['kind'] == 'num':
                if r['end']:
                    break
                continue
            if r['kind'] == 'ko' and r['ind'] == '0' and not r.get('inbox'):
                r['kind'] = 'stem'
                if r['end']:
                    break
            else:
                break
    return out


def load(trdir):
    """a paper's tr/ folder -> rows in reading order"""
    files = sorted(glob.glob(f'{trdir}/q*.lines.txt'))
    rows = []
    for f in files:
        d = read(f)
        q = d['num']
        if d['header']:
            src = [d['hpage'], d['hcol']]
            for i, h in enumerate(d['header']):
                rows.append(dict(kind='hdr' if i == 0 else 'hdr2', q=q, src=tuple(src), text=h, raw=d['header_line'], set_start=i == 0))
        else:
            src = [d['page'], d['col']]
        pr = rows_of(d['passage'], 'P', q, src)
        if pr and not d['header'] and not d['same']:
            pr[0]['set_start'] = True       # a passage above question 1 (the listening notice)
        rows += pr
        src = [d['page'], d['col']]
        qr = rows_of(d['question'], 'Q', q, src)
        for r in qr:
            if r['kind'] == 'num':
                r['q_start'] = True
                if not d['header'] and not pr:
                    r['set_start'] = True
                break
        rows += qr
    flex(rows)
    return rows


def flex(rows):
    """mark the rows that open a shared space above them (KICE makes these equal down a column): a question or set
    start, not right under a set header (a fixed space) nor under the listening notice above question 1; and the
    notice box that ends the listening part"""
    prev, via = None, []
    for i, r in enumerate(rows):
        if r['kind'] in ('boxtop', 'tabletop', 'boxend', 'tableend', 'colbreak', 'gap'):
            via.append(r['kind'])
            continue
        if prev is not None:
            if (r.get('set_start') or r.get('q_start')) and prev['kind'] not in ('hdr', 'hdr2', 'notice'):
                r['flex'] = True
            elif r['kind'] == 'notice' and prev['kind'] != 'notice' and 'boxtop' in via:
                r['flex'] = True
        prev, via = r, []
