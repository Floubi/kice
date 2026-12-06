"""eqaudit.py: every formula of the KICE math papers (the formula JSONL from kiceeq: LaTeX + exact glyph origins) laid out by eqtype and
compared glyph by glyph.
  1. structure: does our glyph multiset (code, size) equal KICE's?  no -> the LaTeX or eqtype's code map is off
  2. shape (structure equal only): after the best translation, each glyph's residual dx/dy; width error
Grouped by the constructs in the formula; single-construct formulas isolate one construct's error.
usage: [EQGOLD=gold.jsonl] [EXAM_YEAR=Y] [EQCAPS=0] python -m kice.measure.eqaudit [OUT.json]  (Y: every paper with year Y's rules)"""
import sys, os, json, re, collections, statistics as st, difflib
from kice import config   # every environment switch is listed in kice/config.py
from kice import paths
from kice.eq import eqtype as E

GOLD = config.get('EQGOLD') or paths.corpus('gold3_formulas.jsonl')   # EQGOLD=another formula jsonl
PAPERS = [l.strip() for l in open(paths.corpus('papers.txt')) if l.strip()]
BAR = 0xE06D                                    # fraction / sqrt / overline bars: eqtype draws rules
# brackets: KICE scales them with the text matrix, which the formula file (texttrace font size) does not record -> compare code only
BRK = {0xE044, 0xE045, 0xE049, 0xE04A, 0xE04B, 0xE04C, 0xE101, 0xE07B}
def key(g):
    # Hangul in a formula (\\text: cases conditions, blank labels): KICE's text font is 10.91 against the formula's
    # 11.04 -> code only
    return (g[0], 0 if g[0] in BRK or 0xAC00 <= g[0] <= 0xD7A3 else round(g[3], 1))
FEAT = [('frac', r'\\frac'), ('sqrt', r'\\sqrt'), ('sup', r'\^'), ('sub', r'_'), ('sum', r'\\sum'), ('int', r'\\int'),
        ('lim', r'\\lim'), ('cases', r'\\begin\{cases\}'), ('over', r'\\overline'), ('vec', r'\\overrightarrow|\\vec'),
        ('prime', r"'|\\prime"), ('hangul', r'[가-힣]'), ('left', r'\\left'), ('paren', r'[(\[]'), ('func', r'\\(log|ln|sin|cos|tan)')]


def pair_glyphs(kg, og):
    def order(gs):
        ref = min(gs, key=lambda g: g[1])[2]
        return sorted(gs, key=lambda g: (round((g[2] - ref) / 9), g[1]))
    byc = collections.defaultdict(list)
    for g in order(og): byc[key(g)].append(g)
    return [(g, byc[key(g)].pop(0)) for g in order(kg)]


def feats(t):
    return tuple(k for k, p in FEAT if re.search(p, t))


def ours(latex, size):
    b = E.layout(latex, size)
    return [(c, x, y, s) for c, x, y, s, sy, sx in b.glyphs if c != BAR], b


def cap_context():
    """{(paper, latex): the formula as the typesetter sets it in its question}: KICE picks the upright (point) or
    slanted (variable) capital from the question's words ('점 $P$', '넓이를 $S$'; typeset.math_caps / cap_prefix);
    the formula file has no words, so without this every formula got the bare default (most of the 206 structure
    misses). Read from the line files (KICE_CORPUS/ALLDIR/<paper>/<section>/tr) like typeset.parse, in paper order
    (common, e1, e2, e3; questions in file order). A LaTeX string met n times in the lines and n times in the
    formula file (page, then position on the page) is matched occurrence by occurrence (every paper has as many
    formulas in both: 2025_수능 527, 2024_6월 556); otherwise one way for all, else the bare default.
    -> {(paper, latex): [the formula as set, in order]}"""
    from kice.layout import typeset as T
    root = paths.corpus(config.get('ALLDIR', 'all14'))
    if not os.path.isdir(root):
        return {}
    got = collections.defaultdict(list)
    for paper in os.listdir(root):
        for sec in ('common', 'e1', 'e2', 'e3'):
            tr = os.path.join(root, paper, sec, 'tr')
            if not os.path.isdir(tr): continue
            for fn in sorted(os.listdir(tr)):
                if not fn.endswith('.lines.txt'): continue
                body = T.curly(open(os.path.join(tr, fn), encoding='utf-8').read().split('DIFFS:')[0])
                rows = [r_.split('|', 1)[1].rstrip().rstrip('¶') for r_ in body.split('\n') if re.match(r'\s*[\d.RC]*\|', r_)]
                caps = T.math_caps(rows)
                prev = ''
                for text in rows:
                    pre = T.cap_prefix(text, prev, caps)
                    for a, b in zip(re.findall(r'\$([^$]+)\$', text), re.findall(r'\$([^$]+)\$', pre)):
                        got[(paper, a.strip())].append(b)
                    prev = text
    return got


def cap_ranks():
    """{(pdf, page, k): (occurrence index of its LaTeX in its paper, occurrences in the paper)}, page then k order"""
    occ = collections.defaultdict(list)
    for line in open(GOLD):
        r = json.loads(line)
        occ[('_'.join(r['pdf'].split('_')[:2]), (r['latex'] or '').strip())].append((r['page'], r['k'], r['pdf']))
    return {(pdf, pg, k): (i, len(v)) for v in occ.values() for i, (pg, k, pdf) in enumerate(sorted(v))}


def cap_pick(ctx, rank, r, t):
    v = ctx.get(('_'.join(r['pdf'].split('_')[:2]), t.strip()))
    if not v: return t
    i, n = rank.get((r['pdf'], r['page'], r['k']), (0, 0))
    if n == len(v): return v[i]
    return v[0] if len(set(v)) == 1 else t


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else 'results/eqaudit.json'
    struct_bad = collections.Counter(); struct_n = collections.Counter()
    miss = collections.Counter(); extra = collections.Counter(); sizebad = collections.Counter()
    res = collections.defaultdict(list)          # feature tuple -> [(max |res|, width err, latex)]
    gl = collections.defaultdict(list)           # (feature of the glyph's neighbourhood) residuals per code
    n = err = 0
    code_res = collections.defaultdict(list); per = {}
    # EQCAPS=0: every formula without its question's words (before 2026-12)
    ctx = None if config.get('EQCAPS') == '0' else cap_context()
    rank = cap_ranks() if ctx is not None else {}
    for line in open(GOLD):
        r = json.loads(line)
        if r['pdf'] not in PAPERS: continue
        t = r['latex']
        if not t or t.startswith('!ERR'): err += 1; continue
        if not config.get('EXAM_YEAR'):
            # each formula with its own paper's year rules (wide operators, overlines, blank boxes), as typesetting
            # that paper does; EXAM_YEAR=Y lays every paper out with Y's rules (before 2026-12: all as 2027)
            y_, s_ = r['pdf'].split('_')[:2]
            E.set_paper(y_, s_)
        n += 1
        if ctx is not None:
            t = cap_pick(ctx, rank, r, t)
        size = max((g[3] for g in r['glyphs']), key=[g[3] for g in r['glyphs']].count)
        size = 11.04 if (abs(size - 11.04) < 0.2 or any(abs(g[3] - 11.04) < 0.2 for g in r['glyphs'])) else size
        kg = [tuple(g) for g in r['glyphs'] if g[0] != BAR]
        try:
            og, box = ours(t, size)
        except Exception:
            struct_bad['EXC'] += 1; continue
        f = feats(t)
        for k in f or ('plain',): struct_n[k] += 1
        ka = collections.Counter(key(g) for g in kg)
        oa = collections.Counter(key(g) for g in og)
        if ka != oa:
            for k in f or ('plain',): struct_bad[k] += 1
            kc = collections.Counter(g[0] for g in kg); oc = collections.Counter(g[0] for g in og)
            for c, v in (kc - oc).items(): miss[c] += v
            for c, v in (oc - kc).items(): extra[c] += v
            if kc == oc: sizebad[f] += 1
            continue
        # match glyphs: same (code, size), each code's occurrences in (row band, x) order; the band is the height
        # against the leftmost glyph in 9pt steps, so stacked rows (cases, fractions) pair row with row
        pairs = pair_glyphs(kg, og)
        tx = st.median(k[1] - o[1] for k, o in pairs); ty = st.median(k[2] - o[2] for k, o in pairs)
        rs = [((o[1] + tx) - k[1], (o[2] + ty) - k[2], k, o) for k, o in pairs]
        worst = max(max(abs(dx), abs(dy)) for dx, dy, _, _ in rs)
        kw = max(g[1] + E.ADV.get(g[0], 0.5) * g[3] for g in kg) - min(g[1] for g in kg)
        ow = max(g[1] + E.ADV.get(g[0], 0.5) * g[3] for g in og) - min(g[1] for g in og)
        res[f].append((round(worst, 2), round(ow - kw, 2), t)); per[n] = [round(max(max(abs(dx), abs(dy)) for dx, dy, _, _ in rs), 3), round(abs(ow - kw), 3), ",".join(f)]
        for dx, dy, k, o in rs:
            if abs(k[3] - size) < 0.1: code_res[k[0]].append((dx, dy))
            gl[f'{k[0]:04X}@{round(k[3] / size, 2)}' + ('|' + ','.join(f) if len(f) == 1 else '')].append((round(dx, 2), round(dy, 2)))
    allr = [max(abs(a), abs(b)) for v in code_res.values() for a, b in v]
    same = sum(len(v) for v in res.values())
    print(f'formulas {n} (kiceeq errors {err}) | structure equal {same} ({100 * same / n:.1f}%) | base glyphs placed: '
          f'within 0.3pt {100 * sum(a <= 0.3 for a in allr) / len(allr):.1f}%, within 1pt {100 * sum(a <= 1 for a in allr) / len(allr):.1f}%, n={len(allr)}')
    print('\n== structure mismatch rate by feature (glyph multiset differs)')
    for k, v in struct_n.most_common():
        print(f'  {k:8s} {struct_bad[k]:5d}/{v:5d}  {100 * struct_bad[k] / v:5.1f}%')
    print('  exceptions', struct_bad['EXC'])
    print('\n== glyphs KICE has that we lack (code: count)', [(f'{c:04X}', v) for c, v in miss.most_common(15)])
    print('== glyphs we draw that KICE lacks', [(f'{c:04X}', v) for c, v in extra.most_common(15)])
    print('== same codes, sizes differ, by features', sizebad.most_common(8))
    print('\n== shape: structure-equal formulas, by feature set (n, median worst residual, 90%, median |width err|)')
    rows = []
    for f, v in res.items():
        w = [a for a, _, _ in v]; we = [abs(b) for _, b, _ in v]
        rows.append((len(v), f, st.median(w), st.quantiles(w, n=10)[8] if len(w) >= 10 else max(w), st.median(we)))
    for nn, f, m, q9, we in sorted(rows, reverse=True)[:30]:
        print(f'  {",".join(f) or "plain":28s} n={nn:5d}  worst med {m:5.2f}  90% {q9:5.2f}  |w| med {we:5.2f}')
    json.dump(dict(per=per, res={','.join(k): sorted(v, reverse=True)[:40] for k, v in res.items()},
                   code={f'{k:04X}': (len(v), st.median(a for a, _ in v), st.median(b for _, b in v)) for k, v in code_res.items()},
                   glyph={k: (len(v), st.median(a for a, _ in v), st.median(b for _, b in v)) for k, v in gl.items() if len(v) >= 5}),
              open(out, 'w'), ensure_ascii=False, indent=0)


main()
