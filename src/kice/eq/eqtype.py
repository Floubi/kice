"""eqtype: lay out a math formula the way KICE's papers do (Hancom equation editor, font HyhwpEQ).

Every number here was measured on the text layer of the 2022~2027 KICE math papers (data/eq/layout.json and the
tables below): glyph code points, sizes and origins are exact there, so this reproduces the papers' formulas glyph
for glyph instead of imitating them with a TeX font. The font is Hancom's HYHWPEQ.TTF, which you supply (FONTS.md).

    layout(src, size) -> Box(glyphs=[(code, x, y, size, sy, sx)], rules=[(x, y, w, h)], w, asc, desc)   (pt, y down)
src is a small LaTeX subset: letters, digits, + - = < > , . ( ) [ ] | ^{} _{} \\frac{}{} \\sqrt{} \\overline{}
\\ln \\log \\sin \\cos \\tan \\lim \\pi \\alpha.. \\infty \\to \\le \\ge \\times \\cdot \\angle \\perp \\circ,
\\overset{\\frown}{AB} (arc), \\textcircled{1}, \\boxed{..}. unknown_commands(src) lists what it cannot draw."""
import json, os, re, unicodedata
from kice import config   # every environment switch is listed in kice/config.py

from kice import paths, fonts
# formula glyphs: Hancom's equation font. KICE's PDFs embed subsets of it; every code they use is in the font Hancom
# Office installs (HYHWPEQ.TTF), with the same advances and outlines
FONT = fonts.path('eq')
TEXTFONT = fonts.path('sm')
_G = json.load(open(paths.data('eq', 'glyphs.json'), encoding='utf-8'))
EQSET = {int(k, 16) for k in _G}
LMFONT = fonts.path('lm')
# KICE sets the prime in its text font HaansoftBatang (U+2032, all 226 primes of the 17 papers' text layers; advance 2.99 = 0.27 em,
# ink 0.54~0.83 em up): the LM prime was lower and wider; the double prime is HaansoftBatang U+2033 (f″(π), 2026_9월 p15)
HBFONT = fonts.path('r')
HB_CODES = {0x2032, 0x2033}
# circled labels (① ⓐ Ⓐ ㉠ ㉮): KICE sets them in its text faces, digits in 한양신명조 (658 choice labels ①~⑤, 17 papers),
# Hangul in 명조 (㉠ ㉡, 2026 수능; typeset.glyph_style takes the same faces). 신명 중명조 (kmj) has none of them
CIRCFONT = {'hs': fonts.path('hs'), 'mj': fonts.path('mj')}
CIRC_CODES = set(range(0x2460, 0x2474)) | set(range(0x24B6, 0x24EA)) | set(range(0x3260, 0x327C))
_FB = {}


def font_of(u):
    """which font draws code u: KICE's equation font, the Hangul text font (Hangul, CJK), KICE's text faces for
    circled labels, else Latin Modern Math (symbols the measured glyph table lacks: in, subset, pm, therefore ...)"""
    if u in EQSET: return 'eq'
    if u in HB_CODES and os.path.exists(HBFONT): return 'hb'
    if u in CIRC_CODES:
        k = 'hs' if u <= 0x2473 else 'mj'          # 명조 lacks ⑩~⑳, 한양신명조 lacks Ⓐ~Ⓩ
        if os.path.exists(CIRCFONT[k]): return k
    if 0xAC00 <= u <= 0xD7A3 or 0x1100 <= u <= 0x11FF or 0x3130 <= u <= 0x318F or 0x2460 <= u <= 0x24FF or 0x3000 <= u <= 0x9FFF:
        return 'kmj'
    return 'lm'


class _Adv(dict):
    def __missing__(self, u):
        import pymupdf
        f = font_of(u)
        if f in ('kmj', 'hs', 'mj'):
            v = 1.0
        elif f == 'hb':
            if 'hb' not in _FB: _FB['hb'] = pymupdf.Font(fontfile=HBFONT)
            v = _FB['hb'].text_length(chr(u), 1.0) or 0.27
        else:
            if 'lm' not in _FB: _FB['lm'] = pymupdf.Font(fontfile=LMFONT)
            v = _FB['lm'].text_length(chr(u), 1.0) or 0.5
        self[u] = v
        return v

    def get(self, k, d=None):
        return self[k]


ADV = _Adv({int(k, 16): v['adv'] / 1024 for k, v in _G.items()})
_GOK = {}


def _glyph_check(u):
    """report a code whose font has no glyph (it was drawn as nothing, its width guessed). KICE-font
    private-use codes outside the measured set are not reported: only the converter copies them (one KICE line,
    2023_수능 Q09, E100 E102~E105); line files written by people never contain them"""
    if u in EQSET or 0xE000 <= u <= 0xF8FF or u == 0x20: return
    ok = _GOK.get(u)
    if ok is None:
        import pymupdf
        f = font_of(u)
        path = {'kmj': TEXTFONT, 'lm': LMFONT, 'hb': HBFONT, **CIRCFONT}.get(f)
        if path not in _FB: _FB[path] = pymupdf.Font(fontfile=path)
        ok = _GOK[u] = bool(_FB[path].has_glyph(u))
    if not ok: _unk('no glyph U+%04X' % u)
LAY = json.load(open(paths.data('eq', 'layout.json'), encoding='utf-8'))

ITALIC = {**{c: 0xE0E5 + i for i, c in enumerate('abcdefghi')}, 'k': 0xE0EF, 'l': 0xE0F0, 'm': 0xE0F1, 'n': 0xE0F2,
          'p': 0xE0F4, 'q': 0xE0F5, 'r': 0xE0F6, 's': 0xE0F7, 't': 0xE0F8, 'u': 0xE0F9, 'v': 0xE0FA, 'w': 0xE0FB,
          'x': 0xE0FC, 'y': 0xE0FD, 'z': 0xE0FE}
# KICE has two capital sets (4,754 capitals, 17 math papers): ASCII 'A' (thin) for point names, 82% of all,
# and E000+ (heavier) for variables: X Y Z S T, M, curves/figures with an index (C_1, R_n), probability events
# inside P( ), functions F(x). The rule below (cap_code) matches KICE on 92%; the rest are author choices.
CAPS = {c: 0xE000 + i for i, c in enumerate('ABCDEFGHIJKLMNOPQRSTUVWXYZ') if 0xE000 + i in ADV}
CAP_VAR = set('XYZSTM')
_CTX = {'event': 0, 'point': 0, 'vset': '', 'pset': ''}
DIGIT = {c: 0xE034 + i for i, c in enumerate('1234567890')}
SYM = {'-': 0xE046, '=': 0xE047, '+': 0xE048, ',': 0xE052, '.': 0xE053, '/': 0xE054, '<': 0xE055, '>': 0xE056,
       '(': 0xE044, ')': 0xE045, '[': 0xE049, ']': 0xE04A, '{': 0xE04B, '}': 0xE04C, '|': 0xE101, ':': 0xE04F,   # bar: E101 (KICE 348 of 358)
       '*': 0xE043, "'": 0x2032}
CMD = {'pi': 0xE0AC, 'alpha': 0xE09D, 'beta': 0xE09E, 'gamma': 0xE09F, 'delta': 0xE0A0, 'theta': 0xE0A4,
       'lambda': 0xE0A7, 'mu': 0xE0A8, 'rho': 0xE0AD, 'sigma': 0xE0AE, 'phi': 0xE0B1, 'omega': 0xE0B4,
       'Delta': 0xE088, 'Omega': 0xE09C, 'infty': 0x221E, 'to': 0x2192, 'rightarrow': 0x2192, 'le': 0x2264,
       'leq': 0x2264, 'ge': 0x2265, 'geq': 0x2265, 'ne': 0x2260, 'neq': 0x2260, 'times': 0xD7, 'cdot': 0x22C5,
       'angle': 0x2220, 'perp': 0x22A5, 'circ': 0x2218, 'cup': 0x222A, 'cap': 0x2229, 'sim': 0x223C,
       'int': 0xE05B, 'sum': 0xE067, 'ell': 0xE0BB, 'equiv': 0x2261, 'cdots': 0x22EF,
       'in': 0x2208, 'notin': 0x2209, 'ni': 0x220B, 'subset': 0x2282, 'supset': 0x2283, 'subseteq': 0x2286,
       'supseteq': 0x2287, 'not\\subset': 0x2284, 'emptyset': 0x2205, 'varnothing': 0x2205, 'pm': 0xB1, 'mp': 0x2213,
       'div': 0xF7, 'therefore': 0x2234, 'because': 0x2235, 'Rightarrow': 0x21D2, 'Leftarrow': 0x21D0,
       'Leftrightarrow': 0x21D4, 'iff': 0x21D4, 'Longrightarrow': 0x27F9, 'leftarrow': 0x2190, 'leftrightarrow': 0x2194,
       'longrightarrow': 0x27F6, 'triangle': 0x25B3, 'parallel': 0x2225, 'cong': 0x2245, 'square': 0x25A1,
       'bigcirc': 0x25CB, 'odot': 0x2299, 'star': 0x22C6, 'bullet': 0x2219, 'vdots': 0x22EE, 'ldots': 0x2026,
       'dots': 0x2026, 'leqq': 0x2266, 'geqq': 0x2267, 'approx': 0x2248, 'propto': 0x221D, 'forall': 0x2200,
       'exists': 0x2203, 'mid': 0xE101, 'Sigma': 0x3A3, 'Pi': 0x3A0, 'Gamma': 0x393, 'Theta': 0x398, 'Lambda': 0x39B,
       'Phi': 0xE099, 'epsilon': 0xE10E, 'varepsilon': 0xE10E, 'nu': 0x3BD, 'tau': 0x3C4, 'eta': 0x3B7, 'xi': 0x3BE,
       'zeta': 0x3B6, 'kappa': 0x3BA, 'psi': 0x3C8, 'chi': 0xE0B2, 'varphi': 0xE0B1, 'vartheta': 0xE0A4,
       'neq': 0x2260, 'geq': 0x2265, 'leq': 0x2264, 'heartsuit': 0x2661, 'downarrow': 0x2193, 'uparrow': 0x2191,
       'lfloor': 0x230A, 'rfloor': 0x230B, 'lceil': 0x2308, 'rceil': 0x2309, 'langle': 0x27E8, 'rangle': 0x27E9,
       'cdotp': 0x22C5, 'ast': 0xE043, 'colon': 0xE04F, 'deg': 0xB0}
FUNCS = ('lim', 'log', 'ln', 'sin', 'cos', 'tan', 'sec', 'csc', 'cot', 'max', 'min')
OPNAMES = ('exp', 'arcsin', 'arccos', 'arctan', 'sinh', 'cosh', 'tanh', 'coth', 'det', 'gcd', 'lcm', 'arg', 'dim',
           'ker', 'Pr', 'sup', 'inf', 'limsup', 'liminf', 'lg', 'sgn')
# pairs2.json: per-pair gap = the MODE over 45k measured KICE formulas (Hancom's gaps are discrete, other values
# are author-typed spaces), falling back to the first table (pairs.json, medians within one text span)
PAIRS = json.load(open(paths.data('eq', 'pairs2.json'), encoding='utf-8'))
# upright capitals F G P Q R sit 0.065 em above the digit baseline like A B C (the table had F G P at half that,
# Q R missing). KICE base-size glyphs vs the median digit/italic baseline of their formula, 2022~2025 (tune):
# F 37/37, G 2/2, P 111/120, Q 37/39, R 3/3 at -0.065 +-0.003; 2026~2027 the same (mathtune/capdy). The prime
# after any capital stays 0.73 pt under the capital's origin (KICE 84 of 84), i.e. on the baseline (prime code).
PAIRS['dy'].update({f'{ord(c):04X}': -0.066 for c in 'FGPQR'})
# corrections from the measured KICE formulas (structure-equal formulas; KICE step = origin to origin):
#   'n,t' 0.616 was a bad mode ('\sin t' 1.157 em vs KICE 0.668, 3 of 3) -> the fn,it class gap 0.127
#   'a\cos' no pair (cpair it,fn 0.214) -> as 'a\sin' 0.075 (KICE step 0.598, 4 of 4)
#   ')\cdot' close,bin 0.2 -> -0.052 (KICE step 0.337, 8 of 8); '\cdot(' bin,open 0.13 -> -0.049 (0.951, 7 of 7)
#   modes that were author spaces: 'a=' 0.37 -> 0.156 (KICE steps 0.685~0.728, 8), 'b=' 0.395 -> 0.223 (0.614~0.739,
#   11), '<2' 0.305 -> 0.183 (1.022~1.027, 5 of 6), 'p-' 0.405 -> 0.225 (3), '4-' 0.265 -> 0.117 (0.614~0.723, 4)
PAIRS['pair'].update({'006E,E0F8': 0.127, 'E0E5,0063': 0.075, 'E045,22C5': -0.052, '22C5,E044': -0.049,
                      'E0E5,E047': 0.156, 'E0E6,E047': 0.223, 'E055,E035': 0.183, 'E0F4,E046': 0.225,
                      'E037,E046': 0.117})
# narrow bases for the wide convention (OPS_WIDE below adds 0.125): table modes that were wide-formula values or bad
# modes, set to KICE's median in narrow formulas (n = narrow formulas), or
# mode - 0.125 where KICE has under 2 narrow ones: '1+' 0.240 -> 0.114 (12), 'p+' 0.235 -> 0.111 (27), 'e+' 0.275
# -> 0.149 (10), 'b+' 0.24 -> 0.12 (5), '3+' '6+' -> 0.114 (3, 3), 'n+' 0.15 -> 0.08 (3), 'π-' 0.225 -> 0.112 (2),
# '>-' '<-' 0.305 -> 0.181 / 0.184 (4, 2), '=A' '=B' '=C' '=D' '=F' '=Q' '<A' '<P' 0.16 -> 0.229 (KICE 0.226~0.230,
# 2~7 each: '=' before an upright capital is 0.229 in narrow formulas); '=n' 0.305 -> 0.18 (as every '=' letter);
# '0+' 'p-' 'θ+' 'π+' (narrow n <= 1) mode - 0.125
PAIRS['pair'].update({'E034,E048': 0.114, 'E036,E048': 0.114, 'E039,E048': 0.114, 'E03D,E048': 0.115,
                      'E047,0041': 0.229, 'E047,0042': 0.229, 'E047,0043': 0.229, 'E047,0044': 0.229,
                      'E047,0046': 0.226, 'E047,0051': 0.229, 'E047,E0F2': 0.18, 'E055,0041': 0.227,
                      'E055,0050': 0.23, 'E055,E046': 0.184, 'E056,E046': 0.181, 'E0A4,E048': 0.145,
                      'E0AC,E046': 0.112, 'E0AC,E048': 0.11, 'E0E6,E048': 0.12, 'E0E9,E048': 0.149,
                      'E0F2,E048': 0.08, 'E0F4,E046': 0.1, 'E0F4,E048': 0.111})
SUP, SUB, FR = LAY['sup'], LAY['sub'], LAY['frac']
# a superscript after a closing bracket: KICE puts its baseline 0.407 em under the bracket's ink top (47 of 52
# superscripts after ')' within 0.01 em: plain 0.440 em up (= SUP), with a superscript inside 0.608, with a fraction
# inside 1.10; the old fixed 0.44 was 0.66 em low after a fraction).
# Ink top of E044/E045/E049/E04A 0.802 em, E101 0.792 em at y-scale 1 (rendered outline)
SCRIPT_UNDER_TOP = 0.407
BRACKET_INK_TOP = {0xE045: 0.802, 0xE04A: 0.802, 0xE101: 0.792}
# after \overline{BD} (2024_9월 p7) and |\overrightarrow{..}| (2 samples) the script baseline is 0.646 / 0.647 em up
SCRIPT_RAISE_OVER = 0.646
# fraction (2026 수능 p2 "-1/5", trace): the bar is the overline glyph E06D at the text size, stretched in x; its
# origin sits 0.315 em below the line's baseline, the parts' baselines 0.972 em above / 0.348 em below it, the bar
# 0.299 em wider than the wider part; 0.233 em before the bar after an operator, 0.098 em after it
FRAC_ORIGIN, FRAC_BEFORE_OP, FRAC_BEFORE_ATOM, FRAC_AFTER = 0.315, 0.233, 0.10, 0.098
BAR_INK = (598 / 1024, 639 / 1024)          # E06D ink band above its origin, in em


# gaps (em) between an arrow's body and its neighbours, KICE medians by neighbour (17 papers); others: pair table
VEC_BEFORE = {0xE101: 0.028, 0xE046: 0.178, 0xE048: 0.158, 0xE044: 0.122, 0x22C5: -0.001, 0xE047: 0.23,
              0xE035: 0.027, 0xE036: 0.022}
VEC_AFTER = {0xE046: 0.25, 0xE101: 0.015, 0xE048: 0.242, 0x22C5: 0.021, 0xE045: 0.145, 0x2265: 0.476, 0x2264: 0.352,
             0xE047: 0.266, 0xE055: 0.266, 0xE056: 0.266}


# script-size (7.44 pt) glyphs sit wider than the base table scaled down: after + - 0.058 em (KICE step 0.944~0.952
# vs our 0.886; 97 pairs, all within 0.03 em), after = 0.059 (1.016, 33), digit-digit 0.026 ('S_{10}' 0.500, 33),
# '(' then a letter 0.065 (5); before + - no change
SCRIPT_GAP = {('bin', '*'): 0.058, ('rel', '*'): 0.059, ('digit', 'digit'): 0.026, ('open', 'it'): 0.065,
              ('it', 'close'): 0.063}      # a letter before ')' 0.063 ('e^{f(x)}', 3 of 3)
# ... and wider than the base pair for 'n+' and 'x-' 'x+' (a_{n+1}, 2^{x-1}): KICE script gap minus ours, em
# (mathtune/scriptpair.py on ry11.pkl, structure-equal formulas, narrow ones): 'n+' tune 24 of 25 at 0.062~0.07
# (median 0.07), hold 6 of 6 narrow at 0.062~0.07 (the other 7 add the wide 1/8 em); 'x-' tune 7 of 7 0.064, hold
# 4 of 4 0.056~0.064; 'x+' tune 3 of 3 0.056 (hold 1, wide). Other letters stay (a+ e+ k+ l+ 'n-': 0.00~0.03)
SCRIPT_PAIR = {'E0F2,E048': 0.07, 'E0FC,E046': 0.064, 'E0FC,E048': 0.056}


# gap from a script's end to the next base glyph, KICE medians by its class (1,000+)
AFTER_SCRIPT = {'bin': 0.201, 'rel': 0.25, 'close': 0.004, 'punct': 0.125, 'other': 0.128, 'open': 0.087}


# gap (em) after a radical's vinculum before the next glyph, KICE 17 papers' text layers,
# measured from the body's end (its last glyph's advance) to the next glyph's origin, minus our vinculum's overhang
# 0.161 em (sqrt.bar_extra; KICE's vinculum glyph box ends 0.126 em after a flat body, 554 of 554). Flat radical: a
# letter / digit / '(' / function / + - 0.143~0.148 (54 of 59) -> 0 as before; ',' '.' 0.270 (6 of 6), ')' 0.268 (7 of
# 11), '=' 0.402 (1; '2x+\sqrt{y}=xy' was 0.24 em short), ':' 0.398 / 0.479 (2). Tall radical (a script or a
# fraction inside): KICE spreads more (0.15~0.53): + - median 0.404 (11), '(' 0.490 (5), a letter 0.392 (2), ')' 0.184
# (2); other classes take the flat values (no tall sample)
AFTER_SQRT = {'punct': 0.109, 'close': 0.107, 'rel': 0.241, 'other': 0.278}
AFTER_SQRT_TALL = {'bin': 0.243, 'open': 0.329, 'it': 0.231, 'cap': 0.231, 'close': 0.023}


# gaps (em) between an \overline body and its neighbours, KICE medians (476 bars); a digit
# before a segment ('2\overline{AB}'): KICE step digit origin -> first letter 0.646 em (4 of 6; the other 2
# 0.52), so 0.146 after the digit's advance (was 0.927, which drew the letter 1.43 em on)
OVER_BEFORE = {0xE047: 0.229, 0xE04F: 0.251, 0xE048: 0.158, 0xD7: 0.123, 0xE055: 0.227, 0xE056: 0.227, 0xE046: 0.178,
               0xE044: 0.122, **{c: 0.146 for c in range(0xE034, 0xE03E)}}
# by year: '=' / '<' / '+' / x before a segment is wide (+WIDE_STEP) in
# 2027학년도 only (rel 7 of 7 +1.32~1.39 pt, x 1 of 1; 2022~2026 rel 47 / bin 29 all +0.00) -> EXAM_YEAR >= 2027 (the
# default). After a segment no year differs (rel 180: median -0.17 pt; x after one 2027 sample +1.05, not used).
# '(' before a one-letter mean \overline{X} ('P(\overline{X}\le 215)'): KICE +1.85~1.96 pt over our 0.122 em in 2022 9월
# (2) and 2024 9월 (1), +0.47 / +0.52 in 2025 9월 (the latest) -> +0.167 em for EXAM_YEAR <= 2024, +0.045 after.
# A formula opening with an overline starts 0.53 pt further from the text before it (Hangul + space:
# 7 of 10 lines -0.53 / -0.54, 2022~2027 9월) -> OVER_LEAD, as _frac_lead does for fractions
from kice import values as _V
from kice.values import eq as _VE   # the numbers and year tables below, with provenance (kice/values/eq.py)
_YR = int(config.get('EXAM_YEAR', '2027') or 2027)
OVER_WIDE_BEFORE = _V.by_paper(_VE.OVER_WIDE_BEFORE, _YR) and config.get('EQ_OPS') != 'narrow'
OVER_OPEN_VAR = _V.by_paper(_VE.OVER_OPEN_VAR, _YR)
ROOT_INDEX = _V.by_paper(_VE.ROOT_INDEX, _YR)      # n-th root index size (em of the body size)
OVER_LEAD = _VE.OVER_LEAD
OVER_AFTER = _VE.OVER_AFTER


def cls(u):
    if 0xE034 <= u <= 0xE03D: return 'digit'
    if 0xE0E5 <= u <= 0xE0FE or 0xE09D <= u <= 0xE0B4 or u == 0xE0AC: return 'it'
    if 0xE000 <= u <= 0xE019 or 0x41 <= u <= 0x5A: return 'cap'
    if 0x61 <= u <= 0x7A: return 'fn'
    if u in (0xE047, 0x2264, 0x2265, 0xE055, 0xE056, 0x2260, 0x2192, 0x2208, 0x2209, 0x220B, 0x2282, 0x2283, 0x2286,
             0x2287, 0x2284, 0x21D2, 0x21D0, 0x21D4, 0x27F9, 0x2190, 0x2194, 0x27F6, 0x2225, 0x2245, 0x2248, 0x221D,
             0x2266, 0x2267, 0x2261, 0x223C, 0x22A5): return 'rel'
    if u in (0xE048, 0xE046, 0xD7, 0x22C5, 0xB1, 0x2213, 0xF7, 0x2229, 0x222A): return 'bin'
    if u in (0xE044, 0xE049, 0xE04B): return 'open'
    if u in (0xE045, 0xE04A, 0xE04C): return 'close'
    if u in (0xE052, 0xE053): return 'punct'
    return 'other'


def gap(u0, u1):
    """space after u0's advance before u1, em (KICE median for the exact pair, else for the class pair)"""
    k = f'{u0:04X},{u1:04X}'
    if k in NARROW_PAIR and not OPS_WIDE:
        return NARROW_PAIR[k]
    if k in PAIRS['pair']:
        return PAIRS['pair'][k]
    return PAIRS['cpair'].get(f'{cls(u0)},{cls(u1)}', [0.0])[0]


# KICE operator spacing, one convention (where KICE is inconsistent, set what KICE would choose).
# From 2025학년도 9월 on a share of KICE's formulas sets every gap after a relation (= < > ≤ ≥, before a digit, letter,
# capital, '(', lim, a sign) and every gap from a letter/digit to + - × 1/8 em (0.125) wider, all or nothing per
# formula; never after ')' or a script, never before a fraction bar ('p+' step 0.614
# -> 0.739 em, '=2' gap 0.181 -> 0.304 em). Share of such formulas per paper: 2022~2025_6월 5~13 %,
# 2025_9월 48, 2025_수능 60, 2026_6월 23, 2026_9월 47, 2026_수능 45, 2027_6월 57, 2027_9월 53 %: rising, and the
# majority in both papers of the latest year (2027학년도) -> the wide convention, in every formula. Both kinds sit in
# one question, so it follows the formula object (the editor's newer setting), not the text.
# EQ_OPS=narrow restores the older one (measurement only).
# the era decides when re-typesetting an old paper: KICE papers up to 2024학년도 (and 2025 6월) set 87~95 % of formulas
# narrow; the wide convention starts in 2025학년도 9월. New material (no year, or 2025 on) takes the current, wide one.
OPS_WIDE = config.get('EQ_OPS') != 'narrow' if config.get('EQ_OPS') else _V.by_paper(_VE.OPS_WIDE, int(config.get('EXAM_YEAR', '2027') or 2027), (config.get('EXAM_SESSION') or '').replace('월', ''))
WIDE_STEP = _VE.WIDE_STEP
# ')' -> '≤': the table's 0.285 em is the wide papers' (2025_6월 1, 2025_수능 5: step 7.38~7.44pt); narrow papers set it
# like ')' '=' / ')' '≥' (0.2: step 6.48 in 2022_수능 22 (가) and 2023_6월 2 of 2; 2023_수능 5.82 in 2) - our 2022 수능 22
# condition line was 0.96pt wide there 
NARROW_PAIR = _VE.NARROW_PAIR
WIDE_BIN = (0xE048, 0xE046, 0xD7)          # + - ×
# two finer points of the wide convention:
# - a sign right after '=' ('y=-\frac{1}{5}x^2+3'): wide 0.305 em in 2027학년도 (12 of 12) and most of 2025_9월~수능
#   (4 of 6), but narrow 0.180 in every 2026학년도 paper (8 of 8, also in formulas whose other gaps are wide) -> narrow
#   only when re-typesetting a 2026 paper (EXAM_YEAR=2026)
# - an italic letter before '=': +0.036 em in wide formulas (KICE median, 45 pairs from 2025_9월 on, 26 of them +0.03~0.04,
#   'y=' +0.04 in 8 of 12); narrow formulas +0.000 (109 of 134). Capitals and ')' before '=' keep the table (+0.002).
#   NOT applied (0.0): 134 of the 179 new-era pairs are in narrow formulas, so eqaudit 0.3pt fell 69.0 -> 68.5 % (all)
#   and 71.0 -> 70.5 % (2025_9월 on); set 0.036 only if the audit learns which formulas are wide
EXAM_YEAR_N = int(config.get('EXAM_YEAR', '2027') or 2027)
# KICE blank boxes by paper (side padding, top above baseline, bottom below; em): medians of 3~8 boxes each
_BOXED = _VE.BOXED
BOXED_GEOM = _V.by_paper(_BOXED, EXAM_YEAR_N, (config.get('EXAM_NO') or config.get('EXAM_SESSION') or '').replace('월', ''))


def set_paper(year, no=''):
    """re-read the year rules above for another paper (the module reads EXAM_YEAR once at import); the formula audit
    lays out each KICE formula with its own paper's rules, as typesetting that paper does. EQ_OPS still overrides."""
    global _YR, OVER_WIDE_BEFORE, OVER_OPEN_VAR, OPS_WIDE, EXAM_YEAR_N, BOXED_GEOM, ROOT_INDEX
    _YR = EXAM_YEAR_N = int(year)
    OVER_WIDE_BEFORE = _V.by_paper(_VE.OVER_WIDE_BEFORE, _YR) and config.get('EQ_OPS') != 'narrow'
    OVER_OPEN_VAR = _V.by_paper(_VE.OVER_OPEN_VAR, _YR)
    ROOT_INDEX = _V.by_paper(_VE.ROOT_INDEX, _YR)
    OPS_WIDE = config.get('EQ_OPS') != 'narrow' if config.get('EQ_OPS') else _V.by_paper(_VE.OPS_WIDE, _YR, str(no).replace('월', ''))
    BOXED_GEOM = _V.by_paper(_BOXED, _YR, str(no).replace('월', ''))


_NOBLANK = [False]           # inside \boxed the label is not padded again as an unboxed blank


def _layout_noblank(src, size):
    _NOBLANK[0] = True
    try:
        return layout(src, size)
    finally:
        _NOBLANK[0] = False
WIDE_IT_REL = _VE.WIDE_IT_REL


def wide_gap(u0, u1, size):
    """extra em the wide convention adds between base-size glyphs u0 -> u1 (u1 None: lim / sum after a relation)"""
    if not OPS_WIDE or size < 9.0 or u0 is None:
        return 0.0
    c0 = cls(u0)
    if u0 == 0xE047 and u1 == 0xE046 and _V.by_paper(_VE.SIGN_AFTER_EQ_NARROW, EXAM_YEAR_N):   # read at call time (tests set EXAM_YEAR_N)
        return 0.0
    if c0 == 'it' and u1 == 0xE047 and WIDE_IT_REL:
        return WIDE_IT_REL
    # relation -> italic letter stays narrow in wide papers ('X=x', 'y=x'): the minority of KICE's pairs is wide
    # (2027 24 of 68; per class, not per formula: rel and bin gaps of one
    # formula disagree in 39 of 94)
    if c0 == 'rel' and u1 is not None and cls(u1) == 'it' and not _VE.WIDE_REL_IT:
        return 0.0
    # not after '\to' (no wide arrow in the measured formulas)
    if c0 == 'rel' and u0 != 0x2192 and (u1 is None or cls(u1) in ('digit', 'it', 'cap', 'fn', 'open', 'bin')):
        return WIDE_STEP
    if u1 in WIDE_BIN and c0 in ('it', 'digit'):
        return WIDE_STEP
    return 0.0


def dy(u):
    return PAIRS['dy'].get(f'{u:04X}', 0.0)


class Box:
    def __init__(self):
        self.glyphs, self.rules, self.w = [], [], 0.0
        self.asc, self.desc = 0.0, 0.0
        self.tags = []          # per glyph: None, 'lim' (the word), 'limsub' (its under-script) or 'fnum' (a fraction numerator), for typeset.eq_obj

    def put(self, code, x, y, size, sy=1.0, sx=1.0, tag=None):
        self.glyphs.append((code, x, y, size, sy, sx))
        self.tags.append(tag)
        self.asc = max(self.asc, -y + 0.75 * size * sy)
        self.desc = max(self.desc, y + 0.25 * size * sy)

    def add(self, other, dx, dy):
        if getattr(other, 'has_frac', False): self.has_frac = True
        for (c, x, y, s, sy, sx), tg in zip(other.glyphs, other.tags):
            self.put(c, x + dx, y + dy, s, sy, sx, tg)
        for x, y, w, h in other.rules:
            self.rules.append((x + dx, y + dy, w, h))
            self.asc = max(self.asc, -(y + dy))
            self.desc = max(self.desc, y + dy + h)


def _group(s, i):
    while i < len(s) and s[i] == ' ':
        i += 1
    if i < len(s) and s[i] == '{':
        d = 0
        for j in range(i, len(s)):
            d += {'{': 1, '}': -1}.get(s[j], 0)
            if d == 0:
                return s[i + 1:j], j + 1
    if i < len(s) and s[i] == '\\':
        m = re.match(r'\\([A-Za-z]+|.)', s[i:], re.S)
        if m is None:                       # a lone trailing backslash
            _unk('\\')
            return '', i + 1
        j = i + len(m.group(0))
        # an ungrouped argument that is itself a command with arguments ('x^\frac12', 'a^\sqrt{2}'): take them too
        nargs = {'frac': 2, 'dfrac': 2, 'tfrac': 2, 'sqrt': 1, 'overline': 1, 'bar': 1, 'vec': 1, 'overrightarrow': 1,
                 'text': 1, 'mathrm': 1, 'boxed': 1}.get(m.group(1), 0)
        if m.group(1) == 'sqrt': j = _opt(s, j)[1]
        for _ in range(nargs):
            j = _group(s, j)[1]
        return s[i:j], j
    return s[i:i + 1], i + 1


def _opt(s, i):
    """optional [..] argument"""
    if i < len(s) and s[i] == '[':
        j = s.index(']', i)
        return s[i + 1:j], j + 1
    return None, i


# \left / \right: the whole word only (\leftarrow, \rightarrow, \Leftrightarrow are arrows), then spaces, then one
# delimiter token: '\lfloor', '\{', '\|' or one character
_LEFT = re.compile(r'\\left(?![A-Za-z])\s*(\\[A-Za-z]+|\\.|.)', re.S)
_RIGHT = re.compile(r'\\right(?![A-Za-z])\s*(\\[A-Za-z]+|\\.|.)?', re.S)
_DELIMS = ('(', ')', '[', ']', '|', '.', '\\{', '\\}', '\\|', '\\lfloor', '\\rfloor', '\\lceil', '\\rceil', '\\langle',
           '\\rangle', '\\lvert', '\\rvert', '\\vert', '\\lbrace', '\\rbrace', '\\lbrack', '\\rbrack')


def _match_right(src, i):
    """i just after \\left<delim>: -> (inner, right delim, index after it)"""
    d, j = 1, i
    while j < len(src):
        if src[j] != '\\': j += 1; continue
        m = _LEFT.match(src, j)
        if m: d += 1; j = m.end(); continue
        m = _RIGHT.match(src, j)
        if m:
            d -= 1
            if d == 0:
                return src[i:j], m.group(1) or '.', m.end()
            j = m.end(); continue
        j += 2 if src.startswith('\\\\', j) else 1
    return src[i:], '.', len(src)


def _delim(dl):
    """a \\left / \\right delimiter -> the form the paren token uses ('(' '\\{' '\\lfloor' ...); unknown ones reported"""
    dl = {'\\lvert': '|', '\\rvert': '|', '\\vert': '|', '\\lbrace': '\\{', '\\rbrace': '\\}', '\\lbrack': '[',
          '\\rbrack': ']', '\\langle': '\\langle', '\\rangle': '\\rangle'}.get(dl, dl)
    if dl not in _DELIMS:
        _unk('delimiter ' + dl)
        return '.'
    return dl


UPRIGHT_LC = {c: ord(c) for c in 'abcdefghijklmnopqrstuvwxyz'}
STRUCT = json.load(open(paths.data('eq', 'struct.json')))


def S(k, default):
    v = STRUCT.get(k)
    return v['med'] if v else default


STRICT = [False]


class EqStrictError(Exception):
    """STRICT[0] on and an unknown command: not caught by layout's parse fallbacks (a ValueError was)"""
_UNK = [None]           # unknown_commands(): a list collecting the commands tokens() drops, else None

# \textcircled{..} -> one precomposed circled glyph: 1~20, a~z, A~Z, ㄱ~ㅎ (㉠~㉭), 가~하 (㉮~㉻)
CIRC_MAP = {**{str(n): 0x2460 + n - 1 for n in range(1, 21)}, **{c: 0x24D0 + i for i, c in enumerate('abcdefghijklmnopqrstuvwxyz')},
            **{c: 0x24B6 + i for i, c in enumerate('ABCDEFGHIJKLMNOPQRSTUVWXYZ')},
            **{c: 0x3260 + i for i, c in enumerate('ㄱㄴㄷㄹㅁㅂㅅㅇㅈㅊㅋㅌㅍㅎ')},
            **{c: 0x326E + i for i, c in enumerate('가나다라마바사아자차카타파하')}}
ARC_MARKS = ('\\frown', '\\smallfrown', '⌢', '\\wideparen', '\\overparen')


def _unk(name):
    """record something eqtype cannot draw as KICE would (unknown_commands lists it); STRICT[0]: raise instead"""
    if STRICT[0]:
        raise EqStrictError('eqtype cannot draw: ' + name)
    if _UNK[0] is not None: _UNK[0].append(name)


def unknown_commands(src, size=11.04):
    """-> the commands in src that eqtype cannot draw (dropped, or drawn as their bare argument), in order, each once:
    callers log them instead of shipping a wrong label. Unknown commands do not change the layout."""
    old, _UNK[0] = _UNK[0], []
    try:
        layout(src, size)
        got = _UNK[0]
    finally:
        _UNK[0] = old
    return list(dict.fromkeys(got))


# Unicode characters written instead of the TeX command -> the command, so it takes KICE's glyph and spacing
# ('−' was a Latin Modern minus with no operator gap, 'π' / 'α' the code point instead of KICE's E0AC / E09D)
UNI = {'−': '-', '–': '-', '×': '\\times ', '÷': '\\div ', '±': '\\pm ', '∓': '\\mp ', '≠': '\\ne ', '≤': '\\le ',
       '≥': '\\ge ', '≦': '\\leqq ', '≧': '\\geqq ', '·': '\\cdot ', '⋅': '\\cdot ', '∙': '\\cdot ', '∞': '\\infty ',
       '→': '\\to ', '←': '\\leftarrow ', '↔': '\\leftrightarrow ', '⇒': '\\Rightarrow ', '⇐': '\\Leftarrow ',
       '⇔': '\\Leftrightarrow ', '∠': '\\angle ', '⊥': '\\perp ', '∘': '\\circ ', '°': '^{\\circ}', '∈': '\\in ',
       '∉': '\\notin ', '∋': '\\ni ', '⊂': '\\subset ', '⊃': '\\supset ', '⊆': '\\subseteq ', '⊇': '\\supseteq ',
       '⊄': '\\not\\subset ', '∪': '\\cup ', '∩': '\\cap ', '∅': '\\emptyset ', '∴': '\\therefore ', '∵': '\\because ',
       '≡': '\\equiv ', '≈': '\\approx ', '∼': '\\sim ', '≅': '\\cong ', '∥': '\\parallel ', '△': '\\triangle ',
       '□': '\\square ', '…': '\\ldots ', '⋯': '\\cdots ', '⋮': '\\vdots ', '∫': '\\int ', '∑': '\\sum ', '″': "''",
       '∣': '|', '｜': '|', '（': '(', '）': ')', '，': ',', '＝': '=', '＋': '+', '\u00a0': ' ', '\t': ' ', '\n': ' ',
       '\r': ' ', '~': '\\ ',
       **{chr(u): '\\' + n + ' ' for n, u in (('alpha', 0x3B1), ('beta', 0x3B2), ('gamma', 0x3B3), ('delta', 0x3B4),
          ('epsilon', 0x3B5), ('zeta', 0x3B6), ('eta', 0x3B7), ('theta', 0x3B8), ('kappa', 0x3BA), ('lambda', 0x3BB),
          ('mu', 0x3BC), ('nu', 0x3BD), ('xi', 0x3BE), ('pi', 0x3C0), ('rho', 0x3C1), ('sigma', 0x3C3), ('tau', 0x3C4),
          ('phi', 0x3C6), ('chi', 0x3C7), ('psi', 0x3C8), ('omega', 0x3C9), ('varphi', 0x3D5), ('epsilon', 0x3F5),
          ('Gamma', 0x393), ('Delta', 0x394), ('Theta', 0x398), ('Lambda', 0x39B), ('Pi', 0x3A0), ('Sigma', 0x3A3),
          ('Phi', 0x3A6), ('Omega', 0x3A9))}}


def _char_ok(ch):
    """a character eqtype draws as it is: ASCII, Hangul (syllables, jamo), circled labels, primes, KICE's own font codes"""
    u = ord(ch)
    return (u < 0x80 or 0xAC00 <= u <= 0xD7A3 or 0x3131 <= u <= 0x318E or 0x2460 <= u <= 0x24FF
            or 0x3260 <= u <= 0x327F or ch in '’′' or u in EQSET or 0xE000 <= u <= 0xF8FF)


def _norm(src):
    """UNI applied outside \\text{..} (whose Hangul / Unicode is text), any other character reported ('U+XXXX', drawn
    as before); 'x\\to 0^{+}' -> 'x\\to 0+' (KICE writes the side inline: 25 lims measured, 0 raised)"""
    if all(ord(ch) < 0x80 for ch in src) and '~' not in src and '\\to' not in src and '\t' not in src and '\n' not in src:
        return src
    out, i, n = [], 0, len(src)
    while i < n:
        m = re.match(r'\\text[A-Za-z]*\s*\{', src[i:])
        if m:                                   # copy a \text{..} group untouched
            d, j = 0, i + m.end() - 1
            while j < n:
                d += {'{': 1, '}': -1}.get(src[j], 0)
                j += 1
                if d == 0: break
            out.append(src[i:j]); i = j; continue
        ch = src[i]
        if ch == '\\' and i + 1 < n:            # a command or escaped character: copy both
            out.append(src[i:i + 2]); i += 2; continue
        if ch in UNI:
            out.append(UNI[ch])
        else:
            if not _char_ok(ch): _unk('U+%04X %s' % (ord(ch), ch))
            out.append(ch)
        i += 1
    t = ''.join(out)
    return re.sub(r'(\\to(?![A-Za-z])\s*-?\s*(?:[0-9A-Za-z.]+|\\[A-Za-z]+\s*))\^\s*(?:\{\s*([+-])\s*\}|([+-]))', r'\1\2\3', t)


def tokens(src, rm=False):
    """-> list of tokens: ('g', code) | ('sup'|'sub', src) | ('frac', num, den) | ('sqrt', src, index) |
    ('over', src) | ('vec', src) | ('paren', open, inner, close, stretch) | ('op', 'sum'|'int'|'lim') |
    ('cases', [rows]) | ('text', str) | ('space', em) | ('prime',)"""
    src = _norm(src)
    out, i = [], 0
    angle = False               # after \angle the capitals are points (KICE lines: 231 of 231)
    trig = False                # '\sin A': a lone capital after sin/cos/tan is an angle variable (7 of 7)
    while i < len(src):
        c = src[i]
        if angle and not ('A' <= c <= 'Z' or c in "_ '"):
            angle = False
        # ... also after a power or a coefficient ('\sin^{2}A', '\sin 2A': A was upright there, slanted in '\sin A';
        # KICE has no such sample, so they follow '\sin A')
        if trig and c not in ' ^(' and not c.isdigit() and not (
                'A' <= c <= 'Z' and not 'A' <= src[i + 1:i + 2] <= 'Z' and src[i + 1:i + 2] != '_'):
            trig = False
        if c == ' ':
            i += 1
        elif c in '^_':
            arg, i = _group(src, i + 1)
            a_ = arg.strip()
            if c == '^' and re.fullmatch(r"(\\prime\s*|'\s*|’\s*|′\s*)+", a_):
                # f^{\prime}(x): KICE's prime is a base-size HaansoftBatang glyph, never a superscript
                out += [('prime',)] * len(re.findall(r"\\prime|['’′]", a_))
            elif c == '^' and a_ in ('\\circ', '\\degree'):
                # 60^{\circ}: the degree sign. KICE's math papers have none; Hancom's HYHWPEQ.TTF has U+00B0, and a
                # 2022_6월 지구과학I paper sets it at the base size, as typed text would be (no spacing sample)
                out.append(('g', 0xB0))
            else:
                if c == '_' and (not out or out[-1][0] == 'empty'):
                    # a pre-subscript ('{}_{n}C_{r}'): KICE has no combination symbol in 17 papers (formulas 0, line files 0)
                    # -> reported, drawn as before
                    _unk('prescript {}_')
                out.append(('sup' if c == '^' else 'sub', arg))
        elif src.startswith('\\frac', i) or src.startswith('\\dfrac', i) or src.startswith('\\tfrac', i):
            i += 5 if src.startswith('\\frac', i) else 6
            num, i = _group(src, i)
            den, i = _group(src, i)
            out.append(('frac', num, den))
        elif src.startswith('\\sqrt', i):
            idx, i = _opt(src, i + 5)
            arg, i = _group(src, i)
            out.append(('sqrt', arg, idx))
        elif src.startswith('\\overset', i) and not src[i + 8:i + 9].isalpha():
            j = i + 8
            mark, i = _group(src, j)
            arg, i = _group(src, i)
            if mark.strip() in ARC_MARKS:
                out.append(('arc', arg))
            else:                       # another mark: as before, the mark then the base on the line
                _unk('overset')
                out += tokens(src[j:i], rm)
        elif re.match(r'\\(hat|widehat)(?![A-Za-z])', src[i:]):
            # p-hat (표본비율, KICE 2011 수능 가형 only; 2022~ have none)
            m = re.match(r'\\(hat|widehat)', src[i:])
            arg, i = _group(src, i + len(m.group(0)))
            out.append(('hat', arg))
        elif re.match(r'\\(overarc|arc|wideparen|overparen)(?![A-Za-z])', src[i:]):
            m = re.match(r'\\(overarc|arc|wideparen|overparen)', src[i:])
            arg, i = _group(src, i + len(m.group(0)))
            out.append(('arc', arg))
        elif re.match(r'\\(textcircled|circled)(?![A-Za-z])', src[i:]):
            m = re.match(r'\\(textcircled|circled)', src[i:])
            arg, i = _group(src, i + len(m.group(0)))
            key = re.sub(r'\\(text|mathrm|rm)\b|[{}\s]', '', arg)
            if key in CIRC_MAP:
                out.append(('circ', CIRC_MAP[key]))
            else:
                _unk(m.group(1))
                out += tokens(arg, rm)
        elif re.match(r'\\(boxed|fbox)(?![A-Za-z])', src[i:]):
            m = re.match(r'\\(boxed|fbox)', src[i:])
            arg, i = _group(src, i + len(m.group(0)))
            out.append(('boxed', arg))
        elif src.startswith('\\overline', i) or src.startswith('\\bar', i):
            arg, i = _group(src, i + (9 if src.startswith('\\overline', i) else 4))
            out.append(('over', arg))
        elif src.startswith('\\overrightarrow', i) or src.startswith('\\vec', i):
            arg, i = _group(src, i + (15 if src.startswith('\\overrightarrow', i) else 4))
            out.append(('vec', arg))
        elif _LEFT.match(src, i):
            m = _LEFT.match(src, i)
            inner, dr, i = _match_right(src, m.end())
            out.append(('paren', _delim(m.group(1)), inner, _delim(dr), True))
        elif src.startswith('\\begin{pmatrix}', i) and '\\end{pmatrix}' in src[i:]:
            # 행렬 (KICE 2005~2016 papers only; 2022~ have none, so nothing here touches their layout)
            j = src.index('\\end{pmatrix}', i)
            rows_ = [[c_ for c_ in r.split('&')] for r in re.split(r'\\\\', src[i + 15:j]) if r.strip()]
            out.append(('matrix', rows_))
            i = j + 13
        elif src.startswith('\\begin{cases}', i):
            j = src.index('\\end{cases}', i)
            body = src[i + 13:j]
            # '\\[4pt]': the row gap is KICE's own (measured), the TeX spacing argument is dropped, not printed
            rows_ = [r.split('&') for r in re.split(r'\\\\(?:\s*\[\s*-?[\d.]+\s*(?:pt|em|ex|mm|cm|mu|in|bp)\s*\])?', body) if r.strip()]
            if any(len(r) > 2 for r in rows_):
                # KICE cases have two columns (63 of 63): a third cell was silently dropped -> reported, kept in column 2
                _unk('cases: 3+ columns')
                rows_ = [r[:1] + ['\\quad '.join(r[1:])] if len(r) > 2 else r for r in rows_]
            out.append(('cases', rows_))
            i = j + 11
        elif src.startswith('\\mathrm', i) or src.startswith('\\rm', i):
            if src.startswith('\\mathrm', i):
                arg, i = _group(src, i + 7)
                out += tokens(arg, rm=True)
            else:
                i += 3; rm = True
        elif src.startswith('\\text', i):
            name = re.match(r'\\([A-Za-z]+)', src[i:]).group(1)
            # \textrm{cm} is \text{cm} (KICE writes units as text); \textbf, \textit ... are reported. The whole name
            # is skipped: before, the argument started at its 6th letter ('\textbf{abc}' drew 'b', 'f', then abc)
            if name not in ('text', 'textrm'):
                _unk(name)
            arg, i = _group(src, i + 1 + len(name))
            out.append(('text', arg))
        elif src.startswith('\\,', i) or src.startswith('\\;', i) or src.startswith('\\ ', i) or src.startswith('\\quad', i):
            em = {',': 0.167, ';': 0.278, ' ': 0.333}.get(src[i + 1], 1.0)
            i += 5 if src.startswith('\\quad', i) else 2
            out.append(('space', em))
        elif c == '\\':
            m = re.match(r'\\([A-Za-z]+|.)', src[i:], re.S)
            if m is None:               # a lone trailing backslash (crashed before)
                _unk('\\')
                i += 1
                continue
            i += len(m.group(0))
            name = m.group(1)
            if name in ('\n', '\t', '\r'):
                continue                # backslash + line break: a space, as in TeX
            if name == 'not':
                # \not + relation: the negated symbol (Unicode U+0338 composition: \not\subset -> U+2284, \not= -> U+2260);
                # before, '\not' was dropped and the plain relation drawn, inverting the meaning
                m2 = re.match(r'\s*(\\[A-Za-z]+|[=<>])', src[i:])
                base = m2 and (chr(CMD[m2.group(1)[1:]]) if m2.group(1)[1:] in CMD else m2.group(1) if len(m2.group(1)) == 1 else None)
                neg = unicodedata.normalize('NFC', base + '\u0338') if base else ''
                if len(neg) == 1:
                    out.append(('g', ord(neg)))
                    i += m2.end()
                else:
                    _unk('not')
                continue
            if name == 'begin' or name == 'end':
                # an environment eqtype does not know (aligned, array, matrix ...): name it in the report and do not
                # print its name as letters (cases is handled above)
                env, i = _group(src, i)
                _unk(name + '{' + env + '}')
                continue
            if name in ('sum', 'int', 'lim'):
                out.append(('op', name))
            elif name in FUNCS:
                out += [('g', ord(ch)) for ch in name]
                trig = name in ('sin', 'cos', 'tan')
            elif name == 'prime':
                out.append(('prime',))
            elif name == '{' and _brace_close(src, i) > 0:
                # a brace pair sizes like a parenthesis pair (KICE 176 pairs)
                j = _brace_close(src, i)
                out.append(('paren', '\\{', src[i:j], '\\}', False))
                i = j + 2
            elif name in ('{', '}', '|'):
                out.append(('g', SYM[name]))
            elif name in CMD:
                out.append(('g', CMD[name]))
                angle = name == 'angle'
            elif name == 'qquad':
                out.append(('space', 2.0))      # TeX: two \quad
            else:
                _unk(name)
                if name in OPNAMES:
                    # a TeX operator name KICE never writes (\exp, \arcsin ...): reported, and drawn upright like \ln
                    # rather than vanishing
                    out += [('g', ord(ch)) for ch in name]
        elif c in "'’′":
            i += 1                      # ’ / ′: a prime that a quote-curling editor turned into another mark
            out.append(('prime',))
        elif c in '([':
            # a bracket pair: its height follows what it holds. Either closer ends it: half-open intervals '(0,1]',
            # '[0,\infty)' (6 measured formulas; scanning only for its own closer drew an extra ')' / ']')
            d, j = 0, i
            while j < len(src):
                d += (src[j] in '([') - (src[j] in ')]')
                if d == 0:
                    break
                j += 1
            if j < len(src):
                inner = src[i + 1:j]
                if trig and c == '(' and re.fullmatch(r'[A-Z0-9+\-\s]+', inner) and re.search('[A-Z]', inner):
                    inner = '\\varcaps ' + inner     # '\sin(A+B)': the angles as in '\sin A'
                out.append(('paren', c, inner, src[j], False))
            else:   # unclosed: as before, an implied closer of its own type
                out.append(('paren', c, src[i + 1:j], ')' if c == '(' else ']', False))
            i = j + 1
        elif c == '{':
            arg, i = _group(src, i)
            if arg.strip() == '':
                out.append(('empty',))
            else:
                out += tokens(arg, rm)
        elif c == '}':
            i += 1
        elif re.match(r'sin|cos|tan|log|ln', src[i:]):
            # a function name a line file or the text-layer rebuild left without its backslash ('cosx', 'acos^3'): upright
            name = re.match(r'sin|cos|tan|log|ln', src[i:]).group(0)
            out += [('g', ord(ch)) for ch in name]
            i += len(name)
        elif ord(c) >= 0xAC00 and ord(c) <= 0xD7A3:
            j = i
            while j < len(src) and 0xAC00 <= ord(src[j]) <= 0xD7A3:
                j += 1
            out.append(('text', src[i:j]))
            i = j
        elif c == '|' and _bar_close(src, i) > 0:
            # a flat bar pair is a bracket pair too: KICE sizes and shifts its bars exactly like parentheses by
            # what is inside (Tm y 11.28 / origin -0.027 em plain 42 of 42, 13.5 / +0.131 with a subscript, 13.5 /
            # -0.071 round an arrow; mathtune/tmbar.py, first 40 bar formulas per kind). Before: the plain glyph on the
            # baseline, 0.30 pt low plain, 1.44 pt high round 'a_{m}', 0.79 pt low round an arrow (284 bars).
            # Round a fraction / sum / integral / lim they grow the same way: 'g(x)=|f(\frac{2}{1+e^{-x}})|' (2026_6월
            # p16) sets its bars exactly like the parentheses inside (origin 0.5 em down)
            j = _bar_close(src, i)
            out.append(('paren', '|', src[i + 1:j], '|', False))
            i = j + 1
        else:
            i += 1
            if c in 'jo' and not rm:
                # KICE's italic set has no j / o (never used in 17 papers; the code-point pattern gives E0EE / E0F3,
                # absent from every KICE PDF's embedded font): drawn upright as before, reported
                _unk('no italic ' + c)
            if rm and c.isalpha() and c.isascii():
                out.append(('g', ord(c) if c.isupper() else UPRIGHT_LC[c]))
            else:
                out.append(('g', ITALIC.get(c) or ((ord(c) if angle else CAPS.get(c, ord(c)) if trig and not _CTX['point'] else cap_code(src, i - 1, c)) if 'A' <= c <= 'Z' else None) or DIGIT.get(c) or SYM.get(c)
                            or CMD.get({'·': 'cdot', '×': 'times', '≤': 'le', '≥': 'ge', '∞': 'infty', '→': 'to'}.get(c, ''))
                            or ord(c)))
    return out


def _bar_close(src, i):
    """src[i] == '|': index of the next bar at the same brace depth (its closer), else -1"""
    d, j = 0, i + 1
    while j < len(src):
        ch = src[j]
        if ch == '\\':
            if re.match(r'\\(left|right)(?![A-Za-z])', src[j:]): return -1
            j += 2; continue
        if ch == '{': d += 1
        elif ch == '}':
            d -= 1
            if d < 0: return -1
        elif ch == '|' and d == 0:
            return j
        j += 1
    return -1


def cap_code(src, i, c):
    """glyph for capital c at src[i] (see CAPS)"""
    if _CTX['point']: return ord(c)                       # \overline{AB}, \overrightarrow{AX}: points
    nxt = src[i + 1:i + 2]
    if nxt == '(' and c not in 'FGHP':
        # 'S(4,0)', 'N(m,5^{2})': a capital before coordinates is a point (KICE lines: 82 of 82);
        # F(x) / F(c, 0) and P( ) keep their own rules below
        j = src.find(')', i)
        if j > 0 and ',' in src[i:j]: return ord(c)
    if _CTX['event']: return CAPS.get(c, ord(c))
    # the line's text named this letter elsewhere in the question (typeset.math_caps): '점 S' / '원 C', '넓이를 A'
    if c in _CTX['pset']: return ord(c)
    if c in _CTX['vset']: return CAPS.get(c, ord(c))
    if c in CAP_VAR: return CAPS.get(c, ord(c))
    if c in 'CR' and nxt == '_': return CAPS.get(c, ord(c))
    if c in 'FGH' and nxt == '(':                          # F(x) a function; F(c, 0) a point
        j = src.find(')', i)
        if j > 0 and ',' not in src[i:j]: return CAPS.get(c, ord(c))
    return ord(c)


def _brace_close(src, i):
    """i just after '\\{': index of the matching '\\}', or -1"""
    d, j = 1, i
    while j < len(src) - 1:
        if src.startswith('\\{', j): d += 1; j += 2; continue
        if src.startswith('\\}', j):
            d -= 1
            if d == 0: return j
            j += 2; continue
        j += 1
    return -1


# KICE cases extension piece by the gap between the two pieces it joins (em): (gap, origin below the upper piece,
# glyph size), medians from the PDFs' real (scaled) sizes, 112 pieces 
CASE_EXT = [(1.081, 0.320, 0.483), (1.244, 0.500, 0.752), (1.511, 0.807, 1.061), (1.598, 0.900, 1.142),
            (1.663, 0.975, 1.200), (1.707, 1.027, 1.238), (1.897, 1.240, 1.391), (2.304, 1.696, 1.666),
            (2.397, 1.802, 1.723), (4.609, 4.292, 2.752)]


def _case_ext(g):
    """(origin offset, size) in em for an extension joining pieces g em apart (linear between measured points)"""
    T = CASE_EXT
    if g <= T[0][0]: return T[0][1] * g / T[0][0], T[0][2] * g / T[0][0]
    for (g0, o0, s0), (g1, o1, s1) in zip(T, T[1:]):
        if g <= g1:
            t_ = (g - g0) / (g1 - g0)
            return o0 + t_ * (o1 - o0), s0 + t_ * (s1 - s0)
    g0, o0, s0 = T[-1]
    return o0 + (g - g0), s0 * g / g0


def _w(code, size):
    return ADV.get(code, 0.5) * size


def safe_src(src):
    """A formula the parser cannot take (unbalanced braces in a line file or the KICE text-layer rebuild, an empty cases)
    -> the nearest one it can: drop empty environments, then balance braces by dropping the unmatched ones."""
    t = re.sub(r'\\begin\{cases\}\s*\\end\{cases\}', '', src)
    out, depth = [], 0
    for ch in t:
        if ch == '{': depth += 1
        elif ch == '}':
            if depth == 0: continue
            depth -= 1
        out.append(ch)
    return ''.join(out) + '}' * depth


def layout(src, size, _toks=None):
    if src.startswith('\\varcaps'):
        # the text names it a curve, set, event, figure ...: its capitals are variables (see CAPS)
        return _in_ctx('event', src[8:].lstrip(), size)
    if src.startswith('\\ptcaps'):
        # the text names it a point, segment, triangle ...: its capitals are points
        return _in_ctx('point', src[7:].lstrip(), size)
    m = re.match(r'\\caps\{([A-Z]*)\}\{([A-Z]*)\}\s*', src)
    if m:
        # per-letter roles the question's text gave (typeset.math_caps): \caps{variables}{points}
        old = _CTX['vset'], _CTX['pset']
        _CTX['vset'], _CTX['pset'] = m.group(1), m.group(2)
        try:
            return layout(src[m.end():], size)
        finally:
            _CTX['vset'], _CTX['pset'] = old
    if _toks is None and not getattr(layout, '_inner', False):
        layout._inner = True
        try:
            # parse failures (unbalanced braces, a cut-off command ...) fall back to a repaired source, then to the bare
            # characters; both are reported to unknown_commands ('!parse-error', '!parse-error-raw')
            errs = (RecursionError, IndexError, KeyError, ValueError, AttributeError, TypeError)
            try:
                return _frac_lead(_lead(_layout(src, size)), size)
            except errs:
                _unk('!parse-error')
                try:
                    return _layout(safe_src(src), size)
                except errs:
                    _unk('!parse-error-raw')
                    return _layout(re.sub(r'[\\{}^_]', ' ', src).strip() or ' ', size)    # last resort: the characters as they are
        finally:
            layout._inner = False
    return _layout(src, size, _toks)


def _lead(b):
    """KICE's formula object starts at its leftmost glyph: a lim whose subscript is wider than 'lim', an arrow over the
    first letter, start there (lines opening with lim: ours 3.46 left of KICE)"""
    m = min((g[1] for g in b.glyphs), default=0.0)
    if m < -0.01:
        b.glyphs = [(c, x - m, *r) for c, x, *r in b.glyphs]
        b.rules = [(x - m, *r) for x, *r in b.rules]
        b.w -= m
    return b


def _frac_lead(b, size):
    """a formula that opens with a fraction keeps the fraction's own lead (FRAC_BEFORE_ATOM, 0.10 em) before its bar:
    KICE Hangul + space -> parts 8.35 against ours 7.12 (11 pairs); display / continuation lines that open with a
    fraction start their parts 2.8 right of a letter's place. Top level only."""
    if getattr(b, 'frac_start', False) or getattr(b, 'over_start', False):
        d = (FRAC_BEFORE_ATOM if getattr(b, 'frac_start', False) else OVER_LEAD) * size
        b.glyphs = [(c, x + d, *r) for c, x, *r in b.glyphs]
        b.rules = [(x + d, *r) for x, *r in b.rules]
        b.w += d
    return b


def _in_ctx(key, src, size):
    """layout src with a capital-letter context on (see cap_code)"""
    _CTX[key] += 1
    try:
        return layout(src, size)
    finally:
        _CTX[key] -= 1


def _layout(src, size, _toks=None):
    b = Box()
    x = 0.0
    last = None                 # code of the last base-size glyph (None at the start)
    after_script = False
    over_end = False            # the previous token was an \overline
    vec_end = False             # the previous token was an arrow: KICE spaces its neighbours by their own table
    vec_head, vec_lc = 0.0, False   # its head glyph's origin; a one-letter (small italic) arrow
    raise_next = None           # a superscript right after a tall thing sits higher: its baseline, em above ours
    toks = _toks if _toks is not None else tokens(src)
    k = 0
    while k < len(toks):
        t = toks[k]
        kind = t[0]
        ve, vec_end = vec_end, False
        oe, over_end = over_end, False
        rn, raise_next = raise_next, None
        if kind == 'g':
            u = t[1]
            _glyph_check(u)
            if ve and u == 0xE101:
                # '|\overrightarrow{QP}|^{2}': KICE's script baseline 0.647 em up (2 of 2), like after \overline
                raise_next = SCRIPT_RAISE_OVER
            if ve and u == 0xE101:
                x = vec_head + 0.332 * size     # '|' closing on an arrow: 0.332 em after the head's origin (KICE 38 of 47)
            elif ve and vec_lc and cls(u) in ('bin', 'rel', 'close'):
                # after a one-letter arrow the next glyph keys on the head: + - 0.59, = 0.58, ) 0.457 em (KICE medians, 36 / 37 / 9 arrows)
                x = vec_head + {'bin': 0.59, 'rel': 0.582, 'close': 0.457}[cls(u)] * size
            elif ve and last is not None:
                x += VEC_AFTER.get(u, gap(last, u)) * size
            elif oe and last is not None:
                x += OVER_AFTER.get(u, gap(last, u)) * size
            elif last is not None:
                if after_script:
                    x += AFTER_SCRIPT.get(cls(u), 0.087) * size
                else:
                    x += (gap(last, u) + wide_gap(last, u, size)) * size
                    if size < 9.0:
                        x += SCRIPT_GAP.get((cls(last), cls(u)), SCRIPT_GAP.get((cls(last), '*'), 0.0)) * size
                        x += SCRIPT_PAIR.get(f'{last:04X},{u:04X}', 0.0) * size
                        # lim under-scripts: after the arrow KICE keeps the
                        # plain table (ours was 0.45pt wide after '\to', 103 pairs, every target), and a closing side
                        # sign '+' ('0+', 'a+') sits 0.23pt further off (21 pairs; '-' already within 0.01)
                        if last == 0x2192:
                            x -= SCRIPT_GAP[('rel', '*')] * size
                        if u == 0xE048 and k == len(toks) - 1:
                            x += 0.031 * size
            b.put(u, x, dy(u) * size, size)
            x += ADV.get(u, 0.5) * size
            last, after_script = u, False
        elif kind == 'empty':
            pass
        elif kind == 'space':
            x += t[1] * size
        elif kind == 'text':
            if last is not None:
                x += 0.15 * size
            for ch in t[1]:
                if ch != ' ':
                    _glyph_check(ord(ch))
                    b.put(ord(ch), x, 0.0, size)
                x += (1.0 if font_of(ord(ch)) == 'kmj' else 0.33 if ch == ' ' else ADV[ord(ch)]) * size
            last, after_script = None, False
        elif kind == 'prime':
            # KICE (17 papers): the prime starts 0.128 em after an italic letter's advance (0.068 after a
            # capital); the next glyph's origin is 0.273 em on for '(' (137), 0.39 a capital, 0.447 a relation
            # after a slanted variable capital (E000+) 0.22 em (KICE: S' 0.239, F' 0.207; 3 primes)
            # upright F then the prime (F' focus, 66 measured): KICE uses one step per paper, origin to origin 0.611 em
            # (2023_9월, 2024_6월, 2025_9월~2027_9월 but 2026_수능) or 0.736 (the other older papers); 6 of the 7 papers
            # from 2025_9월 take 0.611 -> 0.611 - adv(F) 0.625 = -0.014 em (was the all-capital median 0.068: a step
            # of 0.693 no paper uses)
            x += (0.22 if last is not None and 0xE000 <= last <= 0xE019 else -0.014 if last == 0x46
                  else 0.068 if last is not None and cls(last) == 'cap' else 0.128) * size
            # after an upright capital the prime sits 0.73 pt (0.066 em) under the capital's origin, which is raised by
            # dy(c) = -0.066 for every measured capital: the prime is on the digit baseline (KICE F' 22 of 24 within
            # 0.01 pt, 2022~2027; the old 0.37 pt drop after F G P came from their half-size dy, now corrected above)
            py = (dy(last) + 0.066) * size if last is not None and 0x41 <= last <= 0x5A else 0.0
            np_ = 1
            while k + 1 < len(toks) and toks[k + 1][0] == 'prime':
                np_ += 1; k += 1
            # a double prime is KICE's one glyph U+2033 at the prime's place, the next '(' 0.410 em after its origin
            # (f″(π), 2026_9월 p15: the only one, 0.137 more than after a prime); other neighbours: the prime's table
            # + 0.137. Three or more: no KICE sample, reported, the rest as primes touching (advance 0.27 em)
            b.put(0x2033 if np_ >= 2 else 0x2032, x, py, size)
            if np_ >= 3:
                _unk("prime x%d" % np_)
                for _ in range(np_ - 2):
                    x += 0.4365 * size if _ == 0 else ADV[0x2032] * size
                    b.put(0x2032, x, py, size)
            nt = toks[k + 1] if k + 1 < len(toks) else None
            nc = 'open' if nt and nt[0] == 'paren' else cls(nt[1]) if nt and nt[0] == 'g' else None
            x += ({'cap': 0.39, 'rel': 0.447, 'it': 0.39}.get(nc, 0.273) + (0.137 if np_ == 2 else 0.0)) * size
            last, after_script = None, False          # the step above is the whole gap
        elif kind in ('sup', 'sub'):
            r, d = SUP if kind == 'sup' else SUB
            g = (PAIRS['supgap'] if kind == 'sup' else PAIRS['subgap']).get(cls(last) if last else 'it', 0.05)
            x += g * size if last is not None else 0.0
            # A^{C}, the complement: KICE's C is the variable glyph (16 of 16 on its lines)
            sb = _in_ctx('event', t[1], size * r) if kind == 'sup' and t[1].strip() == 'C' else layout(t[1], size * r)
            # a fraction in a superscript (9^(1/4), 16 in KICE): its denominator sits where a plain superscript's
            # baseline would (-0.437 em), the numerator at -1.324 em, so the whole fraction rises 0.444 em 
            lift = 0.444 * size if kind == 'sup' and getattr(sb, 'has_frac', False) else 0.0
            # after a tall closing bracket or an \overline the superscript rises with it (raise_next)
            # (not for a superscript holding a fraction: '(\frac{5}{\sqrt[3]{25}})^{\frac{3}{2}}', KICE's one sample,
            # rises 0.195 em more than its plain lift where this rule gives 0.66: kept at the plain lift)
            rise = max(0.0, rn - SUP[1]) * size if rn and not getattr(sb, 'has_frac', False) else 0.0
            b.add(sb, x, (-d if kind == 'sup' else d) * size - lift - (rise if kind == 'sup' else 0.0))
            # x_1^2: KICE never stacks a sub and a sup at the same x (2022~ papers, 9 of 9). 'x_{1}{}^{2}' (the
            # converter writes it when KICE's sup starts where the sub ends: 2027 수능 20, 3 of 9) puts the sup right
            # after the sub; plain 'x_{1}^{2}' puts it 0.25 em right of the sub's start (the other 6: 0.17~0.34 em,
            # median 0.25). A sup followed by a sub (no sample) still stacks
            nxt = k + 2 if k + 2 < len(toks) and toks[k + 1][0] == 'empty' else k + 1
            if nxt < len(toks) and toks[nxt][0] in ('sup', 'sub') and toks[nxt][0] != kind:
                t2 = toks[nxt]
                r2, d2 = SUP if t2[0] == 'sup' else SUB
                sb2 = layout(t2[1], size * r2)
                off = (sb.w if nxt == k + 2 else 0.25 * size) if kind == 'sub' else 0.0
                b.add(sb2, x + off, (-d2 if t2[0] == 'sup' else d2) * size - (rise if t2[0] == 'sup' else 0.0))
                # after 'x_{1}{}^{2}' KICE leaves 0.72pt more before a '-' than after a plain sup (2.94 vs 2.22pt,
                # 3 of 3 in 2027 수능 20 against 111 plain ones)
                x += max(sb.w, off + sb2.w) + (0.065 * size if nxt == k + 2 else 0.0)
                k = nxt
            else:
                x += sb.w
            after_script = True
        elif kind == 'frac':
            bn, bd = layout(t[1], size), layout(t[2], size)
            bw = max(bn.w, bd.w) + FR['extra'] * size
            if last is not None:
                # KICE medians by what precedes: + - 0.233 (277), relations 0.278 (263), a function name 0.106
                x += {'bin': 0.233, 'rel': 0.278, 'fn': 0.106, 'punct': 0.414, 'other': 0.425, 'it': 0.55,
                      'cap': 0.55}.get(cls(last), FRAC_BEFORE_ATOM) * size
            yo = FRAC_ORIGIN * size
            b.rules.append((x, yo - BAR_INK[1] * size, bw, (BAR_INK[1] - BAR_INK[0]) * size))
            b.has_frac = True
            # KICE (1,900 fractions, 17 papers): a superscript in the denominator pushes it 0.172 em further
            # down (0.348 -> 0.52 em under the bar), a subscript in the numerator lifts it 0.2 em; the bar stays
            dsup = any(g[3] < 0.9 * size and g[2] < -0.1 * size for g in bd.glyphs)
            nsub = any(g[3] < 0.9 * size and g[2] > 0.05 * size for g in bn.glyphs)
            # a fraction in the numerator (alone or in brackets) or a fraction / \overline in the denominator: KICE
            # moves that part away from the bar by how far it reaches past a plain line (numerator depth over 0.25 em,
            # denominator height over 0.75 em) less 0.02 em. Measured: '\frac{\frac{5}{n}+\frac{3}{n^{2}}}{\frac{1}{n}-..}'
            # (2022_수능) and '\frac{(\frac{1}{2})^{n}+..}{(\frac{1}{2})^{n+1}+..}' (2025_6월): pushes 0.81 / 0.62 up,
            # 0.68 / 0.86 down, this rule within 0.05 em; 3 \overline denominators 0.14~0.20 (rule 0.17). The same rule
            # gives the measured ones above (subscript 0.17 vs 0.2, superscript 0.18 vs 0.172), which keep their values.
            # Before, inner fractions crossed the bar and an overline touched it.
            # An arrow in the denominator (no sample): the overline's push + 0.075 em, its ink being that much higher
            def _has(src_, kinds):
                return any(tk[0] in kinds or (tk[0] == 'paren' and '\\frac' in tk[2] and 'frac' in kinds)
                           for tk in tokens(src_))
            nup = max(0.2 if nsub else 0.0, bn.desc / size - 0.25 - 0.02 if _has(t[1], ('frac',)) else 0.0)
            dtop = max([bd.asc] + [-r_[1] for r_ in bd.rules])       # an overline's rule is not in asc
            ddn = max(0.172 if dsup else 0.0, dtop / size - 0.75 - 0.02 if _has(t[2], ('frac', 'over', 'arc')) else 0.0,
                      0.235 if _has(t[2], ('vec',)) else 0.0)
            n0_ = len(b.glyphs)
            b.add(bn, x + (bw - bn.w) / 2, yo - (FR['num'] + nup) * size)
            # numerator glyphs: typeset.eq_obj gives them a taller HWP box (FRAC_NUM_AL)
            b.tags[n0_:] = [tg_ or 'fnum' for tg_ in b.tags[n0_:]]
            b.add(bd, x + (bw - bd.w) / 2, yo + (FR['den'] + ddn) * size)
            # gap to the next glyph, KICE medians: + - 0.223 (106), relations 0.348 (101), else 0.098
            nt = toks[k + 1] if k + 1 < len(toks) else None
            nc = cls(nt[1]) if nt and nt[0] == 'g' else None
            x += bw + {'bin': 0.223, 'rel': 0.348, 'punct': 0.223}.get(nc, FRAC_AFTER) * size
            last, after_script = None, False      # the step above is the whole gap to the next glyph
        elif kind == 'sqrt':
            body = layout(t[1], size)
            tall = body.asc > 0.8 * size or any(g[3] < 0.9 * size for g in body.glyphs)
            rs = S('sqrt.rad_size_tall', 1.3) if tall else S('sqrt.rad_size_flat', 1.0)
            # gap before the radical, KICE medians by what precedes (17 papers)
            if after_script:
                x += 0.255 * size
            elif last is not None:
                x += {'digit': -0.022, 'open': -0.052, 'punct': 0.316, 'rel': 0.18, 'it': 0.008, 'bin': 0.13,
                      'cap': 0.008}.get(cls(last), 0.1) * size
            if t[2]:
                # n-th root index, KICE (10 indices, 17 papers): ROOT_INDEX em (5.52 pt to 2025, 6.0 in 2027), origin
                # 0.2065 em right of the radical's, baseline 0.47 em above the body's (was 0.6 em at x+0, -0.45 em)
                ib = layout(t[2], size * ROOT_INDEX)
                b.add(ib, x + 0.2065 * size, -0.47 * size)
                x += max(0.0, ib.w - 0.35 * size)
            rdy = S('sqrt.rad_dy', 0.076) * size
            sy = max(1.0, (body.asc + body.desc) / (0.95 * size)) if tall else 1.0
            if tall and '\\frac' in t[1]:
                # a root over a fraction: KICE stretches the radical from 0.172 em above the body to 0.145 em above
                # its bottom, ink by the font's E05C box (-0.1963 .. 0.8018 em). KICE text matrices, all 5 such
                # formulas (2022_9월, 2023_9월, 2025_9월 x2, 2025_수능; none in 2026~2027, so not checked on held-out
                # papers): y-scale 28.08 / 26.28 pt, origin 4.81 / 3.36 below the baseline -> ink top 17.70 above
                # in all 5, bottom 1.56~1.66 above the body's (mathtune/tmrad.py); before, the scale came from the
                # body height and the origin stayed at the plain one, 4.2~5.7 pt too high (column tops 1.9~3.7 low)
                top_, bot_ = body.asc + 0.172 * size, body.desc - 0.145 * size
                H_ = (top_ + bot_) / (0.8018 + 0.1963)
                b.put(0xE05C, x, -top_ + 0.8018 * H_, rs * size, H_ / (rs * size))
            else:
                b.put(0xE05C, x, rdy - (sy - 1) * 0.0, rs * size, sy if tall else 1.087)    # KICE Tm 1.0 x 1.087 (449)
            bx0 = x + S('sqrt.bar_dx', 0.93) * size * (rs if not tall else 1.0)
            ink = max(S('sqrt.bar_ink_above', 0.82) * size, body.asc + 0.08 * size)
            th = (BAR_INK[1] - BAR_INK[0]) * size
            # in a script the body starts 0.056 em further (KICE radical-to-digit step 1.008 em, 16 of 16)
            bodyx = bx0 + (S('sqrt.body_dx', 0.02) + (0.056 if size < 9.0 else 0.0)) * size
            b.add(body, bodyx, 0.0)
            bw = body.w + S('sqrt.bar_extra', 0.1) * size + (bodyx - bx0)
            b.rules.append((bx0, -ink - th / 2, bw, th))
            x = bx0 + bw
            # gap from the vinculum's end to the next glyph, by its class
            nt = toks[k + 1] if k + 1 < len(toks) else None
            nc = 'open' if nt and nt[0] == 'paren' else cls(nt[1]) if nt and nt[0] == 'g' else None
            x += (AFTER_SQRT_TALL.get(nc, AFTER_SQRT.get(nc, 0.0)) if tall else AFTER_SQRT.get(nc, 0.0)) * size
            last, after_script = None, False
        elif kind == 'over':
            # \overline{AB} is a segment (points); \overline{X} a sample mean (a variable: X keeps E017)
            body = _in_ctx('point', t[1], size) if len(re.findall(r'[A-Z]', t[1])) >= 2 else layout(t[1], size)
            ink = max(S('over.ink_above', 0.92) * size, body.asc + 0.1 * size)
            th = (BAR_INK[1] - BAR_INK[0]) * size
            if last is not None:
                x += OVER_BEFORE.get(last, gap(last, body.glyphs[0][0]) if body.glyphs else 0.05) * size
                if OVER_WIDE_BEFORE and cls(last) in ('rel', 'bin'):
                    x += WIDE_STEP * size
            ox = x + S('over.dx', 0.0) * size
            b.add(body, x, 0.0)
            b.rules.append((ox, -ink - th / 2, body.w + S('over.extra', 0.0) * size, th))
            x += body.w
            last, after_script = (body.last if hasattr(body, 'last') else None), False
            over_end = True
            raise_next = SCRIPT_RAISE_OVER
        elif kind == 'hat':
            # KICE's hat (2011 수능 가형 4 times) is its own glyph E063 at 12 pt, origin 0.42 pt left of the letter's and
            # 2.8 pt higher; the measured glyph table (EQSET) lacks it, so LM Math U+02C6 at 1.087 size, centred on the letter
            # and lifted as far as the letter reaches over x-height. Spaced like the letter alone.
            body = layout(t[1], size)
            if last is not None and body.glyphs:
                x += gap(last, body.glyphs[0][0]) * size
            b.add(body, x, 0.0)
            hs = 1.087 * size
            b.put(0x02C6, x + body.w / 2 - ADV[0x02C6] * hs / 2, -max(0.0, body.asc - 0.75 * size) - 0.05 * size, hs)
            x += body.w
            last, after_script = (body.last if hasattr(body, 'last') else None), False
        elif kind == 'arc':
            # arc AB (호): KICE prints none (its papers write '호 AB' as text: 19 lines, no mark), so the shape is TeX's
            # (i.upmath.me \overset{\frown}{\mathrm{AB}}, 10.95 pt, ink rasterized):
            # the frown is not stretched, ink 0.689 em wide (0.47 of the AB box), 0.188 em tall, stroke 0.038 em
            # (KICE's own bar 0.040), its ink bottom 0.293 em over the capitals' ink top, centred on the base.
            # Drawn with LM Math U+2322 (ink 0.055..0.945 em wide, 0.130..0.380 em up at 1 em), scaled to that box;
            # wider bases (3+ letters) widen it in proportion. Neighbours spaced like a segment (\overline).
            body = _in_ctx('point', t[1], size) if len(re.findall(r'[A-Z]', t[1])) >= 2 else layout(t[1], size)
            if last is not None:
                x += OVER_BEFORE.get(last, gap(last, body.glyphs[0][0]) if body.glyphs else 0.05) * size
            b.add(body, x, 0.0)
            aw = max(0.689 * size, 0.4726 * body.w)
            sx, sy = aw / (0.89 * size), 0.188 / 0.25
            bot = body.asc - 0.083 * size + 0.293 * size      # caps' ink top = asc - 0.083 em (dy -0.066, ink 0.667)
            asc0 = b.asc
            b.put(0x2322, x + body.w / 2 - 0.5 * sx * size, -(bot - 0.130 * sy * size), size, sy, sx)
            b.asc = max(asc0, bot + 0.188 * size)
            x += body.w
            last, after_script = (body.last if hasattr(body, 'last') else None), False
            over_end = True
            raise_next = SCRIPT_RAISE_OVER
        elif kind == 'circ':
            # circled label: KICE's precomposed glyph in its text face (see CIRCFONT). The 658 choice labels: text
            # 11.19 pt against formulas' 11.01 (x 1.016), Tm scaled 0.975 wide x 1.025 tall (advance 0.975 em; ink
            # 0.88 x 0.917 em of 11.19, top 0.812 / bottom 0.105 em), the converted face raised 0.05 em; spaced like \text
            gs, gx_, gy_ = 1.016 * size, 0.975, 1.025
            if last is not None:
                x += 0.15 * size
            b.put(t[1], x, -0.05 * size, gs, gy_, gx_)
            x += ADV[t[1]] * gs * gx_
            last, after_script = None, False
        elif kind == 'boxed':
            # a box round an item: KICE's blank boxes. Path 0.36 pt; its size changes from paper to paper (32 boxes in
            # 7 papers, losscheck.blank_boxes + char origins; em of the 11.19 pt label): side padding / top above
            # the baseline / bottom below -- BOXED_GEOM by EXAM_YEAR (and EXAM_NO for 2027). The relation/+ gaps
            # before it: 2022 수능 p5 (3 / 1 boxes); the next glyph 0.13 em after it (3).
            pad, topk, botk = BOXED_GEOM
            body = _layout_noblank(t[1], size)
            th = 0.0327 * size
            if last is not None:
                x += {'rel': 0.148, 'bin': 0.268}.get(cls(last), 0.13) * size
            # taller content pushes the edges out by how far it passes a plain label '(가)' (asc 0.794, desc 0.25 em)
            top = topk * size + max(0.0, body.asc - 0.794 * size)
            bot = botk * size + max(0.0, body.desc - 0.25 * size)
            b.add(body, x + pad * size, 0.0)
            x1 = x + body.w + 2 * pad * size
            for r_ in ((x - th / 2, -top - th / 2, x1 - x + th, th), (x - th / 2, bot - th / 2, x1 - x + th, th),
                       (x - th / 2, -top - th / 2, th, top + bot + th), (x1 - th / 2, -top - th / 2, th, top + bot + th)):
                b.rules.append(r_)
            b.asc, b.desc = max(b.asc, top + th / 2), max(b.desc, bot + th / 2)
            x = x1 + (0.13 * size if k + 1 < len(toks) else th / 2)
            last, after_script = None, False
        elif kind == 'vec':
            body = _in_ctx('point', t[1], size)
            lc1 = len(body.glyphs) == 1 and 0xE0E5 <= body.glyphs[0][0] <= 0xE0FE
            if last is not None:
                # '|' then one small letter: the letter 0.647 em after the bar's origin (KICE 7 of 18; capitals 0.522)
                x += (0.153 if lc1 and last == 0xE101 else VEC_BEFORE.get(last, gap(last, body.glyphs[0][0]) if body.glyphs else 0.05)) * size
            # KICE draws the arrow as two glyphs (130 two-letter arrows, 17 papers): the shaft
            # E06D stretched in x to (0.598 W + 0.804) em from 0.022 em before the body, and the head E06E unscaled
            # at 0.911 W - 0.193 em (W = body width in em; both fits within 0.03 em); origins 0.391 em up
            b.add(body, x, 0.0)
            W = body.w / size
            vy = -0.391 * size - max(0.0, body.asc - 0.75 * size)
            hx = x + (0.911 * W - 0.193) * size
            if lc1:
                # one italic small letter (134 in KICE): the arrow sits higher, head 0.25 em after the letter's origin
                # (a, p 0.315; u 0.38: 45 of 67 such arrows)
                vy, hx = -0.457 * size, x + {0xE0E5: 0.315, 0xE0F4: 0.315, 0xE0F9: 0.38}.get(body.glyphs[0][0], 0.25) * size
            b.put(0xE06D, x - 0.022 * size, vy, size, 0.995, 1.621 * W + 0.433)    # x-scale from the PDF Tm
            b.put(0xE06E, hx, vy, size)
            vec_head, vec_lc = hx, lc1
            x += body.w
            last, after_script = (body.last if hasattr(body, 'last') else None), False
            vec_end = True
            raise_next = SCRIPT_RAISE_OVER      # '\overrightarrow{AB}^{2}': no KICE sample, as after \overline
        elif kind == 'op':
            name = t[1]
            # limits that follow
            sub = sup = None
            while k + 1 < len(toks) and toks[k + 1][0] in ('sub', 'sup'):
                k += 1
                if toks[k][0] == 'sub': sub = toks[k][1]
                else: sup = toks[k][1]
            if last is not None:
                # gap before the operator, KICE medians: lim after + - x 0.311 (18), after a relation 0.34;
                # sum after + - 0.217 (19), relation 0.319, '(' 0.255; the integral takes the sum's
                c_ = 'script' if after_script else cls(last)
                tab = {'bin': 0.311, 'rel': 0.34} if name == 'lim' else {'bin': 0.217, 'rel': 0.319, 'open': 0.255}
                x += (tab.get(c_, 0.1 if after_script else 0.15) + (0.0 if after_script else wide_gap(last, None, size))) * size
            if name == 'sum':
                os_ = S('sum.size', 1.79) * size
                ow = _w(0xE067, os_)
                ls = S('sum.lim_size', 0.674) * size
                bs_ = layout(sub, ls) if sub else None
                bp = layout(sup, ls) if sup else None
                W = max([ow] + [bb.w for bb in (bs_, bp) if bb])
                cx = x + W / 2
                b.put(0xE067, cx - ow / 2, S('sum.dy', 0.27) * size, os_)
                if bs_: b.add(bs_, cx - bs_.w / 2 + S('sum.sub_center_dx', 0) * size, S('sum.sub_dy', 0.91) * size)
                if bp: b.add(bp, cx - bp.w / 2 + S('sum.sup_center_dx', 0) * size, S('sum.sup_dy', -1.1) * size)
                x += W + S('sum.gap_after', 0.1) * size
            elif name == 'int':
                # KICE's integral is 21.96 pt (1.989 em) in 81 of 83 signs (17 papers, all pages); the other 2
                # are 27.96 pt (2.533 em), both signs of the one formula (2027 9월 p16) that holds a fraction with a
                # script in it ('\frac{2^{4g(x)}g'(x)}{x}'); fractions of plain terms keep 21.96 ('\frac{x+2}{x+1}',
                # '\frac{1}{g'(f(x))f(x)}'). Big sign: origin 0.375 em down, limits at 1.2935 / 1.565 em, top -1.185 em
                # every fraction of the formula counts, not only the integrand's: in KICE's one sample both signs are
                # big, also the first, '\int _{f(1)}^{f(3)}g(x)dx' with no fraction of its own
                big = any(tk[0] == 'frac' and re.search(r'[\^_]|\\frac', tk[1] + tk[2]) for tk in toks)
                os_ = 2.5326 * size if big else S('int.size', 1.6) * size
                b.put(0xE05B, x, (0.375 if big else S('int.dy', 0.2)) * size, os_)
                ls = SUP[0] * size
                end = x + _w(0xE05B, os_)
                sbx = 1.2935 if big else S('int.sub_dx', 0.6)
                spx, spy = (1.565, -1.185) if big else (S('int.sup_dx', 0.9), S('int.sup_dy', -0.75))
                if sub:
                    bs_ = layout(sub, ls); b.add(bs_, x + sbx * size, S('int.sub_dy', 0.4) * size)
                    end = max(end, x + sbx * size + bs_.w)
                if sup:
                    bp = layout(sup, ls); b.add(bp, x + spx * size, spy * size)
                    end = max(end, x + spx * size + bp.w)
                x = end + S('int.gap_after_limits', 0.1) * size
            else:   # lim
                # KICE (129 lims): the letters at 1.196 em, touching, their baseline 0.09 em
                # under the body's; the subscript (0.674) centred under them, its baseline 0.783 em under theirs;
                # the next glyph 0.105 em after whichever ends later
                lx, ly, lsz = x, 0.09 * size, 1.196 * size
                for ch in 'lim':
                    b.put(ord(ch), x, ly, lsz, tag='lim')
                    x += _w(ord(ch), lsz)
                lw = x - lx
                end = x
                # what follows decides the step: a fraction 0.105 em after
                # whichever ends later (41 of 41 within 0.4pt); anything else 0.129 em after 'lim' (4) or, when the
                # script is wider (55), just past the script's last glyph: '-' 0.034, '+' 0.020, '∞' 0.005 em
                # (KICE 0.38 / 0.22 / 0.05pt; the old 0.105 em set f, g, S, '(' ~1pt too far: '(가)' box of 2022 수능 22)
                nt_ = toks[k + 1][0] if k + 1 < len(toks) else None
                step = 0.105 if nt_ in (None, 'frac') else 0.129
                x = end + step * size
                if sub:
                    bs_ = layout(sub, 0.674 * size)
                    sx0 = lx + lw / 2 - bs_.w / 2
                    n0_ = len(b.glyphs)
                    b.add(bs_, sx0, ly + 0.783 * size)
                    b.tags[n0_:] = ['limsub'] * (len(b.glyphs) - n0_)
                    lastc = max(bs_.glyphs, key=lambda g_: g_[1])[0] if bs_.glyphs else None
                    tail = 0.105 if nt_ in (None, 'frac') else {0xE046: 0.034, 0xE048: 0.020, 0x221E: 0.005}.get(lastc, 0.105)
                    x = max(x, sx0 + bs_.w + tail * size)
            last, after_script = None, False
        elif kind == 'paren':
            o, inner, c, stretch = t[1], t[2], t[3], t[4]
            od = {'\\{': '{', '\\}': '}', '.': None}.get(o, o)
            cd = {'\\{': '{', '\\}': '}', '.': None}.get(c, c)
            # \lfloor \langle ...: their CMD glyph (Latin Modern; KICE has none), sized like a bracket; '\|' the double
            # bar U+2016 (it was drawn as a single bar)
            dcode = lambda d_: SYM.get(d_) or (0x2016 if d_ == '\\|' else CMD.get(d_[1:]) if d_.startswith('\\') else None)
            uo, uc = dcode(od) if od else None, dcode(cd) if cd else None
            bi = _in_ctx('event', inner, size) if (last == 0x50 and o == '(') else layout(inner, size)
            tall = any(g[3] < size * 0.9 for g in bi.glyphs) or bi.asc > 0.85 * size
            if getattr(bi, 'has_frac', False) and bi.desc < 1.2 * size:
                # a fraction inside (KICE 34 pairs): the glyph at 1.529 em (1.583 when the
                # denominator reaches deeper), its origin 0.36 em under the line (0.43 / 0.5 deeper)
                d_ = bi.desc / size
                psz, ddy = (1.529, 0.36) if d_ <= 0.93 else (1.529, 0.43) if d_ <= 1.0 else (1.583, 0.5)
                sy = None
            elif stretch and (bi.asc + bi.desc) > 1.3 * size:
                sy = (bi.asc + bi.desc) / (1.0 * size)
                ddy = (bi.desc - bi.asc) / 2 + 0.25 * size * sy - 0.0
                sy, ddy = sy, ddy / size
            else:
                # KICE parentheses are the bracket glyph at a larger size (not stretched), by what is inside
                # (2,410 pairs in 19 math papers): plain 1.011 / -0.027 em,
                # subscripts inside 1.106 / +0.131, superscripts 1.091 / -0.065, both 1.211 / +0.095
                small = [g for g in bi.glyphs if g[3] < size * 0.9]
                has_sub = any(g[2] > 0.05 * size for g in small); has_sup = any(g[2] < -0.1 * size for g in small)
                psz, ddy = ((1.211, 0.095) if has_sub and has_sup else (1.106, 0.131) if has_sub
                            else (1.091, -0.065) if has_sup else (1.011, -0.027))
                sy = None
                if not small and any(g[0] == 0xE06E for g in bi.glyphs):
                    # an arrow inside ('|\overrightarrow{AB}|', '(\overrightarrow{PQ}\cdot ...)'): KICE's Tm y-scale
                    # 1.223 (13.5 / 11.04) and the origin 0.071 em up (first 80 arrow formulas of the 17 papers: bars 74 of 74 and
                    # parentheses 44 of 48 scaled ones at -0.071 / -0.076 em, the modes 0.05 pt apart; mathtune/tm.py).
                    # Before: the plain size, 0.49 pt low (parentheses) / 0.79 pt low (bars)
                    sy, ddy = 1.223, -0.071
            # KICE scales brackets in y only (PDF Tm 1.0 x 1.022 / 1.223 / 1.19 / 2.337 ...): the sizes above are the
            # text layer's geometric mean, so the vertical scale is their square and the advance stays unscaled (pscale 1.0)
            if sy is None:
                sy = psz * psz
            pscale = 1.0
            # a proof blank '(가)' inside a formula: KICE pads it 0.68 em before and 0.72 em after (5 formulas:
            # 6.6~7.7 / 5.0~8.2 pt; 'B((가),-sin a)' was 15 pt short) and sets its parentheses 0.05 em lower
            # (bare '(가)' too: Hangul becomes text by itself)
            blank = (o == '(' and not _NOBLANK[0]
                     and re.fullmatch(r'\s*(\\text\{[가-힣]\}|[가-힣])\s*', inner) is not None)
            if blank:
                x += 0.68 * size       # also first in a bracket: 'B((가), ...)' pads after the outer '('
                ddy += 0.05
            if uo:
                if last is not None:
                    x += (AFTER_SCRIPT['open'] if after_script else gap(last, uo) + wide_gap(last, uo, size)) * size
                b.put(uo, x, ddy * size, size, sy)
                x += ADV[uo] * size * pscale
            first = next((g for g in bi.glyphs if g[1] == min(h[1] for h in bi.glyphs)), None)
            if uo == SYM['{']:
                # KICE braces (180): the next glyph's origin 0.478 em after the brace's, whatever its size
                x += (0.478 - ADV[uo] * pscale) * size
            else:
                x += (VEC_BEFORE.get(uo, 0.0) if (uo and getattr(bi, 'vec_start', False))
                      else gap(uo, first[0]) + (SCRIPT_GAP.get((cls(uo), cls(first[0])), 0.0) if size < 9.0 else 0.0)
                      if (first and uo) else 0) * size
                if uo == 0xE044 and re.match(r'\s*\\overline\{[A-Z]\}', inner):
                    x += OVER_OPEN_VAR * size      # 'P(\overline{X}...' (see OVER_OPEN_VAR)
            b.add(bi, x, 0.0)
            x += bi.w
            lastin = bi.last if hasattr(bi, 'last') else None
            if uc:
                if uc == SYM['}']:
                    x += (0.004 if getattr(bi, 'after_script', False) else -0.022) * size      # KICE braces (132 / 35)
                else:
                    x += (VEC_AFTER.get(uc, 0.0) if getattr(bi, 'vec_end', False) else gap(lastin, uc) + (
                        SCRIPT_GAP.get((cls(lastin), cls(uc)), 0.0) if size < 9.0 else 0.0) if lastin else 0) * size
                b.put(uc, x, ddy * size, size, sy)
                x += ADV[uc] * size * pscale
                if uc in BRACKET_INK_TOP:
                    raise_next = BRACKET_INK_TOP[uc] * sy - ddy - SCRIPT_UNDER_TOP
            if blank:
                # before a binary operator less: 'l=(가)\times k' 5.0 pt against 7.9~8.2 before ',' or ')' (also
                # last in a bracket: 'tan((다))')
                nt = toks[k + 1] if k + 1 < len(toks) else ('end',)
                x += (0.37 if nt[0] == 'g' and cls(nt[1]) in ('bin', 'rel') else 0.72) * size
            last, after_script = uc, False
        elif kind == 'matrix':
            # KICE 행렬 (older papers, measured on 2015 수능 B 1·6, 2013 9월 가 1, 2014 6월 A 2·8): rows 1.168 em apart
            # (plus any extra depth / height over a digit's), centred on the baseline; entries right-aligned in their
            # column (centred where the column holds a fraction), columns 0.668 em apart; first entry 0.462 em after '(' and ')' 0.107 em after the last; the
            # parentheses are E044 / E045 stretched in y over [first row top - 0.096 em, last row bottom - 0.091 em]
            # (2 plain rows: KICE ink -1.427 .. +0.747 em)
            rows = [[layout(cell.strip(), size) for cell in r] for r in t[1]]
            n, ncol = len(rows), max(len(r) for r in rows)
            asc = [max(c.asc for c in r) / size for r in rows]; dsc = [max(c.desc for c in r) / size for r in rows]
            ys = [0.0]
            for i in range(1, n):
                ys.append(ys[-1] + (1.168 + max(0.0, dsc[i - 1] - 0.25) + max(0.0, asc[i] - 0.75)) * size)
            ys = [y - (ys[0] + ys[-1]) / 2 for y in ys]
            colw = [max((r[j].w for r in rows if j < len(r)), default=0.0) for j in range(ncol)]
            top = ys[0] / size - max(asc[0], 0.75) - 0.096
            bot = ys[-1] / size + max(dsc[-1], 0.25) - 0.091
            k_ = (bot - top) / 0.951            # this font's E044 ink: 0.795 em over the origin, 0.156 under, per unit y-scale
            y0 = (top + 0.795 * k_) * size
            if last is not None:
                x += gap(last, 0xE044) * size
            b.put(0xE044, x, y0, size, k_)
            cx = x + 0.462 * size
            for yy, r in zip(ys, rows):
                xx = cx
                for j in range(ncol):
                    if j < len(r):
                        # right-aligned ('2' over '-1', 2013 9월 가 1); a column with fractions centred (2013 9월 가 8)
                        fr = any(j < len(r_) and '\\frac' in t[1][ri][j] for ri, r_ in enumerate(rows))
                        b.add(r[j], xx + (colw[j] - r[j].w) / (2 if fr else 1), yy)
                    xx += colw[j] + (0.668 * size if j < ncol - 1 else 0.0)
            x = cx + sum(colw) + 0.668 * size * (ncol - 1) + 0.107 * size
            b.put(0xE045, x, y0, size, k_)
            x += ADV[0xE045] * size
            last, after_script = 0xE045, False
        elif kind == 'cases':
            # KICE cases (63 two-row cases, 17 papers): consecutive rows 1.178 (depth of the
            # upper + height of the lower, em) + 1.103 em apart (fit within 0.05 em), centred on the baseline; brace
            # top piece E078 0.386 em over the first row, bottom E07A 0.325 em under the last, middle E079 0.049 em
            # up; one extension E07B per half, its size and place by the gap between the pieces (CASE_EXT, PDF sizes);
            # brace 0.304 em after the previous glyph, rows from brace + 0.974 em, condition column 1.37 em after the
            # widest row (median of 63; authors' spacing varies 1.0~1.7).
            # Row constant 1.103 -> 1.074 em (mathtune/casefit.py on ry12.pkl, two-row cases with matching glyphs):
            # ours were 0.35pt too far apart (tune median, n=26) and 0.40pt (hold 2026~2027, n=5); 1.074 = tune median
            # of (KICE pitch - 1.178 x (dsc+asc)) over the 20 rows within 1pt (hold median 1.095, n=4); rows within
            # 0.3pt tune 7 -> 16 of 26, hold 1 -> 2 of 5
            rows = [[layout(cell.strip(), size) for cell in r] for r in t[1]]
            n = len(rows)
            asc = [max(c.asc for c in r) / size for r in rows]; dsc = [max(c.desc for c in r) / size for r in rows]
            ys = [0.0]
            for i in range(1, n):
                ys.append(ys[-1] + (1.178 * (dsc[i - 1] + asc[i]) + 1.074) * size)
            ys = [y - ys[-1] / 2 for y in ys]
            if last is not None:
                x += 0.304 * size
            ytop, ybot, ymid = ys[0] - 0.386 * size, ys[-1] + 0.325 * size, -0.049 * size
            b.put(0xE078, x, ytop, size); b.put(0xE079, x, ymid, size); b.put(0xE07A, x, ybot, size)
            for a_, c_ in ((ytop, ymid), (ymid, ybot)):
                off, esz = _case_ext((c_ - a_) / size)
                b.put(0xE07B, x, a_ + off * size, size, esz * esz)       # y-only scale (PDF Tm 1.0 x esz^2)
            x0_ = x + 0.974 * size
            c0w = max(r[0].w for r in rows)
            for yy, r in zip(ys, rows):
                b.add(r[0], x0_, yy)
                if len(r) > 1:
                    b.add(r[1], x0_ + c0w + 1.37 * size, yy)
            x = x0_ + c0w + (1.37 * size + max(r[1].w for r in rows if len(r) > 1) if any(len(r) > 1 for r in rows) else 0)
            last, after_script = None, False
        k += 1
    b.w = x
    b.last = last
    b.vec_end = vec_end
    b.after_script = after_script
    b.vec_start = bool(toks) and toks[0][0] == 'vec'
    b.frac_start = bool(toks) and toks[0][0] == 'frac'
    b.over_start = bool(toks) and toks[0][0] == 'over'
    b.frac_end = bool(toks) and toks[-1][0] == 'frac'
    return b


def render_png(items, size=11.04, dpi=200, pad=3.0):
    """items: LaTeX strings -> list of (gray uint8 numpy image, ok). One small page per formula: PyMuPDF rescans a
    page's whole content on every insert, so a shared page makes drawing quadratic in the glyph count."""
    import pymupdf, numpy as np
    out = []
    if 'doc' not in _RDOC:
        _RDOC['doc'] = pymupdf.open()     # one document for the process: fonts' width tables are built once per document
    doc = _RDOC['doc']
    for src in items:
        try:
            bx = layout(src, size)
        except Exception:
            out.append((None, False)); continue
        W, H = bx.w + 2 * pad, bx.asc + bx.desc + 2 * pad
        pg = doc.new_page(width=max(4, W), height=max(4, H))
        draw(pg, src, pad, pad + bx.asc, size)
        pix = pg.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
        a = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.stride)[:, :pix.width]
        out.append((a.copy(), True))
        doc.delete_page(-1)
    return out


_FONTBUF, _PAGE_FONTS, _RDOC = {}, {}, {}


def draw(page, src, x, y, size, anchor='start', color=(0, 0, 0), hscale=1.0):
    """Draw onto a pymupdf page at baseline (x, y) pt. hscale < 1 narrows the whole formula (an overfull line)."""
    import pymupdf
    bx = layout(src, size)
    x0 = x - {'start': 0, 'middle': bx.w / 2, 'end': bx.w}[anchor] * hscale
    for code, gx, gy, s, sy, sx in bx.glyphs:
        # stretched brackets/arrows: morph about the glyph's origin; Hangul (\text) in 신명 중명조
        fo = font_of(code)
        fname = {'eq': 'kiceeq', 'kmj': 'kmj', 'lm': 'lmmath', 'hb': 'hbatang', 'hs': 'hsmj', 'mj': 'kicemj'}[fo]
        done = getattr(page, '_eqfonts', None)
        if done is None:
            done = page._eqfonts = set()
        if fname not in done:          # embed each font once per page, from memory
            if fname not in _FONTBUF:
                _FONTBUF[fname] = open({'eq': FONT, 'kmj': TEXTFONT, 'lm': LMFONT, 'hb': HBFONT, **CIRCFONT}[fo], 'rb').read()
            page.insert_font(fontname=fname, fontbuffer=_FONTBUF[fname])
            done.add(fname)
        sxh = sx * hscale
        if 0xE000 <= code <= 0xE019:
            # KICE draws its variable capitals slanted: PDF Tm 11.04 0 3.7758 10.98 (shear 0.344, y 0.995; 605 of 605)
            mx = pymupdf.Matrix(sxh, 0, 0.344 * sy, 0.995 * sy, 0, 0)     # (pymupdf morph: +c leans the top right)
        elif sy != 1.0 or sxh != 1.0:
            mx = pymupdf.Matrix(sxh, sy)
        else:
            mx = None
        gxh = x0 + gx * hscale
        page.insert_text((gxh, y + gy), chr(code), fontsize=s, fontname=fname, color=color,
                         morph=(pymupdf.Point(gxh, y + gy), mx) if mx is not None else None)
    for rx, ry, rw, rh in bx.rules:
        page.draw_rect(pymupdf.Rect(x0 + rx * hscale, y + ry, x0 + (rx + rw) * hscale, y + ry + rh), color=None, fill=color)
    return bx


def scene_items(src, x, y, size, anchor='start', U=10.0):
    """kice.figure.scene items for a formula at baseline (x, y) in scene units; size in pt. Glyphs use the font
    key 'kice-eq'; stretched brackets go in a group scaled [1, sy] about their origin."""
    bx = layout(src, size)
    x0 = x / U - {'start': 0, 'middle': bx.w / 2, 'end': bx.w}[anchor]
    out = []
    for code, gx, gy, s, sy, sx in bx.glyphs:
        t = dict(type='text', x=0, y=0, s=chr(code), size=s * U, font={'eq': 'kice-eq', 'kmj': 'kice-text', 'lm': 'lm-math', 'hb': 'lm-math', 'hs': 'kice-text', 'mj': 'kice-text'}[font_of(code)], sx=1.0)
        out.append(dict(type='group', translate=[(x0 + gx) * U, y + gy * U], scale=[sx, sy], items=[t]))
    for rx, ry, rw, rh in bx.rules:
        out.append(dict(type='rect', x=(x0 + rx) * U, y=y + ry * U, w=rw * U, h=rh * U, fill=0, stroke=None))
    return out, bx
