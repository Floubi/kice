"""Typeset converted KICE 국어 papers (kice.convert.kor2tr output) and compare positions with the original.
usage: python -m kice.measure.kor_compare TAG [paper ...]  -> results/kor_TAG.json + summary on stdout
KORDIR (default 'kor') holds, per paper, <paper>/sections.json, <paper>.trace.json and <paper>/<section>/tr.
Compared per section: every question number line and every set header ([n～m]): KICE's page within the section,
column and baseline (from the trace: the PDF glyphs each line came from) against ours (the typesetter's REPORT),
and the page count. KICE_NO_TYPESET=1 reuses the PDFs and reports of an earlier run with the same TAG."""
import glob, json, os, re, subprocess, sys, statistics as st, collections
from kice import config, paths

TAG = sys.argv[1]; only = sys.argv[2:]
PY = paths.PY
KORDIR = os.path.abspath(config.get('KORDIR', 'kor'))
os.makedirs('results', exist_ok=True); os.makedirs('out', exist_ok=True)
HDR = re.compile(r'HEADER: \[(\d+)[～∼](\d+)\]')   # ∼ (U+223C): the 2028 예시 sample
QNUM = re.compile(r'0\|(\d{1,2})\. ')
FNUM = re.compile(r'q0*(\d+)\.lines\.txt$')


def kice_pos(trace, sec, pages):
    """{('q'|'h', n): (page in section 1.., column, baseline)} from the conversion trace"""
    r = {}
    for k, v in trace.items():
        if not k.startswith(sec + '/'):
            continue
        for t, g in v:
            if not g:
                continue
            m = HDR.match(t)
            key = ('h', int(m.group(1))) if m else (('q', int(QNUM.match(t).group(1))) if QNUM.match(t) else None)
            # a numbered line inside a passage ('0|1. ...' in a dialogue or a list) is not the question: only
            # the number of the file's own question counts
            if key and key[0] == 'q' and key[1] != int(FNUM.search(k).group(1)):
                continue
            if key is None or key in r:
                continue
            y = collections.Counter(round(c[2], 2) for c in g).most_common(1)[0][0]   # '[' sits 0.24 off the line
            r[key] = (pages.index(g[0][0]) + 1, 0 if g[0][1] < 421 else 1, y)
    return r


def ours_pos(rep):
    r = {('q', q['q']): (q['page'], q['col'], q['first_base']) for q in rep['questions']}
    r.update({('h', h['q']): (h['page'], h['col'], h['base']) for h in rep.get('headers', [])})
    return r


rows, secs = [], []
for tf in sorted(glob.glob(KORDIR + '/*.trace.json')):
    name = os.path.basename(tf)[:-len('.trace.json')]
    if only and name not in only:
        continue
    meta = json.load(open(f'{KORDIR}/{name}/sections.json', encoding='utf-8'))
    trace = json.load(open(tf, encoding='utf-8'))
    year, sess = name.split('_')[:2]
    for s in meta['sections']:
        sec = s['name']
        o = os.path.abspath(f'out/kor_{TAG}_{name}_{sec}.pdf')
        rp = o[:-4] + '.report.json'
        if config.get('KICE_NO_TYPESET') != '1':
            env = dict(os.environ, STYLE='kice-kor', EXAM_YEAR=year, EXAM_SESSION=sess, CLOSING=s['closing'], REPORT=rp)
            env.pop('AUTO_BREAK', None)
            if config.get('KOR_AUTO_BREAK'):      # KOR_AUTO_BREAK=2: the line files hold one paragraph per line
                env['AUTO_BREAK'] = config.get('KOR_AUTO_BREAK')
            env['PYTHONPATH'] = os.path.dirname(paths.PKG)
            r = subprocess.run([PY, '-m', 'kice.layout.typeset', o, f'{KORDIR}/{name}/{sec}/tr',
                                f"({s['elective']})" if s['elective'] else '-', f"{s['pages'][0] + 1}/{meta['pages']}"],
                               env=env, capture_output=True, text=True)
            if r.returncode or not os.path.exists(rp):
                print('FAILED', name, sec, r.stderr[-300:]); continue
        rep = json.load(open(rp, encoding='utf-8'))
        kp, op = kice_pos(trace, sec, s['pages']), ours_pos(rep)
        secs.append(dict(paper=name, sec=sec, kice_pages=len(s['pages']), ours_pages=rep['pages']))
        for key in sorted(kp, key=lambda k: (k[1], k[0] == 'q')):
            rows.append(dict(paper=name, sec=sec, kind=key[0], n=key[1], kice=kp[key], ours=op.get(key)))
json.dump(dict(rows=rows, sections=secs), open(f'results/kor_{TAG}.json', 'w'), ensure_ascii=False)


def summary(rs, label):
    same = [r for r in rs if r['ours'] and list(r['ours'][:2]) == list(r['kice'][:2])]
    dy = [abs(r['ours'][2] - r['kice'][2]) for r in same]
    if not rs:
        return
    print(f'{label}: items {len(rs)} | same page+column {len(same)} ({len(same) / len(rs):.1%}) | '
          f'within 3pt {sum(x <= 3 for x in dy) / len(rs):.1%}, within 10pt {sum(x <= 10 for x in dy) / len(rs):.1%} '
          f'(of all items) | |dy| median {st.median(dy) if dy else 0:.1f} pt')


summary(rows, TAG)
summary([r for r in rows if r['kind'] == 'q'], TAG + ' questions')
summary([r for r in rows if r['kind'] == 'h'], TAG + ' headers')
ok = sum(s['kice_pages'] == s['ours_pages'] for s in secs)
print(f'page counts equal in {ok} of {len(secs)} sections')
for s in secs:
    if s['kice_pages'] != s['ours_pages']:
        print(f"  {s['paper']} {s['sec']}: KICE {s['kice_pages']}, ours {s['ours_pages']}")
