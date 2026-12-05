"""lineaudit.py TAG [OUT.json] : glyph-level audit of HORIZONTAL placement inside text lines, KICE vs our render.

For every line both have (same question, same text once spaces/$/number are stripped), the glyphs on that baseline are
read from both PDFs (pymupdf rawdict; formulas = HyhwpEQ / 'HyhwpEQ Merged' glyph runs, merged into one token per run),
aligned (difflib on token keys) and measured:
  start/end x of the line, the gap between neighbouring tokens (next.x0 - prev.x1, bbox edges) by class pair
  (H Hangul, F formula run, D digit/latin in text, P . , ? :, O ( [, C ) ], N circled ①..⑤, Q question number;
  '_' = KICE has a space char between them), token widths (formula runs), glyph sizes and widths per class.
Lines are 'full' when KICE's line ends within 3pt of the column's text edge, else 'final'.
Ours = out/TAG_<paper>_<sec>.pdf + .lines.json (DUMP_LINES), KICE = kicepdf + all14/<paper>/<sec>/pos.json."""
import sys, os, re, json, glob, collections, statistics as st, difflib
from kice import config   # every environment switch is listed in kice/config.py
import pymupdf as f

TAG = sys.argv[1]
OUT = sys.argv[2] if len(sys.argv) > 2 else f'results/lineaudit_{TAG}.json'
ALL = config.get('ALLDIR', 'all14')
from kice import paths
KDIR = paths.corpus('kicepdf') + '/'
PAPERS = [l.strip() for l in open('papers.txt') if l.strip()]
SECS = [('common', 0)] + [(f'e{i + 1}', 8 + 4 * i) for i in range(3)]


def cls(c, font, size):
    if c == ' ':
        return 'S'
    if 'HyhwpEQ' in font:
        return 'F'
    if size > 12.3:
        return 'Q'
    if '가' <= c <= '힣' or 'ㄱ' <= c <= 'ㅣ':
        return 'H'
    if c in '①②③④⑤':
        return 'N'
    if c.isascii() and c.isalnum():
        return 'D'
    if c in '.,?:;':
        return 'P'
    if c in '([':
        return 'O'
    if c in ')]':
        return 'C'
    if c == ' ':
        return 'S'
    return 'X'


def glyphs(page):
    out = []
    for b in page.get_text('rawdict')['blocks']:
        for l in b.get('lines', []):
            for s in l['spans']:
                for c in s['chars']:
                    out.append(dict(c=c['c'], x=c['origin'][0], y=c['origin'][1], x1=c['bbox'][2], w=c['bbox'][2] - c['bbox'][0],
                                    s=s['size'], k=cls(c['c'], s['font'], s['size'])))
    return out


def norm(t):
    t = re.sub(r'^\d{1,2}\.\s*', '', t)
    return re.sub(r'[\s$①②③④⑤]', '', t)


def line_glyphs(gs, base, others, xl, xr):
    """glyphs whose nearest baseline (among this page/column's lines) is `base`, within -14..+10"""
    r = []
    for g in gs:
        if not (xl <= g['x'] < xr) or not (base - 14 <= g['y'] <= base + 10):
            continue
        near = min(others, key=lambda b: abs(b - g['y']))
        if abs(near - base) < 0.01:
            r.append(g)
    return r


def tokens(gs):
    """one token per text glyph, one per formula run (consecutive F glyphs in x order); spaces kept aside"""
    gs = sorted(gs, key=lambda g: g['x'])
    toks, spaces = [], []
    for g in gs:
        if g['c'] == '\ue06d':
            continue            # bars (fraction, root, overline, arrow body): KICE draws them as glyphs, we as rules
        if g['k'] == 'S':
            spaces.append(g['x'])
            continue
        if g['k'] == 'F' and toks and toks[-1]['k'] == 'F':
            t = toks[-1]
            t['x1'] = max(t['x1'], g['x1']); t['codes'].append(g['c']); t['n'] += 1
            continue
        toks.append(dict(k=g['k'], c=g['c'], x=g['x'], x1=g['x1'], w=g['w'], s=g['s'], y=g['y'], codes=[g['c']], n=1))
    return toks, spaces


def keyof(t):
    return 'F' if t['k'] == 'F' else t['c']


def pairs_of(kt, ot):
    sm = difflib.SequenceMatcher(None, [keyof(t) for t in kt], [keyof(t) for t in ot], autojunk=False)
    m = {}
    for a, b, n in sm.get_matching_blocks():
        for i in range(n):
            m[a + i] = b + i
    return m


def main():
    rows = []           # per pair measurement
    lines = []          # per line
    sizes = collections.defaultdict(list)
    for pname in PAPERS:
        name = '_'.join(pname.split('_')[:2])
        if not os.path.isdir(f'{ALL}/{name}'):
            continue
        K = f.open(KDIR + pname)
        for sec, off in SECS:
            pj, oj, op = f'{ALL}/{name}/{sec}/pos.json', f'out/{TAG}_{name}_{sec}.lines.json', f'out/{TAG}_{name}_{sec}.pdf'
            if not (os.path.exists(pj) and os.path.exists(oj) and os.path.exists(op)):
                continue
            O = f.open(op)
            pos = json.load(open(pj)); dump = json.load(open(oj))
            # KICE lines by question; base lists per (page, col)
            kl = collections.defaultdict(list); kb = collections.defaultdict(list)
            for q, ls in pos.items():
                for e in ls:
                    if e[0] != 'line':
                        continue
                    kl[int(q)].append((e[2], e[3], e[4], e[1])); kb[(e[2], e[3])].append(e[4])
            # our lines: merge entries with the same (page, y) (choice rows are drawn one choice at a time)
            ol = collections.defaultdict(list); ob = collections.defaultdict(list); seen = {}
            for _, q, pg, x0, y, t in dump:
                c = 0 if x0 < 420 else 1
                kk = (q, pg, c, y)
                if kk in seen:
                    seen[kk][3] += t; continue
                e = [pg, c, y, t]; seen[kk] = e; ol[q].append(e); ob[(pg, c)].append(y)
            kg = {}; og = {}
            for q in kl:
                if q not in ol:
                    continue
                K_ = kl[q]; O_ = ol[q]
                sm = difflib.SequenceMatcher(None, [norm(t)[:12] for *_, t in K_], [norm(t)[:12] for *_, t in O_], autojunk=False)
                for a, b, n in sm.get_matching_blocks():
                    for i in range(n):
                        kp, kc, ky, kt = K_[a + i]; opg, oc, oy, ot = O_[b + i]
                        if not norm(kt) or norm(kt)[:30] != norm(ot)[:30] and not norm(kt).startswith(norm(ot)[:30]):
                            continue
                        if kp + off not in kg:
                            kg[kp + off] = glyphs(K[kp + off])
                        if opg not in og:
                            og[opg] = glyphs(O[opg])
                        xl, xr = (0, 420) if kc == 0 else (420, 842)
                        G1 = line_glyphs(kg[kp + off], ky, kb[(kp, kc)], xl, xr)
                        xl, xr = (0, 420) if oc == 0 else (420, 842)
                        G2 = line_glyphs(og[opg], oy, ob[(opg, oc)], xl, xr)
                        kt_, ksp = tokens(G1); ot_, _ = tokens(G2)
                        if len(kt_) < 2 or len(ot_) < 2:
                            continue
                        m = pairs_of(kt_, ot_)
                        nm = len(m) / max(len(kt_), len(ot_))
                        ktext = ''.join(keyof(t) for t in kt_)
                        L = dict(paper=name, sec=sec, q=q, col=kc, text=kt[:50], match=round(nm, 3),
                                 kx0=kt_[0]['x'], ox0=ot_[0]['x'], kx1=max(t['x1'] for t in kt_), ox1=max(t['x1'] for t in ot_),
                                 first=(kt_[0]['k'], ot_[0]['k']), last=(kt_[-1]['k'], ot_[-1]['k']), n=len(kt_),
                                 disp=kt_[0]['k'] == 'F' and 38 < kt_[0]['x'] - (87.9 if kc == 0 else 436.6) < 43)
                        lines.append(L)
                        if nm < 0.9:
                            continue
                        for i in m:
                            a_, b_ = kt_[i], ot_[m[i]]
                            if a_['k'] != 'F':
                                sizes[a_['k'] + ('[' if False else '')].append((b_['s'] / a_['s'], b_['w'] / a_['w'] if a_['w'] > 0.5 else None, a_['c']))
                            else:
                                rows.append(dict(L=len(lines) - 1, cat='Fw', d=(b_['x1'] - b_['x']) - (a_['x1'] - a_['x']), kg=a_['x1'] - a_['x'], codes=''.join(a_['codes'])))
                        for i in range(len(kt_) - 1):
                            if i not in m or i + 1 not in m or m[i + 1] != m[i] + 1:
                                continue
                            a1, a2, b1, b2 = kt_[i], kt_[i + 1], ot_[m[i]], ot_[m[i + 1]]
                            sp = any(a1['x'] < s < a2['x'] for s in ksp)
                            cat = a1['k'] + ('_' if sp else '') + a2['k']
                            if a1['c'] == '[' or a2['c'] == ']' or (a1['k'] == 'D' and a2['c'] == '점') or (a1['c'] == '점' and a2['c'] == ']'):
                                cat = 'pt:' + cat          # inside '[3점]'
                            kg_ = a2['x'] - a1['x1']; og_ = b2['x'] - b1['x1']
                            rows.append(dict(L=len(lines) - 1, cat=cat, d=og_ - kg_, kg=kg_, og=og_, pair=a1['c'] + a2['c'] if 'F' not in cat else cat,
                                             ka=a2['x'] - a1['x'], oa=b2['x'] - b1['x'], c1=a1['c'] if a1['k'] != 'F' else 'F', c2=a2['c'] if a2['k'] != 'F' else 'F',
                                             w2=''.join(keyof(t) for t in kt_[i + 1:i + 4]), cl=a1['codes'][-1], cf=a2['codes'][0]))
    # classify full/final by KICE line end against the column's text edge
    edge = {}
    for c in (0, 1):
        ends = [L['kx1'] for L in lines if L['col'] == c]
        edge[c] = st.quantiles(ends, n=20)[18] if ends else 0
    for L in lines:
        L['full'] = L['kx1'] > edge[L['col']] - 3
    json.dump(dict(lines=lines, rows=rows, sizes={k: v for k, v in sizes.items()}, edge=edge), open(OUT, 'w'), ensure_ascii=False)
    report(lines, rows, sizes, edge)


def report(lines, rows, sizes, edge):
    ok = [L for L in lines if L['match'] >= 0.9]
    print(f'{TAG}: lines compared {len(lines)}, token match >= 90% {len(ok)}; column text edge (95th pct of KICE ends) {edge[0]:.2f} / {edge[1]:.2f}')
    def stat(v):
        v = sorted(v)
        return f'n={len(v):5d} med {st.median(v):+6.2f}  |med| {st.median(abs(x) for x in v):5.2f}  p10 {v[len(v) // 10]:+6.2f} p90 {v[9 * len(v) // 10]:+6.2f}'
    for full in (True, False):
        G = [L for L in ok if L['full'] == full]
        if not G:
            continue
        print(f"\n== {'full (justified)' if full else 'paragraph-final'} lines: {len(G)}")
        print('  start x (ours-KICE)', stat([L['ox0'] - L['kx0'] for L in G]))
        print('  end x   (ours-KICE)', stat([L['ox1'] - L['kx1'] for L in G]))
        print('  KICE end - edge    ', stat([L['kx1'] - edge[L['col']] for L in G]))
    print('\n== gaps between neighbouring tokens: ours - KICE (pt), by class pair, split full/final; score = |median| x n')
    agg = collections.defaultdict(list)
    for r in rows:
        if r['cat'] == 'Fw':
            continue
        agg[(r['cat'] + ('/disp' if lines[r['L']]['disp'] else ''), ok_full(lines, r))].append(r)
    out = []
    for (cat, full), v in agg.items():
        d = [r['d'] for r in v]
        if len(d) < 5:
            continue
        out.append((abs(st.median(d)) * len(d), cat, full, d, [r['kg'] for r in v]))
    for sc, cat, full, d, kg in sorted(out, reverse=True)[:40]:
        print(f"  {cat:8s} {'full ' if full else 'final'} score {sc:7.1f}  {stat(d)}   KICE gap med {st.median(kg):+5.2f}")
    fw = [r['d'] for r in rows if r['cat'] == 'Fw']
    if fw:
        print('\n== formula run width ours-KICE', stat(fw))
    print('\n== glyph size ratio ours/KICE (text layer size) and bbox width ratio, by class')
    for k, v in sorted(sizes.items(), key=lambda kv: -len(kv[1])):
        s = [a for a, _, _ in v]; w = [b for _, b, _ in v if b]
        print(f'  {k}: n={len(v):6d} size {st.median(s):.4f}  width {st.median(w) if w else 0:.4f}')


def ok_full(lines, r):
    return lines[r['L']]['full']


if __name__ == '__main__':
    main()
