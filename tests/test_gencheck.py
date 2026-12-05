"""gencheck.py KICE-convention checks: each bad example in gencheck_cases/ must fire its check, good.lines.txt
must be clean, the 782 line files of the 17 KICE math papers
(2022학년도 6월 ~ 2027학년도 9월) must give 0 ERROR, and an 'ANSWER:' line after DIFFS: must not change the
typeset page. The KICE-file check needs KICE_CORPUS (skipped otherwise).
Run: python tests/test_gencheck.py (prints 'all passed' at the end)"""
import glob, os, shutil, subprocess, sys
from collections import Counter

import kicetest
from kice.check import gencheck as G
HERE = kicetest.HERE
CASES = os.path.join(HERE, 'gencheck_cases')
fails, done = [], []

WANT = {   # case file -> (level, tag in the message)
    'B01_manjok': ('ERROR', '[B01]'), 'C01_lim_plus0': ('ERROR', '[C01]'), 'C02_pyegugan': ('ERROR', '[C02]'),
    'C06_leqq': ('ERROR', '[C06]'), 'A08_answer_range': ('ERROR', '[A08]'), 'ANS_before_diffs': ('ERROR', '[ANS]'),
    'A01_points': ('WARN', '[A01]'), 'A02_ending': ('WARN', '[A02]'), 'A03_dan_position': ('WARN', '바로 앞에'),
    'A03_coprime_last': ('WARN', '맨 끝에'), 'A04_pq_no_decl': ('WARN', '[A04]'), 'A05_descending': ('WARN', '[A05]'),
    'A06_uneven': ('WARN', '[A06]'), 'A09_frac_pq': ('WARN', '[A09]'), 'A10_ra': ('WARN', '(다)까지'),
    'A10_lone_ga': ('WARN', '(가) 없이'), 'B03_no_count': ('WARN', '[B03]'), 'B04_comma_pair': ('WARN', '[B04]'),
    'B05_graph_no_hamsu': ('WARN', '[B05]'), 'B07_miman': ('WARN', '[B07]'), 'C03_circ': ('WARN', '[C03]'),
    'C04_sigma_index': ('WARN', '[C04]'), 'C05_year': ('WARN', '[C05]'), 'D01_letter_skip': ('WARN', '[D01]'),
    'D02_bare_g': ('WARN', '[D02]'), 'D06_origin': ('WARN', '[D06]'), 'E01_right_fig': ('WARN', '[E01]'),
}


def check(name, ok, detail=''):
    done.append(name)
    if not ok: fails.append(f'{name}: {detail}')


have = {os.path.basename(p)[:-len('.lines.txt')] for p in glob.glob(CASES + '/*.lines.txt')}
check('every case has a file', set(WANT) | {'good'} <= have, sorted(set(WANT) | {'good'} - have))
for case, (lvl, tag) in sorted(WANT.items()):
    msgs = G.check(os.path.join(CASES, case + '.lines.txt'))
    check(f'{case} fires {lvl} {tag}', any(l == lvl and tag in m for l, _, m in msgs), msgs)
good = G.check(os.path.join(CASES, 'good.lines.txt'))
check('good.lines.txt is clean', good == [], good)

# 0 ERROR on the 17 KICE papers 2022 6월 ~ 2027 9월 (782 files); WARN counts per check printed for the log
if kicetest.corpus():
    kf = sorted(glob.glob(kicetest.corpus('all14', '*', '*', 'tr', '*.txt')))
    cnt, errs = Counter(), []
    for f in kf:
        for lvl, _, m in G.check(f, True, '수능' in f):
            if lvl == 'ERROR': errs.append((f, m))
            tag = m.rsplit('[', 1)[-1].rstrip(']') if m.endswith(']') else 'format'
            cnt[f'{lvl} {tag}'] += 1
    check(f'KICE {len(kf)} files: 0 ERROR', len(kf) == 782 and not errs, errs[:3])
    print('KICE warn counts:', dict(sorted(cnt.items())))
else:
    print('skip  KICE files: 0 ERROR (KICE_CORPUS not set)')

# ANSWER: after DIFFS: is ignored by the engine (same page as without it)
import tempfile
tmp = tempfile.mkdtemp(prefix='kice_test_gencheck_')
src = open(os.path.join(CASES, 'good.lines.txt'), encoding='utf-8').read()
check('good case carries an ANSWER line after DIFFS:', 'ANSWER:' in src.split('DIFFS:')[1], '')
pix = []
for tag, txt in (('with', src), ('without', src.replace('ANSWER: 25\n', ''))):
    d = f'{tmp}/{tag}/tr'; os.makedirs(d)
    open(f'{d}/Q17_01.lines.txt', 'w', encoding='utf-8').write(txt)
    o = f'{tmp}/{tag}/out.pdf'
    r = kicetest.typeset(o, d, STYLE='kice-math', EXAM_YEAR='2026', AUTO_BREAK='2')
    check(f'typeset {tag} ANSWER runs', r.returncode == 0 and os.path.exists(o), r.stderr[-300:])
    if r.returncode == 0:
        import pymupdf
        doc = pymupdf.open(o)
        pix.append([p.get_pixmap(dpi=60).samples for p in doc])
check('ANSWER line does not change the page', len(pix) == 2 and pix[0] == pix[1], '')

shutil.rmtree(tmp, ignore_errors=True)
for x in fails: print('FAIL', x)
print('all passed' if not fails else f'{len(fails)} of {len(done)} failed', f'({len(done)} checks)')
sys.exit(1 if fails else 0)
