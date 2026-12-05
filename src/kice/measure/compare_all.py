"""Typeset every converted KICE math section with the engine and compare question placement with the original.
usage: python -m kice.measure.compare_all TAG [paper ...]  -> results/TAG.json + summary on stdout
Per question: KICE (page within section, column, number baseline) vs ours. Same slot = same page and column."""
import glob, json, os, re, subprocess, sys, statistics as st
from kice import config   # every environment switch is listed in kice/config.py
import pymupdf as f
from kice.values.page import COLS   # question number x = column left edge
TAG = sys.argv[1]; only = sys.argv[2:]
from kice import paths
PY = paths.PY
os.makedirs('results', exist_ok=True); os.makedirs('out', exist_ok=True)
def qpos(doc, pages):
    r = {}
    for k, pn in enumerate(pages):
        for b in doc[pn].get_text('rawdict')['blocks']:
            for l in b.get('lines', []):
                if not l['spans'] or not l['spans'][0]['chars']: continue
                t = ''.join(c['c'] for s in l['spans'] for c in s['chars']).strip()
                m = re.match(r'^(\d{1,2})\.', t); c0 = l['spans'][0]['chars'][0]
                if m and l['spans'][0]['size'] > 12 and (abs(c0['origin'][0] - COLS[0][0]) < 1.5 or abs(c0['origin'][0] - COLS[1][0]) < 1.5):
                    r.setdefault(int(m.group(1)), (k, 0 if c0['origin'][0] < 420 else 1, round(c0['origin'][1], 2)))
    return r
rows = []
for d in sorted(glob.glob(os.path.abspath(config.get('ALLDIR', 'all')) + '/*')):
    name = os.path.basename(d)
    if only and name not in only: continue
    pdf = [p for p in glob.glob(paths.corpus('kicepdf', '*수학영역_문제지*.pdf')) if os.path.basename(p).startswith(name.split('_')[0] + '_' + name.split('_')[1]) and '짝수형' not in p]
    if not pdf: continue
    K = f.open(pdf[0]); year = int(name[:4])
    for sec, pages in [('common', range(0, 8))] + [(f'e{i + 1}', range(8 + 4 * i, 12 + 4 * i)) for i in range(3)]:
        if not os.path.isdir(f'{d}/{sec}/tr'): continue
        o = os.path.abspath(f'out/{TAG}_{name}_{sec}.pdf')
        env = dict(os.environ, STYLE='kice-math', EXAM_YEAR=str(year), EXAM_SESSION=name.split('_')[1], DUMP_LINES=o[:-4] + '.lines.json', P1_ALIGN='1' if name >= '2026_9월' else '0')
        env['PYTHONPATH'] = os.path.dirname(paths.PKG)
        r = subprocess.run([PY, '-m', 'kice.layout.typeset', o, f'{d}/{sec}/tr'], env=env, capture_output=True, text=True)
        if not os.path.exists(o): print('FAILED', name, sec, r.stderr[-300:]); continue
        kp, op = qpos(K, pages), qpos(f.open(o), range(len(f.open(o))))
        for q in sorted(kp):
            rows.append(dict(paper=name, sec=sec, q=q, kice=kp[q], ours=op.get(q), npages=len(f.open(o))))
json.dump(rows, open(f'results/{TAG}.json', 'w'), ensure_ascii=False)
same = [r for r in rows if r['ours'] and r['ours'][:2] == tuple(r['kice'][:2]) or (r['ours'] and list(r['ours'][:2]) == list(r['kice'][:2]))]
dy = [abs(r['ours'][2] - r['kice'][2]) for r in same]
print(f'{TAG}: questions {len(rows)} | same page+column {len(same)} ({len(same) / max(1, len(rows)):.1%}) | '
      f'|dy| median {st.median(dy):.1f} pt, within 3pt {sum(x <= 3 for x in dy) / max(1, len(dy)):.1%}, within 10pt {sum(x <= 10 for x in dy) / max(1, len(dy)):.1%}')
pg = [r for r in rows if r['sec'] == 'common']
print('common sections with 8 pages:', sum(1 for n in {r['paper'] for r in pg} if any(r['npages'] == 8 for r in pg if r['paper'] == n)), 'of', len({r['paper'] for r in pg}))
