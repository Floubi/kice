"""Roundtrip check for kor2tr line files (국어).

usage: python -m kice.convert.korcheck PDF OUTDIR TRACE.json [--list] [--json out.json]
  OUTDIR / TRACE.json from: KTR_TRACE=TRACE.json python -m kice.convert.kor2tr PDF OUTDIR

The PDF text layer is read again on its own (not through kor2tr) and every glyph must land in exactly one TR line:
  furniture  running head, title block, footer, closing notice: not expected in the TR
  missing    a body glyph that no TR line was made from
  duplicate  a body glyph two TR lines claim
  figure     glyphs inside a cropped picture (their TR line is the <<IMG>> marker)
  roundtrip  per TR line, the characters it writes against the glyphs it was made from:
             lost = a glyph not written, extra = written without a glyph (spaces and marks not counted)
  untraced   a TR line with text that the trace does not know"""
import sys, os, re, json, glob, collections
import pymupdf as fitz
from kice import paths

TOP, BOT, TITLE_Y = 150.0, 1075.0, 224.0
MARKS = re.compile(r'\*\*|__|\^\^|\[\[|\]\]|\$[\^_]\{|\}\$|[¶\t ‖⏎]')


def furniture_font(fn_, size):
    """a glyph never set in the body (the elective title face); eng2tr's check replaces this"""
    return '신그래픽' in fn_


def font_name(f):
    try:
        return f.encode('latin-1').decode('cp949')
    except (UnicodeEncodeError, UnicodeDecodeError):
        return f


_inv = None


def canon(ch):
    """a Hanyang PUA syllable is compared as the jamo the TR writes"""
    global _inv
    if _inv is None:
        _inv = {chr(v): k for k, v in json.load(open(paths.data('hypua.json'), encoding='utf-8')).items()}
    return list(_inv.get(ch, ch))


def page_glyphs(pg):
    out, seen = [], set()
    for sp in pg.get_texttrace():
        fn = font_name(sp['font'])
        for u, _, org, bb in sp['chars']:
            ch = chr(u)
            if ch.isspace() or ch == '​':
                continue
            k = (ch, round(org[0] / 0.3), round(org[1] / 0.3))
            if k in seen:
                continue
            seen.add(k)
            out.append((ch, org[0], org[1], fn, sp['size']))
    return out


def text_tokens(line):
    """characters a TR line writes"""
    if line.startswith('HEADER:'):
        t = line[7:]
    elif line.startswith('<<BOX'):
        t = re.sub(r'\s*\bp=[\d.]+ s=[\d.]+$', '', line[5:-2].strip())     # a small-type frame's pitch and size
        if re.search(r'\sside=[\d.]+$', t):
            t = re.sub(r'\s*side=[\d.]+$', '', t)          # a label set beside the frame: no brackets
        else:
            t = '<' + t + '>' if t else ''
    elif line.startswith('<<'):
        return None                                 # IMG / END / TABLE / SAME / COLBREAK: no text of their own
    elif re.fullmatch(r'\S+:\s*\d+-\d+', line):
        t = line.split(':')[0]                      # BRACKETS: the label
    elif re.match(r'^[A-Z]+:', line):
        return []
    else:
        t = line.split('|', 1)[1] if '|' in line else line
    out = []
    for c in MARKS.sub('', t):
        out.append(c)
    return out


def main(argv):
    pdf, outdir, tpath = argv[:3]
    lst = '--list' in argv
    jout = argv[argv.index('--json') + 1] if '--json' in argv else None
    doc = fitz.open(pdf)
    meta = json.load(open(f'{outdir}/sections.json', encoding='utf-8'))
    trace = json.load(open(tpath, encoding='utf-8'))
    report = {}
    for sec in meta['sections']:
        name, pages = sec['name'], sec['pages']
        used = collections.Counter()
        lost = extra = untraced = 0
        cases = []
        imgs = []
        for fp in sorted(glob.glob(f'{outdir}/{name}/tr/*.lines.txt')):
            fn = os.path.basename(fp)
            tl = trace.get(f'{name}/{fn}', [])
            tmap = collections.defaultdict(list)
            for t, gs in tl:
                tmap[t].append(gs)
            for line in open(fp, encoding='utf-8').read().split('\n'):
                m = re.match(r'<<IMG (P\d+) (\d+),(\d+),(\d+),(\d+)', line)
                if m:
                    k = 72.0 / 200
                    imgs.append((int(m.group(1)[1:]) - 1, *(int(m.group(i)) * k for i in range(2, 6))))
                toks = text_tokens(line)
                if line.startswith(('PAGE:', 'HPAGE:', 'COL:', 'HCOL:', 'TOPCUT:', 'BOTTOMCUT:', 'PASSAGE:', 'QUESTION:', 'BRACKETS:')) or line == 'HEADER: NONE' or re.fullmatch(r'~(\s+-?[\d.]+)?', line):
                    continue
                if not line.strip():
                    continue
                if not tmap.get(line):
                    if toks:
                        untraced += 1
                        extra += len(toks)
                        cases.append(('untraced', fn, line))
                    continue
                gs = tmap[line].pop(0)
                for g in gs:
                    used[(g[0], round(g[1], 2), round(g[2], 2), g[3])] += 1
                if toks is None:
                    continue
                want = collections.Counter(c for g in gs for c in canon(g[3]))
                have = collections.Counter(toks)
                lo, ex = want - have, have - want
                if lo or ex:
                    lost += sum(lo.values()); extra += sum(ex.values())
                    cases.append(('roundtrip', fn, line[:60], ''.join(lo.elements()), ''.join(ex.elements())))
        # coverage against the PDF's own glyphs
        furn = fig = missing = dup = body = 0
        for pi in pages:
            pg = doc[pi]
            gl = page_glyphs(pg)
            notice = None
            if pi == pages[-1]:
                for ch, x, y, fn_, s in gl:
                    if ch in '※*' and x > 421 and y > 700 and '확인' in ''.join(c for c, x2, y2, *_ in gl if abs(y2 - y) < 2 and x2 > x):
                        notice = y - 20
            for ch, x, y, fn_, s in gl:
                k = (pi, round(x, 2), round(y, 2), ch)
                top = TITLE_Y if pi == pages[0] else TOP
                if y < top or y > BOT or furniture_font(fn_, s) or (notice is not None and x > 421 and y > notice):
                    furn += 1
                    if used.get(k):
                        cases.append(('furniture used', pi + 1, ch, round(x, 1), round(y, 1)))
                    continue
                body += 1
                n = used.get(k, 0)
                if any(p == pi and a - 2 <= x <= c + 2 and b - 2 <= y <= d + 2 for p, a, b, c, d in imgs):
                    fig += 1
                    if n == 0:
                        missing += 1
                        cases.append(('missing (figure)', pi + 1, ch, round(x, 1), round(y, 1)))
                    continue
                if n == 0:
                    missing += 1
                    cases.append(('missing', pi + 1, ch, round(x, 1), round(y, 1), fn_, round(s, 1)))
                elif n > 1:
                    dup += 1
                    cases.append(('duplicate', pi + 1, ch, round(x, 1), round(y, 1)))
        r = dict(body=body, furniture=furn, figure=fig, missing=missing, duplicate=dup, lost=lost, extra=extra, untraced=untraced)
        report[name] = r
        print(f"{name:9s} " + ' '.join(f'{k}={v}' for k, v in r.items()))
        if lst:
            for c in cases:
                print('   ', *c)
    tot = {k: sum(r[k] for r in report.values()) for k in next(iter(report.values()))}
    print('total     ' + ' '.join(f'{k}={v}' for k, v in tot.items()))
    if jout:
        json.dump(dict(sections=report, total=tot), open(jout, 'w'), ensure_ascii=False, indent=1)
    return report


if __name__ == '__main__':
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    main(sys.argv[1:])
