"""Typeset converted KICE 영어 papers (kice.convert.eng2tr output) and compare positions with the original.
usage: python -m kice.measure.eng_compare TAG [paper ...]  -> results/eng_TAG.json + summary on stdout
ENGDIR (default 'eng') holds, per paper, <paper>/trace.json and <paper>/common/tr (eng2tr's OUTDIR).
Compared: every question number line, set header ([n～m]) and listening notice (the first line of each notice
frame): KICE's page, column and baseline (from the trace) against ours (kice.layout.eng's REPORT). Summaries are
given for the papers up to 2025 (the ones the values were measured on) and from 2026 on (held out) separately.
SRC_PAGES passes through (1: follow the line files' pages and columns, 0: rules only). KICE_NO_TYPESET=1 reuses
the PDFs and reports of an earlier run with the same TAG."""
import glob, json, os, re, subprocess, sys, statistics as st
from kice import config, paths

TAG = sys.argv[1]; only = sys.argv[2:]
PY = paths.PY
ENGDIR = os.path.abspath(config.get('ENGDIR', 'eng'))
HELD = 2026                     # papers from this 학년도 on were not used to set any value
os.makedirs('results', exist_ok=True); os.makedirs('out', exist_ok=True)
HDR = re.compile(r'HEADER: \[(\d+)[～∼~]')
QNUM = re.compile(r'0\|(?:\*\*)?(\d{1,2})\.(?:\*\*)?(?: |¶|$)')


def base(g):
    ys = [round(c[2], 1) for c in g]
    return max(set(ys), key=ys.count)


def kice_pos(trace):
    """{('q'|'h'|'n', n): (page 1.., column, baseline)} from the conversion trace"""
    r = {}
    for k, v in trace.items():
        m = re.search(r'q(\d+)\.lines\.txt$', k)
        if not m:
            continue
        qn = int(m.group(1))
        notice = False
        for t, g in v:
            if not g:
                notice = False
                continue
            key = None
            if HDR.match(t):
                key = ('h', qn)
            elif '@@' in t and not notice:
                key = ('n', qn)
            elif QNUM.match(t) and int(QNUM.match(t).group(1)) == qn:
                key = ('q', qn)
            notice = '@@' in t
            if key and key not in r:
                g0 = [c for c in g if c[2] < min(x[2] for x in g) + 3] if key[0] == 'h' else g
                r[key] = (g[0][0] + 1, 0 if min(c[1] for c in g) < 421 else 1, base(g0))
    return r


def ours_pos(rep):
    r = {('q', q['num']): (q['page'], q['col'], q['first_base']) for q in rep['questions']}
    r.update({('h', h['q']): (h['page'], h['col'], h['base']) for h in rep.get('headers', [])})
    r.update({('n', h['q']): (h['page'], h['col'], h['base']) for h in rep.get('notices', [])})
    return r


def main():
    rows = []
    for tf in sorted(glob.glob(ENGDIR + '/*/trace.json')):
        name = os.path.basename(os.path.dirname(tf))
        if only and name not in only:
            continue
        year, sess = name.split('_')[:2]
        o = os.path.abspath(f'out/eng_{TAG}_{name}.pdf')
        rp = o[:-4] + '.report.json'
        if config.get('KICE_NO_TYPESET') != '1':
            env = dict(os.environ, STYLE='kice-eng', EXAM_YEAR=year, EXAM_SESSION=sess, REPORT=rp)
            env['PYTHONPATH'] = os.path.dirname(paths.PKG)
            r = subprocess.run([PY, '-m', 'kice.layout.eng', f'{ENGDIR}/{name}/common/tr', o], env=env,
                               capture_output=True, text=True)
            if r.returncode or not os.path.exists(rp):
                print('FAILED', name, r.stderr[-300:]); continue
        rep = json.load(open(rp, encoding='utf-8'))
        kp, op = kice_pos(json.load(open(tf, encoding='utf-8'))), ours_pos(rep)
        for key in sorted(kp, key=lambda k: (k[1], 'nhq'.index(k[0]))):
            rows.append(dict(paper=name, kind=key[0], n=key[1], kice=kp[key], ours=op.get(key)))
    json.dump(dict(rows=rows), open(f'results/eng_{TAG}.json', 'w'), ensure_ascii=False)
    for part, rs in (('tune 2022~2025', [r for r in rows if int(r['paper'][:4]) < HELD]),
                     ('held-out 2026~', [r for r in rows if int(r['paper'][:4]) >= HELD])):
        summary(rs, f'{TAG} {part} questions', 'q')
        summary(rs, f'{TAG} {part} headers+notices', 'hn')


def summary(rs, label, kinds):
    rs = [r for r in rs if r['kind'] in kinds]
    if not rs:
        return
    same = [r for r in rs if r['ours'] and list(r['ours'][:2]) == list(r['kice'][:2])]
    dy = [abs(r['ours'][2] - r['kice'][2]) for r in same]
    print(f'{label}: items {len(rs)} | same page+column {len(same) / len(rs):.1%} | '
          f'within 3pt {sum(x <= 3 for x in dy) / len(rs):.1%}, within 10pt {sum(x <= 10 for x in dy) / len(rs):.1%} '
          f'(of all items) | |dy| median {st.median(dy) if dy else 0:.1f} pt')


if __name__ == '__main__':
    main()
