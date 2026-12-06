"""Loss checker for kice2tr line files (TR).

usage: python -m kice.convert.losscheck PDF OUTDIR TRACE.json [--list]
  OUTDIR / TRACE.json from: KTR_TRACE=TRACE.json python -m kice.convert.kice2tr PDF OUTDIR

Checks, per section:
  A. coverage: every glyph of the PDF text layer on the section's pages that no TR line was made from (overprinted
     copies of a used glyph count as used). Uncovered glyphs on page furniture (header/footer, '5지선다형', '단답형',
     <보기> title, closing notice, inside a figure crop) are 'explained'; the rest is loss.
  B. roundtrip: for every TR line, the tokens of its text (formulas tokenised back to glyph-level symbols) against
     the tokens of the glyphs it was made from: missing = glyph not written, extra = written without a glyph.
  C. merged lines: a TR line whose glyphs lie on two text lines of the page (a formula object running over a line
     break, e.g. a display ending on '= (다)' on the next line).
  D. blank boxes: small frames drawn around a label '(가)' on the page vs '\\boxed{' in the TR.
Prints counts per class and, with --list, every case."""
import sys, os, re, json, collections
from kice import config   # every environment switch is listed in kice/config.py
import pymupdf as f
from kice.convert import kiceeq as KP

STRUCT = {KP.BAR, KP.ARROW, KP.RADIC} | KP.BRACE_PARTS
KP.INV.setdefault(KP.HAT, '')      # the hat accent is structure (\\hat): older papers, 2028 예시 (2022~2027: none)
SKIPCMD = {'frac', 'overline', 'sqrt', 'overrightarrow', 'begin', 'end', 'left', 'right', 'boxed', 'displaystyle',
           'textstyle', 'mathrm', 'text', 'rm', 'mathbf', 'quad', 'qquad', ',', ';', '!', ' ', 'dfrac', 'tfrac', 'overset',
           'underset', 'hat', 'bar', 'vec', 'fbox'}
FUNCS = {'sin', 'cos', 'tan', 'sec', 'csc', 'cot', 'log', 'ln', 'lim', 'max', 'min', 'exp'}
CANON = {'′': "'", '−': '-', '–': '-', '\\deg': '\\circ', '∙': '·', '\\bullet': '·', '•': '·', '\\cdot': '·', '⋅': '·', '･': '·', '\\{': '{', '\\}': '}',
         '\\lbrace': '{', '∈': '\\in', '″': "''", '\\rbrace': '}', '\\vert': '|', '\\mid': '|', '\\leq': '\\le', '\\geq': '\\ge', '\\neq': '\\ne',
         '≤': '\\le', '≥': '\\ge', '≠': '\\ne', '×': '\\times', '→': '\\to', '∞': '\\infty', '∠': '\\angle', '⊥': '\\perp',
         '∼': '\\sim', '∩': '\\cap', '∪': '\\cup', '○': '\\bigcirc', '△': '\\triangle', '≦': '\\leqq', '≧': '\\geqq', '…': '…', '\\cdots': '…', '\\ldots': '…', '\\dots': '…'}


def tex_tokens(s):
    """LaTeX -> glyph-level symbols: letters, digits, operators, \\commands for symbols; structure dropped"""
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == '\\':
            m = re.match(r'\\([A-Za-z]+)|\\(.)', s[i:])
            name = m.group(1) or m.group(2)
            i += m.end()
            if name == 'sqrt' and s[i:i + 1] == '[':
                j = s.index(']', i); out += tex_tokens(s[i + 1:j]); i = j + 1; continue
            if name in ('begin', 'end'):
                m2 = re.match(r'\{[a-z*]+\}', s[i:]); i += m2.end() if m2 else 0
                if m2 and m2.group(0) == '{pmatrix}': out.append('(' if name == 'begin' else ')')    # older papers' matrices
                continue
            if name == '\\': continue
            if name in FUNCS: out += list(name); continue
            if name in SKIPCMD: continue
            if name in ('{', '}', '|'): out.append(CANON.get('\\' + name, '\\' + name)); continue
            out.append(CANON.get('\\' + name, '\\' + name)); continue
        i += 1
        if c in '{}^_& \t\n$': continue
        out.append(CANON.get(c, c))
    return out


def glyph_tokens(ch):
    u = ord(ch)
    if u in STRUCT: return []
    if ch == '″': return ["'", "'"]
    if u >= 0xE000 and u < 0xF900 or u in KP.INV:
        t = KP.INV.get(u)
        if t is None: return ['?U+%04X' % u]
        return tex_tokens(t)
    if ch.isspace(): return []
    return [CANON.get(ch, ch)]


def line_tokens(line):
    """TR line '1|text $tex$ text¶' -> tokens"""
    t = re.sub(r'^\d\|', '', line).replace('¶', '').replace('‖', '')
    m = re.match(r'<<TABLE ?(.*)>>$', t)
    if m: t = m.group(1)
    out = []
    for k, part in enumerate(re.split(r'(\$[^$]*\$)', t)):
        if part.startswith('$') and part.endswith('$') and len(part) > 1: out += tex_tokens(part[1:-1])
        else: out += [CANON.get(c, c) for c in part if not c.isspace()]
    return out


def main():
    pdf, outdir, tpath = sys.argv[1:4]
    lst = '--list' in sys.argv
    paper = os.path.basename(outdir.rstrip('/'))
    doc = f.open(pdf)
    tr = json.load(open(tpath, encoding='utf-8'))
    n = min(len(doc), 20)
    sections = [('common', range(0, 8))] + [(f'e{i + 1}', range(8 + 4 * i, 12 + 4 * i)) for i in range((n - 8) // 4)]
    if KP.one_booklet(doc):             # 2028학년도 on, as in kice2tr.py
        sections = [('common', KP.one_booklet(doc))]
    if config.get('KTR_SECTIONS'):      # older papers, as in kice2tr.py
        sections = [(s.split(':')[0], range(int(s.split(':')[1].split('-')[0]), int(s.split(':')[1].split('-')[1]) + 1))
                    for s in config.need('KTR_SECTIONS').split(',')]
        n = len(doc)
    res = collections.Counter(); cases = []
    tglyph = {pn: [(chr(c[0]), c[2][0], c[2][1], c[3][0], c[3][2]) for sp in doc[pn].get_texttrace() if 'HyhwpEQ' not in sp['font']
                   for c in sp['chars'] if c[0] != 32] for pn in range(n)}
    bars = {pn: [(c[3][0], c[3][2], c[2][1]) for sp in doc[pn].get_texttrace() if 'HyhwpEQ' in sp['font'] for c in sp['chars'] if c[0] == KP.BAR]
            for pn in range(n)}
    for sec, pages in sections:
        # TR files must hold exactly the traced lines
        qkeys = sorted((int(k.split('/')[1]) for k in tr if k.startswith(sec + '/')))
        used = collections.defaultdict(list)       # page -> [(ch, x, y, q)]
        for q in qkeys:
            body = open(f'{outdir}/{sec}/tr/Q{q:02d}_01.lines.txt', encoding='utf-8').read()
            body = body.split('QUESTION:\n', 1)[1].split('\nBRACKETS:', 1)[0].split('\n')
            tl = tr[f'{sec}/{q}']
            it = iter(body)
            for line, gl0, pn in tl:
                gl = [tuple(g[:3]) for g in gl0]
                textg = {i for i, g in enumerate(gl0) if len(g) > 3 and g[3] == 't'}
                for b in it:
                    if b == line or (line.startswith('<<TABLE') and b.startswith('<<TABLE')): break
                else:
                    res['trace-mismatch'] += 1; cases.append(('trace-mismatch', sec, q, line)); break
                for ch, x, y in gl: used[pn].append((ch, x, y, q))
                # B. roundtrip
                a = collections.Counter(line_tokens(line))
                g = collections.Counter(t for ch, x, y in gl for t in glyph_tokens(ch))
                if line.startswith('<<TABLE'):
                    a = collections.Counter(line_tokens(line))
                miss, extra = g - a, a - g
                if miss:
                    res['B-missing-glyphs'] += sum(miss.values()); res['B-lines-missing'] += 1
                    cases.append(('B-missing', sec, q, line, dict(miss)))
                if extra:
                    res['B-extra-tokens'] += sum(extra.values()); res['B-lines-extra'] += 1
                    cases.append(('B-extra', sec, q, line, dict(extra)))
                # F. word spaces: text-font glyphs of the line in x order against the TR's text chars; within one text
                # piece, a gap over 2pt in the PDF must be a space in the TR (and under 0.6pt must not be)
                if not line.startswith('<<'):
                    tseq = []
                    body_ = re.sub(r'^\d\|', '', line).replace('¶', '')
                    for si, part in enumerate(re.split(r'(\$[^$]*\$|‖)', body_)):
                        if part.startswith('$') and len(part) > 1:
                            for m_ in re.finditer(r'\\text\{([^}]*)\}', part): tseq += [(c, -1, False) for c in m_.group(1) if not c.isspace()]
                            tseq += [(c, -1, False) for c in re.findall(r'[()]', re.sub(r'\\text\{[^}]*\}', '', part))] if False else []
                            continue
                        if part == '‖': continue
                        sp_ = False
                        for c in part:
                            if c.isspace(): sp_ = True; continue
                            tseq.append((c, si, sp_)); sp_ = False
                    pg_ = []
                    for i_, (ch, x, y) in enumerate(gl):
                        if i_ not in textg: continue
                        if not ch.strip() or 0xE000 <= ord(ch) < 0xF900 or ord(ch) in STRUCT: continue
                        m_ = [t for t in tglyph.get(pn, []) if t[0] == ch and abs(t[1] - x) < 0.3 and abs(t[2] - y) < 0.3]
                        if m_ and not any(q_[0] == ch and abs(q_[1] - x) < 1.5 and abs(q_[2] - y) < 1.5 for q_ in pg_): pg_.append(m_[0])
                    pg_.sort(key=lambda t: t[1])
                    ts = [t for t in tseq if t[1] >= 0]
                    tx = ''.join(CANON.get(t[0], t[0]) for t in ts)
                    px = ''.join(CANON.get(t[0], t[0]) for t in pg_ if t[0] not in '()' or True)
                    # text-font chars taken into formulas (\text{..}, parentheses) are not in the TR's text pieces
                    if tx == px:
                        for i in range(1, len(ts)):
                            if ts[i][1] != ts[i - 1][1]: continue
                            gap = pg_[i][3] - pg_[i - 1][4]
                            if gap > 2.0 and not ts[i][2]:
                                res['F-missing-space'] += 1; cases.append(('F-missing-space', sec, q, line, f'{pg_[i - 1][0]}|{pg_[i][0]} gap {gap:.1f}'))
                            elif gap < 0.6 and ts[i][2]:
                                res['F-extra-space'] += 1; cases.append(('F-extra-space', sec, q, line, f'{pg_[i - 1][0]}|{pg_[i][0]} gap {gap:.1f}'))
                    else:
                        res['F-unaligned-lines'] += 1; cases.append(('F-unaligned', sec, q, line, tx + ' <> ' + px))
                # C. merged lines: glyph baselines of the line split by a gap no formula part explains: the lower
                # group starts left of the upper group's right end and both groups hold 3+ glyphs at one baseline
                ys = sorted(round(y, 1) for ch, x, y in gl if ord(ch) not in STRUCT)
                if ys and ys[-1] - ys[0] > 18:
                    rows = collections.Counter(round(y) for ch, x, y in gl if ord(ch) not in STRUCT)
                    bases = sorted(y for y, c in rows.items() if c >= 3)
                    for y1, y2 in zip(bases, bases[1:]):
                        if y2 - y1 > 14:
                            up = [x for ch, x, y in gl if abs(y - y1) < 1.5]; dn = [x for ch, x, y in gl if abs(y - y2) < 1.5]
                            under = any(y1 - 2 < by - 6.74 < y2 and bx0 - 2 < min(dn) and max(dn) < bx1 + 2 for bx0, bx1, by in bars.get(pn, []))
                            if min(up) + 20 < min(dn) < max(up) - 30 and not under and not re.search(r'\\begin\{cases\}', line):
                                res['C-merged-lines'] += 1; cases.append(('C-merged', sec, q, line, (y1, y2))); break
        # E. duplicates: one PDF glyph (or an overprinted copy of it) used twice
        for pn, U in used.items():
            seen = []
            for u in U:
                if not u[0].strip(): continue
                tw = [v for v in seen if v[0] == u[0] and abs(v[1] - u[1]) < 1.5 and abs(v[2] - u[2]) < 1.5]
                if tw:
                    res['E-dup-glyphs'] += 1; cases.append(('E-dup', sec, u[3], f'p{pn + 1} ({u[1]:.0f},{u[2]:.0f}) {u[0]!r} also q{tw[0][3]}'))
                seen.append(u)
        # A. coverage
        for pn in pages:
            pg = doc[pn]
            allg = []
            for sp in pg.get_texttrace():
                for c in sp['chars']:
                    if c[0] == 32 or chr(c[0]).isspace(): continue
                    allg.append((chr(KP.old_code(c[0]) if KP.OLD else c[0]), c[2][0], c[2][1], sp['size']))
            imgs = KPmerge([i['bbox'] for i in pg.get_image_info() if i['bbox'][1] > 150 and i['bbox'][3] < 1075
                            and i['bbox'][2] - i['bbox'][0] > 20 and i['bbox'][3] - i['bbox'][1] > 20])
            U = used.get(pn, [])
            key = lambda ch: tuple(glyph_tokens(ch)) or (ch,)
            UK = [(key(u[0]),) + tuple(u[1:]) for u in U]
            def covered(ch, x, y, tol):
                k = key(ch)
                return next((u for u in UK if u[0] == k and abs(u[1] - x) < tol and abs(u[2] - y) < tol), None)
            unc = []
            for ch, x, y, s in allg:
                if ord(ch) in STRUCT and False: continue
                u = covered(ch, x, y, 0.3) or covered(ch, x, y, 1.5) or (covered(ch, x, y, 3.6) if '가' <= ch <= '힣' or ch in '()' else None)
                if u: continue
                # pieces of a tall square bracket (E100..E105) the converter wrote as one '[' / ']'
                if 0xE100 <= ord(ch) <= 0xE105 and any(v[0] in ('\ue049', '\ue04a') and abs(v[1] - x) < 0.5 and abs(v[2] - y) < 20 for v in U): continue
                unc.append((ch, x, y, s))
            # dedupe overprinted uncovered copies
            uniq = []
            for g in unc:
                if any(h[0] == g[0] and abs(h[1] - g[1]) < 1.5 and abs(h[2] - g[2]) < 1.5 for h in uniq): continue
                uniq.append(g)
            # group into runs on one line
            runs = []
            for g in sorted(uniq, key=lambda g: (g[1] >= 428, round(g[2]), g[1])):
                if runs and runs[-1][-1][2] - 3 < g[2] < runs[-1][-1][2] + 3 and (runs[-1][-1][1] >= 428) == (g[1] >= 428) and g[1] - runs[-1][-1][1] < 40:
                    runs[-1].append(g)
                else: runs.append([g])
            frames = [d['rect'] for d in pg.get_drawings() if d['rect'].width > 150]
            for r in runs:
                txt = ''.join(g[0] for g in r); x, y = r[0][1], r[0][2]
                nearq = min(U, key=lambda u: abs(u[2] - y) + (0 if (u[1] >= 428) == (x >= 428) else 1e4), default=(0, 0, 0, '?'))[3]
                if y < 150 or y > 1070: cls = 'A-explained-margin'
                elif any(i[0] - 2 <= x <= i[2] + 2 and i[1] - 2 <= y <= i[3] + 2 for i in imgs): cls = 'A-explained-figure'
                elif re.fullmatch(r'(5지선다형|단답형|홀수형|짝수형|수학영역|수학 영역|<보기>|보기|<|>|[<>보기]+)', txt): cls = 'A-explained-label'
                elif all(g[3] > 14 and ord(g[0]) not in STRUCT and not 0xE000 <= ord(g[0]) < 0xF900 for g in r): cls = 'A-explained-title'
                elif '확인' in txt or (y > 900 and any('확인' in ''.join(h[0] for h in rr) for rr in runs)): cls = 'A-explained-notice'
                elif all(ord(g[0]) in STRUCT for g in r): cls = 'A-struct-only'
                else: cls = 'A-lost'
                res[cls + '-glyphs'] += len(r); res[cls + '-runs'] += 1
                if cls in ('A-lost', 'A-struct-only'):
                    cases.append((cls, sec, nearq, f'p{pn + 1} ({x:.0f},{y:.0f}) {txt!r} sizes={sorted({round(g[3], 1) for g in r})}'))
        # D. blank boxes: small frames around a label
        nb_pdf = 0
        for pn in pages:
            pg = doc[pn]
            for r in blank_boxes(pg):
                inner = pg.get_text('text', clip=f.Rect(r[0] - 1, r[1] - 1, r[2] + 1, r[3] + 1)).strip()
                if re.search(r'[가-힣]', inner): nb_pdf += 1
        nb_tr = sum(open(f'{outdir}/{sec}/tr/Q{q:02d}_01.lines.txt', encoding='utf-8').read().count('\\boxed{') for q in qkeys)
        res['D-boxes-pdf'] += nb_pdf; res['D-boxes-tr'] += nb_tr
        if nb_pdf != nb_tr: cases.append(('D-boxes', sec, '-', f'pdf {nb_pdf} tr {nb_tr}'))
    print(json.dumps({'paper': paper, 'counts': dict(sorted(res.items()))}, ensure_ascii=False))
    if lst:
        for c in cases: print('  ', paper, *c)


def blank_boxes(pg):
    """small frames (proof blanks '(가)'): a rectangle path, or four 0.36 lines (2026 수능 20)"""
    out = []
    hs, vs = set(), set()
    for d in pg.get_drawings():
        r = d['rect']
        if d.get('color') is None: continue
        if 15 < r.width < 90 and 9 < r.height < 20 and 150 < r.y0 < 1070 and not any(abs(o[0] - r.x0) < 1 and abs(o[1] - r.y0) < 1 for o in out):
            out.append((r.x0, r.y0, r.x1, r.y1))
        if r.height < 1 and 15 < r.width < 90: hs.add((round(r.x0, 1), round(r.x1, 1), round(r.y0, 1)))
        if r.width < 1 and 9 < r.height < 20: vs.add((round(r.x0, 1), round(r.y0, 1), round(r.y1, 1)))
    for a in hs:
        for b in hs:
            if abs(a[0] - b[0]) < 0.6 and abs(a[1] - b[1]) < 0.6 and 9 < b[2] - a[2] < 20 and \
                    any(abs(v[0] - a[0]) < 0.6 and abs(v[1] - a[2]) < 0.6 and abs(v[2] - b[2]) < 0.6 for v in vs) and \
                    any(abs(v[0] - a[1]) < 0.6 and abs(v[1] - a[2]) < 0.6 and abs(v[2] - b[2]) < 0.6 for v in vs):
                out.append((a[0], a[2], a[1], b[2]))
    uniq = []                      # one box drawn twice (a path and four lines, 2022_수능 15): once
    for r in out:
        if not any(abs((o[0] + o[2]) - (r[0] + r[2])) < 6 and abs((o[1] + o[3]) - (r[1] + r[3])) < 6 for o in uniq): uniq.append(r)
    return uniq


def KPmerge(rs, gap=4):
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


if __name__ == '__main__':
    main()
