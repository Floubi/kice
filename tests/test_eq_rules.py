"""Formula engine rules (kice.eq.eqtype): arc, circled, boxed, unknown commands and edge cases; the numbers sit
in eqtype.py next to the code. Run: python tests/test_eq_rules.py   (prints 'all passed (...)' after each group)"""
import os, sys
import kicetest  # noqa: F401  (src/ on sys.path)
fails = []
def check(name, got, want):
    if got != want: fails.append(f'{name}: got {got!r}, want {want!r}')
# eqtype: arc, circled, boxed, unknown commands (numbers in eqtype.py next to the code)
from kice.eq import eqtype as EQ
_b = EQ.layout(r'\overset{\frown}{\mathrm{AB}}', 11.04)
_arc = [g for g in _b.glyphs if g[0] == 0x2322]
check('arc: one arc glyph over AB', (len(_arc), sorted(g[0] for g in _b.glyphs if g[0] != 0x2322)), (1, [0x41, 0x42]))
check('arc: above the capitals (ink bottom > cap top)', _arc and -_arc[0][2] + 0.130 * _arc[0][3] * _arc[0][4] > 0.733 * 11.04, True)
check('arc: centred on AB', _arc and abs(_arc[0][1] + 0.5 * _arc[0][3] * _arc[0][5] - _b.w / 2) < 0.05, True)
check('arc aliases', [g[0] for g in EQ.layout(r'\overarc{AB}', 11.04).glyphs].count(0x2322), 1)
_c = EQ.layout(r'\textcircled{1}', 11.04)
check('circled 1: one glyph U+2460', [g[0] for g in _c.glyphs], [0x2460])
check('circled ㄱ / 가 / a', [EQ.layout(r'\textcircled{%s}' % t, 11.04).glyphs[0][0] for t in ('ㄱ', '가', 'a', '12')], [0x3260, 0x326E, 0x24D0, 0x246B])
check('circled glyph font has it', EQ.font_of(0x2460) in ('hs', 'mj'), True)
_x = EQ.layout(r'\boxed{2}', 11.04)
check('boxed 2: digit kept', [g[0] for g in _x.glyphs], [0xE035])
check('boxed 2: four rules around it', len(_x.rules), 4)
_xs = min((r[0] for r in _x.rules), default=0); _xe = max((r[0] + r[2] for r in _x.rules), default=0)
check('boxed 2: digit inside, KICE pad 0.56 em', (_xs < _x.glyphs[0][1] - 0.5 * 11.04, _xe > _x.glyphs[0][1] + 0.5 * 11.04 + 0.5 * 11.04), (True, True))
check('boxed: top edge at the paper\'s measured height above the baseline', abs(min((r[1] for r in _x.rules), default=0) + (EQ.BOXED_GEOM[1] + 0.0327 / 2) * 11.04) < 0.05, True)
# blank boxes measured on 32 KICE boxes in 7 papers; a label inside \boxed is not padded again as a bare blank
_b = EQ.layout(r'\boxed{(가)}', 11.19); _w = _b.rules[0][2] - 0.0327 * 11.19
check('boxed (가): width = label + 2 x paper padding (KICE 2026 30.2 pt, 2022 31.2, 2027-9 31.6)', abs(_w - (EQ._layout_noblank('(가)', 11.19).w + 2 * EQ.BOXED_GEOM[0] * 11.19)) < 0.05, True)
check('boxed (가): no double padding (under 34 pt)', _w < 34.0, True)
check('unknown: none in a plain formula', EQ.unknown_commands(r'\frac{1}{2}+\sqrt{x}\overline{AB}'), [])
check('unknown: three known constructs', EQ.unknown_commands(r'\overset{\frown}{\mathrm{AB}}+\textcircled{1}+\boxed{2}'), [])
check('unknown: reported', EQ.unknown_commands(r'\foo{x}+\frac{\bar{y}}{\qux}+\foo'), ['foo', 'qux'])
check('unknown: \\textbf reported', EQ.unknown_commands(r'\textbf{A}'), ['textbf'])
check('unknown: overset of another mark', EQ.unknown_commands(r'\overset{\triangle}{AB}'), ['overset'])
check('unknown: layout unchanged', [g[0] for g in EQ.layout(r'x+\foo y', 11.04).glyphs], [g[0] for g in EQ.layout(r'x+ y', 11.04).glyphs])
def _eqm(src):
    g = EQ.layout(src, 11.04).glyphs; e = [x for x in g if x[0] == 0xE047][0]; m = [x for x in g if x[0] == 0xE046][0]
    return round((m[1] - e[1]) / 11.04 - EQ.ADV[0xE047], 3)
if EQ.OPS_WIDE:
    check("'= -' wide by default (2027: 12 of 12)", _eqm('y=-1'), 0.305)
    _y = EQ.EXAM_YEAR_N; EQ.EXAM_YEAR_N = 2026
    check("'= -' narrow for 2026 papers (8 of 8)", _eqm('y=-1'), 0.18)
    EQ.EXAM_YEAR_N = _y
print('FAIL\n' + '\n'.join(fails) if fails else 'all passed (eqtype arc circled boxed)')
# eqtype edge cases A1~A16: each input either draws as KICE would or is reported by unknown_commands
_L = lambda s: EQ.layout(s, 11.04)
_codes = lambda s: [g[0] for g in _L(s).glyphs]
_U = EQ.unknown_commands
check('A1 unbalanced brace reported', '!parse-error' in _U(r'\frac{1}{2'), True)
check('A3 trailing backslash no crash, reported', (_U('x+\\'), _codes('x+\\')[:2]), (['\\'], [0xE0FC, 0xE048]))
_s = EQ.STRICT[0]; EQ.STRICT[0] = True
try:
    EQ.layout(r'x+\foo', 11.04); _r = 'no raise'
except EQ.EqStrictError:
    _r = 'raised'
EQ.STRICT[0] = _s
check('A2 STRICT raises past the fallbacks', _r, 'raised')
check('A4 \\left ( with a space: one pair, stretched', [c for c in _codes(r'\left ( \frac{a}{b} \right )') if c in (0xE044, 0xE045)], [0xE044, 0xE045])
check('A4 \\left\\lfloor: floor glyphs, no letters', _codes(r'\left\lfloor x \right\rfloor'), [0x230A, 0xE0FC, 0x230B])
check('A4 \\rightarrow inside \\left..\\right', _codes(r'\left( a \rightarrow b \right)'), [0xE044, 0xE0E5, 0x2192, 0xE0E6, 0xE045])
check('A4 \\leftarrow is an arrow', _codes(r'a\leftarrow b'), [0xE0E5, 0x2190, 0xE0E6])
check('A5 Unicode minus = ASCII minus', _codes('x−1'), _codes('x-1'))
check('A5 π α θ ≠ ± ∠ -> commands', [_codes(a) == _codes(b) for a, b in (('2π', r'2\pi'), ('α+θ', r'\alpha+\theta'), ('a≠b', r'a\ne b'), ('a±b', r'a\pm b'), ('∠A', r'\angle A'))], [True] * 5)
check('A5 tab / newline / ~ are spaces', (0x9 in _codes('a\tb'), 0xA in _codes('a\nb'), 0x7E in _codes('a~b')), (False, False, False))
check('A5 other Unicode reported', 'U+2605 ★' in _U('a★b'), True)
check('A6 italic j / o reported', (_U('a_j'), _U('o')), (['no italic j'], ['no italic o']))
check("A7 f^{\\prime} = f'", _L(r"f^{\prime}(x)").glyphs, _L("f'(x)").glyphs)
_dp = [g for g in _L("f''(x)").glyphs if g[0] in (0x2032, 0x2033)]
check("A7 f'' one U+2033, '(' 0.410 em after it (KICE 2026_9 p15)", (len(_dp), _dp[0][0], round((_codes("f''(x)").index(0xE044) and [g for g in _L("f''(x)").glyphs if g[0] == 0xE044][0][1] - _dp[0][1]) / 11.04, 3)), (1, 0x2033, 0.41))
check('A7 U+2033 has a glyph', EQ.unknown_commands("f''(x)"), [])
_bb = [g for g in _L(r'|\frac{a}{b}|').glyphs if g[0] == 0xE101]
check('A8 bars round a fraction grow like brackets (y-scale > 2)', [round(g[4], 2) > 2 for g in _bb], [True, True])
check('A8 flat bars unchanged', _L('|x|+|y|').glyphs, _L(r'|x|+|y|').glyphs)
# the bars pair up round 'a_{k}' (not round '=6+\sum'): bracket size with a subscript inside, KICE Tm y 13.5 / 11.04
# for all 4 bars of this formula (2023_6월; mathtune/tmbar.py); a sum inside would stretch them over 2
check('A8 sequential bars: second bar not an opener', [round(g[4], 2) for g in _L(r'\sum_{k=1}^{6} |a_{k}|=6+\sum_{k=1}^{6} |a_{2k}|').glyphs if g[0] == 0xE101], [1.22] * 4)
_sp = [g for g in _L(r'\left(\frac{1}{2}\right)^{n}').glyphs if g[0] == 0xE0F2][0]
check('A9 script after (fraction) 1.10 em up (KICE 1.102~1.107)', round(-_sp[2] / 11.04, 2) in (1.10, 1.11), True)
_sp = [g for g in _L(r'(x+1)^{2}').glyphs if g[3] < 9][0]
check('A9 script after a plain bracket stays 0.44 em', round(-_sp[2] / 11.04, 3), 0.44)
_sp = [g for g in _L(r'\overline{BD}^{2}').glyphs if g[3] < 9][0]
check('A9 script after an overline 0.646 em up (KICE 2024_9 p7)', round(-_sp[2] / 11.04, 3), 0.646)
_g = _L(r'\sqrt{y}=x').glyphs; _e = [g for g in _g if g[0] == 0xE047][0]; _y = [g for g in _g if g[0] == 0xE0FD][0]
check('A10 = after a radical 0.241 em further (KICE 0.402 after the body)', round((_e[1] - _y[1]) / 11.04 - EQ.ADV[0xE0FD] - 0.161, 3), 0.241)
check('A10 letter after a flat radical unchanged', round(([g for g in _L(r'\sqrt{3}x').glyphs if g[0] == 0xE0FC][0][1] - [g for g in _L(r'\sqrt{3}x').glyphs if g[0] == 0xE036][0][1]) / 11.04, 3), 0.661)
_b = _L(r'\frac{1}{1+\frac{1}{x}}'); _bar = min(_b.rules, key=lambda r: r[1])
_inner_num = [g for g in _b.glyphs if g[0] == 0xE034][2]      # outer numerator, denominator's 1, inner numerator
check('A11 nested fraction: inner numerator ink below the outer bar', _inner_num[2] - 0.75 * 11.04 > _bar[1] + _bar[3], True)
_b = _L(r'\frac{\overline{AC}}{\overline{AB}}'); _r = sorted(_b.rules, key=lambda r: r[1])
check('A11 overline under a fraction bar clears it by > 0.1 em', _r[2][1] - (_r[1][1] + _r[1][3]) > 0.1 * 11.04 if len(_r) == 3 else None, True)
check('A12 bare (가) padded like (\\text{가})', _L('l=(가)\\times k').glyphs == _L('l=(\\text{가})\\times k').glyphs, True)
check('A13 prescript reported', _U(r'{}_{n}C_{r}'), ['prescript {}_'])
check('A14 \\sin^{2}A, \\sin 2A, \\sin(A+B): A as in \\sin A', [0xE000 in _codes(s) for s in (r'\sin^{2}A', r'\sin 2A', r'\sin(A+B)', r'\sin A')], [True] * 4)
check('A15 \\textbf{abc}: text abc, reported', ([chr(c) for c in _codes(r'\textbf{abc}')], _U(r'\textbf{abc}')), (['a', 'b', 'c'], ['textbf']))
check('A15 \\textrm{cm} = \\text{cm}', (_codes(r'\textrm{cm}') == _codes(r'\text{cm}'), _U(r'\textrm{cm}')), (True, []))
check('A15 \\not\\subset negated', _codes(r'A\not\subset B')[1], 0x2284)
check('A15 aligned reported by name, not drawn as letters', (_U(r'\begin{aligned}x&=1\end{aligned}')[:1], 0xE0E5 in _codes(r'\begin{aligned}x\end{aligned}')), (['begin{aligned}'], False))
check('A15 \\exp drawn upright, reported', (_codes(r'\exp x')[:3], _U(r'\exp x')), ([0x65, 0x78, 0x70], ['exp']))
check('A16 lim 0^{+} inline like KICE 0+', _L(r'\lim_{x\to 0^{+}}f(x)').glyphs, _L(r'\lim_{x\to 0+}f(x)').glyphs)
check('A16 60^{\\circ}: degree sign at base size', [(g[0], g[3]) for g in _L(r'60^{\circ}').glyphs][-1], (0xB0, 11.04))
check('A16 cases \\\\[4pt] dropped, 3rd cell reported', (_codes(r'\begin{cases}a&b\\[4pt]c&d\end{cases}') == _codes(r'\begin{cases}a&b\\c&d\end{cases}'), _U(r'\begin{cases}a&b&e\\c&d\end{cases}')), (True, ['cases: 3+ columns']))
check('A16 x^\\frac12 = x^{\\frac{1}{2}}', _L(r'x^\frac12').glyphs, _L(r'x^{\frac{1}{2}}').glyphs)
check('A16 missing glyph reported', 'no glyph U+1F600' in _U('a😀'), True)
_g = _L(r'2\overline{AB}').glyphs
check('A16 digit before \\overline: step 0.646 em (KICE 4 of 6)', round((_g[1][1] - _g[0][1]) / 11.04, 3), 0.646)
print('FAIL\n' + '\n'.join(fails) if fails else 'all passed (eqtype edge cases)')
sys.exit(1 if fails else 0)
