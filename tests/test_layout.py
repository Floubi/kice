"""Layout rules: fraction numerator box, lim in a frame,
figure gaps by era, the generated-text break allowance, overline gaps, 2027 6월 fraction-end gap, 국어 AUTO_BREAK.
Each check imports the engine in a subprocess with its EXAM_YEAR / EXAM_SESSION / AUTO_BREAK (module constants).
Run: python tests/test_layout.py   (prints 'all passed' at the end)"""
import json, sys
import kicetest
fails, done = [], []


def probe(code, **env):
    e = dict({k: None for k in ('EXAM_YEAR', 'EXAM_SESSION', 'AUTO_BREAK', 'BRK_C')}, **dict(dict(STYLE='kice-math'), **env))
    src = "import json\nfrom kice.layout import typeset as T\nfrom kice.eq import eqtype as E\n" + code
    r = kicetest.run(['-c', src], **e)
    if r.returncode:
        return 'ERR ' + r.stderr.strip().splitlines()[-1]
    return json.loads(r.stdout.strip().splitlines()[-1])


def check(name, ok, detail=''):
    done.append(name)
    if not ok:
        fails.append(f'{name}: {detail}')


# 1. a plain fraction's object ascent: numerator glyph top + 0.04 em more (inline 79 / display 40 / choices 275 pairs)
a = probe("print(json.dumps([T.eq_obj(r'\\frac{1}{3}', 11.5)[0], T.eq_obj('3', 11.5)[0],"
          " T.eq_obj(r'\\lim_{x\\to 0}\\frac{f(x)}{x}', 11.5)[0]]))")
b = probe("print(json.dumps([T.eq_obj(r'\\frac{1}{3}', 11.5)[0], T.eq_obj('3', 11.5)[0],"
          " T.eq_obj(r'\\lim_{x\\to 0}\\frac{f(x)}{x}', 11.5)[0]]))", FRAC_NUM_AL='0')
check('frac numerator box +0.04 em', isinstance(a, list) and isinstance(b, list) and abs(a[0] - b[0] - 0.04 * 11.04) < 0.02,
      f'{a} vs FRAC_NUM_AL=0 {b}')
check('lim + fraction keeps its box', isinstance(a, list) and isinstance(b, list) and abs(a[2] - b[2]) < 1e-6, f'{a} {b}')

# 2. a lim in a condition frame reaches less high (2022 수능 22 (가): 0.836 em instead of 0.857)
c = probe("s = r'\\lim_{t\\to a+}g(t)\\le 2'; print(json.dumps([T.eq_obj(s, 11.5)[0], T.eq_obj(s, 11.5, True)[0]]))",
          EXAM_YEAR='2022')
check('frame lim ascent lower', isinstance(c, list) and abs((c[0] - c[1]) - (0.857 - 0.836) * 13.2) < 0.05, str(c))

# 3. question figure gaps by era: (top after text, top after a number line, bottom -> text, bottom -> choices) shifts
want = {('2022', '수능'): [-3.3, -2.9, -2.2, -1.6], ('2023', '수능'): [-3.3, -2.9, -2.2, -1.6],
        ('2024', '6월'): [0.0, 0.0, 0.15, 0.15], ('2026', '9월'): [0.0, 0.0, 0.77, 1.66], ('2027', '6월'): [0.0, 0.0, 0.77, 1.66],
        ('2027', '9월'): [-1.07, 0.0, 0.08, 0.7], (None, None): [-1.07, 0.0, 0.08, 0.7]}
for (y, s), w in want.items():
    env = {k: v for k, v in (('EXAM_YEAR', y), ('EXAM_SESSION', s)) if v}
    g = probe("print(json.dumps([T.FIG_DT, T.FIG_DTN, T.FIG_DB, T.FIG_DBC]))", **env)
    check(f'figure gaps {y} {s}', g == w, f'{g} want {w}')

# 4. break allowance: generated text (AUTO_BREAK=2) 0 for the default 2027, 0.5 for 2026, 2.5 up to 2025 and for KICE files
for env, w in [(dict(AUTO_BREAK='2'), 0.0), (dict(AUTO_BREAK='2', EXAM_YEAR='2026'), 0.5),
               (dict(AUTO_BREAK='2', EXAM_YEAR='2024'), 2.5), (dict(EXAM_YEAR='2027'), 2.5), (dict(AUTO_BREAK='1'), 2.5)]:
    g = probe("print(json.dumps(T.BRK_C))", **env)
    check(f'BRK_C {env}', g == w, f'{g} want {w}')

# 5. overline: '=' before a segment wide (+0.125 em) in 2027 only; a formula opening with one +0.048 em; the '(' gap in P(\overline{X}) by year
code = ("def x0(s): b = E.layout(s, 11.04); return min(g[1] for g in b.glyphs if g[0] in (0x41, 0xE0E5, 0xE017))\n"
        "def step(s, c): b = E.layout(s, 11.04); xs = sorted(g[1] for g in b.glyphs if g[0] == c); return xs[-1]\n"
        "print(json.dumps([step(r'x=\\overline{AB}', 0x41), x0(r'\\overline{AB}'), step(r'P(\\overline{X})', 0xE017)]))")
o27, o26, o24 = probe(code), probe(code, EXAM_YEAR='2026'), probe(code, EXAM_YEAR='2024')
check('= before segment wide in 2027', isinstance(o27, list) and isinstance(o26, list) and abs((o27[0] - o26[0]) - 0.125 * 11.04) < 0.01,
      f'{o27} {o26}')
check('formula opening with an overline', isinstance(o26, list) and abs(o26[1] - 0.048 * 11.04) < 0.01, str(o26))
check('P( before a mean: 2024 vs 2026', isinstance(o24, list) and isinstance(o26, list) and abs((o24[2] - o26[2]) - (0.167 - 0.045) * 11.04) < 0.01,
      f'{o24} {o26}')

# 6. a formula ending in a fraction before Hangul: 2027 6월 1.57 tighter, 2027 9월 / default as before
f6 = probe("print(json.dumps(T.EQ_RGAP['frac']))", EXAM_YEAR='2027', EXAM_SESSION='6월')
f9 = probe("print(json.dumps(T.EQ_RGAP['frac']))")
check('fraction end gap 2027 6월', isinstance(f6, float) and abs(f6 - 1.21) < 1e-6 and f9 == 2.78, f'{f6} {f9}')

# 7. 국어 AUTO_BREAK: the word straddling the fill point F is pulled up (one syllable past F, a period not counted),
# sent down (one syllable before F) or broken at F; only a one-line paragraph is marked for breaking, 'a/b|' gives
# the indent of the lines made from it
cs = "[[c, 0, False, False] for c in s]"
k7 = probe("import os, tempfile\ns = '가나 다라마바 사아'\nc = " + cs + "\n"
           "r = [T.kor_settle(c, 0, 6), T.kor_settle(c, 0, 4), T.kor_settle(c, 0, 5)]\n"
           "s = '가나 다라마. 사아'\nc = " + cs + "\nr.append(T.kor_settle(c, 0, 5))\n"
           "f = tempfile.NamedTemporaryFile('w', suffix='.lines.txt', delete=False, encoding='utf-8')\n"
           "f.write('PASSAGE:\\n1/2|가나 다라¶\\n0|마바\\n0|사아¶\\nQUESTION:\\n'); f.close()\n"
           "d = T.parse(f.name); os.unlink(f.name)\n"
           "r.append([[getattr(x, 'kb', False), getattr(x, 'cind', None)] for x in d['PASSAGE'] if isinstance(x, T.Line)])\n"
           "print(json.dumps(r))", STYLE='kice-kor', AUTO_BREAK='2')
check('국어 break: pull, push, mid, a/b indent, one-line paragraphs only',
      k7 == [7, 2, 5, 7, [[True, 2.0], [False, None], [False, None]]], str(k7))

# 8. 국어 AUTO_BREAK in a passage with an [A] bracket: the range over source paragraph 2 covers every line made from it
k8 = probe("import os, tempfile\nw, v = ' '.join(['가나다라'] * 40), ' '.join(['마바사아'] * 40)\n"
           "f = tempfile.NamedTemporaryFile('w', suffix='.lines.txt', delete=False, encoding='utf-8')\n"
           "f.write('PASSAGE:\\n0|' + w + '¶\\n0|' + v + '¶\\n0|끝.¶\\nQUESTION:\\nBRACKETS:\\n[A]: 2-2\\n'); f.close()\n"
           "d = T.parse(f.name); os.unlink(f.name)\n"
           "out, br = T.kor_break_passage(d['PASSAGE'], d['BRACKETS'])\n"
           "n = [sum(1 for x in out if x.src == d['PASSAGE'][i].src) for i in range(3)]\n"
           "print(json.dumps([len(out), n, br]))", STYLE='kice-kor', AUTO_BREAK='2')
check('국어 break: [A] bracket renumbered', isinstance(k8, list) and k8[1][0] >= 2 and k8[1][1] >= 2 and
      k8[0] == sum(k8[1]) and k8[2] == [['[A]', k8[1][0], k8[1][0] + k8[1][1] - 1]], str(k8))

# 9. 국어 pull-back: a 4-syllable word overflowing 5pt is pulled (limit -6 + 3.75 * 4 = 9pt), one overflowing 12pt is not
k9 = probe("c = [(ch, 0, False, False) for ch in '가나 다라마바 사']\nt = T.Line(0, '', True, 'L', T.SIZE); t.cells = c[:7]\n"
           "w = t.natural()\nprint(json.dumps([T.kor_pull(c, 0, 4, 2, w - 5, T.SIZE), T.kor_pull(c, 0, 4, 2, w - 12, T.SIZE)]))",
           STYLE='kice-kor', AUTO_BREAK='2')
check('국어 break: pull-back by word length', k9 == [7, 2], str(k9))

for x in fails:
    print('FAIL', x)
print(f'{len(done) - len(fails)} of {len(done)} passed' if fails else 'all passed')
sys.exit(1 if fails else 0)
