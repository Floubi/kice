"""Stem last line: with AUTO_BREAK=2 KICE keeps the stem's last word when it is up to
BRK_LAST over (2026~2027 5pt) and sets [n점] alone at the right edge; a word further over goes down with [n점].
Renders lastword_cases (a made-up 13번 stem whose last line ends just over the column) with DUMP_LINES; KICE-file runs keep BRK_LAST = BRK_C.
Run: python tests/test_lastword.py   (prints 'all passed' at the end)"""
import json, os, shutil, sys, tempfile
import kicetest
CASES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lastword_cases')
fails, done = [], []


def check(name, ok, detail=''):
    done.append(name)
    if not ok:
        fails.append(f'{name}: {detail}')


def render(src, **env):
    d = tempfile.mkdtemp()
    os.makedirs(d + '/tr')
    open(d + '/tr/Q13_01.lines.txt', 'w', encoding='utf-8').write(src)
    e = dict({k: None for k in ('EXAM_YEAR', 'EXAM_SESSION', 'AUTO_BREAK', 'BRK_C', 'BRK_LAST')}, STYLE='kice-math', DUMP_LINES=d + '/l.json', **env)
    kicetest.typeset(d + '/o.pdf', d + '/tr', **e)
    try:
        out = [x[5] for x in json.load(open(d + '/l.json', encoding='utf-8')) if x[0] == 'line']
    except Exception as ex:
        out = ['ERR ' + str(ex)]
    shutil.rmtree(d)
    return out


q13 = open(CASES + '/Q13_01.lines.txt', encoding='utf-8').read()
for env in [dict(AUTO_BREAK='2'), dict(AUTO_BREAK='2', EXAM_YEAR='2026')]:
    L = render(q13, **env)
    i = next((j for j, t in enumerate(L) if t.startswith('를 만족시킨다')), None)
    check(f'Q13 last word kept {env}', i is not None and L[i].endswith('고른 것은?') and L[i + 1] == '[4점]', L[i:i + 2] if i is not None else L[:4])
# a word far over still goes down with the mark (the allowance is for a small squeeze only)
far = q13.replace('있는 대로 고른 것은?', '있는 대로 모두 고른 것은?')
L = render(far, AUTO_BREAK='2')
check('word far over goes down', any(t == '것은? [4점]' for t in L), [t for t in L if '점]' in t])
# KICE-file runs (no AUTO_BREAK=2): the allowance is BRK_C
src = "import json; from kice.layout import typeset as T; print(json.dumps([T.BRK_C, T.BRK_LAST]))"
for env, want in [({}, [2.5, 2.5]), (dict(AUTO_BREAK='1'), [2.5, 2.5]), (dict(AUTO_BREAK='2'), [0.0, 5.0]),
                  (dict(AUTO_BREAK='2', EXAM_YEAR='2026'), [0.5, 5.0]), (dict(AUTO_BREAK='2', EXAM_YEAR='2024'), [2.5, 2.5]),
                  (dict(AUTO_BREAK='2', EXAM_YEAR='2023'), [2.5, 7.0])]:
    e = dict({k: None for k in ('EXAM_YEAR', 'EXAM_SESSION', 'AUTO_BREAK', 'BRK_C', 'BRK_LAST')}, STYLE='kice-math', **env)
    r = kicetest.run(['-c', src], **e)
    g = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else r.stderr[-200:]
    check(f'BRK_LAST {env}', g == want, f'{g} want {want}')
for x in fails:
    print('FAIL', x)
print(f'{len(done) - len(fails)} of {len(done)} passed' if fails else 'all passed')
sys.exit(1 if fails else 0)
