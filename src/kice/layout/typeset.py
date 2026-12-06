"""Typeset *.lines.txt files into a KICE-style exam PDF, keeping the source's own line breaks.

Frame and type numbers are measured on KICE's papers (A3, two columns, 11.5pt body at 95% width; math text -3.34%
tracking and 18.97pt line pitch, the 국어 style -5.54% and 18.38pt). Glyph shapes come from the fonts you supply
(kice/fonts.py, FONTS.md; KICE's Hancom faces raised 0.05em); advance widths come from KICE's own pages (data/widths.json).

usage: python -m kice.layout.typeset out.pdf line-file-folder [elective|-] [page range]
"""
import copy, functools, glob, json, math, os, re, sys, time
from kice import config   # every environment switch is listed in kice/config.py
# pymupdf imports its optional layout analyser (pymupdf.layout: an ONNX model, ~2.5 s and several threads per process)
# when it is installed; the typesetter never analyses layouts, so it is kept out (7.8 s -> 5 s a set)
sys.modules.setdefault('pymupdf.layout', None)
import pymupdf as fitz

from kice import paths, fonts
GOLD = None   # the line-file folder (argv[2])
FONT_FILES = fonts.files([k for k in fonts.TABLE if k not in ('eq', 'lm')])
FONTS = {k: fitz.Font(fontfile=v) for k, v in FONT_FILES.items() if os.path.exists(v)}
STYLE = {0: 'r', 1: 'b', 2: 'g', 3: 'gr'}     # cell weight -> font key (2, 3 = sans bold / sans regular)
FALLBACK = {'r': 'ur', 'b': 'ub'}             # HY fonts carry 2,350 Hangul only

# KICE advance widths (em). Hangul-context punctuation comes from Sinmyeong Jungmyeongjo, digits and
# Latin from Hanyang Sinmyeongjo; a glyph the measurements never met keeps the substitute font's width.
_M = json.load(open(paths.data('widths.json'), encoding='utf-8'))
# KICE sets . , ? ( ) and digits in Hanyang Sinmyeongjo, so its widths win; bold text takes Hanyang
# Gyeonmyeongjo widths where measured.
KW = {c: w for c, w in _M['신명-중명조'].items() if w > 0 and c != ' '}
KW.update({c: w for c, w in _M['한양신명조'].items() if w > 0 and c != ' '})
KWB = dict(KW)
KWB.update({c: w for c, w in _M['한양견명조'].items() if w > 0 and c != ' '})


def face(ch, key):
    """Font key that really has this glyph."""
    return key if FONTS[key].has_glyph(ord(ch)) or key not in FALLBACK else FALLBACK[key]


# Per-character glyph tables (data/glyphfix) for the older substitute fonts; glyph_style() below does not read them.
def _table(name):
    try:
        return {c: (v[0], v[1]) for c, v in json.load(open(paths.data('glyphfix', name), encoding='utf-8'))['table'].items()}
    except FileNotFoundError:
        return {}


T_DIGIT, T_LATIN, T_PUNCT = (_table(f'perchar_latin_digits_{k}_HBATANG.json') for k in ('digit', 'latin', 'punct'))
T_GP, T_BDIGIT, T_SYM = _table('perchar_rec_hygprm_punct.json'), _table('perchar_bold_qnum_digit_HYMJRE.json'), _table('perchar_symbol_mj_sym_HBATANG.json')
T_PAGENUM = _table('perchar_pagenum_gyeonmj_digit_HYMJRE.json')
_has = lambda key, ch: key in FONTS and FONTS[key].has_glyph(ord(ch))


# characters KICE takes from its "명조" face (measured usage, data/widths.json)
MJ_CHARS = set(_M.get('명조', {}))
_hypua = {}


def hypua():
    if not _hypua:
        _hypua.update(json.load(open(paths.data('hypua.json'), encoding='utf-8')))
    return _hypua


outlines = fonts.outlines   # flattened glyph contours (em units, y up), cached per font file


def glyph_style(ch, key):
    """(font key, x scale, y scale, dx em (+ right), dy em (+ up), stroke em) for one glyph in a role.
    With the Hancom faces installed a role is just KICE's own font for that kind of character, raised
    0.05em (the converted HFT files sit 0.05em too low). The older substitutes remain as fallbacks."""
    o = ord(ch[0])
    hangul, hanja = 0xac00 <= o <= 0xd7a3, 0x4e00 <= o <= 0x9fff or 0xf900 <= o <= 0xfaff
    if key in ('r', 'ur'):
        if (hangul or hanja) and _has('sm', ch):          # 신명 중명조: Hangul and Hanja
            return ('sm', 1, 1, 0, 0.050, 0)
        if ch in MJ_CHARS and _has('mj', ch):             # "명조": circled labels, arrows, shapes
            return ('mj', 1, 1, 0, 0.050, 0)
        if _has('hs', ch):                                # 한양신명조: digits, Latin, punctuation, ①~⑤, jamo
            return ('hs', 1, 1, 0, 0.050, 0)
        if _has('mj', ch):
            return ('mj', 1, 1, 0, 0.050, 0)
        if _has('sm', ch):
            return ('sm', 1, 1, 0, 0.050, 0)
        if hanja:
            return ('hj', 1.057, 1.078, 0, 0.020, 0.0095) if _has('hj', ch) else ('r', 1.042, 1.023, 0, -0.015, 0.012)
        return ('r', 1.024, 1, 0, -0.010, 0.0025) if _has('r', ch) else ('ur', 1, 1, 0, 0, 0)
    if key in ('b', 'ub'):
        if _has('hg', ch):                                # 한양견명조: bold text and question numbers
            return ('hg', 1, 1, 0, 0.050, 0)
        if hangul and _has('bh', ch):
            return ('bh', 1, 1, 0, 0.050, 0)
        return (face(ch, 'b'), 1, 1, 0, 0, 0)
    if key == 'xt':                                       # #태고딕: the brackets of set headers
        return ('xt', 1, 1, 0, 0.050, 0) if _has('xt', ch) else ('g', 0.981, 1, 0, 0.045, 0)
    if key == 'g':
        if ch in '～~' and _has('tr', ch):         # KICE takes the wave dash of set headers from 태그래픽
            return ('tr', 1, 1, 0, 0.050, 0)
        if ch in '[]' or not _has('tg', ch):       # KICE's header brackets are another face (#태고딕); 태고딕's own are tortoise-shell
            return ('g', 0.981, 1, 0, 0.045, 0.0036)
        return ('tg', 1, 1, 0, 0.050, 0)
    if key == 'gr':
        if ch in '[]' or not _has('jg', ch):       # 중고딕's own [ ] are tortoise-shell brackets
            return ('gr', 1.024, 1.035, 0, -0.040, 0.0034)
        return ('jg', 1, 1, 0, 0.050, 0)
    if key == 'h':
        return ('tr', 1, 1, 0, 0.050, 0.022) if _has('tr', ch) else ('h', 1, 1.04, 0, 0, 0.035)
    if key == 'hf':                                # 한양견고딕: HGGGT carries its outlines, 0.05em low
        return ('hf', 1, 1, 0, 0.050, 0) if _has('hf', ch) else ('g', 1, 1, 0, 0.045, 0)
    if key == 'pn':
        return ('pn', 1, 1, 0, 0.050, 0) if _has('pn', ch) else ('b', 1.033, 1.026, 0, -0.025, 0.0086)
    return (key, 1, 1, 0, 0, 0)

PW, PH = 842, 1191
from kice.values.page import COLS, TEXT_X, DISP_X   # column edges, text / display indents (values table)
from kice.values.page import MATH_SLOT_2028, KOR_PAGES_2028, COL_NUM_2028, SAMPLE_2028 as S28, NUM_2028, BLANK as BLANK_AT, HEADER_2028 as H28, MATH_LABEL_2028 as ML28, COPYRIGHT as COPYRIGHT_AT   # 2028 (provisional, values table)
TOP, BOTTOM = 160.4, 1068.0
# Vertical rhythm measured on KICE 2025 수능 국어 (baseline to baseline unless noted)
# Numbers below are 16-exam measurements.
TITLE_SHIFT = 70.92        # first page: head rule 218.34 instead of 147.42, columns start this much lower
from kice.layout import styles
SERIES_LINE = config.get('SERIES_LINE') or styles.PROFILE['series_line'].format(year=styles.YEAR, no=styles.NO)   # profile per STYLE (styles.py)
COL_HDR, COL_NUM, COL_TXT = 167.4, 168.7, 167.4   # first baseline in a column: set header / question number / passage text
FRAME_FOOT = 1066.5                                # lowest bottom rule of a 국어 question frame (KICE 1066.4)
LAST_BASE = 1064.3                                 # lowest baseline a column takes
HDR_RULE, RULE_TXT, TXT_RULE, RULE_NUM = 16.74, 19.58, 9.74, 28.28   # header > top rule > first line ... last line > bottom rule > number
NUM_STEM, NUM_CHOICE, STEM_CHOICE = 19.50, 25.56, 24.36         # number line > stem continuation / first choice; stem continuation > first choice
# KICE shares a column's leftover height equally among the gaps before each question and set header;
# these are the smallest gaps it uses, and the usual ones for a column that is not filled.
Q_MIN, SET_MIN, Q_USUAL, SET_USUAL = 38.0, 36.7, 63.4, 42.2
INSET = 8.5                                        # passage text inset from the column edges
# KICE math sets its text at 18.96~18.97 baseline to baseline (19 papers, lines without formulas), 국어 at 18.38
SIZE, SX, PITCH = 11.5, 0.95, (18.97 if styles.PROFILE['subject'] == '수학영역' else 18.38) * float(config.get('PITCH_SCALE', '1'))   # PITCH_SCALE: fit a page budget
PITCH0 = PITCH
# PAGE_PITCH="1:0.96,…": a further scale on single pages only (the first page must hold questions 1~3 while the
# rest keeps KICE's pitch)
PAGE_PITCH = {int(a): float(b) for a, b in (kv.split(':') for kv in config.get('PAGE_PITCH', '').split(',') if kv)}
PAGE_PITCH0 = dict(PAGE_PITCH)          # build() starts from these every time (it tightens PAGE_PITCH, next_col sets PITCH)
QSQ_PITCH = {}                          # rules-only: (page, column) -> scale the Q_SQUEEZE rule asks for (build)
COL_PITCH = {}                          # SRC_PAGES: (page, column) -> scale; KICE squeezes single columns (work2/pitchcmp.py)
TRK = -0.0554                                 # KICE tracking: every glyph gives up this share of its own advance
TRACK = SX * TRK                              # the same for a 1em glyph, in em
SPACE = 0.4                                   # word space glyph, in em (before SX)
SPACE_EXTRA = 0.069                           # KICE adds this much to every word space, in em
HAN = SIZE * (SX + TRACK)                     # advance of one Hangul glyph
PAD = 9.0                                     # box border to text
MARK = re.compile(r'(__|\*\*|\^\^|\[\[|\]\])')
FORMULA = re.compile(r'(\$[^$]+\$)')


class TypesetError(Exception):
    """Input the engine cannot set. The message names the file, and the question or source line."""


def _eqtype():
    from kice.eq import eqtype
    return eqtype


# KICE math sets formulas at 11.04pt against 11.19pt Hangul (2026 수능 수학 text layer: HyhwpEQ body glyphs 11.01~11.04,
# sigma 19.8 = 1.793 x 11.04), 4 % under the 11.5pt text size. Math style only.
def EQS(size):
    return size * (11.04 / 11.5) if styles.PROFILE['subject'] == '수학영역' else size


@functools.lru_cache(maxsize=4096)
def eq_box(src, size):
    b = _eqtype().layout(src, EQS(size))
    return b.asc, b.desc


# KICE math line height = Hancom HWP's rule (fitted on 17 papers' line pairs; tune 9 papers, test 8):
# every item on a line (a text character of size F, a formula object) has a height and an ascent; the line's height H
# is the largest item height and its ascent A the largest item ascent, each on its own (a superscript can raise A without
# raising H). Text: H = F, A = 0.85 F. The next baseline = this baseline + (H - A) + 0.65 F + next line's A (165 % of
# the text size: 11.5 -> 18.975, number line 13pt -> 20.17), plus paragraph spacing (choices, displays, box items).
# A formula object's box is HWP's glyph-box union, not ink: per glyph top = -y + al x S, bottom = y + be x S
# (S = size x vertical scale), al/be by glyph kind (body, script < 9pt, the arrow pieces E06D/E06E, big > 13pt), rules
# (fraction bars, overlines) by their edges; object ascent = top + 0.75, height = top + bottom.
EQ_AL, EQ_BE, EQ_PT, EQ_PB = (0.76, 0.78, 0.52, 0.72), (0.22, 0.24, 0.22, 0.22), 0.75, -0.75
# a lim object (KICE line pairs): the line into a lim line was 1.26~1.48 short in 7 of 7
# stem pairs (2022 수능 22 (가) box line 1.10) and the line after it 0.38 long in 11 of 12 -> the 13.2pt 'lim' word
# reaches 0.857 em (not the big-sign 0.72) and its under-script only 0.177 em below its baseline (not 0.24)
LIM_AL, LIMSUB_BE = 0.857, 0.177
# in a frame the lim word reaches less high: 2022 수능 22 (가) (the only frame line whose tallest item is a lim; KICE
# first baseline = top rule + 8.47 + A with A = 10.73; ours was 0.3 low with 0.857) ->
# 0.836 there. One sample (2022학년도); no frame lim line in the newer papers, so the default keeps it too
LIM_AL_FRAME = 0.836
# a fraction numerator's glyph box reaches higher (KICE line pairs with the display baselines re-measured):
# the gap INTO a line whose tallest item is a plain fraction was short in every paper and
# kind (inline 79 pairs median -0.40, display 40 -0.52, choices 275 -0.26, box lines 18 -0.38) while the gap OUT of it
# was right (125 / 40 pairs +0.06 / +0.05) -> the object's ascent and height, not its depth, grow; numerator glyph
# al + FRAC_NUM_AL (all years alike). Not with a lim in the formula: lim + fraction
# lines (15) were right without it (median -0.03, +0.40 with it)
FRAC_NUM_AL = float(config.get('FRAC_NUM_AL', '0.04'))
EQ_ACC = (0xE06D, 0xE06E)
LS_PCT = 0.65                       # 165 % line spacing: (pct - 1) x the line's text size


@functools.lru_cache(maxsize=4096)
def eq_obj(src, size, frame=False):
    """(ascent, height) of a formula's HWP object box, in pt (frame: the line is inside a condition / proof frame)"""
    s_ = EQS(size)
    b = _eqtype().layout(src, s_)
    k_ = s_ / 11.04
    top = bot = -1e9
    tags = getattr(b, 'tags', None) or [None] * len(b.glyphs)
    has_lim = 'lim' in tags
    for (c_, x_, y_, sz, sy, sx), tg in zip(b.glyphs, tags):
        S_ = sz * sy
        if tg == 'lim':
            top, bot = max(top, -y_ + (LIM_AL_FRAME if frame else LIM_AL) * S_), max(bot, y_ + EQ_BE[3] * S_)
            continue
        j = 2 if c_ in EQ_ACC else 3 if S_ > 13 * k_ else 1 if S_ < 9 * k_ else 0
        top = max(top, -y_ + (EQ_AL[j] + (FRAC_NUM_AL if tg == 'fnum' and not has_lim else 0.0)) * S_)
        bot = max(bot, y_ + (LIMSUB_BE if tg == 'limsub' else EQ_BE[j]) * S_)
    for x_, y_, w_, h_ in b.rules:
        top, bot = max(top, -y_), max(bot, y_ + h_)
    if top < -1e8:
        return 0.0, 0.0
    return top + EQ_PT * k_, top + bot + (EQ_PT + EQ_PB) * k_


def line_AH(cells, size, F=None, frame=False):
    """(A, H) of a math line: its largest item ascent and its largest item height (see EQ_AL)"""
    F = F or size
    A, H = 0.85 * F, F
    for ch, *_ in cells:
        if len(ch) > 2 and ch[0] == '$' == ch[-1]:
            a_, h_ = eq_obj(ch[1:-1], size, frame)
            A, H = max(A, a_), max(H, h_)
    return A, H


# Line measurements below are pure functions of a line's cells (and size, flags); a layout runs them again and again
# (2026_수능 국어 common, 327 layout passes: eq_room 644k calls, natural 120k, kor_kind 334k), so they are kept by
# content: the same cells give the same value, a line whose cells were changed gets a new key
_MEMO_LINE = {}


def eq_room(cells, size, F=None, frame=False):
    """extra room a line's formulas need above and below plain text (fractions, integrals, sums)"""
    key = ('eq_room', tuple(cells), size, F, frame)
    v = _MEMO_LINE.get(key)
    if v is None:
        v = _MEMO_LINE[key] = _eq_room(cells, size, F, frame)
    return v


def _eq_room(cells, size, F=None, frame=False):
    if styles.PROFILE['subject'] == '수학영역':
        # up: this line's ascent over plain text's; dn: how much further the next baseline moves than after plain
        # text ((H - A) and the spacing share; negative when a formula raises A but not H, e.g. a number line's x^3)
        A, H = line_AH(cells, size, F, frame)
        F = F or size
        return A - 0.85 * size, (H - A) - 0.15 * size + LS_PCT * (F - size)
    up = dn = 0.0
    for ch, *_ in cells:
        if len(ch) > 2 and ch[0] == '$' == ch[-1]:
            a, d = eq_box(ch[1:-1], size)
            up, dn = max(up, a - 0.85 * size), max(dn, d - 0.35 * size)
    return max(0.0, up), max(0.0, dn)


@functools.lru_cache(maxsize=16384)
def eq_width(src, size):
    eqtype = _eqtype()
    return eqtype.layout(src, EQS(size)).w
# One pre-modern Hangul syllable written with conjoining jamo; it is drawn as a single 1em cell.
OLD = re.compile(r'[\u1100-\u115f\ua960-\ua97f]+[\u1160-\u11a7\ud7b0-\ud7c6]+[\u11a8-\u11ff\ud7cb-\ud7fb]*|.', re.S)
BAR = re.compile(r'\{\{BAR\s*(.*?)\}\}')


def is_cjk(ch):
    o = ord(ch)
    return 0x1100 <= o <= 0x11ff or 0x2e80 <= o <= 0xd7ff or 0xf900 <= o <= 0xfaff or 0x3000 <= o <= 0x303f


def runs(text):
    """Split inline marks into (char, bold, underline, boxed) cells."""
    out, b, u, x = [], 0, False, False
    for seg in FORMULA.split(text):
        if FORMULA.fullmatch(seg):          # $latex$ -> one cell, measured and drawn by eqtype (math pages)
            out.append((seg, b, u, x)); continue
        for part in MARK.split(seg):
            if part == '**': b = 0 if b == 1 else 1
            elif part == '^^': b = 0 if b == 2 else 2
            elif part == '__': u = not u
            elif part == '[[': x = True
            elif part == ']]': x = False
            else: out += [(c, b, u, x) for c in OLD.findall(part)]
    # KICE sets the colon after a speaker label in the body face, not in the label's sans
    return [(c, 0, u, x) if c == ':' and b == 2 else (c, b, u, x) for c, b, u, x in out]


LABEL = 10.5 / 11.5      # a sans label inside body text (speaker names) is 10.5pt against 11.5pt (KICE 2025 p18)


def cell_size(b, size):
    return size * LABEL if b == 2 and size == SIZE else size


def raw(ch, bold, size):
    """Advance of a glyph before tracking."""
    if ch == ' ':
        return (SPACE * SX + SPACE_EXTRA_T) * size
    if len(ch) > 2 and ch[0] == '$' == ch[-1]:
        return eq_width(ch[1:-1], size)     # formula: eqtype's own width, no tracking (adv keeps it)
    if len(ch) > 1:
        return SX * size
    a = (KWB if bold == 1 else KW).get(ch) if bold < 2 else None
    if a is None:
        a = FONTS[glyph_style(ch, STYLE[int(bold)])[0]].glyph_advance(ord(ch))
    return a * SX * size


# KICE math tracks its text less than 국어: Hangul origin to origin 10.56 against our 10.324 (17 papers, 15,453
# Hangul pairs in unjustified lines) -> 10.56 / 10.925 - 1 = -3.34 %; digits and brackets
# then land within 0.04pt (KICE 3 5.283, [ 3.78, ( 4.144)
TRK_T = -0.0334 if styles.PROFILE['subject'] == '수학영역' else TRK
# KICE math word space between Hangul words in unjustified lines: 4.94 from ink box to ink box (7,413 pairs), ours 4.80
# after the tracking above -> +0.14pt (0.0122 em)
SPACE_EXTRA_T = SPACE_EXTRA + (0.0122 if styles.PROFILE['subject'] == '수학영역' else 0.0)


def adv(ch, bold, size):
    w = raw(ch, bold, size)
    return w if ch == ' ' or (len(ch) > 2 and ch[0] == '$') else w * (1 + TRK_T)


TITLE_XS = (365.24, 392.60, 427.94, 453.81)
SUBJECT_TITLE = config.get('SUBJECT_TITLE', styles.PROFILE['subject'])   # four glyphs on KICE's title places ('수학영역' for math)
TEXT_STROKE = False
COPYRIGHT_ON = config.get('COPYRIGHT', '0') == '1' and not config.get('WORKBOOK_COL_W')   # KICE's blue line: off unless asked (reproducing a KICE paper)
CLOSING = config.get('CLOSING')   # '' = last page (one item), '화법과 작문' = next elective, unset = no box
PAGE0, TOTAL = 1, None    # first printed page number and total pages (argv[4], e.g. 13/20)
ELECTIVE = None            # '(언어와 매체)' / '(화법과 작문)' / '' to force; None = judge from the text (argv[3])
KYOSI_INK = [(100.0, 164.2, 113.8, 184.8), (122.2, 166.2, 129.1, 182.4), (134.5, 167.6, 150.6, 180.8), (151.1, 164.2, 164.6, 184.8)]
FORM_INK = [(680.7, 174.4, 701.6, 199.0), (703.2, 174.8, 724.1, 199.1), (726.6, 174.4, 745.5, 199.2)]
KYOSI_W, FORM_W = 0.0, 0.05       # strokes (pt) fitted to KICE's ink area
KICE_FRAME = 0.58                 # 교시 stadium and 홀수형 box rules (ink area 124.5 / 143.9 against 0.54's 110 / 123)
SUFFIX_BOLD = 0.021        # the elective suffix is 신그래픽 thickened by this stroke (overlap 0.95 with KICE p18)
FRAME_L, FRAME_R = 0.7, 2.8      # room a framed word ([[...]]) takes before and after it (measured)
MARKS = re.compile('[\u3260-\u327b\u24d0-\u24e9\u3200-\u321c]')   # ㉠ ⓐ ㈀: labels written against a word
KW['「'] = KW['」'] = 0.5         # KICE sets book-title brackets half-width


MATH = styles.PROFILE['subject'] == '수학영역'
# 국어: KICE's pages are set by hand -- which set and question go on which page is the editors' choice, not a fill rule
# (15 papers 2022~2026, 281 column breaks before a question: 8 left room for it; 14 of 120 set headers moved on with
# 357~466pt of room, while others start mid-column with 234~419). The line files say where the source put each question
# ('PAGE:'/'COL:') and set header ('HPAGE:'/'HCOL:'), and where a passage or question runs on into the next column
# (<<COLBREAK>>); SRC_PAGES (default on, 국어 only) starts them in those columns, as the source's line breaks are kept,
# and a page whose content runs past them is squeezed the way KICE squeezes (SQ_STEP below). SRC_PAGES=0: fill rules only.
SRC_PAGES = not MATH and config.get('SRC_PAGES', '1') != '0'
# KICE squeezes a crowded column by lowering its line spacing in steps: line pitch per column over its longest run of
# plain lines (15 papers 2022~2026, 532 columns): 18.38 in 462 (+-0.01; 18.37 37), then 18.26~18.30 (8), 18.14 (4),
# 18.06 (4), 17.94 (1), 17.82 (5), 17.70 (2), 17.58 (2), 17.46 (1), 17.26 (3): about 0.12 a step, at most 10 steps
SQ_STEP, SQ_MAX = 0.12, 10
# KICE math, gap from a formula's last glyph (ink box = advance box) to the next text glyph, by that glyph (17 papers,
# 4,144 formula -> particle / comma / period / '(' pairs without a space; codes met >= 19
# times; others 1.68). Same table before a particle and before punctuation (e.g. ')' 1.41, x 1.37, digits 1.68).
EQ_RGAP = {0xE045: 1.41, 0xE034: 1.68, 0xE035: 1.68, 0xE0FC: 1.62, 0xE0E5: 1.37, 0x42: 1.35, 0xE03D: 1.67, 0xE036: 1.68,
           0xE0EF: 1.46, 0xE037: 1.68, 0xE04C: 0.80, 0xE0F5: 1.50, 0xE0E6: 1.68, 0x43: 1.34, 0x51: 1.60, 0xE0F2: 1.36,
           0xE0F8: 1.73, 0x44: 1.60, 0xE038: 1.68, 0xE039: 1.68, 0xE0F4: 1.65, 0xE0FD: 1.79, 0xE0F1: 1.23, 0xE0A4: 2.02,
           0x4F: 1.60, 0xE03B: 1.68, 0xE017: 0.28, 0xE0AC: 1.63, 0xE101: 1.75, 0xE03A: 1.68, 0xE0E7: 1.65, 0xE09D: 1.63,
           0xE03C: 1.68, 0x52: 1.35, 0xE06E: 0.06,
           # a formula that ends in a fraction: KICE parts -> particle 4.47 against ours 3.34 (63 pairs, bar glyph end ->
           # particle 3.00): the fraction's own after-pad stays (FRAC_AFTER 0.098 em) on top of 1.68
           'frac': 2.78}
# ... and before its first glyph: Hangul-space-formula 5.47 against Hangul-space-Hangul 4.94, number-formula 8.36 against
# number-Hangul 7.82, '('-formula 0.43 against '('-Hangul -0.16 (same for every first glyph) -> 0.55
EQ_LPAD = 0.55
DISP_COMMA = 5.4
BOX_DISP = 16.0
# paragraph spacing over the line rule (eq_room), KICE math tune half: display before / after,
# a choice row after stem text (all papers 11.26~11.38), a new item in a condition frame (2022 9월 ~ 2025 9월)
DISP_SP = (11.23, 11.37)
CHOICE_SP = 11.36
BOX_ITEM_SP = 4.91
# frame edges by the line rule: top rule = previous baseline + its (H - A) + 20.21, first baseline = top + 8.47 + A,
# bottom rule = last baseline + its (H - A) + 8.51, next baseline = bottom + 20.19 + A (148 / 138 / 150 / 121 frames;
# the old fixed 21.9 / 18.2 / 10.2 / 30.0 are these for plain lines)
try:
    EXAM_YEAR = int(config.get('EXAM_YEAR', '2027'))
except ValueError:
    EXAM_YEAR = 2027
# KICE question numbers (17 papers): 2022학년도 6월·9월·수능 and 2023학년도 6월·9월 set
# the number at 13.5pt (text layer 13.16, digit pitch 6.84, period ends 10.87 / 17.71) with the text at 18.84 / 25.68
# (1 / 2 digits; 35 + 157 number lines, all of them); from 2023학년도 수능 on 13pt (12.67, pitch 6.55, 10.42 / 16.96),
# text at 18.24 / 24.78 (median; 1-digit 18.06~18.24, 2-digit 23.64~24.78). EXAM_SESSION ('6월' / '9월' / '수능') tells
# 2023's papers apart; unset, 2023 counts as its majority (6월·9월). The next line under it is 20.6 rather than 20.17:
# the same 13.5pt number (0.65 x 13.5 + its 0.15 x 13.5 below the baseline)
EXAM_SESSION = config.get('EXAM_SESSION', '')
# 2028학년도 on (provisional, 잠정: measured on KICE's 2028학년도 예시문항 only, 국어 16 pages / 수학 12 pages):
# one booklet. 국어 1~45 with no elective part (화법과 작문 / 언어와 매체 merged into the common part, no subject name
# on any page), 수학 1~30 (공통 + 확률과 통계) on 12 pages with no elective page. Body pitch and line starts are the
# 2027 ones (sample: 국어 18.4, 수학 19.0 pt, the same x).
ONE_BOOKLET = EXAM_YEAR >= 2028
# EXAM_SESSION=예시: the 예시문항 file's own page furniture (no 홀수형 box, '…예시문항 문제지' series line in 태고딕,
# its 교시 stadium, footer page box, closing box, the blue copyright line); everything else stays as in 2027
SAMPLE = EXAM_SESSION == '예시'
if ONE_BOOKLET:
    # 국어: a question opening a column sits on the set header's line, 167.4 (2028 예시 13 of 13; 2022~2027 168.54~168.66)
    COL_NUM = COL_NUM_2028
BIG_NUM =EXAM_YEAR <= 2022 or (EXAM_YEAR == 2023 and EXAM_SESSION != '수능')
NUM_SIZE, NUM_PITCH = (13.5, 6.84) if BIG_NUM else (13.0, 6.55)
NUM_TEXT = (18.84, 25.68) if BIG_NUM else (18.24, 24.78)
if not MATH:
    BIG_NUM, NUM_SIZE, NUM_PITCH, NUM_TEXT = EXAM_YEAR <= 2023, 13.0, 6.55, (18.2, 24.8)    # as before (국어 not measured)
NUM_FACE = None      # 2022~2027: 한양견명조 as text ('b')
if ONE_BOOKLET:      # 2028 on: KICE's GG_Medium 13.8pt, ours 한양신명조 filled and stroked (values table NUM_2028)
    NUM_FACE, NUM_SIZE, NUM_PITCH, NUM_TEXT = NUM_2028['face'], NUM_2028['size'], NUM_2028['pitch'], NUM_2028['text']
# question figures, KICE ink box vs ours (64 figures, 62 of them the same height):
# shifts to the picture top (after a text / number line) and to the next baseline under it (text / choices), added to
# the 23.8 / 24.5 / 30.7 / 30.1 below. Three eras:
#   2022학년도 6월 ~ 2023학년도 수능 (29 figures): top -3.3 (text, 21 of 26 within 0.4; ink 20.5), -2.9 (number, 3/3),
#     bottom -2.2 (text, 7 of 7 within 0.4), -1.6 (choices, 22 of 22)
#   2024학년도 9월 ~ 2027학년도 6월 (28): top 0 (ink 23.76 the most frequent, but only 9 of 24 within 0.5), bottom +0.77
#     (text, 7 of 8 within 0.4), +1.66 (choices, 13 of 20); 2024학년도 6월 (3): top 0, bottom +0.15 (3/3)
#   2027학년도 9월 (3, the latest -> the default for generated problems): top -1.07 (3/3 -0.95~-1.19), bottom +0.08
#     (text, 1), +0.7 (choices, 2: +0.57 / +0.82); after a number line no sample -> 2027 6월 0
# a formula ending in a fraction, then Hangul: 2027학년도 6월 sets it 1.57 tighter (KICE parts -> particle 2.73 / 2.87 /
# 3.06, 3 of 3, in lines with normal 4.94 word spaces), 2027 9월 keeps 4.44 in 5 of 7 (two
# 2.91 / 3.18), 2026 15 of 15 4.11~4.56 -> only when re-typesetting 2027 6월
if EXAM_YEAR == 2027 and EXAM_SESSION == '6월':
    EQ_RGAP['frac'] = 2.78 - 1.57
_ses = EXAM_SESSION or '9월'
if EXAM_YEAR <= 2023:
    FIG_DT, FIG_DTN, FIG_DB, FIG_DBC = -3.3, -2.9, -2.2, -1.6
elif EXAM_YEAR == 2024 and _ses == '6월':
    FIG_DT, FIG_DTN, FIG_DB, FIG_DBC = 0.0, 0.0, 0.15, 0.15
elif EXAM_YEAR < 2027 or _ses == '6월':
    FIG_DT, FIG_DTN, FIG_DB, FIG_DBC = 0.0, 0.0, 0.77, 1.66
else:
    FIG_DT, FIG_DTN, FIG_DB, FIG_DBC = -1.07, 0.0, 0.08, 0.7


def num_text_x(digits):
    """text start after a question number, from the number's x"""
    return NUM_TEXT[1] if len(digits) > 1 else NUM_TEXT[0]


def box_display(cells):
    """a frame line that KICE displays: formulas (with ', ' between), proof blanks '(가)', '…… ㉠' markers, words in
    brackets '(삼각형 $AOD$ 의 넓이)', a trailing '( $n\\ge 2$)'; not a '(가) ...' condition label line, a '∙' item,
    nor a list that runs on (ends with ','); a formula must stand outside brackets ('(단, $n$ 은 자연수이다.)' is
    not one). A lone '(나)' stays at the edge: KICE displays it in 2026_9월 20 but sets a lone label at the edge in
    2022_9월 e2 30 (e1/e2/e3: the three electives 확률과 통계, 미적분, 기하), and the text cannot tell them apart."""
    s = ''.join('\0' if len(ch) > 2 and ch[0] == '$' == ch[-1] else ch for ch, *_ in cells).strip()
    if not s or s[0] == '∙' or s.endswith(',') or re.match(r'\([가-마]\)\s*\S', s):
        return False
    t = re.sub(r'\([가-마]\)|…+|[㉠-㉻]', ' ', s)
    t = re.sub(r'\([^()]*[가-힣][^()]*\)', ' ', t)
    t = re.sub(r'\(\s*\0[^()]*\)\s*$', ' ', t)
    return '\0' in t and re.fullmatch(r'[\0\s,.;:]*', t) is not None


PARTICLE_START = re.compile(r'(일|를|을|이다|가|이라|라|의|에|에서|과|와|인|이고|이며|로|으로|은|는|이면|이므로)(\s|,|\.|$)')


@functools.lru_cache(maxsize=4096)
def eq_tail(src, size):
    """(code of the formula's rightmost glyph, formula width beyond that glyph's advance box)"""
    E = _eqtype()
    b = E.layout(src, EQS(size))
    ends = [(x + E.ADV.get(c, 0.5) * s * sx, c) for c, x, y, s, sy, sx in b.glyphs]
    ends += [(x + w, 0xE06D) for x, y, w, h in b.rules]
    if not ends:
        return None, 0.0
    end, code = max(ends)
    if getattr(b, 'frac_end', False):
        code = 'frac'           # a fraction last: its bar and its own after-pad (EQ_RGAP['frac'])
    return code, b.w - end


def advances(cells, size):
    key = ('advances', tuple(cells), size)
    v = _MEMO_LINE.get(key)
    if v is None:
        v = _MEMO_LINE[key] = tuple(_advances(cells, size))
    return list(v)


def _advances(cells, size):
    """Advance after each cell, with KICE's context rules: a circled label before an underlined word
    stands 2.58pt further off, the space after a Latin letter or a hyphen is narrow (2.2pt of white
    instead of 4.56), and a word frame takes room on both sides."""
    out = []
    k = size / SIZE
    for i, (ch, b, u, bx) in enumerate(cells):
        a = adv(ch, b, cell_size(b, size))
        prev = cells[i - 1] if i else None
        nxt = cells[i + 1] if i + 1 < len(cells) else None
        if ch == ' ' and prev and (prev[0] == '-' or (prev[0].isascii() and prev[0].isalpha())
                                   or (prev[0] in ')]' and nxt and nxt[0] == ':')):
            a -= 2.36 * k
        if b == 2 and nxt and nxt[0] == ':' and nxt[1] != 2:
            a += 2.52 * k                     # speaker label, then its colon 2.52 further on
        if nxt and nxt[2] and not u and MARKS.fullmatch(ch):
            a += 2.58 * k
        if MATH and nxt and len(ch) > 2 and ch[0] == '$' == ch[-1] and (
                '가' <= nxt[0][:1] <= '힣' or nxt[0] in ',.?:;(%'):
            # KICE math: the text right after a formula (particle, comma, period, '(') stands off its last glyph's ink
            # box by an amount that depends on that glyph (EQ_RGAP; was 1.7 / 1.36 for particles only)
            code, tail = eq_tail(ch[1:-1], size)
            a += (EQ_RGAP.get(code, 1.68) - tail) * k
        elif MATH and nxt and nxt[0] == ')' and len(ch) > 2 and ch[0] == '$' == ch[-1]:
            a += (0.30 - eq_tail(ch[1:-1], size)[1]) * k     # formula then ')': 0.30 (85 pairs)
        if MATH and ch == ' ' and i == 3 and cells[0][0] == '(' and cells[2][0] == ')' and '가' <= cells[1][0] <= '힣' \
                and int(styles.YEAR) >= 2025:
            # a condition label's space: ')' -> text 6.30 from the 2025학년도 papers on (2025 6월~2027 9월 but 2026 9월,
            # 32 labels), 5.28 before (63): +1.02
            a += 1.02 * k
        if MATH and nxt and len(nxt[0]) > 2 and nxt[0][0] == '$' == nxt[0][-1] and not (len(ch) > 2 and ch[0] == '$'):
            a += EQ_LPAD * k              # every formula keeps 0.55 clear before its first glyph
        if bx and not (prev and prev[3]):
            a += FRAME_L * k
        if bx and not (nxt and nxt[3]):
            a += FRAME_R * k
        out.append(a)
    return out


_old_cache = {}


def old_hangul(s):
    """PNG (ink as alpha) of one conjoining-jamo syllable. Our text writer does no shaping, so the
    syllable is shaped by Pillow/raqm with UnBatang, the one font here whose GSUB builds these."""
    if s not in _old_cache:
        import io
        from PIL import Image, ImageDraw, ImageFont
        em = 256
        f = ImageFont.truetype(UN + 'UnBatang.ttf', em, layout_engine=ImageFont.Layout.RAQM)
        m = Image.new('L', (em, int(em * 1.25)), 0)
        ImageDraw.Draw(m).text((0, int(em * 0.9)), s, font=f, fill=255, anchor='ls')
        im = Image.new('LA', m.size, 0)
        im.putalpha(m)
        buf = io.BytesIO(); im.save(buf, 'PNG')
        _old_cache[s] = buf.getvalue()
    return _old_cache[s]


CAPTAG = re.compile(r'\\(?:varcaps|ptcaps|caps\{[A-Z]*\}\{[A-Z]*\}) ?')


def math_text(text, prev='', caps=None):
    """KICE math line-text conventions applied before the line is split into cells (spaces around formulas, capital
    letter context); kept apart so they can be measured on KICE's own lines"""
    # KICE math writes a particle / word right after a formula without a space ('f(x)에', 'a의', '=0일 때');
    # line files often put one there
    # ... except before a word of its own: 위(의/에) 109 of 110 spaced, 이하 28/37, 이상, 중, 사이, 및, 또는, 합계
    # (17 papers, gap 5.5 = a word space)
    text = re.sub(r'(\$[^$]+\$) +(?=[가-힣])(?!위|이하|이상|중|사이|및|또|합계|제품)', r'\1', text)
    # KICE never spaces a formula from a comma or period after it (132 '$A$ , $B$' read with one: gap 1.8),
    # nor '(' from a formula inside it (75: gap 0.43), nor '제' from its ordinal ('제$n$항')
    text = re.sub(r'(\$[^$]+\$) +(?=[,.%])', r'\1', text)     # ('$95$ %의': 8 of 8 unspaced, gap 1.65)
    text = re.sub(r'\( +(?=\$)', '(', text)
    text = re.sub(r'(?<![가-힣])제 +(?=\$)', '제', text)
    if re.search('[가-힣]', text):
        text = re.sub(r'(\$[^$]+\$) +(?=\()', r'\1', text)   # 't ( t>0 )' in a text line: 92 unspaced, gap 1.7
    # a condition label '(가)' is followed by a word space (81 of 81; line files often drop it)
    text = re.sub(r'^(\s*\([가-마]\))(?=[^\s])', r'\1 ', text)
    return cap_prefix(text, prev, caps)


# KICE has two capital sets (eqtype.CAPS): upright ASCII for points, slanted E000+ for variables. The word before a
# formula says which (KICE's own lines; stems, one particle stripped):
CAP_PT_WORDS = {'점', '선분', '삼각형', '직선', '호', '초점', '사각형', '부채꼴', '정사각형', '직사각형', '중점', '교점',
                '사각뿔대', '원점', '발', '꼭짓점', '평면', '각각', '차례로', '상자', '학생', '사면체', '정사면체',
                '삼각뿔', '사각뿔', '정육면체', '직육면체', '마름모', '평행사변형', '사다리꼴', '정삼각형', '중심',
                '접점', '오각형', '육각형', '선분과', '반직선'}
CAP_VAR_WORDS = {'원', '구', '타원', '쌍곡선', '포물선', '곡선', '집합', '사건', '그림', '넓이', '합', '평균', '영역',
                 '확률변수', '이산확률변수', '연속확률변수', '함수', '최댓값', '최솟값', '치역', '정의역', '공역',
                 '표본평균', '참이면', '거짓이면', '부피', '극댓값', '극솟값'}


def _cap_word_role(w):
    for v in (w, w[:-1] if len(w) > 1 and w[-1] in '을를이가은는의과와에도' else None):
        if v in CAP_PT_WORDS: return 'p'
        if v in CAP_VAR_WORDS: return 'v'
    return None


def cap_roles(text, prev=''):
    """the role ('p' point, 'v' variable, None) the words give each formula of a line: the Hangul word before it, or
    before the first of a list ('두 점 $A$, $B$', '$A$와 $B$'); a formula opening the line reads the previous line's
    last word"""
    parts = re.split(r'(\$[^$]+\$)', text)
    out = []
    for j in range(1, len(parts), 2):
        k = j - 1
        while k >= 2 and re.fullmatch(r'\s*(,|와|과|및|또는)\s*', parts[k]):
            k -= 2
        before = ''.join(parts[:k + 1])
        if not re.search('[가-힣]', before) and re.search('[가-힣]$', prev.rstrip()):
            before = prev + ' ' + before
        m = re.search(r'(?:([가-힣]+)\s+)?([가-힣]+)[^가-힣$.]*$', before)
        if not m:
            out.append(None); continue
        w0, w = m.group(1) or '', m.group(2)
        r = _cap_word_role(w)
        if w in ('각각', '차례로'):
            # '최댓값과 최솟값을 각각 $M$, $m$': the word before 각각 decides; else a point ('각각 $C$, $D$')
            r = _cap_word_role(w0) or 'p'
        elif w in ('길이를', '길이가') and w0 == '반지름의':
            r = 'v'                                   # '반지름의 길이를 $R$'
        out.append(r)
    return out


def math_caps(texts):
    """letters a question's words name as points / variables anywhere ('점을 $R$', '원 $C$'): {letter: 'p'|'v'},
    a letter named both ways is left out"""
    seen = {}
    prev = ''
    for t in texts:
        fs = re.findall(r'\$([^$]+)\$', t)
        for f, r in zip(fs, cap_roles(t, prev)):
            if r:
                for L in set(re.findall(r'(?<![\\A-Za-z])[A-Z]', f)):
                    seen.setdefault(L, set()).add(r)
        prev = t
    return {L: r.pop() for L, r in seen.items() if len(r) == 1}


def cap_prefix(text, prev='', caps=None):
    """prefix each formula with its capitals' roles for eqtype: \\varcaps / \\ptcaps from the word before, else
    \\caps{variables}{points} from the question (math_caps)"""
    roles = cap_roles(text, prev)
    parts = re.split(r'(\$[^$]+\$)', text)
    for n, j in enumerate(range(1, len(parts), 2)):
        f = parts[j][1:-1]
        Ls = set(re.findall(r'(?<![\\A-Za-z])[A-Z]', f))
        if not Ls or f.startswith('\\'+'varcaps') or f.startswith('\\caps'):
            continue
        if roles[n] == 'v':
            parts[j] = '$\\varcaps ' + f + '$'
        elif roles[n] == 'p':
            parts[j] = '$\\ptcaps ' + f + '$'
        elif caps:
            v = ''.join(sorted(L for L in Ls if caps.get(L) == 'v')); p = ''.join(sorted(L for L in Ls if caps.get(L) == 'p'))
            if v or p:
                parts[j] = '$\\caps{%s}{%s} %s$' % (v, p, f)
    return ''.join(parts)


class Line:
    def __init__(self, indent, text, last, align='L', size=SIZE, caps=None, prev=''):
        self.indent, self.last, self.align, self.size = indent, last, align, size
        self.right = self.bar = None
        m = BAR.search(text)
        if m:
            self.bar, text = m.group(1), text[:m.start()]
        if '\t' in text:
            text, self.right = text.split('\t', 1)
        self.src, self.caps, self.prev_src = text, caps, prev      # (math auto line breaking re-joins source text)
        if styles.PROFILE['subject'] == '수학영역':
            text = math_text(text, prev, caps)
        self.cells = runs(text.strip())
        if styles.PROFILE['subject'] == '수학영역' and re.fullmatch(r'\[\s*\d\s*점\s*\]', text.strip()):
            self.align = 'R'                  # KICE math: a [3점] left alone on its line sits at the right edge

    def natural(self):
        """Width of the ink: advances with their context rules, without the tracking after the last glyph."""
        key = ('natural', tuple(self.cells), self.size, bool(getattr(self, 'disp', False)))
        v = _MEMO_LINE.get(key)
        if v is None:
            v = _MEMO_LINE[key] = self._natural()
        return v

    def _natural(self):
        cs = self.cells
        if not cs:
            return 0.0
        c, b = cs[-1][0], cs[-1][1]
        w = sum(advances(cs, self.size)) + (raw(c, b, self.size) - adv(c, b, self.size))
        if getattr(self, 'disp', False):
            # the room draw_line adds after each ', ' of a display (it was left out, so a display list
            # measured 5.4 per comma short)
            w += DISP_COMMA * self.size / SIZE * sum(1 for i in range(1, len(cs)) if cs[i][0] == ' ' and cs[i - 1][0] == ',')
        return w


class _EqPage:
    """What eqtype.draw needs of a page, with every glyph and rule of one text line gathered in one Shape: page.insert_text
    and page.draw_rect commit (and re-scan the whole page content) once per glyph, which was half the run time of a
    30-question set. Same drawing operators, committed once at the end of draw_line."""
    def __init__(self, page):
        self.page, self.shape = page, page.new_shape()

    @property
    def _eqfonts(self):
        return getattr(self.page, '_eqfonts', None)

    @_eqfonts.setter
    def _eqfonts(self, v):
        self.page._eqfonts = v

    def insert_font(self, **kw):
        return self.page.insert_font(**kw)

    def insert_text(self, point, text, fontsize=11, fontname='helv', color=None, morph=None):
        return self.shape.insert_text(point, text, fontsize=fontsize, fontname=fontname, color=color, morph=morph)

    def draw_rect(self, rect, color=(0,), fill=None):
        self.shape.draw_rect(fitz.Rect(rect))
        self.shape.finish(color=color, fill=fill, width=1)


class Canvas:
    def __init__(self):
        self.doc = fitz.open()
        self.page = None
        self.dry = False            # True while measuring: nothing is drawn
        self.layout = False         # True for the whole dry layout pass: pages are only counted
        self.pages = 0
        self.total = 0              # page count for the footer box, known after the layout pass
        self.prev_line = None       # last line set (carried across place() calls; not touched while measuring)
        self.measuring = False
        self.coltop = False         # the next line set opens a column
        self.subject = {}           # page number -> '(언어와 매체)' / '(화법과 작문)' on elective pages
        self.titled = {1}           # pages that open with KICE's title block (page 1; math: an elective's first page)
        self.form = '' if SAMPLE else '홀수형'     # text of the form box; '' draws none (the 예시문항 file has none)
        self.rep_q = None           # REPORT: the record of the question being set (real pass only)

    def note_bot(self, v):
        """REPORT: the lowest ink of the question being set (lines, frames, tables, pictures)"""
        if self.rep_q is not None and not self.dry:
            self.rep_q['ink_bottom'] = round(max(self.rep_q.get('ink_bottom') or 0.0, v), 2)

    def new_page(self):
        self.pages += 1
        if self.layout:
            return
        self.flush()
        self.page = self.doc.new_page(width=PW, height=PH)
        self.tw = {}
        n = len(self.doc) + PAGE0 - 1          # printed page number (a paper's own numbering, argv[4] '13/20')
        first = len(self.doc) in self.titled   # a paper's first page carries KICE's title block (2025 수능 p1, p13, p17)
        rule_y = 147.4 + (TITLE_SHIFT if first else 0)
        sh = self.page.new_shape()
        sh.draw_line((87.8, rule_y), (754.3, rule_y)); sh.finish(width=1.14)
        if not config.get('WORKBOOK_COL_W'):          # workbook mode: one wide column, no middle rule
            sh.draw_line((420.96, rule_y), (420.96, 1067.3))
        sh.finish(width=1.14)
        # footer page box "n / total": KICE box x 395.7~446.22, y 1082.1~1104.12, 0.36 lines, diagonal from the
        # top right to the bottom left; 신명 견명조 12pt at 95 %. The page number starts at 399.9 (digit pitch
        # 7.74, baseline 1093.68); the total ends at 441.6 (pitch 7.32, baseline 1100.88), so a one-digit
        # total sits where KICE's second digit does.
        # 예시문항 (provisional): the box 1.38 lower (y 1083.48~1105.5), its digits (a narrower face, GG_Medium 12pt)
        # 1.44 lower at pitch 6.0 / 6.12, the total ending at 442.14 (국어 p1~p16, 수학 p1~p12 the same)
        if COPYRIGHT_ON:
            self.copyright()
        dy = S28['page_box_dy'] if SAMPLE else 0.0
        sh.draw_rect(fitz.Rect(395.7, 1082.1 + dy, 446.22, 1104.12 + dy)); sh.draw_line((446.22, 1082.1 + dy), (395.7, 1104.12 + dy))
        sh.finish(width=0.36); sh.commit()
        if SAMPLE:
            (x0, p0, b0), (x1, p1, b1) = S28['page_no'], S28['page_total']
            for i, ch in enumerate(str(n)):
                self.text(x0 + i * p0, b0, ch, 'pn', 12)
            tot = str(TOTAL or self.total or n)
            for i, ch in enumerate(tot):
                self.text(x1 - (len(tot) - i) * p1, b1, ch, 'pn', 12)
        else:
            for i, ch in enumerate(str(n)):
                self.text(399.9 + i * 7.74, 1093.68, ch, 'pn', 12)
            tot = str(TOTAL or self.total or n)
            for i, ch in enumerate(tot):
                self.text(441.6 - (len(tot) - i) * 7.32, 1100.88, ch, 'pn', 12)
        # KICE's "국어 영역" is a picture. Its four glyphs are 신명 신그래픽 emboldened by 0.0167em all round
        # (overlap 0.972, ink 1.001 against the picture; plain 신그래픽 0.725, 태그래픽 0.632). Size, width
        # and glyph origins below make each glyph's ink box fall on the picture's.
        # Drawn as filled-and-stroked paths, not as stroked text: viewers disagree on stroke width in text mode.
        # On elective pages (questions 35~45) the title moves 82.32 left and "(언어와 매체)" or "(화법과 작문)"
        # follows it: 신명 신그래픽 28pt at 90 %, glyph origins as measured on KICE 2025 수능 p14 and p18.
        sub = self.subject.get(len(self.doc))    # keyed by page of this document
        if first:
            self.title_block(sub)
        if SAMPLE and not first:
            xs_, b_, z_, p_ = S28['title_run']
            for ch, tx in zip(SUBJECT_TITLE, xs_):
                self.text(tx, b_, ch, 'tg', z_, sx=p_ / z_)
        for ch, tx, ddx in zip(SUBJECT_TITLE, TITLE_XS if not (first or SAMPLE) else (), styles.PROFILE.get('title_dx_run', (0, 0, 0, 0))):
            self.glyph_path(tx - ddx - (82.32 if sub else 0), 133.72, ch, 'sg', 27.48, 0.939, 0.0333)
        if sub and not first:
            for ch, tx in zip(sub, (395.32, 408.44, 433.59, 458.67, 483.82, 495.76, 520.91, 546.06)):
                if ch != ' ':
                    self.glyph_path(tx, 134.69 - 0.05 * 28, ch, 'sg', 28, 0.9, SUFFIX_BOLD)
        # form box ("홀수형"): rounded 0.54 frame opposite the page number; 한양견고딕 20.5pt at 85 %
        di = len(self.doc)
        shown = (di - min(self.subject) + 1) if di in self.subject else n   # KICE restarts the count on elective pages
        if self.form and not first:
            bx = 693.06 if shown % 2 == 0 else 89.4
            sh = self.page.new_shape()
            try:
                sh.draw_rect(fitz.Rect(bx, 108.48, bx + 59.46, 138.18), radius=2.7 / 29.7)
            except TypeError:
                sh.draw_rect(fitz.Rect(bx, 108.48, bx + 59.46, 138.18))
            sh.finish(width=0.54); sh.commit()
            for i, ch in enumerate(self.form):
                self.text(bx + 5.4 + i * 15.63, 129.54, ch, 'hf', 20.5, sx=0.85)
        # KICE restarts the top page number on elective pages (its p18 shows 2); the footer keeps the global one
        di = len(self.doc)
        num = str(di - min(self.subject) + 1) if di in self.subject else str(n)
        if SAMPLE:
            # KICE GG_Medium 33pt at pitch 16.5 from 87.9 / to 754.02, baseline 134.88; page 1 draws it twice, the second
            # 0.9 lower. Ours 한양신명조 at 90 % stroked (SAMPLE_2028 top_no_face) with its text layer underneath
            sx_, w_, w1_, dx_, pit_ = S28['top_no_face']
            nx = 87.9 if int(num) % 2 == 0 else 754.02 - pit_ * len(num)
            for ch in num:
                for ddx, ddy in (((0, 0), (-0.06, 0.9)) if first else ((0, 0),)):
                    self.glyph_path(nx + dx_ + ddx, S28['top_no_base'] + ddy, ch, 'hs', 33, sx_, (w1_ if first else w_) / 33)
                self.text(nx, S28['top_no_base'], ch, 'hs', 33, sx=sx_, st=(1, 1, 0, 0, -1))
                nx += pit_
            return
        pa = [FONTS[glyph_style(ch, 'pn')[0]].glyph_advance(ord(ch)) * 33 * 0.9 for ch in num]
        nx = 87.9 if int(num) % 2 == 0 else 754.06 - sum(pa)
        for ch, a in zip(num, pa):                         # 신명 견명조 33pt at 90 %, baseline 135.12
            self.text(nx, 135.12, ch, 'pn', 33, sx=0.9)
            nx += a

    COPYRIGHT = '이 문제지에 관한 저작권은 한국교육과정평가원에 있습니다.'

    def copyright(self):
        """KICE's blue line under the footer box (values table COPYRIGHT, by 학년도), 신명 중고딕 in place of 굴림"""
        x, base, size, sx, ph, po, rgb, bold = by_paper(COPYRIGHT_AT, EXAM_YEAR)
        for c in self.COPYRIGHT:
            if c != ' ':
                self.glyph_path(x, base, c, 'jg', size, sx, bold, color=rgb)
            x += ph if 0xac00 <= ord(c) <= 0xd7a3 else po

    # glyph ink boxes of '제1교시' and '홀수형' on KICE's first page (identical on 2024~2026 수능 p1, 600 dpi):
    # KICE sets them taller than their width suggests (about 1.2x vertical), so each glyph is fitted to its box
    def title_block(self, sub):
        """KICE first-page title block (measured on 2025 수능 p1/p13): series line 신명 디나루 20.97pt at 0.851 centred
        on 420.95 at baseline 134.1; '제1교시' 한양견명조 fitted to KICE's glyph boxes in a 0.58 stadium x 88.4~179.1,
        y 158.5~189.7; the title picture 1.452x the running one (x 339.1~503.3, y 154.1~196.7; elective: 97pt left and
        the subject in 신명 신그래픽 29.7pt from x 406.3, baseline 188.2); '홀수형' 한양견고딕 fitted to its glyph boxes
        in a 0.58 rounded box x 673.3~754.0, y 165.5~209.5; the head rule moves down to 218.34."""
        # series line: KICE's 디나루 is 19.36pt at 0.922 장평 in its own metrics; on ours that is a digit ink
        # 16.92 tall and 9.0 wide (2026 수능 p1, 600 dpi), i.e. 20.97pt at 0.851, set on KICE's pitches:
        # Hangul 17.82, digits and Latin 11.16, space 8.95, centred on 420.95 at baseline 134.1
        line = SERIES_LINE
        if SAMPLE:
            self.series_sample()
        else:
            S, SXL = 20.97, 0.851
            adv_ = lambda c: 8.95 if c == ' ' else 17.82 if 0xac00 <= ord(c) <= 0xd7a3 else 11.16
            w = sum(adv_(c) for c in line[:-1]) + FONTS['dn'].glyph_advance(ord(line[-1])) * S * SXL
            x = 420.95 - w / 2
            for c in line:
                if c != ' ':
                    self.text(x, 134.1, c, 'dn', S, sx=SXL, st=(1, 1, 0, 0.05, 0))
                x += adv_(c)
            sh = self.page.new_shape()
            sh.draw_rect(fitz.Rect(88.4, 158.5, 179.1, 189.7), radius=0.5); sh.finish(width=KICE_FRAME); sh.commit()
            for c, box in zip(styles.PROFILE['period'], KYOSI_INK):
                self.fit_glyph(c, face(c, 'b'), box, KYOSI_W)
        k, c0 = 1.452, 421.15
        dx = -97.0 if sub else 0.0
        if SAMPLE:
            xs_, b_, z_, p_ = S28['title_first']
            for ch, tx in zip(SUBJECT_TITLE, xs_):
                self.text(tx, b_, ch, 'tg', z_, sx=p_ / z_)
        for ch, tx, ddx in zip(SUBJECT_TITLE, TITLE_XS if not SAMPLE else (), styles.PROFILE.get('title_dx_first', (0, 0, 0, 0))):
            self.glyph_path(c0 + (tx - c0) * k + dx - ddx, 154.1 + (133.72 - 111.5) * k, ch, 'sg', 27.48 * k, 0.939, 0.0333)
        if sub:
            for ch, tx in zip(sub, (395.32, 408.44, 433.59, 458.67, 483.82, 495.76, 520.91, 546.06)):
                if ch != ' ':
                    self.glyph_path(406.3 + (tx - 395.32) * 29.7 / 28, 188.2 - 0.05 * 29.7, ch, 'sg', 29.7, 0.9, SUFFIX_BOLD)
        if self.form:
            sh = self.page.new_shape()
            sh.draw_rect(fitz.Rect(673.3, 165.5, 754.0, 209.5), radius=2.7 / 44.0); sh.finish(width=KICE_FRAME); sh.commit()
            for c, box in zip(self.form, FORM_INK):
                self.fit_glyph(c, 'hf', box, FORM_W)

    def series_sample(self):
        """the 예시문항 file's first page (provisional; 2028 국어 p1 and 수학 p1 the same): series line
        '…예시문항 문제지' in a 태고딕 face 21pt (no longer 디나루), pitches Hangul 18.32, digits 11.83, space 10.47,
        centred on 420.91 at baseline 134.1 (KICE x 216.66~625.15); '제n교시' 19.98pt 견명조-like with the digit at
        21pt, origins 98.76 / 122.82 / 138.6 / 157.56 at baseline 181.2, in a 0.54 stadium x 87.9~187.08,
        y 158.46~189.66. The title is text in the same 태고딕 (SAMPLE_2028 title_first; 2027: a 신그래픽 picture)."""
        line = SERIES_LINE if config.get('SERIES_LINE') else SERIES_LINE.replace(' 문제지', ' 예시문항 문제지')
        c0, base, size, ph, pd, ps = S28['series']
        adv_ = lambda c: ps if c == ' ' else ph if 0xac00 <= ord(c) <= 0xd7a3 else pd
        x = c0 - sum(adv_(c) for c in line) / 2
        for c in line:
            if c != ' ':
                self.text(x, base, c, 'tg', size, sx=ph / size)
            x += adv_(c)
        sh = self.page.new_shape()
        sh.draw_rect(fitz.Rect(*S28['period_box']), radius=0.5); sh.finish(width=0.54); sh.commit()
        zh, zd = S28['period_size']
        for c, x in zip(styles.PROFILE['period'], S28['period_x']):
            self.text(x, S28['period_base'], c, face(c, 'b'), zd if c.isdigit() else zh, sx=0.95)

    def fit_glyph(self, ch, key, box, w):
        """One glyph drawn as a path whose ink (outline thickened by a w pt stroke) fills box exactly."""
        pts = [p for c in outlines(key, ch) for p in c]
        ex0, ey0 = min(p[0] for p in pts), min(p[1] for p in pts)
        ex1, ey1 = max(p[0] for p in pts), max(p[1] for p in pts)
        x0, y0, x1, y1 = box
        size = (y1 - y0 - w) / (ey1 - ey0)
        sx = (x1 - x0 - w) / size / (ex1 - ex0)
        self.glyph_path(x0 + w / 2 - ex0 * sx * size, y1 - w / 2 + ey0 * size, ch, key, size, sx, w / size)

    def closing_box(self, nxt):
        """KICE's '확인 사항' box at the foot of the right column on a paper's last page (2026 수능 p12, text layer):
        0.36 frame x 436.56~754.02 ending at 1067.22; 신명 중고딕 10.72pt at KICE's 0.95 장평 (advance 10.14);
        a wrapped item's first line is squeezed to end at 744.05; 「」 명조, '*' 한양신명조, ◦ 명조;
        '*' at +15.0 from the top rule, items +22.2, wrapped lines +16.5, next item +22.2; ◦ at x 446.52, text at
        459.18. nxt: the elective named in the second item ('화법과 작문') or None for the very last page."""
        Z = 10.72
        # 예시문항 (provisional, 국어 p16 and 수학 p12 the same): 10.98pt, box x 436.38~754.2, '*' and ◦ at 443.64,
        # text at 454.55; '*' +18.12 under the top rule, item +21.48, wrapped line +16.56, 9.0 to the bottom rule;
        # the first line ends at 745.48
        if SAMPLE:
            Z, BX0, BX1, XS, XO, XT, D0, DI, DW, DB, END = S28['closing']
        else:
            BX0, BX1, XS, XO, XT, D0, DI, DW, DB, END = 436.56, 754.02, 449.04, 446.52, 459.18, 15.0, 22.2, 16.5, 10.14, 744.05
        items = [['답안지의 해당란에 필요한 내용을 정확히 기입(표기)했는지 확인', '하시오.']]
        if nxt:
            items.append([f'이어서, 「**선택과목({nxt})**」 문제가 제시되오니, 자신이', '선택한 과목인지 확인하시오.'])
        nl = sum(len(i) for i in items)
        top = 1067.22 - (D0 + DI + (nl - len(items)) * DW + (len(items) - 1) * DI + DB)
        if self.dry:
            return top
        sh = self.page.new_shape()
        sh.draw_rect(fitz.Rect(BX0, top, BX1, 1067.22)); sh.finish(width=0.36); sh.commit()
        y = top + D0
        self.text(XS, y, '*', 'hs', Z, sx=1.0)
        if SAMPLE:
            self.run_text(XT, y, '확인 사항', 'jg', Z)
        else:
            self.run_text(454.32, y, ' 확인 사항', 'jg', Z)
        for it in items:
            y += DI
            self.text(XO, y, '◦', 'mj' if _has('mj', '◦') else face('◦', 'r'), Z, sx=1.0)
            for k, ln in enumerate(it):
                self.run_text(XT, y, ln, 'jg', Z, bold='tg', end=END if k + 1 < len(it) else None)
                if k + 1 < len(it):
                    y += DW
        return top

    def run_text(self, x, y, s, key, size, bold=None, sx=SX, end=None):
        """Left-set text in one face at KICE's 장평 (**…** switches to `bold`); 「」 from 명조, as KICE does.
        end: squeeze (or spread) the letter spacing evenly so the last glyph's advance ends there."""
        cells, b = [], False
        for part in re.split(r'(\*\*)', s):
            if part == '**':
                b = not b
                continue
            for ch in part:
                k = bold if b and bold else key
                if ch in '「」':
                    ch = '｢' if ch == '「' else '｣'
                    k = 'mj' if _has('mj', ch) else 'r'
                cells.append((ch, k, FONTS[k].glyph_advance(ord(ch)) * size * sx))
        gap = 0.0
        if end is not None and len(cells) > 1:
            gap = (end - x - sum(c[2] for c in cells)) / (len(cells) - 1)
        for ch, k, a in cells:
            if ch != ' ':
                self.text(x, y, ch, k, size, sx=sx, st=(1, 1, 0, 0.05, 0))
            x += a + gap

    def glyph_path(self, x, y, ch, font, size, sx, bold, color=(0, 0, 0)):
        """Fill one glyph as a path at baseline (x, y), thickened by a stroke of `bold` em."""
        if self.dry:
            return
        sh = self.page.new_shape()
        for contour in outlines(font, ch):
            sh.draw_polyline([(x + px * size * sx, y - py * size) for px, py in contour])
        sh.finish(width=bold * size, color=color, fill=color, even_odd=False, closePath=True, lineJoin=1)
        sh.commit()

    def text(self, x, y, s, font, size, sx=SX, st=None):
        """Draw s at (x, y) in a role font. Each glyph gets its role's correction (glyph_style) unless st
        gives one for the whole string: (x scale, y scale, dx, dy, stroke), in em."""
        if self.dry:
            return
        if (len(s) > 1 and OLD.fullmatch(s) and not s.isascii() and 0x1100 <= ord(s[0]) <= 0xa97f) \
                or (len(s) == 1 and 0x1100 <= ord(s) <= 0x11ff):
            # Pre-modern Hangul is set as real text: KICE's 옛한글 face uses the Hanyang private-use code points,
            # and Haansoft Batang carries a glyph at every one of them. The jamo sequence is looked up in the
            # KTUG Hanyang PUA table (public domain; data/hypua.json). A syllable the table lacks falls back
            # to a picture shaped by Pillow/raqm.
            pua = hypua().get(s)
            if pua and 'oh' in FONTS and FONTS['oh'].has_glyph(pua):       # KICE's own 옛한글 face
                key = ('oh', round(sx, 4), 1, 0)
                if key not in self.tw:
                    self.tw[key] = fitz.TextWriter(self.page.rect)
                self.tw[key].append((x / key[1], y - 0.050 * size), chr(pua), font=FONTS['oh'], fontsize=size)
                return
            if pua and FONTS['r'].has_glyph(pua):
                key = ('r', round(sx * 1.024, 4), 1, 0)
                if key not in self.tw:
                    self.tw[key] = fitz.TextWriter(self.page.rect)
                self.tw[key].append((x / key[1], y + 0.010 * size), chr(pua), font=FONTS['r'], fontsize=size)
                return
            self.page.insert_image(fitz.Rect(x, y - 0.9 * size, x + sx * size, y + 0.35 * size),
                                   stream=old_hangul(s), keep_proportion=False)
            return
        if st is None:
            font, *st = glyph_style(s, font)
        xs, ys, dx, dy, stroke = st
        # Text-mode strokes are off: at least one phone viewer draws them far wider than asked. The faces that
        # needed thickening are replaced by the real ones; what is left would gain 0.02~0.04pt at most.
        # stroke < 0: invisible text (render mode 3) over glyphs drawn as paths, so the text layer still reads them
        key = (font, round(sx * xs, 4), ys, -1 if stroke < 0 else round(stroke * size, 4) if TEXT_STROKE else 0)
        if key not in self.tw:
            self.tw[key] = fitz.TextWriter(self.page.rect)
        # Scaling is a morph about the page origin per writer, so positions are stored pre-divided.
        self.tw[key].append(((x + dx * size) / key[1], (y - dy * size) / ys), s, font=FONTS[font], fontsize=size)

    def flush(self):
        if self.page is None:
            return
        for (_, sx, ys, lw), tw in self.tw.items():
            tw.write_text(self.page, morph=(fitz.Point(0, 0), fitz.Matrix(sx, ys)), render_mode=3 if lw < 0 else 2 if lw else 0)
            if lw > 0:      # fill-and-stroke thickens the face; the writer hard-codes its line width, so set ours
                xref = self.page.get_contents()[-1]
                data, n = re.subn(rb'\n[\d.]+ w\n', b'\n%g w\n' % lw, self.doc.xref_stream(xref))
                assert n >= 1
                self.doc.update_stream(xref, data)
        self.tw = {}

    def draw_line(self, ln, x0, x1, y):
        """Place one source line between x0 and x1 on baseline y."""
        if DUMP is not None and not self.dry and not getattr(self, 'measuring', False) and getattr(self, 'cur_q', None) is not None:
            DUMP.append(['line', self.cur_q, len(self.doc) - 1, round(x0, 1), round(y, 2),
                         CAPTAG.sub('', ''.join(ch for ch, *_ in ln.cells))[:40]])     # without the capital-role tags
        if BREAK_PROBE is not None and not self.dry and not getattr(self, 'measuring', False):
            BREAK_PROBE.append(['L', getattr(self, 'cur_q', None), len(self.doc) - 1, round(y, 2),
                                CAPTAG.sub('', ''.join(ch for ch, *_ in ln.cells)), ln.align])
        if self.dry:
            return
        cells, size = ln.cells, ln.size
        ublank = None
        if ONE_BOOKLET and len(cells) > 4 and cells[-3][0] == '[' and cells[-1][0] == ']' and all(c[2] for c in cells[-3:]) \
                and cells[-4][0] == ' ' and not cells[-4][2]:
            # 2028: an underlined mark ending a line ('학 생 : __[A]__') is an answer blank: the rule runs to the line's
            # end with the mark centred over it (2028 예시 국어 p1: rule 494.64~741.66, [A] centre 618.1)
            ublank, cells = ''.join(c[0] for c in cells[-3:]), cells[:-3]
        x = x0 + ln.indent * HAN * size / SIZE
        if (MATH and cells and len(cells[0][0]) > 2 and cells[0][0][0] == '$' and ln.align == 'L'
                and not getattr(ln, 'disp', False) and not getattr(ln, 'nopad', False)):
            x += EQ_LPAD * size / SIZE      # a line that opens with a formula: its pad too (KICE 12.0 in, ours 11.3; 356 lines)
        nat = ln.natural()
        room = x1 - x
        # spaces just inside a word frame's ends pad it (kor2tr: KICE frames some marks wide, 2024_6월 q12 ㉮ 39.7):
        # they keep their width when the line is justified
        pads = set()
        for i, c in enumerate(cells):
            if c[0] == ' ' and c[3]:
                lo, hi = i, i
                while lo > 0 and cells[lo - 1][3] and cells[lo - 1][0] == ' ': lo -= 1
                while hi + 1 < len(cells) and cells[hi + 1][3] and cells[hi + 1][0] == ' ': hi += 1
                if lo == 0 or not cells[lo - 1][3] or hi + 1 == len(cells) or not cells[hi + 1][3]:
                    pads.add(i)
        m = sum(1 for c in cells if c[0] == ' ') - len(pads)
        n = sum(1 for a, b in zip(cells, cells[1:]) if a[0] != ' ' and b[0] != ' ')
        extra_sp = extra_ch = 0.0
        hs = 1.0
        mt = None
        if MATH and nat > room and ln.align == 'L' and (m or n):
            # KICE math, 292 justified lines: it only ever tightens. Word spaces give up to
            # 1.15 first (gap 4.94 -> 3.79, letters untouched in 181 lines); beyond that every pair, spaces included,
            # tightens in steps of 0.06 (seen down to -1.08) and the spaces take the rest
            kk = size / SIZE
            need = (nat - room) - 1.15 * kk * m
            mt = 0.06 * kk * math.ceil(round(need / (n + m) / (0.06 * kk), 6)) if need > 0 else 0.0
            if mt > 1.2 * kk:
                mt = None
        if MATH and nat > room * (1.015 if mt is None else 9) and ln.align == 'L':
            # math: a line wider than its room by more than spacing can take (formulas don't squeeze; a line could run out of
            # its frame) is set narrower as a whole instead of overlapping (KICE lines never need it). Never below
            # HS_MIN: place() breaks such a line instead (auto_split); what still overflows is a single unbreakable word
            hs = max(HS_MIN, room / nat)
        if ln.align == 'C' and getattr(ln, 'cellpad', None) is not None and nat > x1 - x0 - 2 * ln.cellpad:
            # a table cell wider than its column: narrowed into it, centred; never below 0.8
            hs = max(0.8, (x1 - x0 - 2 * ln.cellpad) / nat)
            nat_c = nat * hs
            x = x0 + (x1 - x0 - nat_c) / 2
        elif ln.align == 'R':
            x = x1 - nat
        elif ln.align == 'C':
            x = x0 + (x1 - x0 - nat) / 2
        elif hs < 1.0:
            pass
        elif (not ln.last or nat > room) and (m or n) and not (
                # math: a formula line far short of the edge is left as set (formula widths differ from the source's,
                # stretching it opened 10pt word gaps); plain text lines keep KICE's justification
                (any(len(c[0]) > 2 and c[0][0] == '$' for c in cells) or sum(c[0] in '①②③④⑤' for c in cells) >= 3)
                and m and (room - nat) / m > 1.2 * size):      # (a math choice row of plain numbers too)
            # KICE's rule, fitted on 13,625 full lines: letter spacing moves in steps of
            # 0.12pt per pair (tighter when the line is too long, looser when the spaces would grow by more
            # than 2.2pt each); the word spaces take what is left.
            S, k = room - nat, size / SIZE
            if mt is not None:
                extra_ch = -mt if m else S / n
                extra_sp = (S + mt * n) / m if m else 0.0
            elif MATH and S > 0:
                # KICE math never opens a line up: of 3,965 KICE lines (17 papers) none
                # widens a Hangul word space past 4.94 (but 6 next to inline pictures); a line the next word did not
                # fit on ends short (non-paragraph-final lines: 42 + 68 end 0.5~3pt short, 1,000+ more), one that
                # fits exactly ends on the edge with plain spaces (2022 수능 22's number line). A shortfall under 2pt
                # is not spread either
                extra_sp = 0.0
                extra_ch = 0.0
            elif not m:
                extra_ch = S / n
            else:
                # the squeeze is shared as if every space were 1.75 glyph pairs, and both sides round down
                if S < 0 and n:
                    extra_ch = -(0.06 + 0.12 * max(0, math.floor((1.25 * -S / k / (n + 1.75 * m) + 0.04) / 0.12))) * k
                elif S / m > 2.2 * k and n:
                    extra_ch = 0.12 * max(1, math.floor((0.375 * S / n / k - 0.18) / 0.12)) * k
                extra_sp = (S - extra_ch * n) / m
        # KICE squeezes the pair right after a parenthesis much less than the others (16 exams, tightened lines:
        # '(' + 한자 -0.12 and ')' + next -0.13 against -0.30 for the line), so 상주(喪主) never touches; the
        # other pairs take up the difference so the line still ends on the edge
        wts = [0.4 if extra_ch < 0 and a[0] in '()' else 1.0
               for a, b2 in zip(cells, cells[1:]) if a[0] != ' ' and b2[0] != ' ']
        unit = extra_ch * len(wts) / sum(wts) if wts else 0.0
        pair_i = 0
        x_start = x
        sh = self.page.new_shape()
        eqp = None
        ustart = bstart = None
        uw = getattr(ln, 'uw', 0.48)
        k = size / SIZE
        for i, ((ch, b, u, bx), a) in enumerate(zip(cells, advances(cells, size))):
            end = i + 1 == len(cells)
            if bx and bstart is None:
                x += FRAME_L * k
                a -= FRAME_L * k
                bstart = x
            if u and ustart is None: ustart = x
            if ch != ' ':
                # 「 keeps its ink in the right half of a full-width glyph, so it is drawn half an em back
                if len(ch) > 2 and ch[0] == '$' == ch[-1]:
                    if eqp is None:
                        eqp = _EqPage(self.page)
                    _eqtype().draw(eqp, ch[1:-1], x, y, EQS(size), hscale=hs)
                elif ch in '「」' and FONTS['r'].has_glyph(0xF0854):
                    self.text(x, y, chr(0xF0854 if ch == '「' else 0xF0855), 'r', size, st=(1, 1, 0, 0, 0))
                elif hs < 1.0:
                    self.text(x, y, ch, STYLE[int(b)], cell_size(b, size), sx=SX * hs)
                else:
                    self.text(x - (0.5 * SX * size if ch == '「' else 0), y, ch, STYLE[int(b)], cell_size(b, size))
            ink = x + raw(ch, b, size) * hs
            x += a * hs + (extra_sp if ch == ' ' and i not in pads else 0)
            if ch == ' ' and i and cells[i - 1][0] == ',' and getattr(ln, 'disp', False):
                x += DISP_COMMA * k          # displayed 'f(0)=0, f(1)=1': KICE comma -> formula 11.0~11.36 (123), text 5.77
            if not end and ch != ' ' and cells[i + 1][0] != ' ':
                x += unit * wts[pair_i]
                pair_i += 1
            if ustart is not None and (end or not cells[i + 1][2]):
                sh.draw_line((ustart, y + 3.1), (ink - 0.5, y + 3.1)); sh.finish(width=uw); ustart = None
            if bstart is not None and (end or not cells[i + 1][3]):
                sh.draw_rect(fitz.Rect(bstart - 0.72, y - 10.9 * k, ink + 0.70, y + 3.26 * k)); sh.finish(width=0.36)
                bstart = None
        if ln.bar is not None:
            sh.draw_rect(fitz.Rect(x + 2, y - size * 0.95, x1, y + size * 0.32)); sh.finish(width=0.36)
            lx = (x + 2 + x1 - sum(adv(c, 1, size) for c in ln.bar)) / 2
            for c in ln.bar:
                self.text(lx, y, c, face(c, 'b'), size)
                lx += adv(c, 1, size)
        if eqp is not None:
            eqp.shape.commit()
        sh.commit()
        bk = by_paper(BLANK_AT, EXAM_YEAR)
        if ublank:
            sh = self.page.new_shape()
            sh.draw_line((x, y + 3.1), (x1 - bk[4], y + 3.1)); sh.finish(width=uw); sh.commit()
            xr = (x + x1 - bk[4] - sum(adv(c, False, size) for c in ublank)) / 2
            for c in ublank:
                self.text(xr, y, c, face(c, 'r'), size)
                xr += adv(c, False, size)
        right = ln.right or ''
        if right.startswith('\t'):
            # an answer blank (kor2tr '\t\t': the mark had its own frame, '◦논의: [A]', '학생3 : [가]') is a frame from the
            # next word's place to the line's end with its mark centred (values BLANK); KICE sets '**[A]**' in 한양견명조
            # before 2028, the 2028 예시 in body text
            top, bot, lg, rg, _, bold = bk
            b = int(bold and '**' in right)
            mk = MARK.sub('', right).strip()
            bl = x - lg + (adv(' ', False, size) if cells else 0.0)
            sh = self.page.new_shape()
            sh.draw_rect(fitz.Rect(bl, y - top, x1 - rg, y + bot)); sh.finish(width=0.36); sh.commit()
            xr = (bl + x1 - rg - sum(adv(c, b, size) for c in mk)) / 2
            for c in mk:
                if c != ' ':
                    self.text(xr, y, c, face(c, 'b' if b else 'r'), size)
                xr += adv(c, b, size)
        elif '**' in right:
            # a bold mark at the line's end with no frame ('시간을 착각했어.  [B]', 2023 9월 화작 38): 한양견명조, no asterisks
            rc = [(c, b) for c, b, *_ in runs(right)]
            xr = x1 - sum(adv(c, b, size) for c, b in rc)
            for c, b in rc:
                if c != ' ':
                    self.text(xr, y, c, face(c, 'b' if b else 'r'), size)
                xr += adv(c, b, size)
        elif right:
            w = sum(adv(c, False, size) for c in right)
            xr = x1 - w
            for c in right:
                if c != ' ':
                    self.text(xr, y, c, face(c, 'r'), size)
                xr += adv(c, False, size)
        if self.rep_q is not None and cells:
            # REPORT: what this line needed. over = ink past the right end of its room (a centred table cell
            # spills as much on the left); squeeze = tightening per glyph pair / per word space; hs = glyph narrowing
            fs = [c_[0][1:-1] for c_ in cells if len(c_[0]) > 2 and c_[0][0] == '$' == c_[0][-1]]
            dsc = max([eq_box(f_, size)[1] for f_ in fs] + [0.25 * size])
            over = ink - x1
            self.rep_q['lines'].append(dict(y=round(y, 2), x0=round(x0, 1), x1=round(x1, 1), xs=round(x_start, 2),
                                            kind=getattr(self, 'rep_kind', 'line'),
                                            text=CAPTAG.sub('', ''.join(c_[0] for c_ in cells))[:60],
                                            over=round(over, 2), squeeze_pair=round(max(0.0, -extra_ch), 3),
                                            squeeze_space=round(max(0.0, -extra_sp), 3), hs=round(hs, 4)))
            self.note_bot(y + dsc)


def curly(t):
    """KICE text uses curly quotes; line files sometimes carry straight ones. A formula's ' is a prime and
    stays as it is (f'(1) was set as f’ (1) in the LM quote glyph: a small low mark and a gap)."""
    if '$' in t:
        parts = re.split(r'(\$[^$\n]+\$)', t)
        if len(parts) > 1:
            return ''.join(p if k % 2 else curly(p) for k, p in enumerate(parts))
    # a quote right after a circled label or a mark (㉢'바로, __'...) opens too
    t = re.sub(r'(^|[\s(\[|㉠-㉻ⓐ-ⓩ①-⑳_*^])"', r'\1“', t).replace('"', '”')
    return re.sub(r"(^|[\s(\[|㉠-㉻ⓐ-ⓩ①-⑳_*^])'", r'\1‘', t).replace("'", '’')


def parse(path):
    d = {'PASSAGE': [], 'QUESTION': [], 'BRACKETS': [], 'FILE': os.path.basename(path).split('.')[0]}
    sec = None
    body = open(path, encoding='utf-8').read().split('DIFFS:')[0]
    # KICE prints the full-width wave dash, unspaced, between ranges: (가)～(다), ㉠～㉤, 70～85 %
    body = re.sub(r'(?<=[)\]\d㉠-㉻ⓐ-ⓩ①-⑳가-힣])[ \t]*[~∼][ \t]*(?=[(\[\d㉠-㉻ⓐ-ⓩ①-⑳가-힣])', '～', body)
    caps, prev, bsz, blank = None, '', [], None
    if styles.PROFILE['subject'] == '수학영역':
        # the capitals' roles the whole question's words give (math_caps): '점을 $R$ 라 하자 ... $R$'
        caps = math_caps([r_.split('|', 1)[1] for r_ in curly(body).split('\n') if re.match(r'\s*[\d.RC]*\|', r_)])
    where = lambda: f'{path}:{lno}'
    for lno, raw in enumerate(curly(body).split('\n'), 1):
        m = re.match(r'(PAGE|HPAGE|COL|HCOL|HEADER|TOPCUT|BOTTOMCUT|PASSAGE|QUESTION|BRACKETS|DIFFS):\s*(.*)$', raw)
        if m:
            sec = m.group(1)
            if sec in ('PAGE', 'HPAGE', 'COL', 'HCOL', 'HEADER', 'TOPCUT', 'BOTTOMCUT'):
                d[sec] = m.group(2).strip().split('  (')[0]
            continue
        if sec is None and raw.strip():
            # (a file without its 'QUESTION:' header parsed to nothing and was set as an empty question 0)
            raise TypesetError(f'{where()}: text before any PASSAGE:/QUESTION: header: {raw.strip()[:40]!r}')
        if sec in ('PASSAGE', 'QUESTION') and raw.strip():
            # markers: '<< END >>' as '<<END>>'; an unknown one is an error (it used to fall through and crash below)
            m = re.fullmatch(r'<<\s*(BOX|END|SAY|IMG|SAME|TABLE|RTABLE|COLBREAK|FIG)(?![A-Za-z])\s*(.*?)\s*>>', raw.strip())
            if m:
                ps = re.fullmatch(r'(.*?)\s*\bp=([\d.]+) s=([\d.]+)', m.group(2)) if m.group(1) == 'BOX' else None
                sd = re.fullmatch(r'(.*?)\s*\bside=([\d.]+)', m.group(2)) if m.group(1) == 'BOX' else None
                if m.group(1) in ('BOX', 'TABLE', 'RTABLE', 'SAY'):
                    # a small-type frame (국어, ' p=… s=…'): its own line pitch, and type size (PDF size / SX)
                    bsz.append((float(ps.group(2)), float(ps.group(3)) / SX) if ps else None)
                elif m.group(1) == 'END' and bsz:
                    bsz.pop()
                if ps:
                    d[sec].append(('BOX', ps.group(1), *bsz[-1]))
                    continue
                if sd:
                    # a label frame beside the frame (국어, ' side=29.0': its width): ('BOX', label, -, -, width)
                    d[sec].append(('BOX', sd.group(1), None, None, float(sd.group(2))))
                    continue
                d[sec].append(('IMG', 'FIG:' + m.group(2)) if m.group(1) == 'FIG' else (m.group(1), m.group(2)))
                continue
            if raw.strip().startswith('<<'):
                raise TypesetError(f'{where()}: unknown marker {raw.strip()[:40]!r} (known: BOX, END, SAY, IMG, FIG, SAME, '
                                   'TABLE, RTABLE, COLBREAK)')
            if re.fullmatch(r'~(\s+-?[\d.]+)?', raw.strip()):
                d[sec].append(None)
                blank = float(raw.strip()[1:]) if raw.strip()[1:].strip() else None    # '~ 12.0': its size (kor2tr)
                continue
            if '|' not in raw:
                raise TypesetError(f"{where()}: a line must start with its indent and '|' ('0|...'): {raw.strip()[:40]!r}")
            ind, text = raw.split('|', 1)
            # '1/1.84|': first-line indent / indent of the lines AUTO_BREAK makes from it (국어, one paragraph per line)
            cind = None
            mc = re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)\s*', ind)
            if mc:
                ind, cind = mc.group(1), float(mc.group(2))
            if ind.strip() not in ('R', 'C') and not re.fullmatch(r'\s*\d+(\.\d+)?\s*', ind):
                raise TypesetError(f"{where()}: bad indent {ind.strip()!r} before '|' (a number, a/b, R or C)")
            last = text.rstrip().endswith('¶')
            text = text.rstrip().rstrip('¶')
            align = ind.strip() if ind.strip() in ('R', 'C') else 'L'
            ln = Line(0 if align != 'L' else float(ind), text, last or align != 'L', align, caps=caps, prev=prev)
            if cind is not None:
                ln.cind = cind
            if KOR_AUTO and last and align == 'L' and not (d[sec] and isinstance(d[sec][-1], Line) and not d[sec][-1].last):
                ln.kb = True        # a whole paragraph on one source line: kor_ends breaks it (KICE line files keep theirs)
            prev = text
            plain = ''.join(c for c, *_ in ln.cells)
            if sec == 'PASSAGE' and re.fullmatch(r'\([가-라]\)', plain):
                ln.cells = [(c, True, u, x) for c, _, u, x in ln.cells]      # (가) labels are set bold
            if bsz and bsz[-1]:
                ln.size = bsz[-1][1]
            ln.pre_blank, blank = blank, None
            if sec == 'PASSAGE' and plain.startswith('*'):
                ln.size = 10.0                                               # footnotes
            ln.sp_after = BREAKS.get(os.path.basename(path), {}).get(f'{sec}:{len(d[sec])}', True)
            d[sec].append(ln)
        elif sec == 'BRACKETS' and ':' in raw:
            lab, rng = raw.split(':', 1)
            a, b = re.findall(r'\d+', rng)[:2]
            d['BRACKETS'].append((lab.strip(), int(a) - 1, int(b) - 1))
            mx = re.search(r'x=(-?[\d.]+)', rng)
            if mx:      # kor2tr 'x=-15.6': the rule's x from the column's right edge, on the lines it marks
                for ln in d['PASSAGE'][int(a) - 1:int(b)]:
                    if isinstance(ln, Line):
                        ln.brx = float(mx.group(1))
    # a speaker's continuation lines hang 19.02pt in (KICE 2025 p18), whatever indent the line file gives
    if any(isinstance(l, Line) and l.cells and l.cells[0][1] == 2 for l in d['PASSAGE']):
        for l in d['PASSAGE']:
            if isinstance(l, Line) and 1.2 <= l.indent <= 2.2:
                l.indent = 19.02 / HAN
            if isinstance(l, Line) and 1.2 <= getattr(l, 'cind', 0) <= 2.2:
                l.cind = 19.02 / HAN
    if MATH and AUTO_BREAK:
        d['QUESTION'] = join_paras(d['QUESTION'])
    return d


def key(ln):
    return ''.join(c for c, *_ in ln.cells if c != ' ') if isinstance(ln, Line) else None


def stitch(a, b):
    """b continues the same passage, repeating the end of a: keep a up to where b starts, then all of b."""
    import difflib
    pa, pb = a['PASSAGE'], b['PASSAGE']
    ratio = lambda x, y: difflib.SequenceMatcher(None, x or '', y or '').ratio()
    ib = next(i for i, l in enumerate(pb) if key(l))
    best, at = max((ratio(key(l), key(pb[ib])), i) for i, l in enumerate(pa) if key(l))
    if best <= 0.8:
        print('NO OVERLAP, appended', a.get('FILE'), b.get('FILE'), key(pb[ib]))
        a['PASSAGE'] = pa + [None] + pb
        return a
    # the overlap is in both files: report where the two disagree
    la, lb = [l for l in pa[at:] if key(l)], [l for l in pb[ib:] if key(l)]
    for x, y in zip(la, lb):
        if key(x) != key(y) and '[가려짐]' not in key(x):
            print('OVERLAP DIFF', b.get('FILE'), '|', key(x), '|', key(y))
    if len(lb) <= len(la):
        return a                      # b shows nothing below what a already has
    # a block opener (bubble, box) just above the matched line belongs with it
    while ib > 0 and at > 0 and isinstance(pb[ib - 1], tuple) and pb[ib - 1][0] != 'END' \
            and isinstance(pa[at - 1], tuple) and pa[at - 1][0] == pb[ib - 1][0]:
        ib, at = ib - 1, at - 1
    a['PASSAGE'] = pa[:at] + pb[ib:]
    a['BRACKETS'] = [(lab, x + at - ib, y + at - ib) for lab, x, y in b['BRACKETS']] or a['BRACKETS']
    a['BOTTOMCUT'] = b.get('BOTTOMCUT', 'no')
    return a


def qnum(d):
    for l in d['QUESTION']:
        if isinstance(l, Line):
            m = re.match(r'(\d+)\.', ''.join(c for c, *_ in l.cells))
            return int(m.group(1)) if m else 0
    return 0


BREAKS = {}
CUR = {}              # build: the question being measured or set (named in error messages)
LOAD_WARN = []        # load_sets: problems found while reading the line files (duplicates), for the report
REFLOW = -0.42        # re-break a paragraph when a source line would need more squeeze per pair than this (pt)
PASS_W = 300.46       # passage text width: 96.4 .. 396.86 (column 87.9 .. 405.36, 8.5 in on each side)


def squeeze(ln, room):
    n = sum(1 for a, b in zip(ln.cells, ln.cells[1:]) if a[0] != ' ' and b[0] != ' ')
    m = sum(1 for c in ln.cells if c[0] == ' ')
    return (room - ln.natural()) / max(1.0, n + 1.75 * m), n, m


def reflow(items, width=None, level=0):
    """level 0: passage paragraphs at PASS_W; level 1: paragraphs directly inside a question's <보기> box, at the
    box's text width. Source lines not broken by KICE (a hand-written line file, a non-KICE paper) can be far too long for KICE's measure.
    A paragraph with such a line is broken again, KICE/HWP style: character by character (Korean words may
    split), a line may run over by the squeeze KICE commonly uses (0.25 pt per pair), a space never starts a
    line and closing marks stay with the line before."""
    width = PASS_W if width is None else width
    out, i, kinds = [], 0, []
    while i < len(items):
        it = items[i]
        if isinstance(it, tuple):
            if it[0] in ('BOX', 'SAY', 'TABLE', 'RTABLE'):
                kinds.append(it[0])
            elif it[0] == 'END' and kinds:
                kinds.pop()
        here = len(kinds) == level and (level == 0 or kinds[-1] == 'BOX')
        if not here or not isinstance(it, Line) or it.align != 'L' or it.bar or it.right:
            out.append(it); i += 1; continue
        par = [it]
        while not par[-1].last and i + len(par) < len(items) and isinstance(items[i + len(par)], Line) \
                and items[i + len(par)].align == 'L' and not items[i + len(par)].bar:
            par.append(items[i + len(par)])
        i += len(par)
        worst = min(squeeze(l, width - l.indent * HAN)[0] for l in par[:-1] or par if not l.last) if len(par) > 1 else 0
        if len(par) < 2 or worst >= REFLOW or any('·····' in l.src for l in par) or getattr(par[0], 'kbd', False):
            out += par; continue        # (leader dots run to the edge by hand: KICE 2024_수능 화작 36, a mark after them)
        cells = []
        for l in par:
            cells += l.cells
            if l is not par[-1] and getattr(l, 'sp_after', True) and l.cells and l.cells[-1][0] != ' ':
                c = l.cells[-1]
                cells.append((' ', 0, c[2], False))
        ind0, ind1 = par[0].indent, par[1].indent
        lines, cur = [], []
        for c in cells:
            if not cur and c[0] == ' ':
                continue
            trial = Line(ind0 if not lines else ind1, '', False, 'L', par[0].size)
            trial.cells = cur + [c]
            room = width - trial.indent * HAN
            s_, n, m = squeeze(trial, room)
            num = lambda ch: ch.isdigit() or ch in ',.'
            if s_ < -0.25 and cur and num(c[0]) and num(cur[-1][0]) and not cur[-1][0] in '.,' or \
                    s_ < -0.25 and cur and c[0].isdigit() and cur[-1][0] == ',' and len(cur) > 1 and cur[-2][0].isdigit():
                # never inside a number (8,360): the whole number goes down
                k = len(cur)
                while k > 0 and num(cur[k - 1][0]):
                    k -= 1
                if k > 0:
                    lines.append(cur[:k])
                    cur = cur[k:] + [c]
                    continue
            if s_ < -0.25 and cur and c[0] not in '.,?!)’”」』:;…·':
                lines.append(cur)
                cur = [] if c[0] == ' ' else [c]
            else:
                cur.append(c)
        if cur:
            lines.append(cur)
        for k, cs in enumerate(lines):
            while cs and cs[-1][0] == ' ':
                cs = cs[:-1]
            ln = Line(ind0 if k == 0 else ind1, '', k == len(lines) - 1, 'L', par[0].size)
            ln.cells = cs
            out.append(ln)
    return out


def load_sets():
    """One set = a passage (stitched from every file that holds part of it) and its questions."""
    global BREAKS
    LOAD_WARN.clear()
    try:
        BREAKS = json.load(open(f'{GOLD}/breaks.json', encoding='utf-8'))
    except FileNotFoundError:
        BREAKS = {}
    ds = [parse(p) for p in sorted(glob.glob(f'{GOLD}/*.lines.txt'))]
    for d in ds:
        if d['PASSAGE'] and isinstance(d['PASSAGE'][0], tuple) and d['PASSAGE'][0][0] == 'SAME':
            d['PASSAGE'] = []
    ranges = []
    for d in ds:
        m = re.match(r'\[(\d+)\s*[~～∼]\s*(\d+)\]', d.get('HEADER', ''))
        if m:
            ranges.append((int(m.group(1)), int(m.group(2))))
    sets = {}
    for d in sorted(ds, key=lambda d: d.get('TOPCUT', 'no').startswith('yes')):
        n = qnum(d)
        if MATH and d['QUESTION'] and n == 0:
            LOAD_WARN.append(dict(kind='no_number', q=0, file=d['FILE'],
                                  msg=f"{d['FILE']}: no question number ('N.') on its first line: set as question 0"))
        rng = next((r for r in ranges if r[0] <= n <= r[1]), (n, n))
        s = sets.setdefault(rng, {'HEADER': 'NONE', 'PASSAGE': [], 'BRACKETS': [], 'QS': {}, 'FILE': d['FILE']})
        if d.get('HEADER', 'NONE') != 'NONE':
            s['HEADER'] = d['HEADER']
        # the source's places ('PAGE: 3/20' + 'COL: 1' = where the question number is, 'HPAGE:' + 'HCOL:' = where the set
        # header is) as (page within this section from 1, column); SRC_PAGES keeps them
        src = lambda pk, ck: (int(re.match(r'\s*(\d+)', d[pk]).group(1)) - PAGE0 + 1, int(d.get(ck, '0') or 0)) \
            if re.match(r'\s*\d', d.get(pk, '')) else None
        if src('PAGE', 'COL'):
            s.setdefault('QPAGE', {}).setdefault(n, src('PAGE', 'COL'))
        if src('HPAGE', 'HCOL') and d.get('HEADER', 'NONE') != 'NONE':
            s['HPAGE'] = src('HPAGE', 'HCOL')
        if d['PASSAGE']:
            if s['PASSAGE']:
                stitch(s, d)
            else:
                s.update(PASSAGE=d['PASSAGE'], BRACKETS=d['BRACKETS'], BOTTOMCUT=d.get('BOTTOMCUT', 'no'))
        qf = s.setdefault('QFILE', {})
        if n not in s['QS']:
            qf[n] = d['FILE']
        elif d['QUESTION']:
            # a second file giving the same question number is dropped: say so
            LOAD_WARN.append(dict(kind='duplicate', q=n, kept=qf.get(n), dropped=d['FILE'],
                                  msg=f"question {n}: {d['FILE']} dropped, {qf.get(n)} already gives it"))
        s['QS'].setdefault(n, d['QUESTION'])
    if KOR_AUTO:
        for s_ in sets.values():
            s_['PASSAGE'], s_['BRACKETS'] = kor_break_passage(s_['PASSAGE'], s_['BRACKETS'])
    if REFLOW is not None:
        for s_ in sets.values():
            if not s_['BRACKETS']:          # [A]~[D] side brackets count source lines: keep those passages as they are
                s_['PASSAGE'] = reflow(s_['PASSAGE'])
            for n_, q_ in s_['QS'].items():
                # a <보기> box in a question: text between 8.5 insets of a frame from the choice indent (11.3).
                # Not math: KICE math never breaks inside a word (17 papers, 564 breaks: all at spaces or after a
                # formula), and place() re-breaks a math line that does not fit at its real width (auto_split)
                if not MATH:
                    s_['QS'][n_] = reflow(q_, COLS[0][1] - COLS[0][0] - TEXT_X - 17.0, level=1)
    return [sets[k] for k in sorted(sets)]


def units(items):
    """Group a flat item list into unsplittable units: a line, a gap, a picture, or a whole block."""
    out, cur, depth = [], [], 0
    for it in items:
        cur.append(it)
        if isinstance(it, tuple) and it[0] in ('BOX', 'SAY', 'TABLE', 'RTABLE'):
            depth += 1
        elif isinstance(it, tuple) and it[0] == 'END':
            depth -= 1
        if depth <= 0:
            out.append(cur); cur, depth = [], 0
    if cur:
        out.append(cur)
    return out


BS, BP = 9.0, 12.0        # chat bubble type size and line pitch (KICE: about 9.1 on 12.0)
_img_cache = {}
_svg_cache = {}


def raster_override(arg):
    """A finished raster redraw for this IMG marker (figs/raster.json: scene name -> png), or None."""
    figs = os.path.dirname(GOLD.rstrip('/')) + '/figs'
    try:
        name = json.load(open(figs + '/map.json', encoding='utf-8')).get(arg)
        path = json.load(open(figs + '/raster.json', encoding='utf-8')).get(name or '')
    except FileNotFoundError:
        return None
    return path if path and os.path.exists(path) else None


def picture(arg):
    """'<page> x0,y0,x1,y1 w=0.9' (a crop of pages/<page>.png) -> (png bytes, pixel w, pixel h, width fraction)."""
    ov = raster_override(arg)
    if ov and arg not in _img_cache:
        import io
        from PIL import Image
        m = re.search(r'w=([\d.]+)', arg)
        im = Image.open(ov).convert('L')          # print in gray, as KICE figures are
        buf = io.BytesIO(); im.save(buf, 'PNG')
        _img_cache[arg] = (buf.getvalue(), im.width, im.height, float(m.group(1)) if m else 0.9)
    if arg not in _img_cache:
        import io
        from PIL import Image
        m = re.match(r'(\S+)\s+(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s+w=([\d.]+))?', arg)
        if m is None:
            raise TypesetError(f"bad <<IMG {arg}>>: want 'photo x0,y0,x1,y1 [w=0.9]', a .svg file or <<FIG name>>")
        if not os.path.exists(f'{os.path.dirname(GOLD.rstrip("/"))}/pages/{m.group(1)}.png'):
            raise TypesetError(f"<<IMG {arg}>>: page picture {os.path.dirname(GOLD.rstrip('/'))}/pages/{m.group(1)}.png not found")
        im = Image.open(f'{os.path.dirname(GOLD.rstrip("/"))}/pages/{m.group(1)}.png').convert('L')
        im = im.crop(tuple(int(m.group(i)) for i in range(2, 6)))
        # a crop of a page picture: stretch levels so its white is paper white
        import numpy as np
        a = np.asarray(im, dtype=np.float32)
        lo, hi = np.percentile(a, 1), np.percentile(a, 80)
        if hi - lo > 40:
            im = Image.fromarray((np.clip((a - lo) / (hi - lo), 0, 1) ** 1.1 * 255).astype('uint8'))
        buf = io.BytesIO(); im.save(buf, 'PNG')
        _img_cache[arg] = (buf.getvalue(), im.width, im.height, float(m.group(6) or 0.9))
    return _img_cache[arg]


def figure_mod():
    from kice.figure import scene as figure
    return figure


def redrawn(arg):
    """Scene of the redrawn figure for this IMG marker (figs/map.json names it), or None."""
    figs = os.path.dirname(GOLD.rstrip('/')) + '/figs'
    try:
        fmap = json.load(open(figs + '/map.json', encoding='utf-8'))
        name = fmap.get(arg)
        if name is None:
            # boxes given by hand differ slightly: take the entry of the same page picture that overlaps most (IoU > 0.5)
            box = lambda a: [float(v) for v in re.match(r'\S+\s+([\d.]+),([\d.]+),([\d.]+),([\d.]+)', a).groups()]
            def iou(p, q):
                ix = max(0, min(p[2], q[2]) - max(p[0], q[0])); iy = max(0, min(p[3], q[3]) - max(p[1], q[1]))
                u = (p[2] - p[0]) * (p[3] - p[1]) + (q[2] - q[0]) * (q[3] - q[1]) - ix * iy
                return ix * iy / u if u else 0
            try:
                me = box(arg)
                cand = [(iou(me, box(k)), v) for k, v in fmap.items() if k.split()[0] == arg.split()[0]]
                best = max(cand) if cand else (0, None)
                name = best[1] if best[0] > 0.5 else None
            except (AttributeError, ValueError):
                name = None
        return figure_mod().load_scene(f'{figs}/{name}.json') if name and os.path.exists(f'{figs}/{name}.json') else None
    except FileNotFoundError:
        return None


TS, TR_ = 9.0, 13.6       # table type size and row height (KICE data tables in <보기>: about 9pt on 13~14)


def table(cv, rows, xl, xr, c, off):
    """Rows of cells split on '‖'. Column widths follow the widest cell, scaled to the room; the first row is
    the header (10 % gray). Returns the cursor after the table."""
    grid = [[x.strip() for x in r.split('‖')] for r in rows if r.strip()]
    if not grid:
        return c
    nc = max(len(r) for r in grid)
    grid = [r + [''] * (nc - len(r)) for r in grid]
    lines = [[Line(0, t, True, 'C', TS) for t in r] for r in grid]
    nat = [max(l[j].natural() for l in lines) + 6.0 for j in range(nc)]
    scale = (xr - xl) / sum(nat)
    ws = [w * scale for w in nat]
    top = c - off + 7.5
    TR = TR_
    if styles.PROFILE['subject'] != '수학영역':
        # KICE 국어 grid tables (work2/tabgeo.py, 15 papers): rows 17.8 apart (67 rows, p10~p90 16.6~19.9),
        # previous baseline -> first row 22.6 (23 tables)
        TR = 17.8
        top = c - off + 22.6 - 0.72 * TR
    xs = [xl]
    for w in ws:
        xs.append(xs[-1] + w)
    bot = top + TR * len(grid)
    if not cv.dry:
        sh = cv.page.new_shape()
        sh.draw_rect(fitz.Rect(xl, top, xr, top + TR))
        sh.finish(width=0, fill=(0.9, 0.9, 0.9), color=None); sh.commit()
        sh = cv.page.new_shape()
        for i in range(len(grid) + 1):
            sh.draw_line((xl, top + i * TR), (xr, top + i * TR))
        for x in xs:
            sh.draw_line((x, top), (x, bot))
        sh.finish(width=0.36); sh.commit()
        cv.rep_kind = 'cell'
        for i, l in enumerate(lines):
            for j, ln in enumerate(l):
                cv.draw_line(ln, xs[j], xs[j + 1], top + i * TR + TR * 0.72)
        cv.rep_kind = 'line'
    cv.note_bot(bot)
    return bot + 14.0 - PITCH + off          # next baseline 14 below the bottom rule


# KICE 국어 grids with their source geometry (kor2tr '<<TABLE xs=… s=…>>', work2/tabsurvey.py, 47 tables in 15 papers):
# per cell type size (PDF glyph size): a one-line row's height and its baseline under the row's top rule; the pitch of
# a cell's lines, and for a row of n > 1 lines its height pad + (n - 1) pitch and first baseline under the top rule
KGRID = ((10.2, 17.3, 12.3, 13.6, 16.8, 12.1), (10.7, 17.8, 12.8, 14.6, 20.5, 13.6), (99.0, 19.95, 14.0, 18.38, 18.4, 13.2))
KGRID_IN = 5.6          # a wrapped (left set) cell's text from its left rule
KGRID_MARK = 4.0        # a row's choice mark ('①', left of the grid at the text edge): baseline this far under the row's middle


def kor_grid(cv, rows, spec, xl, c, off):
    """국어 grid with the source's rules (xs: from the column's left edge; '/' between rows' own lists where cells are
    merged), cell type size s (PDF), cells' own line breaks ('⏎') and choice marks before a tab. Returns the cursor."""
    m = re.search(r'xs=([\d.,/g]+)', spec)
    # 'g' before an x: the cell from it is open, the space between two grids set side by side (no rules)
    groups = [[float(v.lstrip('g')) for v in g.split(',')] for g in m.group(1).split('/')]
    opens = [{j for j, v in enumerate(g.split(',')) if v.startswith('g')} for g in m.group(1).split('/')]
    s_ = float((re.search(r'\bs=([\d.]+)', spec) or [0, '10.4'])[1])
    size = s_ / SX
    h1, b1, pt, pad, tm = next(v[1:] for v in KGRID if s_ < v[0])
    cx = COLS[0][0] if xl < PW / 2 else COLS[1][0]
    grid = []
    for i, (mark, body) in enumerate(rows):
        xs = [cx + v for v in groups[min(i, len(groups) - 1)]]
        cells = [[t.strip() for t in x.split('⏎')] for x in body.split('‖')]
        cells += [['']] * (len(xs) - 1 - len(cells))
        n = max(len(x) for x in cells)
        grid.append((mark, xs, cells, n, h1 if n == 1 else pad + (n - 1) * pt, opens[min(i, len(opens) - 1)]))
    top = c - off + 22.6 - b1
    y = top
    for i, (mark, xs, cells, n, h, op) in enumerate(grid):
        if not cv.dry:
            runs_ = []                  # ruled stretches: open cells split the grid
            for j in range(len(xs) - 1):
                if j in op:
                    continue
                if runs_ and runs_[-1][1] == xs[j]:
                    runs_[-1][1] = xs[j + 1]
                else:
                    runs_.append([xs[j], xs[j + 1]])
            sh = cv.page.new_shape()
            if i == 0:
                for a, b in runs_:
                    sh.draw_rect(fitz.Rect(a, y, b, y + h))
                sh.finish(width=0, fill=(0.9, 0.9, 0.9), color=None); sh.commit()
                sh = cv.page.new_shape()
            for a, b in runs_:
                sh.draw_line((a, y), (b, y))
                if i == len(grid) - 1:
                    sh.draw_line((a, y + h), (b, y + h))
            for x in xs:                # an open cell's sides are its neighbours' outer rules
                sh.draw_line((x, y), (x, y + h))
            sh.finish(width=0.36); sh.commit()
            cv.rep_kind = 'cell'
            for j, ls in enumerate(cells[:len(xs) - 1]):
                k_ = len(ls)
                b0 = y + b1 if n == 1 else y + h / 2 - (k_ - 1) * pt / 2 + (tm - pad / 2)   # lines centred in the row
                for li, t in enumerate(ls):
                    if k_ == 1:
                        cv.draw_line(Line(0, t, True, 'C', size), xs[j], xs[j + 1], b0)
                    else:
                        cv.draw_line(Line(0, t, li == k_ - 1, 'L', size), xs[j] + KGRID_IN, xs[j + 1] - KGRID_IN, b0 + li * pt)
            if mark:
                cv.draw_line(Line(0, mark, True, 'L'), xl, xs[0], y + h / 2 + KGRID_MARK)
            cv.rep_kind = 'line'
        y += h
    cv.note_bot(y)
    return y + 14.0 - PITCH + off          # next baseline 14 below the bottom rule


def table_widths(needs, W, first_rule=True):
    """column widths for a math table W wide: KICE's equal columns, the first widened to its widest cell + 12.1
    ('P(X=x)'); when a cell needs more than its column, every column gets its need and the rest of W is shared
    equally; when the needs exceed W, they are scaled to W (draw_line then narrows those cells, and REPORT shows it)
    (before, a wide cell spilled into its neighbours, a wide first cell made the other widths negative)"""
    nc = len(needs)
    w = W / nc
    w0 = max(w, needs[0]) if first_rule else w
    ws = [w0] + [(W - w0) / (nc - 1)] * (nc - 1) if nc > 1 else [W]
    if all(a >= b - 1e-6 for a, b in zip(ws, needs)):
        return ws
    tot = sum(needs)
    if tot <= W:
        return [b + (W - tot) / nc for b in needs]
    return [b * W / tot for b in needs]


def mtable(cv, rows, xl, xr, c, off, caption='', after_table=None, inset=True):
    """KICE math data table in a question (확률분포 / 교차표, 2022 6월 e1 24, 2022 9월 e1 29 (two), 2023 9월 e1 27;
    rules measured in the KICE PDFs): 0.36 rules, no shading, left rule at the column text edge + 11.8 and
    right rule 0.7 inside the column's end (as the condition frames); columns equal (76.2 x 4, 60.9 x 5) unless the first cell needs more
    ('P(X=x)' 55.3 = its width + 12.1, then 41.6 x 6); rows 18.4~19.4 for plain cells (18.84 used), a fraction row 33.1 (= the formula
    height + 7.9); cells centred, baselines 3.9 under the row's middle; top 20.5~23.5 under the previous baseline
    (20.5), a second table 7.5 under the first, the next baseline 31.4~37.1 under the bottom rule (35.5, its formulas
    do not push it). A caption
    '(단위: 명)' sits right-aligned at 9.75 pt, its baseline 31.8 under the previous baseline and 4.26 over the top.
    xl = the column's text edge. Returns (cursor after the table, bottom rule y)."""
    grid = [[x.strip() for x in r.split('‖')] for r in rows if r.strip()]
    if not grid:
        return c, None
    nc = max(len(r) for r in grid)
    grid = [r + [''] * (nc - len(r)) for r in grid]
    lines = [[Line(0, t, True, 'C', SIZE) for t in r] for r in grid]
    if inset:                                    # (a table in a frame takes the frame's text edges)
        xl, xr = xl + 11.8, xr - 0.7             # the condition frames' sides (753.4 = column end 754.1 - 0.7)
    W = xr - xl
    # 'P(X=x)' 43.2 + 12.1 = KICE 55.3; other cells keep 8 clear at least
    needs = [max(l[j].natural() for l in lines) + (12.1 if j == 0 else 8.0) for j in range(nc)]
    ws = table_widths(needs, W)
    xs = [xl]
    for w_ in ws:
        xs.append(xs[-1] + w_)
    hs = []
    for l in lines:
        fs = [ch[1:-1] for ln in l for ch, *_ in ln.cells if len(ch) > 2 and ch[0] == '$' == ch[-1]]
        h = max([sum(eq_box(f_, SIZE)) for f_ in fs] or [0.0])
        hs.append(max(18.84, h + 7.9))
    cap_y = None
    if after_table is not None:
        top = after_table + 7.5
    elif caption:
        cap_y = c - off + 31.8
        top = cap_y + 4.26
    else:
        # captionless: KICE 20.51 (2022_9월 29, standard cells) and 23.52 (2023_9월 27, whose cells carry ~4.8 extra
        # padding: rows 28.4 / 42.8 against 18.8~19.4 / 33.1 in the three other tables) -> the standard table's 20.5
        # (was their mean 22.0, a value no paper uses). Row heights stay the standard ones for 2023_9월 too.
        top = c - off + 20.5
    bot = top + sum(hs)
    if not cv.dry:
        if cap_y is not None:
            cv.draw_line(Line(0, caption, True, 'R', 9.75), xl, xr, cap_y)
        sh = cv.page.new_shape()
        y_ = top
        for h in [0.0] + hs:
            y_ += h
            sh.draw_line((xl - 0.18, y_), (xr + 0.18, y_))
        for x in xs:
            sh.draw_line((x, top), (x, bot))
        sh.finish(width=0.36); sh.commit()
        y_ = top
        cv.rep_kind = 'cell'
        for h, l in zip(hs, lines):
            for j, ln in enumerate(l):
                ln.cellpad = 2.0                 # a cell too wide for its column is narrowed, 2pt clear of its rules
                cv.draw_line(ln, xs[j], xs[j + 1], y_ + h / 2 + 3.9)
            y_ += h
        cv.rep_kind = 'line'
    cv.note_bot(bot)
    return bot + 35.5 - PITCH + off, bot


RT_CHOICE, RT_BASE = 29.3, -1.0     # table bottom -> choice baseline (KICE 28.7, 29.9, 29.3); a baseline-like bottom


def clear_rt(c, off, rt, gap):
    """(place) the cursor moved so that the next baseline-like position (c - off) is `gap` under a floated table's
    bottom, and the table done with (before, choice rows, frames, pictures and the next question ran under it)"""
    if rt is None:
        return c, None
    return max(c, rt[1] + gap + off), None


def rtable(cv, rows, xr, y):
    """KICE math 표준정규분포표 (8 in 17 papers): a grid floated right of the line at y, its right rule on the column's text edge,
    columns 31.2 / 76.5 wide (natural widths when not two columns), rows 17.13, 0.36 rules, no shading, cells
    centred; its header baseline 2.8 under the baseline of the line it starts beside. Takes no vertical room."""
    grid = [[x.strip() for x in r.split('‖')] for r in rows if r.strip()]
    if not grid:
        return
    nc = max(len(r) for r in grid)
    grid = [r + [''] * (nc - len(r)) for r in grid]
    lines = [[Line(0, t, True, 'C', SIZE) for t in r] for r in grid]
    ws = [31.2, 76.5] if nc == 2 else [max(l[j].natural() for l in lines) + 12.0 for j in range(nc)]
    if nc == 2:
        ws = [max(w, max(l[j].natural() for l in lines) + 8.0) for j, w in enumerate(ws)]
    xs = [xr - sum(ws)]
    for w in ws:
        xs.append(xs[-1] + w)
    RP = 17.13
    top = y + 2.8 - 12.3
    if cv.dry:
        return xs[0], top + RP * len(grid)
    sh = cv.page.new_shape()
    for i in range(len(grid) + 1):
        sh.draw_line((xs[0], top + i * RP), (xs[-1], top + i * RP))
    for x in xs:
        sh.draw_line((x, top), (x, top + RP * len(grid)))
    sh.finish(width=0.36); sh.commit()
    cv.rep_kind = 'cell'
    for i, l in enumerate(lines):
        for j, ln in enumerate(l):
            cv.draw_line(ln, xs[j], xs[j + 1], top + i * RP + 12.3)
    cv.rep_kind = 'line'
    cv.note_bot(top + RP * len(grid))
    return xs[0], top + RP * len(grid)


MEMO = {}
DUMP = [] if config.get('DUMP_LINES') else None     # DUMP_LINES=file.json: every question line / picture as set
# question -> slot (2 x page + column within its section) on every KICE math paper 2022~2027 (17 papers, 708 questions)
MATH_SLOT = {1: 0, 2: 0, 3: 1, 4: 1, 5: 2, 6: 2, 7: 3, 8: 4, 9: 4, 10: 5, 11: 6, 12: 7, 13: 8, 14: 9, 15: 10, 16: 11, 17: 11,
             18: 12, 19: 12, 20: 13, 21: 14, 22: 15, 23: 0, 24: 1, 25: 2, 26: 3, 27: 4, 28: 5, 29: 6, 30: 7}
EXPECT_LABEL = {1: '5지선다형', 16: '단답형', 23: '5지선다형', 29: '단답형'}     # the section label over these (KICE)
SHORT_FIRST = (16, 29)     # first 단답형 question of each section
if ONE_BOOKLET:
    # 2028 on (provisional, 잠정: KICE 2028학년도 예시문항 수학, 30 questions on 12 pages, one section): 1~21 5지선다형,
    # 22~30 단답형; the slots as set there (y2028 measure of the sample)
    MATH_SLOT = MATH_SLOT_2028
    EXPECT_LABEL = {1: '5지선다형', 22: '단답형'}
    SHORT_FIRST = (22,)
COL_FOOT = 1067.3          # the column rule ends here: no ink of a question may go lower
REPORT = config.get('REPORT')      # REPORT=file.json: per-question fit report


def math_label(cv, text, x0, rule_y, layout):
    """KICE math section label in a 0.36 box under the head rule (2026 수능 p1/p6/p12, 2027 9월 the same):
    5지선다형 box col+(-0.1..110.3), 단답형 col+(-0.1..79.2), y rule+12.6..36.3; #태고딕 14.62pt on a 15.12 pitch,
    baseline rule+29.74; first glyph at col+21.0 ('5', 14.47pt) / col+17.2 ('단')."""
    if layout or cv.dry:
        return
    w = 110.3 if text == '5지선다형' else 79.2
    sh = cv.page.new_shape()
    sh.draw_rect(fitz.Rect(x0 - 0.1, rule_y + 12.6, x0 + w, rule_y + 36.3)); sh.finish(width=0.36); sh.commit()
    if ONE_BOOKLET:     # 2028: 태고딕 15.0 on a 17.16 pitch (values MATH_LABEL_2028)
        L = ML28; st = (1, 1, L['dx'] / L['size'], L['dy'], 0); yb = rule_y + L['base']
        x = x0 + (L['first'][0] if text == '5지선다형' else L['first'][1])
        if text == '5지선다형':
            cv.text(x0 + L['five'], yb, '5', 'tg', L['size'], sx=L['sx'], st=st)
        for i, ch in enumerate(text.lstrip('5')):
            cv.text(x + L['pitch'] * i, yb, ch, 'tg', L['size'], sx=L['sx'], st=st)
        return
    if text == '5지선다형':
        cv.text(x0 + 21.0, rule_y + 29.74, '5', 'xt', 14.47, sx=1.0)
        xs = [x0 + 29.58 + 15.12 * i for i in range(4)]; chars = '지선다형'
    else:
        xs = [x0 + 17.2 + 15.12 * i for i in range(3)]; chars = '단답형'
    for ch, x in zip(chars, xs):
        cv.text(x, rule_y + 29.74, ch, 'xt', 14.62, sx=1.0)


def math_choice_rows(it):
    """KICE math puts the five choices on tab stops (2026 수능 p1~p20): markers at column + 11.3 + 61.25 k when all
    five fit (value text 16.9 after its marker), else 3 + 2 on a 102.1 pitch, else one per line. A source line that holds
    several markers is split here into those rows (-> [Line]) or None when it is no choice row."""
    cs = it.cells
    mk = [i for i, c in enumerate(cs) if c[0] in '①②③④⑤']
    if len(mk) < 2 or mk[0] != 0:
        return None
    segs = []
    for a, b in zip(mk, mk[1:] + [len(cs)]):
        v = list(cs[a + 1:b])
        while v and v[0][0] == ' ': v = v[1:]
        while v and v[-1][0] == ' ': v = v[:-1]
        segs.append((cs[a], v))
    wid = [sum(advances(v, it.size)) if v else 0.0 for _, v in segs]
    # a source row with fewer than five markers is half of a 3 + 2 layout (KICE <보기> rows 'ㄱ ②ㄱ, ㄴ ...': 102.1 pitch
    # though they would fit 61.25; 9 of 9 rows, 4 papers)
    if max(wid) <= 61.25 - 16.9 - 4.5 and len(segs) == 5:
        per, pitch = len(segs), 61.25
    elif max(wid) <= 102.1 - 16.9 - 4.5:
        per, pitch = 3, 102.1
    else:
        per, pitch = 1, 0.0
    rows = []
    for r0 in range(0, len(segs), per):
        grp = segs[r0:r0 + per]
        ln = Line(0, '', True, 'L', it.size)
        ln.cells = [x for m_, v in grp for x in [m_, *v]]
        ln.tabs = [(TEXT_X + pitch * j, m_, v) for j, (m_, v) in enumerate(grp)]
        rows.append(ln)
    return rows


# ---- KICE math automatic line breaking -------------------------------------------------------------------
# Generated problems come as one paragraph per line; KICE line files carry their own breaks. AUTO_BREAK=1 joins
# every question paragraph (parse) and breaks it here; otherwise only a single-line paragraph wider than its room, or a
# line that would need narrowing below HS_MIN, is re-broken (with the rest of its paragraph). Math questions only.
AUTO_BREAK = config.get('AUTO_BREAK') in ('1', '2')
# AUTO_BREAK=2: generated text (one source line per paragraph): a one-line paragraph goes through the KICE rule too.
# Not for KICE line files: their '¶' lines are KICE's own hand breaks, which its editors squeezed past
# 2.5pt (AUTO_BREAK=1 with this rule, KICE line files within 3pt: 77.7 -> 76.9%, 10 questions 8~10pt lower, '일 때,' / '[3점]' pushed down)
AUTO_ONE = config.get('AUTO_BREAK') == '2'
KOR_AUTO = AUTO_BREAK and not MATH      # 국어: a paragraph written on one source line is broken by kor_ends
KOR_BS = float(config.get('KOR_BRK_S') or 0)     # 국어 AUTO_BREAK: pt a line may run over per word space (default 0)
# KOR_SQ_S=0.25: a paragraph whose last line would fill under a fifth of its room is set at 0.25pt per word space when
# that saves a line (2022~2025 free run: lines 12,648 -> 12,668 of 16,759, net extra lines +99 -> +46; 2026~2027 never
# tuned on: 6,693 -> 6,709 of 8,752, +99 -> +67; grid S 0.2~0.5 x F 0.15~0.3, kbreak-20261206 explore2b.log). Off by
# default: layout on 2022~2026 gains (same column 971 -> 977 of 1,047, within 3pt 590 -> 611) but 2027 loses (within
# 3pt 112 -> 111, 10pt 121 -> 119 of 210)
KOR_SQ_S = float(config.get('KOR_SQ_S') or 0)
KOR_SQ_F = float(config.get('KOR_SQ_F') or 0.2)
# the straddling word is pulled back when it overflows by at most -6 + 3.75 pt per syllable of it: KICE's editors
# squeeze a line further for a longer word (a logistic on 6,650 straddle points of 2022~2025, 664 pulled, gives
# -3.1 + 4.1 per syllable; grid best with paragraphs not worse). Free run 2022~2025: lines 12,648 -> 12,675 of 16,759;
# 2026~2027, never tuned on: 6,693 -> 6,701 of 8,752; layout 2022~2026 within 3pt 590 -> 592, 10pt 659 -> 661 of
# 1,047, 2027 unchanged; KICE's normal-spacing lines 5,032 -> 5,016 of 5,193 (kbreak-20261206 pull3_*.log, lm_kbp_*)
# KOR_PULL=A,C sets it, KOR_PULL=off turns it off
_kp = config.get('KOR_PULL') or '-6,3.75'
KOR_PULL = None if _kp == 'off' else tuple(float(x) for x in _kp.split(','))
HS_MIN = 0.97
BREAK_PROBE = [] if config.get('BREAK_PROBE') else None      # BREAK_PROBE=file.json: fit numbers of every line
NO_START = set('.,?!):;]}’”…·%')
PT_MARK = re.compile(r'\[\s*\d\s*점\s*\]')
LABEL_START = re.compile(r'\s*(\([가-마]\)|[ㄱ-ㅎ]\.\s)')
# Where KICE breaks (17 papers, 569 breaks inside question paragraphs): at a word space (519 with
# the space glyph kept at the line end, 43 more at a word boundary of a full line), or between a long formula and the
# particle after it (7: '$P(A|B)=P(B|A)$ / 일 때', cases blocks; a short one goes down with its particle, 23 of 23),
# never inside a Korean word and never inside a formula. A line holds the words that fit with at most BRK_C pt over
# the room in our widths (fitted on 9 papers: 242 of 306 breaks reproduced line by line; draw_line then squeezes the
# spaces). KICE's own lines run over by more where its editors tightened a paragraph's letter spacing (up to 33pt,
# 2024_수능 e3 26), which a breaking rule cannot know.
# Generated text (AUTO_BREAK=2) has no hand squeeze, so its allowance comes from KICE lines its editors did not tighten
# (letter pairs at the normal -0.35, on a KICE-break probe of the KICE line files):
# need <= C < need-with-the-next-word reproduced by C 2027학년도 -0.75..0 (37 of 39; 2027 9월 -1..0, 19 of 19; 2.5: 34),
# 2026 0.5~0.75 (51 of 61; 0: 50, 2.5: 50), 2022~2025 3.0 (284 of 332; 2.5: 281) -> 0 for the default (2027), 0.5 for
# EXAM_YEAR 2026, 2.5 before. KICE's own line files (AUTO_BREAK unset / 1) keep 2.5: their re-broken paragraphs were
# hand-squeezed (67 of 499 lines tighter, need up to 33pt)
from kice.values import by_paper
from kice.values.page import BRK_C_KICE, BRK_C_AUTO2, BRK_LAST_AUTO2   # by 학년도 (values table)
BRK_C = float(config.get('BRK_C') or (BRK_C_KICE if not AUTO_ONE else by_paper(BRK_C_AUTO2, EXAM_YEAR)))
BRK_B = float(config.get('BRK_B', '0'))     # (per glyph pair; 0 = off, kept for measuring)
# The stem's last line (AUTO_BREAK=2): KICE squeezes harder to keep the sentence's last word before [n점] ('...고른
# 것은?' / '[4점]' alone at the right edge, 2027 9월 13: 3.4pt over in our widths) and to keep [n점] at a line end.
# Measured on a KICE-break probe of the KICE line files: last word kept with [n점] alone
# (KICE overflow > 0, hand-squeezed lines left out) 2027 0.6/2.25/3.4, 2026 4.06; moved down with [n점] (overflow had
# it stayed) 2027 >= 9.74, 2026 >= 5.89 -> 2026~2027 C 4.5~5.5 all 31 of 31 (BRK_C 0/0.5: 27); 2024~25 best 2~3
# (41 of 42; 2.5 = BRK_C), 2022~23 best 7~8 (29 of 32; 2.5: 25). The same C for [n점] kept at a line end: 2026 at 5
# 135 of 138 (0.5: 134), 2027 91 of 91 for any C, 2022~23 at 7 270 of 271 (2.5: 266). Only for AUTO_BREAK=2
BRK_LAST = float(config.get('BRK_LAST') or (BRK_C if not AUTO_ONE else by_paper(BRK_LAST_AUTO2, EXAM_YEAR)))
# A paragraph's rest that fits on one line with at most BRK_REST pt over stays on it (AUTO_BREAK=2): KICE never leaves
# a last line it could have squeezed back. BREAK_PROBE on the KICE line files, common parts of all 17 papers
# (mathtune/widow3.py, rests not ending in [n점]): last lines KICE squeezed run up to 17.5pt over in 2022~2025
# (28 lines) and 19.3 in 2026~2027 (14); its wrapped last lines would have needed 24.5pt or more to join the line
# above (2022~2025, 57 paragraphs; 2026~2027 39.7 or more, 24). 21 = midway between 17.5 and 24.5 on 2022~2025.
# A rest ending in [n점] is left to BRK_LAST: KICE squeezed those 0.7~13.6 over (13 lines) but sent [n점] alone
# at 7.1~24.4 (13 of 24 below 24.5)
BRK_REST = 21.0
FP_W = 50.0                       # a formula at least this wide (pt) may end a line without its particle (KICE: 59~156 split, <= 21 not)
RENDER_SP, RENDER_PAIR = 1.15, 1.2   # what draw_line can squeeze (spaces, then every pair): beyond it a source line is re-broken


def formula_only(cells):
    """a line of formulas with ', ' between (a trailing '( ... )' condition aside): what KICE math displays"""
    dc = cells
    if dc and dc[-1][0] == ')':
        j_ = max((i for i, c_ in enumerate(dc) if c_[0] == '('), default=-1)
        if j_ > 0:
            dc = dc[:j_]
    return bool(dc) and any(len(ch) > 2 and ch[0] == '$' for ch, *_ in dc) and \
        all(ch in ' ,.;:' or (len(ch) > 2 and ch[0] == '$') for ch, *_ in dc)


def src_display(ln, kinds):
    """(join_paras) a source line that is a display: formulas only in the stem, box_display() in a frame
    (whether a line displays is decided on the source lines, before breaking; KICE's 5 formula-only lines inside a
    paragraph, '$P(A\\cup B)=1$, ... / 일 때', are all displays at 40.5)"""
    if not isinstance(ln, Line) or re.match(r'\s*\d+\.', ln.src):
        return False
    if kinds:
        return len(kinds) == 1 and kinds[0] == 'BOX' and box_display(ln.cells)
    return formula_only(ln.cells)


def disp_split(it, room, disp=True):
    """A display list wider than its room ('$a$, $b$, $c$') breaks after a comma, the comma kept on the line (KICE
    2024_수능 e2 29, 2027_6월 22: a display ending ',' then the next display): (head, tail) or (it, None)"""
    t = copy.copy(it); t.disp = disp
    if t.natural() <= room + 1e-6:
        return it, None
    cs = it.cells
    cuts = [i for i in range(1, len(cs) - 1) if cs[i][0] == ' ' and cs[i - 1][0] == ',']
    best = None
    for i in cuts:
        t.cells = cs[:i]
        if t.natural() <= room + 1e-6:
            best = i
        else:
            break
    if best is None:
        if not cuts:
            return it, None
        best = cuts[0]                                 # the first formula alone is too wide: it goes left (disp_x0)
    head, tail = copy.copy(it), copy.copy(it)
    head.cells, tail.cells = cs[:best], cs[best + 1:]
    return head, tail


BULLET_HANG = 14.1       # '∙ ' item: its next lines start this far from the bullet (KICE, 4 lines in 2 papers)
DOTS_STOP = 172.2        # '…… ㉠' markers in a frame: from the frame's text edge (KICE 2026_수능 20, 2 lines)
REL_CODES = (0xE047, 0xE055, 0xE056, 0x2264, 0x2265, 0x2260)      # = < > ≤ ≥ ≠ in eqtype's codes


def first_rel(cells, size):
    """(x of the first full-size relation on the baseline in a line's opening formula, whether the formula starts with
    it) or None"""
    if not cells or not (len(cells[0][0]) > 2 and cells[0][0][0] == '$' == cells[0][0][-1]):
        return None
    gl = sorted(_eqtype().layout(cells[0][0][1:-1], EQS(size)).glyphs, key=lambda g: g[1])
    for i, g in enumerate(gl):
        if g[0] in REL_CODES and abs(g[2]) < 1.5 and g[3] >= 0.9 * EQS(size):
            return g[1], i == 0
    return None


def dots_at(cells):
    """index of the '……' that opens a trailing '…… ㉠' marker, or None"""
    t = ''.join(c[0] if len(c[0]) == 1 else '\0' for c in cells)
    m = re.search(r'…+\s*[㉠-㉻]\s*$', t)
    return m.start() if m and m.start() > 0 else None


def Line_pre(it, mk):
    """the part of a line before its '…… ㉠' marker"""
    t = copy.copy(it)
    cs = it.cells[:mk]
    while cs and cs[-1][0] == ' ':
        cs = cs[:-1]
    t.cells = cs
    return t


def disp_x0(it, width):
    """where a stem display starts, from the column edge: KICE's 40.6 (248 of its 259 displays 39.8~43, the widest
    261.8 ending at 301.6); one wider than the room left after 40.6 moves left only as far as it must, never past the
    text edge 11.3 (KICE has none)"""
    nat = it.natural()
    return DISP_X if nat <= width - DISP_X else max(TEXT_X, width - nat)


def join_paras(items):
    """AUTO_BREAK: each run of source lines up to the paragraph end ('¶') becomes one Line, its texts joined by single
    spaces (math_text then drops the space before a particle). Choice rows and table rows stay as they are."""
    out, kinds, i = [], [], 0
    while i < len(items):
        it = items[i]
        if isinstance(it, tuple):
            if it[0] in ('BOX', 'SAY', 'TABLE', 'RTABLE'):
                kinds.append(it[0])
            elif it[0] == 'END' and kinds:
                kinds.pop()
        if (not isinstance(it, Line) or it.align != 'L' or it.bar or it.right
                or (kinds and kinds[-1] in ('TABLE', 'RTABLE', 'SAY')) or it.src.lstrip()[:1] in '①②③④⑤'):
            out.append(it); i += 1; continue
        if src_display(it, kinds):
            out.append(it); i += 1; continue       # a source line of formulas only is a display: never joined
        if it.last:
            # AUTO_BREAK=2: a one-line paragraph goes through the KICE rule too (before, one 0~50pt over its room
            # was kept whole and squeezed by draw_line, Hangul ink touching)
            it.auto = AUTO_ONE
            out.append(it); i += 1; continue
        par = [it]
        while not par[-1].last and i + len(par) < len(items):
            nx = items[i + len(par)]
            if not isinstance(nx, Line) or nx.bar or nx.right or nx.src.lstrip()[:1] in '①②③④⑤' or \
                    not (nx.align == 'L' or PT_MARK.fullmatch(nx.src.strip())) or LABEL_START.match(nx.src) or \
                    src_display(nx, kinds):
                break                                  # a condition label '(나)' / <보기> 'ㄴ.' opens a paragraph of its own
            par.append(nx)
        i += len(par)
        if len(par) == 1:
            it.auto = AUTO_ONE
            out.append(it); continue
        ln = Line(it.indent, ' '.join(l.src.strip() for l in par), True, 'L', it.size, caps=it.caps, prev=it.prev_src)
        ln.sp_after = getattr(it, 'sp_after', True)
        ln.auto = True
        out.append(ln)
    return out


def fit_need(ln, x0, x1, cells=None):
    """what draw_line will see for ln (or its first `cells`) set from x0 to x1: (width over the room, spaces, pairs)"""
    t = copy.copy(ln)
    if cells is not None:
        t.cells = cells
    cs, k = t.cells, t.size / SIZE
    x = x0 + t.indent * HAN * k
    if (cs and len(cs[0][0]) > 2 and cs[0][0][0] == '$' and t.align == 'L'
            and not getattr(t, 'disp', False) and not getattr(t, 'nopad', False)):
        x += EQ_LPAD * k
    m = sum(1 for c in cs if c[0] == ' ')
    n = sum(1 for a, b in zip(cs, cs[1:]) if a[0] != ' ' and b[0] != ' ')
    return t.natural() - (x1 - x), m, n


def prefix_needs(ln, x0, x1, lo, ends):
    """fit_need(ln, x0, x1, ln.cells[lo:e]) for every e in ends, from one pass of running sums (before, auto_split
    re-measured the whole prefix at every break point, quadratic in the paragraph)"""
    cs, size = ln.cells, ln.size
    k = size / SIZE
    x = x0 + ln.indent * HAN * k
    if (len(cs) > lo and len(cs[lo][0]) > 2 and cs[lo][0][0] == '$' and ln.align == 'L'
            and not getattr(ln, 'disp', False) and not getattr(ln, 'nopad', False)):
        x += EQ_LPAD * k
    room = x1 - x
    seg = cs[lo:]
    a = advances(seg, size)
    P, M, N = [0.0], [0], [0]
    for i, c in enumerate(seg):
        P.append(P[-1] + a[i])
        M.append(M[-1] + (c[0] == ' '))
        N.append(N[-1] + (i > 0 and c[0] != ' ' and seg[i - 1][0] != ' '))
    out = []
    for e in ends:
        j = e - lo
        if j <= 0:
            out.append((-room, 0, 0)); continue
        c, b = seg[j - 1][0], seg[j - 1][1]
        last = advances(seg[max(0, j - 2):j], size)[-1]       # the last cell's advance without a next cell
        out.append((P[j - 1] + last + (raw(c, b, size) - adv(c, b, size)) - room, M[j], N[j]))
    return out


def fits(need, m, n, k):
    """the line draw_line can set without narrowing its glyphs"""
    return need <= (RENDER_SP * m + RENDER_PAIR * (n + m)) * k + 1e-6


def fits_kice(need, m, n, k, c=None):
    """the words KICE (Hancom) keeps on a line (c: the allowance, BRK_C unless given)"""
    return need <= ((BRK_C if c is None else c) + BRK_B * (n + m)) * k + 1e-6


def fits_last(need, m, n, k):
    """the stem's last word kept before a [n점] left alone, or [n점] kept at the line end (BRK_LAST), when draw_line
    can still set it without narrowing glyphs"""
    return fits_kice(need, m, n, k) or (fits_kice(need, m, n, k, BRK_LAST) and fits(need, m, n, k))


def break_ctx(it, q, stack, xl):
    """(x0 of the line's text, indent draw_line will use, cells before the text) as place() sets this line, or None
    when it is not broken (passages, choice rows, displayed formulas, nested boxes)"""
    if q is None or getattr(it, 'tabs', None) or it.align != 'L' or it.bar or it.right or getattr(it, 'disp', False):
        return None
    txt = ''.join(ch for ch, *_ in it.cells)
    if stack:
        if len(stack) != 1:
            return None
        title = stack[-1][3]
        if not title:                                  # condition box: as place()'s box branch
            if re.match(r'\([가-마]\) |∙ ', txt):
                return xl, 0, 0
            if box_display(it.cells) and not getattr(it, 'nodisp', False):
                return None
            return xl, q.get('hang', 0), 0
        if title == '보기':
            if re.match(r'[ㄱ-ㅎ]\. ', txt) or not (q.get('hang') and it.indent):
                return xl, it.indent, 0
            return xl, q['hang'], 0
        return xl, it.indent, 0
    if txt[:1] in '①②③④⑤':
        return None
    if not q.get('started'):
        m = re.match(r'(\d+)\.\s*', txt)
        if m:
            return xl + num_text_x(m.group(1)), 0, m.end()
    if q.get('started') and not getattr(it, 'nodisp', False) and \
            all(ch in ' ,.;:' or (len(ch) > 2 and ch[0] == '$') for ch, *_ in it.cells):
        return None                                    # a displayed formula (place() sets it at 40.6, unbroken)
    pt = 0.68 if not q.get('choice') and (PARTICLE_START.match(txt) or q.get('prev') in ('box', 'img', 'mtable')) else 0.0
    return xl + TEXT_X + pt + (HAN if q.get('choice') else 0), 0, 0


def break_points(cs, lo, size):
    """(end of this line, start of the next) where a line may break: a word space (dropped), not before closing
    punctuation; after a formula FP_W wide or more, before the Hangul that follows it"""
    out = []
    for i in range(lo + 1, len(cs) - 1):
        if cs[i][0] == ' ' and cs[i + 1][0] != ' ' and cs[i + 1][0][:1] not in NO_START and cs[i - 1][0] != ' ':
            out.append((i, i + 1))
        elif (len(cs[i][0]) > 2 and cs[i][0][0] == '$' == cs[i][0][-1] and '가' <= cs[i + 1][0][:1] <= '힣'
              and eq_width(cs[i][0][1:-1], size) >= FP_W):
            out.append((i + 1, i + 1))
    return out


def auto_split(cv, it, items, k, q, stack, xl, xr):
    """Break `it` where KICE (Hancom, 어절 단위) would: the longest run of words that fits with the squeeze KICE uses;
    the rest goes back into items at k as the next line. Returns the line to set now."""
    ctx = break_ctx(it, q, stack, xl)
    if ctx is None:
        return it
    x0, ind, lo = ctx
    kk = it.size / SIZE
    t = copy.copy(it); t.indent = ind
    need, m, n = fit_need(t, x0, xr, it.cells[lo:])
    if BREAK_PROBE is not None and not cv.dry and not cv.measuring:
        nxt = items[k] if k < len(items) else None
        rec = dict(q=getattr(cv, 'cur_q', None), t=''.join(ch for ch, *_ in it.cells)[:40], need=need, m=m, n=n, k=kk,
                   last=it.last, box=stack[-1][3] if stack else None)
        rec['fw'] = sum(eq_width(ch[1:-1], it.size) for ch, *_ in it.cells if len(ch) > 2 and ch[0] == '$' == ch[-1])
        rec['nf'] = sum(1 for ch, *_ in it.cells if len(ch) > 2 and ch[0] == '$' == ch[-1])
        rec['te'] = ''.join(ch for ch, *_ in it.cells)[-24:]
        if not it.last and isinstance(nxt, Line) and nxt.cells:
            j = next((i for i, c in enumerate(nxt.cells) if c[0] == ' '), len(nxt.cells))
            w = list(nxt.cells[:j])
            rec['w'] = ''.join(ch for ch, *_ in w)[:20]
            rec['need1'], rec['m1'], rec['n1'] = fit_need(t, x0, xr, it.cells[lo:] + [(' ', 0, False, False)] + w)
            rec['fw1'] = sum(eq_width(ch[1:-1], it.size) for ch, *_ in w if len(ch) > 2 and ch[0] == '$' == ch[-1])
            rec['needall'] = fit_need(t, x0, xr, it.cells[lo:] + [(' ', 0, False, False)] + list(nxt.cells))[0]
            if len(w) > 1 and len(w[0][0]) > 2 and w[0][0][0] == '$':       # the next word's formula alone
                rec['needf'] = fit_need(t, x0, xr, it.cells[lo:] + [(' ', 0, False, False)] + w[:1])
        elif isinstance(nxt, Line) and nxt.cells:      # (a source line end: the next line's first word, as 'p' fields)
            j = next((i for i, c in enumerate(nxt.cells) if c[0] == ' '), len(nxt.cells))
            w = list(nxt.cells[:j])
            rec['pw'] = ''.join(ch for ch, *_ in w)[:20]
            rec['pnt'] = ''.join(ch for ch, *_ in nxt.cells)[:40]
            rec['pneed1'] = fit_need(t, x0, xr, it.cells[lo:] + [(' ', 0, False, False)] + w)[0]
            rec['pneedall'] = fit_need(t, x0, xr, it.cells[lo:] + [(' ', 0, False, False)] + list(nxt.cells))[0]
        BREAK_PROBE.append(rec)
    auto = getattr(it, 'auto', False)
    if not auto:
        if fits(need, m, n, kk) or not (m or n):
            return it
        nat = need + (xr - x0)
        single = it.last and not (k >= 2 and isinstance(items[k - 2], Line) and not items[k - 2].last)
        if not single and (xr - x0) / max(1.0, nat) >= HS_MIN:
            return it                                  # a source break a little off: draw_line narrows it (>= HS_MIN)
        par = [it]
        while not par[-1].last and k < len(items) and isinstance(items[k], Line) and not items[k].bar and \
                (items[k].align == 'L' or PT_MARK.fullmatch(items[k].src.strip())) and not LABEL_START.match(items[k].src):
            par.append(items.pop(k))
        if len(par) > 1:
            j_ = Line(it.indent, ' '.join(l.src.strip() for l in par), True, 'L', it.size, caps=it.caps, prev=it.prev_src)
            for a in ('sp_after', 'uw'):
                if hasattr(it, a):
                    setattr(j_, a, getattr(it, a))
            it = j_
            need, m, n = fit_need(t, x0, xr, it.cells[lo:])
        it.auto = True
    cs = it.cells
    mark_end = PT_MARK.search(''.join(ch for ch, *_ in cs[lo:])[-8:])
    if fits_kice(need, m, n, kk) or (mark_end and fits_last(need, m, n, kk)) or \
            (AUTO_ONE and not mark_end and fits_kice(need, m, n, kk, BRK_REST)):
        return it
    bps = break_points(cs, lo, it.size)
    best = None
    t.cells = cs                                       # (it may have been re-joined above)
    needs = prefix_needs(t, x0, xr, lo, [b[0] for b in bps])
    if config.get('CHECK_PREFIX'):          # (test hook: the running sums must equal the direct measure)
        for b, nd in zip(bps, needs):
            d_ = fit_need(t, x0, xr, cs[lo:b[0]])
            assert abs(d_[0] - nd[0]) < 1e-6 and d_[1:] == nd[1:], (d_, nd, b)
    for b, nd in zip(bps, needs):
        if fits_kice(*nd, kk):
            best = b
        elif PT_MARK.fullmatch(''.join(ch for ch, *_ in cs[b[1]:]).strip()) and fits_last(*nd, kk):
            best = b                                   # the last word stays, [n점] goes alone (BRK_LAST)
        elif not mark_end:
            break
    if best is None:
        if not bps:
            return it
        best = bps[0]                                  # one word longer than the line: it overflows alone
    head, tail = copy.copy(it), copy.copy(it)
    head.cells, head.last = cs[:best[0]], False
    tail.cells = cs[best[1]:]
    tail.auto = True
    head.nodisp = tail.nodisp = True                   # a wrapped line of formulas only is no display
    txt = ''.join(ch for ch, *_ in head.cells)
    lab = (stack and stack[-1][3] == '보기' and re.match(r'[ㄱ-ㅎ]\. ', txt)) or getattr(it, 'cont', False)
    tail.indent = 1 if (lab or (stack and it.indent)) else 0
    tail.cont = bool(lab)
    if PT_MARK.fullmatch(''.join(ch for ch, *_ in tail.cells).strip()):
        tail.align, tail.last = 'R', True              # KICE: a [4점] that does not fit stands alone at the right edge
    items.insert(k, tail)
    return head


# ---- KICE 국어 automatic line breaking (AUTO_BREAK set, 국어 only) ------------------------------------------------
# Measured on every KICE 국어 paragraph of 2022~2025 (18 papers, 6,973 paragraphs, 16,759 lines; kbreak-20261206):
# each paragraph joined, its line rooms taken from where kice draws each line. KICE (Hancom) does not break at word
# spaces with one overflow allowance: that ceiling is 68.5% of lines (best constant, 12pt). It fills syllables, then
# settles the word that straddles the fill point F: with one syllable of it left past F (punctuation not counted) the
# word is pulled up (2 kept + 1 past F: 883 of 909), with one syllable before F it goes down (1 + 3: 379 of 556,
# 1 + 1 and 1 + 2 are mixed), otherwise it is broken at F inside the word (2 + 2 unpunctuated: 239 of 391; 2 + 3:
# 124 of 200). The fill takes the syllables that fit the room at their natural widths, no allowance (grid on
# 2022~2025 over a constant, per space and per pair allowance: 0 / 0 / 0 best, 84.2% of line ends teacher-forced;
# 2026~2027, never tuned on: 84.1%; paragraphs whole 82.6% / 82.7%, against 77.1% for the best constant). Most of the
# rest are lines KICE's editors re-spaced by hand: on lines KICE set at its normal letter spacing the rule is right
# 5,032 of 5,193 (96.9%), on lines it tightened by 4% or more 77 of 638
KB_PUNCT = set('.,?!)]}’”…·%:;」』〕〉》｣')
_HG = re.compile(r'[가-힣]')


def kor_ends(cells, lo, rooms, size, bs=0.0):
    """KICE's lines for one paragraph's cells from lo: [(start, end)], rooms(i) the text width of line i, bs the pt a
    line may run over per word space"""
    N = len(cells)
    out, s, li = [], lo, 0
    while s < N:
        seg = cells[s:]
        a = advances(seg, size)
        r = rooms(li)
        P_, F, m = 0.0, s, 0
        for j in range(1, N - s + 1):
            c = seg[j - 1]
            P_ += a[j - 1]
            if c[0] == ' ':
                m += 1
                continue
            last = advances(seg[max(0, j - 2):j], size)[-1]
            w = P_ - a[j - 1] + last + (raw(c[0], c[1], size) - adv(c[0], c[1], size))
            if w <= r + bs * m + 1e-6:
                F = s + j
            else:
                break
        e = N if F >= N else kor_settle(cells, s, F)
        if KOR_PULL is not None and F < N and e < N:
            e = kor_pull(cells, s, F, e, r, size)
        if e <= s:
            e = N
        out.append((s, e))
        s = e
        while s < N and cells[s][0] == ' ':
            s += 1
        li += 1
    return out


def kor_pull(cells, s, F, e, r, size):
    """KOR_PULL=A,C: the word holding the first syllable past F, when the line does not take it whole, is pulled up
    when it runs over the room by at most A + C pt per syllable of it (as the English rule, engbreak.pull)"""
    N, k = len(cells), F
    while k < N and cells[k][0] == ' ':
        k += 1
    a, b = k, k
    while a > s and cells[a - 1][0] != ' ':
        a -= 1
    while b < N and cells[b][0] != ' ':
        b += 1
    if b <= e:
        return e
    u = sum(1 for c in cells[a:b] if c[0] != ' ' and c[0] not in KB_PUNCT)
    t = Line(0, '', True, 'L', size)
    t.cells = cells[s:b]
    return b if u > 0 and t.natural() - r <= KOR_PULL[0] + KOR_PULL[1] * u else e


def kor_lines(cells, lo, rooms, size, bs=None):
    """kor_ends with KICE's paragraph squeeze: (spans, the per-space allowance used). A paragraph whose last line would
    fill less than KOR_SQ_F of its room is set at KOR_SQ_S pt per word space when that saves a line (bs: the allowance
    an earlier part of the same paragraph was set at)"""
    if bs is not None:
        return kor_ends(cells, lo, rooms, size, bs), bs
    a = kor_ends(cells, lo, rooms, size, KOR_BS)
    if KOR_SQ_S <= KOR_BS or len(a) < 2:
        return a, KOR_BS
    t = Line(0, '', True, 'L', size)
    t.cells = cells[a[-1][0]:a[-1][1]]
    if t.natural() > KOR_SQ_F * rooms(len(a) - 1):
        return a, KOR_BS
    b = kor_ends(cells, lo, rooms, size, KOR_SQ_S)
    return (b, KOR_SQ_S) if len(b) < len(a) else (a, KOR_BS)


def kor_settle(cs, s, F):
    """the line end for a fill point F (see above): F itself at a word end, else pull, push or break the word"""
    N = len(cs)
    a = F
    while a > s and cs[a - 1][0] != ' ':
        a -= 1
    b = F
    while b < N and cs[b][0] != ' ':
        b += 1
    if F == b:
        return F
    down = a - 1 if a - 1 > s else b               # the word goes down (unless it would leave the line empty)
    if a == F:
        return down
    if sum(1 for c in cs[F:b] if c[0] not in KB_PUNCT) <= 1:
        return b
    if F - a <= 1:
        return down
    k = F
    while k > a and not (_HG.match(cs[k - 1][0]) and _HG.match(cs[k][0])):
        k -= 1
    return k if k > a else down


def kor_cut(it, s, e, first, last):
    """the line of `it` holding cells[s:e]"""
    ln = copy.copy(it)
    cs = it.cells[s:e]
    while cs and cs[-1][0] == ' ':
        cs = cs[:-1]
    ln.cells, ln.last, ln.kb, ln.kbd = cs, last, False, True
    if not first:
        ln.indent, ln.pre_blank = getattr(it, 'cind', 0.0), None
    return ln


def kor_break_passage(items, brackets=()):
    """AUTO_BREAK, 국어 passages (load_sets, so a paragraph may still run on into the next column): every one-line
    paragraph outside frames broken at the passage measure. Returns the items and the [A] bracket ranges renumbered:
    a range over source items a..b covers every line made from them"""
    out, depth, at = [], 0, []
    for it in items:
        at.append(len(out))
        if isinstance(it, tuple):
            depth += it[0] in ('BOX', 'SAY', 'TABLE', 'RTABLE')
            depth -= it[0] == 'END' and depth > 0
        if not (isinstance(it, Line) and getattr(it, 'kb', False)) or depth or it.bar or it.right:
            out.append(it); continue
        k_ = it.size / SIZE
        spans, _ = kor_lines(it.cells, 0, lambda i: PASS_W - (it.indent if i == 0 else getattr(it, 'cind', 0.0)) * HAN * k_,
                             it.size)
        out += [kor_cut(it, s, e, i == 0, i == len(spans) - 1) for i, (s, e) in enumerate(spans)]
    at.append(len(out))
    return out, [(lab, at[a] if a < len(items) else a, at[b + 1] - 1 if b < len(items) else b) for lab, a, b in brackets]


def kor_split(it, items, k, q, stack, xl, xr):
    """AUTO_BREAK, 국어 question lines and frames (place()): this line's end from where place() will set it; the rest
    goes back into items at k as the next line, broken again when it comes up"""
    if it.bar or it.right or it.align != 'L' or (q is None and not stack):
        return it                   # (a passage's own lines were broken in load_sets)
    k_ = it.size / SIZE
    txt = ''.join(ch for ch, *_ in it.cells)
    lo, x0, ind = 0, xl, it.indent
    if q is not None and not stack:
        ind = 0
        mn = re.match(r'(\d+)\.\s*', txt) if not q.get('started') else None
        if mn:
            lo, x0 = mn.end(), xl + num_text_x(mn.group(1))
        elif txt[:1] in '①②③④⑤':
            lo = 1
            while lo < len(it.cells) and it.cells[lo][0] == ' ':
                lo += 1
            x0 = xl + TEXT_X + 15.78
        else:
            x0 = xl + TEXT_X + (HAN if q.get('choice') else 0)
    spans, bs = kor_lines(it.cells, lo, lambda i: xr - x0 - ind * HAN * k_, it.size, getattr(it, 'kbs', None))
    if len(spans) < 2:
        return it
    head = kor_cut(it, 0, spans[0][1], True, False)
    tail = kor_cut(it, spans[1][0], len(it.cells), False, it.last)
    tail.kb, tail.kbs = True, bs          # (the rest of the paragraph keeps the allowance its first line was set at)
    items.insert(k, tail)
    return head


# KICE 국어 question placement (2022~2026, 15 papers, on KICE's own geometry, work2/qfit.py, qsplit.py):
# a question stays in the column iff it fits whole, with 2pt to spare that KICE takes back by a tighter line pitch
# (820 of 834 = 98.3%; 0.5pt: 97.6%); one that does not fit is never split in the common part (0 of 159) and is
# split in an elective iff the room left is 211pt or more (6 of 6 splits at 252~575, 102 of 102 moves at <= 171;
# leave-one-paper-out 106 of 108)
Q_TOL, SPLIT_ROOM, HDR_ROOM = 2.0, 211.0, 280.0
# Q_SQUEEZE: the 2pt above is on KICE's geometry after its own squeezes. At the standard pitch (work2/r10/kroom.py,
# 2022~2026, 15 papers) KICE keeps a question that runs past the foot by 5.2~16.9pt and squeezes its column (pitch
# 17.82~18.24; 10 columns ending in a kept question: 2022_수능 언매 p1, 2023_9월 p8, 2024_수능 p8, 2025_6월 화작 p2,
# 2025_9월 p7·p8, 2025_9월 화작 p4, 2026_6월 p8, 2026_9월 p8·화작 p2; two more at 31 and 48 in sections squeezed for
# the page budget), and sends on every whole question that would run 19.7 or more past (19.7, 19.9, 25.5, ...; 0 of 281
# moves at 2~19.7). Threshold between: 18. Rules-only (SRC_PAGES follows the source). Kept on 2022~2026 rules-only:
# same column 95.7 -> 96.4%, within 3pt 61.7 -> 62.8% (2022~2024 better, 2025~2026 unchanged; work2/results/kor_q10d).
Q_SQUEEZE = float(config.get('KOR_QSQ', '18'))
QSQ_ON = [True]                         # build: off for the fallback pass (Q_SQUEEZE note there)
# KICE 국어 page budget: the common part takes 12 pages and each elective 4 (all 18 papers 2022~2027), every one ending
# in its last page's right column. The two rules above miss in the direction that budget needs (2022~2026: header
# rule 15 misses = 12 held back at room 291~466 + 3 set at 238~275; question rule 20 = 13 sent on with room to spare
# + 7 kept that ran 0.2~2.0 over, work2/r4 HANDOFF). So with SRC_PAGES=0 build() turns decisions over, nearest to
# its rule first, until the section ends in its last column. FLIP: decision key -> turned over.
# KOR_SEARCH: layout feature weights (score = sum of weight x feature; see feats() in build). h_top = headers that
# open a column, q_late = question decisions turned over to 'next column', short_tail = passage pieces of 1~2 lines
# carried over to a new column. Fitted on all 45 sections 2022~2026 (work2/r6/fit.py on the budget-meeting layouts
# of a 10-wide, 4-deep search, work2/out/kdump_r8.jsonl; label = items in KICE's page+column; coordinate search on a
# weight grid). Held out, real runs at beam 10,4 against the round 6 weights at beam 4,3 (rules37, work2/r6/halves.py):
# fitted on 2022~2024, 2025~2026 col 94.5 -> 96.0%, 3pt 59.3 -> 61.7% (s8A); fitted on 2025~2026, 2022~2024
# col 94.7 -> 95.2%, 3pt 57.9 -> 60.0% (s8B). The wider beam alone with the old weights: col 94.7 -> 94.9% (explore8)
SEARCH_W = {'h_top': 0.25, 'q_late': -0.25, 'short_tail': -1.0}
KOR_BUDGET = {'': 12, None: 12}      # elective name -> pages; any elective takes 4
FLIP = {}
# KICE 국어 question <보기> frames come in two spacings (line before -> first line / last line -> next): 43.0 / 35.4 in
# every 수능 (5 of 5) and 4 of 10 mock papers, 46.3~47.3 / 34.0 in the other 6 mocks. PDF producer, creator, PDF version
# and font set do not separate them (work2/boxmeta.py, results/boxmeta.json); by date they do: the mocks up to
# 2024학년도 6월 (5 of 5) have the wider top, those from 2024학년도 9월 on 43.0 (4 of 5; 2026_9월 46.3): 14 of 15 papers
# (work2/boxtop.py; the session alone: 11 of 15)
KOR_MOCK_BOX = styles.PROFILE['subject'] != '수학영역' and EXAM_SESSION in ('6월', '9월') and \
    (EXAM_YEAR, EXAM_SESSION) <= (2024, '6월')


def split_at(q, fits):
    """the last place a question's items can be split (after a paragraph end, a frame or a picture, outside frames)
    with fits(q[:m]); None for none"""
    best, depth = None, 0
    for m in range(1, len(q)):
        it = q[m - 1]
        if isinstance(it, tuple):
            depth += 1 if it[0] in ('BOX', 'SAY', 'TABLE', 'RTABLE') else -1 if it[0] == 'END' else 0
        ok = depth == 0 and (isinstance(it, tuple) and it[0] in ('END', 'IMG') or isinstance(it, Line) and it.last)
        if ok and q[m] is not None and fits(q[:m]):
            best = m
    return best


def kor_kind(ln):
    """국어 passage line kinds the spacing rules below tell apart"""
    if not isinstance(ln, Line):
        return None
    key = ('kor_kind', tuple(ln.cells), ln.align, ln.size, ln.src)
    v = _MEMO_LINE.get(key)
    if v is None:
        v = _MEMO_LINE[key] = _kor_kind(ln)
    return v


def _kor_kind(ln):
    plain = ''.join(c for c, *_ in ln.cells).strip()
    if re.fullmatch(r'\([가-라]\)', plain):
        return 'label'
    if ln.align == 'C' and re.fullmatch(r'\[?[A-Z]\]?|[ⓐ-ⓩⒶ-Ⓩ]', plain):
        return 'mark'                   # a blank's mark ([A], ⓐ)
    if ln.align == 'C' and re.fullmatch(r'\(.*\)', plain):
        return 'cut'                    # (중략), (후략)
    if ln.align == 'R':
        return 'source'
    if ln.size == 10.0:
        return 'note'
    if ln.src.lstrip('*_').startswith('^^['):
        return 'summary'
    return 'text'


def kor_gap(pk, k, top, insum):
    """extra space before a 국어 passage line of kind k after one of kind pk (KICE 2022~2026, 15 papers, line pairs
    in the same column; medians): (가)/(나) labels +18.0 (60 pairs; +16 after a footnote, 12 pairs), (중략) +6.6
    before and after (43 pairs), source line -> footnote +5.0 (32 of 37), footnotes and plot-summary lines 15.4
    apart (-3.0, 64 pairs), a summary paragraph +9.6 before (12), and after it +15.8 to 2023, +7.4 from 2024 (18)"""
    if top or pk in (None, 'other'):
        return 0.0
    if k == 'label':
        return 16.0 if pk == 'note' else 18.0
    if k == 'cut' or pk == 'cut':
        return 6.6
    if pk == 'source' and k == 'note':
        return 5.0
    if pk == 'note' and k == 'note':
        return -3.0
    if insum:
        return -3.0
    if k == 'summary':
        return 9.6
    if pk == 'sumend':
        return 15.8 if EXAM_YEAR <= 2023 else 7.4
    return 0.0


def place(*a, **k):
    """_place, with the line pitch a small-type frame sets (국어 BOX p=) put back however it returns"""
    global PITCH
    p0 = PITCH
    try:
        return _place(*a, **k)
    finally:
        PITCH = p0


def _place(cv, items, xl, xr, c, off, q=None, ys=None):
    """Set items top to bottom between xl and xr. c is the cursor: the next text baseline is
    c + PITCH - off. q holds question state (number, choice indents) or None inside a passage.
    Returns the new cursor. With cv.dry set nothing is drawn, which is how heights are measured.
    Gaps and sizes are KICE measurements."""
    global PITCH
    stack = []                         # open boxes: (top y, xl, xr, title)
    pst = []                           # small-type frames open: (stack depth, the pitch outside)
    side_ = {}                         # frames with a label frame beside them: stack depth -> (x0, x1, label)
    rt = None                          # a table floated right (KICE 표준정규분포표): (its left x, its bottom y)
    last_end = xr                      # right end of the last stem line set (where a floated table may start)
    last_y = c - off
    items = list(items)                # math choice rows are split into extra lines below: never grow the caller's list
    # 국어 passage spacing by line kinds (kor_gap); the state runs on across place() calls, untouched while measuring
    KOR_P = not MATH and q is None and styles.PROFILE['subject'] != '수학영역'
    kp, ktop, ksum = getattr(cv, 'kor', (None, True, False))
    k = 0                              # (measuring passes reuse it; a 3+2 row came out four times)
    while k < len(items):
        it = items[k]
        k += 1
        if KOR_P and not stack:
            kp = None if it is None else kp if isinstance(it, Line) else 'other'
        # after_blank runs on in the dry layout pass too (it was set only when drawing, so the dry pass took a sized
        # blank (kor2tr '~ 12.0') at a full line: 2024_수능 p8 left held 46 passage units dry, 50 drawn); only
        # height() measuring leaves it alone
        if isinstance(it, tuple) and not cv.measuring:
            cv.after_blank = False
        if it is None:
            if stack:
                c += PITCH * 0.54       # blank line inside a box: 28.3 baseline to baseline
            elif q is None:
                c += PITCH              # blank line in a passage is one full line (or the size the next line carries)
                if not cv.measuring:
                    cv.after_blank = True
        elif isinstance(it, Line):
            if q is None and not stack and getattr(cv, 'after_blank', False):
                if getattr(it, 'pre_blank', None) is not None:
                    c += it.pre_blank * PITCH / PITCH0 - PITCH     # kor2tr '~ 12.0': the blank's size at the full pitch
                if not cv.measuring:
                    cv.after_blank = False
            if q is not None and not stack and MATH and not getattr(it, 'tabs', None):
                # five choices written one per line ('① ..' / '② ..' / ...): one row as KICE sets them when they fit
                # 5 across or 3 + 2; one per line stays
                mk_ = lambda l: [c_[0] for c_ in l.cells if c_[0] in '①②③④⑤'] if isinstance(l, Line) else []
                if mk_(it) == ['①'] and it.cells[0][0] == '①' and k + 4 <= len(items) and \
                        all(mk_(items[k + j]) == ['②③④⑤'[j]] and items[k + j].cells[0][0] == '②③④⑤'[j] for j in range(4)):
                    jn = copy.copy(it)
                    jn.cells = [c_ for l in [it] + items[k:k + 4] for c_ in l.cells + [(' ', 0, False, False)]][:-1]
                    r_ = math_choice_rows(jn)
                    if r_ and len(r_) < 5:
                        del items[k:k + 4]
                        it = jn
                rows_ = math_choice_rows(it)
                if rows_:
                    it = rows_[0]; items[k:k] = rows_[1:]
            if MATH and q is not None:
                # beside a floated table the line is broken for the room left of it (before, it was broken at the
                # full width and only then narrowed, so it was squeezed or ran into the table)
                xb = rt[0] - 8.0 if rt is not None and c - off + PITCH < rt[1] + 4 and not getattr(it, 'tabs', None) \
                    and ''.join(ch for ch, *_ in it.cells[:1]) not in tuple('①②③④⑤') else xr
                it = auto_split(cv, it, items, k, q, stack, xl, xb)     # KICE-style breaking where a line is too long
            if KOR_AUTO and getattr(it, 'kb', False):
                it = kor_split(it, items, k, q, stack, xl, xr)          # (before the word-frame push and eq_room below)
            # a word frame pushes its line 2.3 down (1.0 when the line opens a column)
            up, dn = eq_room(it.cells, it.size, frame=bool(stack))       # math: tall formulas push their line, deep ones the next
            isnum = MATH and q is not None and not stack and not q.get('started') and \
                re.match(r'\d+\.', ''.join(ch for ch, *_ in it.cells[:4]))
            if isnum:
                # the number is set at 13pt: the line is 13 high, its ascent 11.05 (KICE number line -> next 20.17;
                # 2022학년도 ~ 2023 6월/9월 20.6: +0.4 when BIG_NUM is set)
                dn = eq_room(it.cells, it.size, F=13.0)[1] + (0.4 if BIG_NUM else 0.0)
                up = max(0.0, line_AH(it.cells, it.size, F=13.0)[0] - 0.85 * 13.0)
            if cv.coltop and styles.PROFILE['subject'] == '수학영역':
                cv.eq_dn = 0.0     # the previous column's deep last line (fraction choices) must not push this one (+6.05 bug)
                # first line of a KICE math column: the HWP line rule as on any line (up = the line's ascent over
                # plain text's; a number line's plain ascent is 0.85 x 13), and the two columns of a page share one
                # first baseline: both take the larger push. Column-top question numbers, 17 papers (544 tops on 343
                # pages, mathtune/tops5.py): up = max(0, A - 11.05) shared per page puts 379 of 384 (2022~2025) and
                # 160 of 160 (2026~2027) within 3pt; the old rule (nothing below 1.5 em, so an inline fraction at
                # 1.41 em stayed up while KICE pushed all 40 by 5.7~5.9) had 312 / 131. Left: 2 pages where only one
                # column dropped (2024_수능 e2 p3, 2025_9월 p3) and 2 with a root over a fraction (our ascent 3~4 high)
                own_ = max(0.0, up)
                if not getattr(cv, 'measuring', False):
                    cur_ = MEMO.setdefault('ctop_cur', {})
                    cur_[cv.pages] = max(cur_.get(cv.pages, 0.0), own_)
                up = max(own_, MEMO.get('ctop', {}).get(cv.pages, 0.0))
            elif MATH and q is not None and not stack and q.get('prev') == 'mtable' and \
                    max([eq_box(ch[1:-1], it.size)[0] / EQS(it.size) for ch, *_ in it.cells if len(ch) > 2 and ch[0] == '$' == ch[-1]] or [0.0]) < 1.5:
                # the line under a question table keeps bottom rule + 35.5 whatever its formulas, as a column's first
                # line keeps its place under the head rule (KICE: plain line 37.1, '\frac{31}{5}' line 35.6, superscript
                # line 31.6 - the fraction does not push it; ours pushed it 7.3 more, 2022_9월 e1 29)
                up = 0.0
            dcells = it.cells
            if styles.PROFILE['subject'] == '수학영역' and dcells and dcells[-1][0] == ')':
                # a trailing condition '$x(t)=t(t-1)(at+b)$ ( $a\ne 0$)', '( $k$ 는 상수)': KICE still displays the
                # line at 40.6 (7 lines in the KICE line files, ours 28.7 left of KICE; lineaudit) -> judge the part before it
                j_ = max((i for i, c_ in enumerate(dcells) if c_[0] == '('), default=-1)
                if j_ > 0:
                    dcells = dcells[:j_]
            disp = (q is not None and not stack and styles.PROFILE['subject'] == '수학영역' and q.get('started')
                    and not getattr(it, 'nodisp', False)
                    and dcells and any(len(ch) > 2 and ch[0] == '$' for ch, *_ in dcells)
                    and all(ch in ' ,.;:' or (len(ch) > 2 and ch[0] == '$') for ch, *_ in dcells)   # 'f=3, g=1/2' displays too
                    and not any(ch[0] in '①②③④⑤' for ch, *_ in it.cells))
            if disp:
                hd_, tl_ = disp_split(it, xr - xl - DISP_X)
                if tl_ is not None:
                    items.insert(k, tl_)
                    it = hd_
                    dn = eq_room(it.cells, it.size)[1]
                    if not cv.coltop:
                        up = eq_room(it.cells, it.size)[0]
            if disp:
                # KICE math displayed formula (488 in 19 papers): set 40.6 in from the column edge, its own paragraph:
                # the line rule (eq_room) plus 11.23 before and 11.37 after (KICE tune half: text -> display 52,
                # display -> text 145 pairs, medians over the line rule); two displays in a row are one paragraph
                # (2027_6월 22: 20.7 between them)
                c += PITCH + up + getattr(cv, 'eq_dn', 0.0) + (-DISP_SP[1] if getattr(cv, 'prev_disp', False) else DISP_SP[0])
                cv.eq_dn = dn + DISP_SP[1]
                it = copy.copy(it); it.last, it.align, it.disp = True, 'L', True
            else:
                c += PITCH + ((1.0 if cv.coltop else 2.3) if any(x[3] for x in it.cells) else 0) + up + getattr(cv, 'eq_dn', 0.0)
                cv.eq_dn = dn
                if KOR_P and not stack:
                    kk = kor_kind(it)
                    c += kor_gap(kp, kk, ktop, ksum)
                    if ksum or kk == 'summary':
                        ksum = not it.last
                        kk = 'sumend' if it.last else kk
                    kp, ktop = kk, False
                if MATH and q is not None and len(stack) == 1 and not getattr(cv, 'box_first', False) and EXAM_YEAR <= 2024 \
                        and re.match(r'(\([가-하]\)|∙|[ㄱ-ㅎ]\.)', ''.join(ch for ch, *_ in it.cells[:4])):
                    # a new (가)/(나), ∙ or ㄱ./ㄴ. item in a frame is a new paragraph 4.91 further down (2022 9월 ~ 2025 9월,
                    # 51 tune pairs; 2025 수능 onwards and 2022 6월 / 2025 6월: none -> EXAM_YEAR <= 2024 only)
                    c += BOX_ITEM_SP
            if MATH:
                cv.prev_disp = bool(disp)
                cv.box_first = False
            cv.coltop = False
            prv = cv.prev_line
            if q is None and it.cells and it.cells[0][1] == 2 and isinstance(prv, Line) \
                    and re.fullmatch(r'\([가-라]\)', ''.join(ch for ch, *_ in prv.cells)):
                c -= 0.96                   # a speaker line right under a (가) label sits 17.4 below it, not 18.38 (KICE 2025 p18)
            y = c - off
            xr_l = xr
            if rt is not None and y < rt[1] + 4:
                # beside a floated table: the line ends 8 before it and is not justified (KICE breaks these by hand)
                xr_l = rt[0] - 8.0
                it = copy.copy(it); it.last = True
            if getattr(it, 'brx', None) is not None and not stack and it.brx > -(xr - xl) / 2 - INSET:
                xr_l = min(xr_l, xr + INSET + it.brx - 12.7)     # beside a ']' rule the line stops 12.7 short (KICE 377.1)
            if ys is not None:
                ys[id(it)] = y
            if not cv.measuring:
                cv.prev_line = it
            if q is None or stack:
                if q is not None:
                    q['prev'] = 'boxline'       # so a picture earlier in the box no longer counts as its last item
                if MATH and q is not None and len(stack) == 1 and not stack[-1][3] and not getattr(it, 'disp', False):
                    # KICE math condition box: every line starts at the box's text edge (the source's question indent
                    # put it 10.3 right; 250 lines), an item's continuation hangs under the text after its '(가) '
                    # (KICE 24.1~25.1 after the label, n=48; ours = the label's own advance)
                    it = copy.copy(it)
                    lab = re.match(r'\([가-마]\) ', ''.join(ch for ch, *_ in it.cells))
                    bul = re.match(r'∙ ', ''.join(ch for ch, *_ in it.cells))
                    isdisp = False
                    if lab:
                        q['hang'] = sum(advances(it.cells[:lab.end()], it.size)) / HAN
                        q['hang_bullet'] = False
                        it.indent = 0
                    elif bul:
                        # a '∙' item's next lines hang under its text, 14.1 from the bullet (KICE 2026_9월 e1 30,
                        # 2026_수능 20: 4 of 4 lines), a display in it 16.0 further (KICE 30.6)
                        q['hang'], q['hang_bullet'] = BULLET_HANG / HAN, True
                        it.indent = 0
                    elif box_display(it.cells) and not getattr(it, 'nodisp', False):
                        isdisp = True
                        # a displayed formula in a frame (proof steps, conditions): KICE indents it per paper, +16.0
                        # from the frame's text edge in 2026_6월, 2027_6월, 2027_9월 (15.4~16.0), +25.2 2026_수능,
                        # +37.0 2024_9월 / 2026_9월 -> the latest papers' 16.0 (lineaudit)
                        hd_, tl_ = disp_split(it, xr_l - xl - BOX_DISP, disp=False)
                        if tl_ is not None:              # a display list too wide for the frame: split at a comma
                            items.insert(k, tl_)
                            it = hd_
                            cv.eq_dn = eq_room(it.cells, it.size)[1]
                        # one wider than the frame's room after 16.0 moves left as far as it must
                        d0 = BOX_DISP + (q.get('hang', 0) * HAN if q.get('hang_bullet') else 0.0)
                        it.indent, it.last = min(d0, max(0.0, xr_l - xl - it.natural())) / HAN, True
                        # a display going on with '=' sets that '=' under the previous display's first '=' (KICE
                        # 2026_수능 20 '$=\boxed{(다)}$': 132.4 against 133.0)
                        fr = first_rel(it.cells, it.size)
                        if fr and fr[1] and q.get('rel_x') is not None:
                            ind_ = (q['rel_x'] - xl - EQ_LPAD - fr[0]) / HAN
                            if ind_ >= 0 and xl + ind_ * HAN + it.natural() <= xr_l:
                                it.indent = ind_
                        q['rel_x'] = xl + it.indent * HAN + EQ_LPAD + fr[0] if fr else None
                    else:
                        it.indent = q.get('hang', 0)
                    if not isdisp:
                        q['rel_x'] = None
                    mk = dots_at(it.cells)
                    if mk is not None:
                        # '…… ㉠' markers of one frame stand at one x: KICE 2026_수능 20, both at the frame's text
                        # edge + 172.2 (the formulas before them end at different places); further right when a
                        # line needs it (8 after the widest)
                        if q.get('dots_x') is None:
                            ws_ = [it.indent * HAN + Line_pre(it, mk).natural()]
                            for nx in items[k:]:
                                if isinstance(nx, tuple) and nx[0] == 'END':
                                    break
                                if isinstance(nx, Line) and dots_at(nx.cells) is not None:
                                    ws_.append(BOX_DISP + Line_pre(nx, dots_at(nx.cells)).natural())
                            q['dots_x'] = max(DOTS_STOP, max(ws_) + 8.0)
                        post = copy.copy(it)
                        post.cells, post.indent, post.last, post.nopad = it.cells[mk:], 0, True, True
                        it = Line_pre(it, mk)
                        cv.draw_line(post, xl + q['dots_x'], xr_l, y)
                elif MATH and q is not None and len(stack) == 1 and stack[-1][3] == '보기' and not getattr(it, 'disp', False):
                    # KICE <보기> items: a wrapped line of 'ㄱ. ...' hangs under the text after the label (12 lines in
                    # the KICE line files: 19.3~20.0 after the item's start; the source's indent 1 put it 9.2 short, lineaudit),
                    # 1.0 further than the label's own advance (column + 41.3~42.1, ours 40.3~40.9 without it)
                    it = copy.copy(it)
                    lab = re.match(r'[ㄱ-ㅎ]\. ', ''.join(ch for ch, *_ in it.cells))
                    if lab:
                        q['hang'] = (sum(advances(it.cells[:lab.end()], it.size)) + 1.0) / HAN
                    elif q.get('hang') and it.indent:
                        it.indent = q['hang']
                cv.draw_line(it, xl, xr_l, y)
                last_y = y
                continue
            it = copy.copy(it)          # measuring runs this too, so the source line stays untouched
            txt = ''.join(ch for ch, *_ in it.cells)
            m = re.match(r'(\d+)\.\s*', txt) if not q.get('started') else None
            q['started'] = True
            prev = q.get('prev')
            if m:
                # 한양견명조 13pt/13.5pt: digit pitch NUM_PITCH, then the period
                nx = xl
                for d in m.group(1) + '.':
                    if NUM_FACE:
                        cv.glyph_path(nx, y, d, NUM_FACE, NUM_SIZE, 1.0, NUM_2028['stroke'] / NUM_SIZE)
                        cv.text(nx, y, d, NUM_FACE, NUM_SIZE, sx=1.0, st=(1, 1, 0, 0, -1))   # its text layer
                    else:
                        cv.text(nx, y, d, 'b', NUM_SIZE)
                    nx += NUM_PITCH     # 한양견명조 13pt: advance 6.95 less tracking (13.5pt: 6.84)
                it.cells, it.indent = it.cells[m.end():], 0
                it.uw = 0.54                # KICE underlines stem words at 0.54, everything else at 0.48
                cv.draw_line(it, xl + num_text_x(m.group(1)), xr_l, y)
                last_end = xl + num_text_x(m.group(1)) + it.natural() if it.last else xr_l
                q['prev'] = 'num'
            elif txt[:1] in '①②③④⑤' and getattr(it, 'tabs', None):
                # KICE math: number line -> choices 31.2, text -> choices 30.3, picture bottom -> choices 30.1 + FIG_DBC
                c += {'num': CHOICE_SP, 'stem': CHOICE_SP, 'img': -0.6 + FIG_DBC - FIG_DB}.get(prev, 0.0)     # (the number line's 20.17 is in eq_dn)
                c, rt = clear_rt(c, off, rt, RT_CHOICE)
                y = c - off
                for off_x, m_, vc in it.tabs:
                    cv.text(xl + off_x, y, m_[0], face(m_[0], 'r'), SIZE)
                    seg = copy.copy(it); seg.cells, seg.indent, seg.last, seg.uw = vc, 0, True, 0.48
                    seg.nopad = True        # the value starts 16.9 after its marker, pad included (KICE, measured)
                    # a text value ('ㄱ, ㄴ') has no formula pad: it starts 0.56 nearer its marker (KICE 5.41 against
                    # 6.01 from the marker's box; 15 rows)
                    vx = 16.9 - (0 if vc and len(vc[0][0]) > 2 and vc[0][0][0] == '$' else EQ_LPAD)
                    cv.rep_kind = 'choice'
                    cv.draw_line(seg, xl + off_x + vx, xr_l, y)
                    cv.rep_kind = 'line'
                q['choice'] = True
                q['prev'] = 'choice'
            elif txt[:1] in '①②③④⑤':
                if styles.PROFILE['subject'] == '수학영역':
                    c += {'num': CHOICE_SP, 'stem': CHOICE_SP, 'img': -0.6 + FIG_DBC - FIG_DB}.get(prev, 0.0)     # (the number line's 20.17 is in eq_dn)
                else:
                    c += {'num': NUM_CHOICE, 'stem': STEM_CHOICE}.get(prev, PITCH) - PITCH
                c, rt = clear_rt(c, off, rt, RT_CHOICE)
                y = c - off
                k2 = 1
                while k2 < len(it.cells) and it.cells[k2][0] == ' ':
                    k2 += 1
                # the text starts 15.78 after the marker whatever the line's justification does
                cv.text(xl + TEXT_X, y, txt[0], face(txt[0], 'r'), SIZE)
                it.cells, it.indent = it.cells[k2:], 0
                it.nopad = True
                q['choice'] = True
                cv.draw_line(it, xl + TEXT_X + 15.78, xr_l, y)
                q['prev'] = 'choice'
            else:
                if prev == 'num' and styles.PROFILE['subject'] != '수학영역':
                    c += NUM_STEM - PITCH       # (KICE math number line -> next line 20.17: the line rule, eq_room F=13)
                    y = c - off
                it.indent = 0
                it.uw = 0.48 if q.get('choice') else 0.54
                # a stem line that opens with a particle or ending ('을 만족시킬 때', '일 때', '이다.') starts 0.68 further in
                # (KICE 12.0 from the column against 11.3; 229 of 247 such lines, 17 papers); so does the first line after a
                # box or a picture ('$f(6)$ 의 값은?': KICE 12.5 / 12.0 against 11.8 / 11.3 in 90 of 96 lines)
                # and the first line under a question table (KICE 2022_9월 29, 2023_9월 27: +0.69)
                pt = 0.68 if MATH and not q.get('choice') and (PARTICLE_START.match(txt) or prev in ('box', 'img', 'mtable')) else 0.0
                x0_ = xl + (disp_x0(it, xr_l - xl) if getattr(it, 'disp', False) else TEXT_X + pt + (HAN if q.get('choice') else 0))
                if MATH and getattr(it, 'disp', False):
                    # a display going on with '=' puts it under the previous display's first '=' (as in frames)
                    fr = first_rel(it.cells, it.size)
                    if fr and fr[1] and q.get('rel_x') is not None and q['rel_x'] - fr[0] >= xl + TEXT_X \
                            and q['rel_x'] - fr[0] + it.natural() <= xr_l:
                        x0_ = q['rel_x'] - fr[0]
                    q['rel_x'] = x0_ + fr[0] if fr else None
                else:
                    q['rel_x'] = None
                last_end = x0_ + it.indent * HAN + it.natural() if it.last else xr_l
                cv.draw_line(it, x0_, xr_l, y)
                q['prev'] = 'choice' if q.get('choice') else 'stem'
            last_y = y
            if ys is not None:
                ys[id(it)] = y
        elif it[0] == 'BOX':
            c, rt = clear_rt(c, off, rt, RT_BASE)
            # top-level box: frame from the choice indent to the column edge, title on the top rule, text inset 8.5
            bl = xl + (TEXT_X if q is not None and not stack else 0)
            if stack:
                top = c - off + 9.0
            else:
                top = c - off + (22.68 if q is not None and q.get('prev') == 'num' else 21.48)
                if q is not None and not it[1] and styles.PROFILE['subject'] != '수학영역':
                    top = c - off + 34.3 - 18.54    # 국어 question frame, no title: previous line -> first line 34.3 (86 in 15 papers, work2/boxp.py)
                if KOR_P:
                    top = c - off + 10.4    # 국어 passage frame: previous baseline -> first line 28.9 (KICE 3 of 4: 28.2~28.9)
                if q is not None and q.get('prev') == 'box':
                    top = c - off + PITCH - 24.0 + 19.3      # box to box: 19.3 between the rules (corpus median)
            if styles.PROFILE['subject'] == '수학영역' and q is not None and len(stack) == 0:
                # KICE math frames ((가)(나) conditions, 207 in 17 papers): 0.36 lines at column + 11.8 .. column end - 0.7,
                # top 21.9 under the previous baseline, first line 18.2 under the top, text 10.1 in from the sides
                # (+ the previous line's depth over plain text, and the first line's own ascent via eq_room: the
                # HWP frame-edge rule, see BOX_ITEM_SP; a cases block opening the frame no longer crosses its top)
                # <보기> frames (12 in 17 papers) sit lower: previous baseline -> top rule 26.5~28.2 (median 27.88),
                # top rule -> first baseline 22.0 (2022~2024) / 25.6 (2026~2027) for a plain first line
                bl, top = xl + 11.8, c - off + (27.88 if it[1] else 21.9) + getattr(cv, 'eq_dn', 0.0)
                cv.eq_dn, cv.box_first = 0.0, True
                stack.append((top, bl, xr - 0.7, it[1], xl))
                q.pop('hang', None)
                q.pop('hang_bullet', None); q.pop('dots_x', None); q.pop('rel_x', None)
                c = top + ((25.6 if EXAM_YEAR >= 2026 else 22.0) if it[1] else 18.2) - PITCH + off
                xl, xr = bl + 10.1, xr - 0.7 - 10.1
            elif len(it) > 4 and q is not None and not stack and not MATH:
                # a label frame beside a content frame, rows 10 apart (KICE 2023_9월 화작 42: previous baseline -> top
                # 15.8, top -> first line 15.7, pitch 17.2, last line -> bottom 7.2; label frame 29 wide, 9 from the
                # content frame, the label 9.98pt centred)
                top, x0_ = c - off + 15.8, xl + TEXT_X
                stack.append((top, x0_ + it[4] + 9.0, xr, '', xl))
                side_[len(stack)] = (x0_, x0_ + it[4], it[1])
                pst.append((len(stack), PITCH))
                PITCH = 17.2
                c = top + 15.7 - PITCH + off
                xl, xr = x0_ + it[4] + 9.0 + 2.6, xr - 2.6
            elif KOR_P and not stack and not it[1] and k + 1 < len(items) and kor_kind(items[k]) == 'mark' and \
                    isinstance(items[k + 1], tuple) and items[k + 1][0] == 'END':
                # a frame holding only a mark ('[A]': a paragraph left blank) is set like one line: the mark 20.9
                # under the previous baseline, the next line or question as after a line (KICE 2023_수능, 2024_9월,
                # 2026_수능 작문 43: 20.9 / 20.9 / 22.4 in, 38.2 / 38.1 / 40.6 to the next number)
                top = c - off + PITCH + 2.5 - 13.0
                stack.append((top, (xl + xr) / 2 - 30.0, (xl + xr) / 2 + 30.0, '', (xl, xr), 'mark'))
                c += 2.5
            else:
                if KOR_MOCK_BOX and q is not None and not stack and it[1]:
                    top += 3.3      # see KOR_MOCK_BOX: line before -> first line 46.3 (47.3) instead of 43.0
                stack.append((top, bl, xr, it[1], xl))
                if len(it) > 2 and it[2]:
                    pst.append((len(stack), PITCH))
                    PITCH = it[2]       # KICE small-type frame: its own pitch (15.4~17.8, work2/boxsize.py)
                c = top + (21.48 if it[1] else 18.54 if len(stack) == 1 else 15.5) - PITCH + off
                xl, xr = bl + 8.5, xr - 8.5
        elif it[0] == 'END' and stack:
            if pst and pst[-1][0] == len(stack):
                PITCH = pst.pop()[1]
            sd_ = side_.pop(len(stack), None)
            top, bl, br, title, oxl, *mk_ = stack.pop()
            bot = c - off + (11.34 if not stack else 8.0)
            if sd_:
                bot = c - off + 7.2
                if not cv.dry:
                    sh = cv.page.new_shape()
                    sh.draw_rect(fitz.Rect(sd_[0], top, sd_[1], bot))
                    sh.finish(width=0.36); sh.commit()
                    lab = Line(0, sd_[2], True, 'C', 9.98 / SX)
                    cv.draw_line(lab, sd_[0], sd_[1], (top + bot) / 2 + 5.05)
            if mk_:
                bot = c - off + 7.0
            mathbox = styles.PROFILE['subject'] == '수학영역' and q is not None and not stack
            if mathbox:
                bot = c - off + 10.2 + getattr(cv, 'eq_dn', 0.0)     # KICE math: last line -> frame bottom 10.2 + its depth over plain text
                cv.eq_dn = 0.0
            if q is not None and q.get('prev') == 'img':
                bot = q['img_bottom'] + 7.9          # a picture closing a box: 7.9 to the bottom rule
            if not cv.dry:
                sh = cv.page.new_shape()
                if title:
                    # "<보 기>": the gap between the two syllables is 3.65 wider than a word space
                    t = '<' + ' '.join(title) + '>' if len(title) == 2 else '<' + title + '>'
                    wd = lambda ch: adv(ch, 0, SIZE) + (3.65 if ch == ' ' else 0)
                    w = sum(wd(ch) for ch in t)
                    tx = (bl + br - w) / 2
                    sh.draw_line((bl, top), (tx, top)); sh.draw_line((tx + w, top), (br, top))
                    for ch in t:
                        if ch != ' ':
                            cv.text(tx, top + 4.02, ch, face(ch, 'r'), SIZE)
                        tx += wd(ch)
                else:
                    sh.draw_line((bl, top), (br, top))
                sh.draw_polyline([(bl, top), (bl, bot), (br, bot), (br, top)])
                sh.finish(width=0.36, closePath=False); sh.commit()
                cv.note_bot(bot)
            xl, xr = oxl, br + (0.7 if mathbox else 0)
            # KICE math: frame bottom -> next 30.0 (<보기> -> choices 28.55, 10 of 11)
            c = bot + ((28.55 if title else 30.0) if mathbox else 24.0 if not stack else 15.0) - PITCH + off
            if q is not None and not stack and not title and not mk_ and not mathbox:
                c -= 35.34 - 34.0               # 국어 question frame, no title: last line -> next 34.0 (87, work2/boxp.py)
            if KOR_MOCK_BOX and q is not None and not stack and title:
                c -= 1.36                       # see KOR_MOCK_BOX: last line -> next 34.0 instead of 35.4
            if KOR_P and not stack:
                c = bot + 19.0 - PITCH + off    # 국어 passage frame: last line -> next 30.3 (KICE 2022_9월 화작 35~37)
            if mk_:
                xl, xr = oxl                    # the mark frame left the text edges alone
                c = bot - 7.0 + off             # the mark's baseline: what follows comes as after a line
            if mathbox:
                cv.eq_dn = 0.0
            nx_ = items[k] if k < len(items) else None
            if sd_ and isinstance(nx_, tuple) and len(nx_) > 4:
                c = bot + 10.0 - 15.8 + off     # the next row: 10 below
            if not stack:
                cv.frame_end = (c, bot)         # where a question ending in a frame has its bottom rule
            if q is not None and not stack:
                q['prev'] = 'box'
        elif it[0] == 'RTABLE':
            rows = []
            while k < len(items) and not (isinstance(items[k], tuple) and items[k][0] == 'END'):
                if isinstance(items[k], Line):
                    rows.append(''.join(ch for ch, *_ in items[k].cells))
                k += 1
            k += 1
            # beside the line just set (KICE: its source line ends short of the table); a line that runs to where the
            # table goes (generated text, one paragraph) keeps its width and the table hangs from the next line
            was = cv.dry; cv.dry = True
            left_ = (rtable(cv, rows, xr, last_y) or (xr, 0))[0]
            cv.dry = was
            rt = rtable(cv, rows, xr, last_y if last_end < left_ - 8.0 + 0.5 else last_y + PITCH)
        elif it[0] == 'TABLE':
            # grid table (KICE <보기> data tables): 0.36 rules, shaded first row, small centred cells
            rows, krows = [], []
            while k < len(items) and not (isinstance(items[k], tuple) and items[k][0] == 'END'):
                if isinstance(items[k], Line):
                    rows.append(''.join(ch for ch, *_ in items[k].cells))
                    r_ = items[k].right
                    krows.append((rows[-1], MARK.sub('', r_)) if r_ else (None, rows[-1]))
                k += 1
            k += 1
            c, rt = clear_rt(c, off, rt, RT_BASE)
            if MATH and q is not None and stack:
                # a table in a frame: KICE's math table style (0.36 rules, no shading) between the frame's text edges,
                # not the 국어 gray-header grid (KICE has none in 17 papers)
                c += getattr(cv, 'eq_dn', 0.0)
                c, _ = mtable(cv, rows, xl, xr, c, off, it[1].strip(), None, inset=False)
                c += 18.2 - 35.5           # back to a frame's text pitch under the table (as under a frame's top rule)
                cv.eq_dn = 0.0
            elif MATH and q is not None and not stack:
                # KICE math question table (<<TABLE caption>> rows 'cell‖cell'; see mtable)
                c += getattr(cv, 'eq_dn', 0.0)        # a deep line before the table pushes it
                c, bot_ = mtable(cv, rows, xl, xr, c, off, it[1].strip(),
                                 getattr(cv, 'mt_bot', None) if q.get('prev') == 'mtable' else None)
                cv.mt_bot = bot_
                cv.eq_dn = 0.0        # the line before the table must not push the one after it
                q['prev'] = 'mtable'
            elif not MATH and 'xs=' in it[1]:
                c = kor_grid(cv, krows, it[1], xl + (TEXT_X if q is not None and not stack else 0), c, off)
                if q is not None:
                    q['prev'] = 'box'
            else:
                c = table(cv, rows, xl + (TEXT_X if q is not None and not stack else 0), xr, c, off)
                if q is not None:
                    q['prev'] = 'box'
        elif it[0] == 'SAY':
            # chat bubble / comment strip: sans text in a rounded frame, speaker name beside or inside it
            body = []
            while k < len(items) and not (isinstance(items[k], tuple) and items[k][0] == 'END'):
                if isinstance(items[k], Line):
                    body.append(items[k])
                k += 1
            k += 1
            parts = it[1].split()
            name, side = (parts[0] if parts else '-'), (parts[1] if len(parts) > 1 else 'L')
            name = '' if name == '-' else name
            strip = side == 'C' and bool(name)          # viewer comment: full-width strip with avatar and nickname inside
            ts, tp, ns = (8.9, 12.0, 9.5) if strip else (BS, BP, 9.3)
            for ln in body:
                ln.cells = [(ch, b if b == 2 else 3, u, x) for ch, b, u, x in ln.cells]
                ln.size, ln.last, ln.indent = ts, True, 0
            nw = sum(adv(ch, 2, ns) for ch in name)
            tw = max([ln.natural() for ln in body] or [0])
            if strip:
                fl, fr = xl + 21.5, xr - 3.9
                tx = fl + 7.4 + 10.9 + 4 + nw + 7
                avail = fr - 6 - tx
            else:
                avail = xr - xl - nw - 2.6 - 11 - 20
            if tw > avail:              # small print in the source: shrink the type rather than squeeze the spacing
                for ln in body:
                    ln.size = max(7.0, ts * avail / tw)
                tw = max(ln.natural() for ln in body)
            if strip:
                top = c - off + 11.1
                h = (len(body) - 1) * tp + 18.4
                base0 = top + 13.4
            else:
                top = c - off + 7.5
                h = len(body) * tp + 4.0
                base0 = top + 11.6
                if side == 'C':
                    fl = (xl + xr - tw - 11) / 2
                    fr, tx = fl + tw + 11, fl + 5.5
                elif side == 'R':
                    fr = xr - nw - 2.6
                    fl = fr - tw - 11; tx = fl + 5.5
                else:
                    fl = xl + nw + 2.6
                    fr = fl + tw + 11; tx = fl + 5.5
            if not cv.dry:
                sh = cv.page.new_shape()
                rad = (5.8 if strip else 4.3) / min(h, fr - fl)
                try:
                    sh.draw_rect(fitz.Rect(fl, top, fr, top + h), radius=min(0.5, rad))
                except TypeError:
                    sh.draw_rect(fitz.Rect(fl, top, fr, top + h))
                # KICE fills the reader's own bubbles (name on the right) with 10 % gray
                sh.finish(width=0.4, fill=(0.9, 0.9, 0.9) if side == 'R' else None)
                if strip:
                    sh.draw_circle((fl + 7.4 + 5.45, base0 - 3.3), 5.45)
                    sh.finish(width=0, color=None, fill=(0.44, 0.44, 0.44))
                sh.commit()
                nx = fl + 7.4 + 10.9 + 4 if strip else xr - nw if side == 'R' else xl
                for ch in name:
                    cv.text(nx, base0, ch, 'g', ns)
                    nx += adv(ch, 2, ns)
                for i, ln in enumerate(body):
                    cv.draw_line(ln, tx, fr - 5.5, base0 + tp * i)
            c = (top + h + 17.0 - PITCH if strip else top + h - 1.5) + off
        elif it[0] == 'IMG':
            c, rt = clear_rt(c, off, rt, RT_BASE)
            svgsrc = None
            spec_ = it[1][4:].strip() if it[1].startswith('FIG:') else it[1].strip()
            if spec_.lower().endswith('.svg'):
                # a vector drawing (an SVG from `kice figure kd`): kept vector, at the print width it was
                # drawn for (its own size in pt; 60 mm = 170 pt)
                path_ = spec_ if os.path.isabs(spec_) else os.path.join(os.path.dirname(GOLD.rstrip('/')), spec_)
                if not os.path.exists(path_):
                    raise TypesetError(f'figure file not found: {path_} (<<IMG {it[1].strip()}>>)')
                if path_ not in _svg_cache:          # converted once per run, not once per measuring pass
                    _svg_cache[path_] = fitz.open('pdf', fitz.open(path_).convert_to_pdf())
                svgsrc = _svg_cache[path_]
                scene, png = None, None
                pw, ph = svgsrc[0].rect.width, svgsrc[0].rect.height
                frac = min(1.0, pw / max(1.0, xr - xl - (11.2 if q is not None and not stack else 0)))
            elif it[1].startswith('FIG:'):        # a vector figure named directly (<<FIG name>>: figs/name.json)
                scene = figure_mod().load_scene(os.path.dirname(GOLD.rstrip('/')) + '/figs/' + it[1][4:].strip() + '.json')
                png, pw, ph, frac = None, scene['size'][0], scene['size'][1], 1.0
            else:
                png, pw, ph, frac = picture(it[1])
                scene = None if raster_override(it[1]) else redrawn(it[1])
            full = xr - xl - (11.2 if q is not None and not stack else 0)
            if scene:                       # a redrawn vector figure carries its own print size (scene units = 1/10 pt)
                sw_, sh_ = scene['size']
                pw_ = scene.get('print_width')      # 'full' or points; scenes traced in page-picture pixels need it
                if pw_ == 'full':
                    w = full
                elif pw_:
                    w = min(full, float(pw_))
                else:
                    w = min(full, sw_ / 10.0) if sw_ / 10.0 < full - 1 else full
                h = w * sh_ / sw_
            else:
                w = full if frac >= 0.85 else frac * full     # wide figures (0.85 and over) run to the text edges
                if styles.PROFILE['subject'] == '수학영역':
                    w = frac * full                           # math: the figure's own width (a 0.864 KICE figure was blown up to full)
                elif re.match(r'P\d+ ', it[1].strip()):
                    # 국어 (kor2tr crops of the 200 dpi source page): the crop's own printed size; blowing a 0.95 crop
                    # up to the text edges made it 5% taller (2026_9월 44 (나): +15.8)
                    w = min(full, pw * 72.0 / 200.0)
                h = w * ph / pw
            lim = LAST_BASE - COL_TXT - 60
            if h > lim:
                w, h = w * lim / h, lim
            if re.search(r"\sfloat\b", it[1]) and not MATH and png is not None and not scene:
                # 국어 (kor2tr ' float'): the source sets lines beside the picture (their breaks kept), so it takes no
                # height: right on the text edge, its top level with the next line's (2022_수능 p1, 2023_수능 p5, ...)
                top = c - off + PITCH - SIZE
                if not cv.dry:
                    cv.note_bot(top + h)
                    cv.page.insert_image(fitz.Rect(xr - w, top, xr, top + h), stream=png)
                continue
            inq = q is not None                 # question and box pictures: 15.75 below the line, 26.2 to the next baseline
            top = c - off + (15.75 if inq else 9.72)
            if inq and stack and not MATH:
                top = c - off + 9.5     # 국어 picture in a box after a line: 9.5 under it (median of 17, work2/imgsurvey.py)
            if inq and styles.PROFILE['subject'] == '수학영역':
                # KICE math (17 papers): previous baseline -> picture top 23.8 after text, 24.5 after the number line,
                # 34.7 after a choice row
                top = c - off + {'choice': 34.7, 'num': 24.5 + FIG_DTN}.get(q.get('prev'), 23.8 + FIG_DT)
                # the previous line's depth over plain text pushes the picture (the number line's own share is in 24.5)
                top += getattr(cv, 'eq_dn', 0.0) - (eq_room([], SIZE, F=13.0)[1] if q.get('prev') == 'num' else 0.0)
                cv.eq_dn = 0.0
            nxt_it = next((x for x in items[k:] if x is not None), None)
            closes = isinstance(nxt_it, tuple) and nxt_it[0] == 'END'
            mid_box = inq and bool(stack) and not closes        # a picture inside a box with text after it
            if mid_box and isinstance(items[k - 2] if k >= 2 else None, tuple) and items[k - 2][0] == 'BOX':
                # the picture opens the box: 13.1 below the top rule (KICE 2025 p18)
                top = c - off + PITCH - (21.48 if stack[-1][3] else 18.54) + 13.1
            if DUMP is not None and not cv.dry and not cv.measuring and q is not None:
                DUMP.append(['img', getattr(cv, 'cur_q', None), len(cv.doc) - 1, round(xl, 1), round(top, 2), ''])
            if not cv.dry:
                left = xl + 11.2 if q is not None and not stack else (xl + xr - w) / 2
                if styles.PROFILE['subject'] == '수학영역' and q is not None and not stack:
                    left = (xl + xr - w) / 2       # KICE math centres question figures in the column (2022~2027 papers: centre 595 in 436.6~754.1)
                box = fitz.Rect(left, top, left + w, top + h)
                cv.note_bot(top + h)
                if svgsrc is not None:
                    cv.page.show_pdf_page(box, svgsrc, 0)
                elif scene:
                    figure_mod().draw(cv.page, scene, box)
                else:
                    cv.page.insert_image(box, stream=png)
            nxt = next((x for x in items[k:] if x is not None), None)
            label = isinstance(nxt, Line) and re.fullmatch(r'\([가-라]\)', ''.join(ch for ch, *_ in nxt.cells))
            c = top + h + (20.5 if mid_box else 26.2 if inq else 30.0 if label else 15.5) - PITCH + off
            if inq and not stack and styles.PROFILE['subject'] != '수학영역':
                # KICE 국어 question pictures: bottom -> next line 23.8 (median of 54, 15 papers); a picture that ends
                # the question is its bottom: the next number 37.6 below it (2024_6월 40, a full column)
                c = top + h + (23.8 - PITCH if nxt is not None else -0.4) + off
            if inq and not mid_box and styles.PROFILE['subject'] == '수학영역':
                c = top + h + 30.7 + FIG_DB - PITCH + off        # KICE math: picture bottom -> next text baseline 30.7 (choices: 30.1 + FIG_DBC)
            if inq:
                q['prev'] = 'img'
                q['img_bottom'] = top + h
    c, rt = clear_rt(c, off, rt, RT_BASE)      # its height is the question's too (the next question starts below it)
    if KOR_P and not cv.measuring:
        cv.kor = (kp, ktop, ksum)
    return c


def header(cv, hdr, x0, x1, y):
    """Set header as KICE sets it (measured on 2025 수능 p18, p20 and the 16-exam corpus): numbers and the
    sentence in 신명 태고딕, the wave dash from 신명 태그래픽, brackets from #태고딕 ('xt'), falling back to
    a measured outline when that font is not installed. Advances: "[" 3.18, digit 7.17, wave 10.33,
    "]" 3.24, space after "]" 5.41, Hangul 10.32, word space 5.16, "(" ")" 5.16, "." "," 4.14.
    A header that wraps is justified by its word spaces on every line but the last; continuation lines
    start 20.0 in and sit 18.35 below. Returns the baseline of its last line."""
    parts = [p.strip() for p in hdr.replace('~', '～').replace('∼', '～').split('⏎')]
    W = {'[': 3.18, ']': 3.24, '(': 5.16, ')': 5.16, '.': 4.14, ',': 4.74, '～': 10.33, ' ': 5.16}   # the comma sits 0.6 into its 4.74

    if ONE_BOOKLET:
        return header_2028(cv, parts, x0, x1, y)

    def hw(ch):
        if ch in W:
            return W[ch]
        if ch.isdigit():
            return 7.17
        if is_cjk(ch):
            return 10.32
        return FONTS[glyph_style(ch, 'g')[0]].glyph_advance(ord(ch)) * SX * SIZE * (1 + TRK)

    def bracket(x, yb, ch):
        # #태고딕 bracket outline, em units at 95 % width: stem 0.098 wide, arms 0.08 thick, 0.798 above and
        # 0.124 below the baseline; it sits 0.3pt higher than the rest of the line
        ex, ey = SIZE * SX, SIZE
        l, r = (0.072, 0.295) if ch == '[' else (0.001, 0.224)
        sl, sr = (0.072, 0.170) if ch == '[' else (0.126, 0.224)
        top, bot = yb - 0.3 - 0.798 * ey, yb - 0.3 + 0.124 * ey
        sh = cv.page.new_shape()
        sh.draw_rect(fitz.Rect(x + sl * ex, top, x + sr * ex, bot))
        sh.draw_rect(fitz.Rect(x + l * ex, top, x + r * ex, top + 0.08 * ey))
        sh.draw_rect(fitz.Rect(x + l * ex, bot - 0.08 * ey, x + r * ex, bot))
        sh.finish(width=0, color=None, fill=(0, 0, 0)); sh.commit()

    for pi, part in enumerate(parts):
        xx = x0 + (20.0 if pi else 0)
        close = part.find(']') if pi == 0 else -1
        ws = [hw(ch) + (0.25 if pi == 0 and i == close + 1 and ch == ' ' else 0) for i, ch in enumerate(part)]
        gaps = [i for i, ch in enumerate(part) if ch == ' ' and i > close + 1]
        last = part[-1]
        ink_end = sum(ws) + (hw(last) * -TRK / (1 + TRK) if is_cjk(last) else 0)   # the last glyph's ink runs past its tracked advance
        extra = (x1 - xx - ink_end) / len(gaps) if pi + 1 < len(parts) and gaps else 0
        for i, ch in enumerate(part):
            if ch in '[]' and 'xt' in FONTS:
                cv.text(xx, y - 0.3, ch, 'xt', SIZE)        # #태고딕, 0.3pt higher than the line
            elif ch in '[]':
                if not cv.dry:
                    bracket(xx, y, ch)
            elif ch != ' ':
                cv.text(xx + (0.6 if ch == ',' else 0), y, ch, 'g', SIZE)
            xx += ws[i] + (extra if i in gaps else 0)
        if pi + 1 < len(parts):
            y += 18.35
    return y


def header_2028(cv, parts, x0, x1, y):
    """2028 on: the set header in one 태고딕 face at 11.52 with KICE's 2028 advances (values HEADER_2028). A line that
    would run past the column gives up the same share of every Hangul and space advance (KICE p1: 9.48 / 4.75); a
    line followed by another is justified by its word spaces, as before."""
    z = H28['size']

    def hw(ch):
        return H28['adv'][ch] if ch in H28['adv'] else H28['digit'] if ch.isdigit() else H28['hangul'] if is_cjk(ch) \
            else FONTS[glyph_style(ch, 'g')[0]].glyph_advance(ord(ch)) * SX * z

    for pi, part in enumerate(parts):
        xx = x0 + (20.0 if pi else 0)
        close = part.find(']') if pi == 0 else -1
        ws = [hw(ch) for ch in part]
        gaps = [i for i, ch in enumerate(part) if ch == ' ' and i > close + 1]
        flex_ = [i for i, ch in enumerate(part) if ch == ' ' or is_cjk(ch)]
        lw = z * H28['sx'] if is_cjk(part[-1]) else ws[-1]          # the last glyph's ink
        over = sum(ws[:-1]) + lw - (x1 - xx)
        if over > 0 and flex_:
            f_ = 1 - over / sum(ws[i] for i in flex_)
            ws = [w * f_ if i in flex_ else w for i, w in enumerate(ws)]
        extra = (x1 - xx - sum(ws[:-1]) - lw) / len(gaps) if pi + 1 < len(parts) and gaps and over <= 0 else 0
        for i, ch in enumerate(part):
            if ch in '[]' and 'xt' in FONTS:
                cv.text(xx, y - 0.3, ch, 'xt', z)
            elif ch in '[]':
                if not cv.dry:
                    sh = cv.page.new_shape()        # the outline bracket of header() at 11.52
                    ex, l, r, sl, sr = z * SX, *((0.072, 0.295, 0.072, 0.170) if ch == '[' else (0.001, 0.224, 0.126, 0.224))
                    top, bot = y - 0.3 - 0.798 * z, y - 0.3 + 0.124 * z
                    sh.draw_rect(fitz.Rect(xx + sl * ex, top, xx + sr * ex, bot))
                    sh.draw_rect(fitz.Rect(xx + l * ex, top, xx + r * ex, top + 0.08 * z))
                    sh.draw_rect(fitz.Rect(xx + l * ex, bot - 0.08 * z, xx + r * ex, bot))
                    sh.finish(width=0, color=None, fill=(0, 0, 0)); sh.commit()
            elif is_cjk(ch) and _has('tg', ch):
                cv.text(xx, y, ch, 'tg', z, sx=H28['sx'], st=(1, 1, 0, H28['dy'], 0))
            elif ch != ' ':
                cv.text(xx, y, ch, 'g', z)
            xx += ws[i] + (extra if i in gaps else 0)
        if pi + 1 < len(parts):
            y += 18.35
    return y


def elective(sets, given=None):
    """'(언어와 매체)' or '(화법과 작문)' for a paper whose questions 35~45 are that elective, judged by the
    words its passages and questions use; '' when there is no elective part (2028 on: one booklet, none)."""
    if ONE_BOOKLET and given is None:
        return ''
    text = ''
    for s in sets:
        if min(s['QS']) < 35:
            continue
        items = list(s['PASSAGE']) + [l for q in s['QS'].values() for l in q]
        text += s.get('HEADER', '') + ''.join(''.join(c for c, *_ in l.cells) for l in items if isinstance(l, Line))
    if given is not None:
        return given
    if not text:
        return ''
    lang = sum(text.count(w) for w in ('매체', '누리 소통망', '방송', '카드 뉴스', '누리집', '중세 국어', '음운', '형태소', '단모음', '품사', '어미', '문장 성분', '중의성'))
    lang += 3 * sum(text.count(w) for w in ('매체', '중세 국어', '음운', '형태소', '단모음'))     # words only that elective uses
    speech = sum(text.count(w) for w in ('발표', '토론', '토의', '협상', '면담', '초고', '작문', '건의', '연설', '고쳐 쓰', '글쓰기', '청중'))
    return '(언어와 매체)' if lang >= speech else '(화법과 작문)'


def finish_report(report, pages):
    """Per question: does it fit its slot (moved? overflow in pt past the lowest baseline / the column foot), the worst
    line (ink past its room, squeeze per pair and per space, glyph narrowing), the section label; for the set: pages
    against KICE's (8 common + 4 elective), load problems. Problems also go to stderr as 'WARNING ...' lines."""
    W = report['warnings']
    W += [dict(w) for w in LOAD_WARN]
    qs = report['questions']
    for rq in qs:
        lines = rq['lines']
        over = [max(0.0, ln['over']) for ln in lines]
        rq['max_line_over'] = round(max(over or [0.0]), 2)
        rq['max_squeeze_pair'] = max([ln['squeeze_pair'] for ln in lines] or [0.0])
        rq['min_hs'] = min([ln['hs'] for ln in lines] or [1.0])
        ob = max([p_['last_base'] - p_['limit'] for p_ in rq.get('parts', [])] + [0.0])
        if rq.get('ink_bottom'):
            ob = max(ob, rq['ink_bottom'] - COL_FOOT)
        rq['overflow_pt'] = round(max(0.0, ob), 2)
        rq['label_skipped'] = bool(rq['label']) and not rq['label_set']
        rq['fits'] = rq['overflow_pt'] == 0 and not rq['moved']
        n, f_ = rq['q'], rq['file']
        if rq['moved']:
            W.append(dict(kind='moved', q=n, msg=f"question {n} ({f_}): set in slot {rq['slot_set']}, KICE's is {rq['slot']}"))
        if rq['overflow_pt'] > 0:
            W.append(dict(kind='overflow', q=n, msg=f"question {n} ({f_}): runs {rq['overflow_pt']}pt past the column foot"))
        if rq['label_skipped']:
            W.append(dict(kind='label_skipped', q=n, msg=f"question {n} ({f_}): its {rq['label']} label was not set (column not empty)"))
        bad = [ln for ln in lines if ln['over'] > 0.5]
        if bad:
            W.append(dict(kind='line_over', q=n, msg=f"question {n} ({f_}): {len(bad)} line(s) run past their room, worst "
                          f"{max(ln['over'] for ln in bad):.1f}pt: {max(bad, key=lambda l_: l_['over'])['text'][:30]!r}"))
    if MATH and qs:
        ns = [rq['q'] for rq in qs]
        exp = (8 if any(1 <= x <= 22 for x in ns) else 0) + (4 if any(23 <= x <= 30 for x in ns) else 0)
        if ONE_BOOKLET:
            exp = 12          # 2028 예시문항 수학: 1~30 on 12 pages (provisional)
        report['pages_expected'] = exp or None
        if exp and pages > exp:
            W.append(dict(kind='pages', q=None, msg=f'{pages} pages, KICE sets these questions on {exp}'))
    report['pages'] = pages
    report['fits'] = all(rq['fits'] for rq in qs) and not any(w['kind'] in ('pages', 'duplicate', 'no_number') for w in W)
    for w in W:
        print('WARNING', w['msg'], file=sys.stderr)
    if REPORT:
        json.dump(report, open(REPORT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def build(out):
    """Two passes: a dry layout pass finds how much height each column leaves over, then the real pass
    shares that height equally among the column's gaps before questions and set headers, as KICE does."""
    global PITCH, PAGE_PITCH
    PITCH, PAGE_PITCH = PITCH0, dict(PAGE_PITCH0)
    COL_PITCH.clear()     # a second build in one process sets the same pages
    QSQ_ON[0] = True
    for lst in (DUMP, BREAK_PROBE):
        if lst is not None:
            lst.clear()
    sets = load_sets()
    suffix = elective(sets, ELECTIVE)
    pageq = {}                           # page number -> question numbers of the sets set on it

    def run(cv, extra):
        try:
            if not cv.dry:
                return run_(cv, extra)      # the real pass keeps the last dry run's Q_SQUEEZE columns
            QSQ_PITCH.clear()
            cv0 = cv
            for _ in range(8):
                st = run_(cv, extra)
                req = MEMO.get('qsq') or {}
                if not req:
                    break
                # a question kept by Q_SQUEEZE: squeeze its column by the steps its overflow needs over ~45 lines
                # (as the page budget squeezes), then lay out again
                for k_, o_ in req.items():
                    s0 = round((1 - min(COL_PITCH.get(k_, 1.0), QSQ_PITCH.get(k_, 1.0))) * PITCH0 / SQ_STEP)
                    QSQ_PITCH[k_] = (PITCH0 - SQ_STEP * min(SQ_MAX, s0 + math.ceil(o_ / (45 * SQ_STEP)))) / PITCH0
                cv = Canvas(); cv.dry = cv.layout = True
            if cv is not cv0:
                cv0.__dict__.update(cv.__dict__)     # callers read the dry canvas (pages)
            return st
        except TypesetError as e:
            raise TypesetError(f"{CUR.get('where', '')}: {e}") from None
        except Exception as e:
            # whatever breaks while a question is measured or set names the question and its file
            raise TypesetError(f"{CUR.get('where', '')}: {type(e).__name__}: {e}") from e

    def run_(cv, extra):
        layout = cv.dry
        state = {'col': 1, 'y': None, 'id': -1, 'shift': 0.0}   # y = natural baseline of the last line in this column
        stats = {}

        def close(over):
            if state['id'] >= 0:
                stats[state['id']].update(nb=state['y'] if state['y'] is not None else COL_TXT, over=over, last=state.get('last'))

        def next_col(over=True):
            global PITCH
            close(over)
            state['col'] += 1
            if state['col'] > 1:
                cv.new_page()
                state['col'] = 0
            PITCH = PITCH0 * PAGE_PITCH.get(cv.pages, 1.0) * min(COL_PITCH.get((cv.pages, state['col']), 1.0), QSQ_PITCH.get((cv.pages, state['col']), 1.0))
            state.update(y=None, shift=0.0, id=state['id'] + 1)
            stats[state['id']] = {'g': 0}

        def lim():
            # a column that must leave room for the closing box stops short of it (set by build after a dry run)
            return limits.get(state['id'], LAST_BASE)

        def height(items, xl, xr, q=None):
            was, cv.dry, cv.measuring = cv.dry, True, True
            keep = cv.coltop, getattr(cv, 'eq_dn', 0.0), getattr(cv, 'prev_disp', False), getattr(cv, 'box_first', False)
            cv.eq_dn, cv.prev_disp, cv.box_first = 0.0, False, False      # measured from a fresh start
            try:
                return place(cv, items, xl, xr, 0.0, 0, None if q is None else {})
            finally:
                cv.dry, cv.measuring = was, False
                cv.coltop, cv.eq_dn, cv.prev_disp, cv.box_first = keep

        def foot_frame(q, top_):
            # a 국어 question ending in a frame fits when its bottom rule does: KICE sets frames down to 1066.4 at a
            # column's foot (rule 9.5~11.3 under the last line; 15 papers 2022~2026, work2/footbox.py)
            if MATH or not q or not (isinstance(q[-1], tuple) and q[-1][0] == 'END') or lim() != LAST_BASE:
                return False
            cv.frame_end = None
            h = height(q, COLS[state['col']][0], COLS[state['col']][1], {})
            fe = getattr(cv, 'frame_end', None)
            return fe is not None and abs(fe[0] - h) < 0.01 and top_ + fe[1] <= FRAME_FOOT

        def flex():
            """A shareable gap starts here."""
            stats[state['id']]['g'] += 1
            state['shift'] += extra.get(state['id'], 0.0)

        def lines(segs, width=0.36):
            if not layout:
                sh = cv.page.new_shape()
                for a, b in segs:
                    sh.draw_line(a, b)
                sh.finish(width=width); sh.commit()

        def to_page(tp):
            # SRC_PAGES: a set header or question the source sets in a later column (page, column) starts there too
            while SRC_PAGES and tp is not None and (cv.pages, state['col']) < tp:
                next_col(over=True)     # KICE fills a column it breaks itself

        def is_late(tp):
            # ... and one that lands past it asks build() to tighten that page (squeeze)
            if SRC_PAGES and tp is not None and (cv.pages, state['col']) > tp:
                MEMO['late'].append(tuple(tp))

        MEMO['late'] = []
        MEMO['qsq'] = {}      # rules-only: (page, column) -> overflow of a question kept by Q_SQUEEZE (run)
        MEMO['dec'] = []      # 국어 column decisions the page budget may turn over (build)
        MEMO['pos'] = {}      # where each set header ('h', n) and question ('q', n) went: (page, column) (layout search)
        MEMO['posy'] = {}     # ... and its natural baseline, shared gaps above it in its column, column id (search dump)
        MEMO['htop'] = 0      # set headers opening a column (layout search)
        MEMO['pp'] = []       # passage column parts: (first question, lines, ends the passage) (layout search)
        next_col()
        report.update(questions=[], warnings=[])
        report.pop('headers', None)
        report.pop('passages', None)
        for s in sets:
            x0, x1 = COLS[state['col']]
            CUR['where'] = f"question {min(s['QS'])} ({s.get('QFILE', {}).get(min(s['QS']), s.get('FILE'))})"
            first_q = s['QS'][min(s['QS'])]
            mark = lambda: pageq.setdefault(cv.pages, set()).add(min(s['QS']))
            hdr = s.get('HEADER', 'NONE')
            has_hdr = bool(hdr) and hdr != 'NONE'
            tp_ = s.get('QPAGE', {}).get(min(s['QS']))
            tp_ = s.get('HPAGE', tp_) if has_hdr else tp_
            to_page(tp_)
            need = 12 * PITCH if s['PASSAGE'] else height(first_q, x0, x1, {})
            gap0 = SET_MIN if has_hdr else Q_MIN
            if styles.PROFILE['subject'] == '수학영역' or not s['PASSAGE']:
                late_ = state['y'] is not None and state['y'] + gap0 + need > lim()   # a set never starts with a few lines left
                if styles.PROFILE['subject'] != '수학영역' and not has_hdr and not SRC_PAGES:
                    # 국어: a lone question (no header, no passage) is placed by the question rule below (Q_TOL, split,
                    # page budget); this check counted its first line twice (18.38 stricter) and took no 2pt. With
                    # SRC_PAGES it stays: there a question that does not fit its source column squeezes the page (is_late)
                    # where the question rule would split an elective question the source keeps whole (sp31: 2 sections)
                    late_ = False
            else:
                # KICE 국어 starts a set (header and passage) under the last question only with HDR_ROOM or more left
                # below its last baseline (165 decisions in 15 papers, work2/hdrfeat.py: 150 fit, leave-one-paper-out
                # 149 = 90.3%; the old 12 lines + gap, 257pt, fits 146)
                late_ = state['y'] is not None and lim() - state['y'] < HDR_ROOM
                if SRC_PAGES and tp_ is not None:
                    late_ = False       # the source's own column for the set wins over the rule (to_page did the rest)
                elif not SRC_PAGES and state['y'] is not None:
                    # the page budget (build) may turn this decision over; it ranks them by distance from the rule
                    key_ = ('h', min(s['QS']))
                    late_ = late_ != bool(FLIP.get(key_))
                    MEMO['dec'].append(dict(key=key_, late=late_, margin=abs(lim() - state['y'] - HDR_ROOM), col=(cv.pages, state['col'])))
            if late_:
                next_col()
            is_late(tp_)
            x0, x1 = COLS[state['col']]
            if has_hdr:
                if state['y'] is None:
                    y = COL_HDR + (TITLE_SHIFT if cv.pages in cv.titled else 0)
                else:
                    flex()
                    y = state['y'] + SET_MIN
                mark()
                MEMO['pos'][('h', min(s['QS']))] = (cv.pages, state['col'])
                MEMO['posy'][('h', min(s['QS']))] = (y, stats[state['id']]['g'], state['id'])
                MEMO['htop'] += state['y'] is None
                if not layout:      # where each set header went (kice.measure.kor_compare reads it)
                    report.setdefault('headers', []).append(dict(q=min(s['QS']), page=len(cv.doc), col=state['col'],
                                                                 base=round(y + state['shift'], 2)))
                state['y'] = header(cv, hdr, x0, x1, y + state['shift']) - state['shift']
            # passage in a 0.36 frame, split across columns between units; the frame stays open at a column break
            us = units(s['PASSAGE'])
            ys = {}
            i = 0
            while i < len(us):
                x0, x1 = COLS[state['col']]
                sft = state['shift']
                if i == 0 and state['y'] is not None:
                    ftop = state['y'] + HDR_RULE + sft
                    lines([((x0 - 0.2, ftop), (x1 + 0.1, ftop))])
                    c = ftop + RULE_TXT - PITCH
                else:
                    ftop = 158.6
                    c = COL_TXT + (TITLE_SHIFT if cv.pages in cv.titled else 0) - PITCH + sft
                c0_ = c
                mark()
                cv.kor = (None, True, False)        # a passage's column part opens with no kind spacing (kor_gap)
                j = i
                is_label = lambda u: len(u) == 1 and isinstance(u[0], Line) and \
                    re.fullmatch(r'\([가-라]\)', ''.join(ch for ch, *_ in u[0].cells))
                while j < len(us):
                    if j == i and us[j] == [None]:      # a blank line never opens a column
                        j += 1
                        continue
                    if us[j][0] == ('COLBREAK', ''):   # the source's column break (SRC_PAGES), else nothing
                        j += 1
                        if SRC_PAGES and j - 1 > i and j < len(us):
                            break
                        continue
                    need = height(us[j], x0 + INSET, x1 - INSET)
                    # a (가)/(나) label stays with what it labels, and a blank line before it goes with it
                    k2 = j + 1 if us[j] == [None] and j + 1 < len(us) and is_label(us[j + 1]) else j
                    if is_label(us[k2]) and k2 + 1 < len(us):
                        need = sum(height(u, x0 + INSET, x1 - INSET) for u in us[j:k2 + 2])
                    if c - sft + need > lim() and j > i and not SRC_PAGES and QSQ_ON[0] and Q_SQUEEZE > Q_TOL and \
                            all(u == [None] for u in us[j + 1:]) and len(us[j]) == 1 and isinstance(us[j][0], Line) and \
                            re.fullmatch(r'\s*-.*-\s*', ''.join(ch for ch, *_ in us[j][0].cells).replace('_', '')) and \
                            c - sft + need <= lim() + need + 0.5 and \
                            round((1 - min(COL_PITCH.get((cv.pages, state['col']), 1.0), QSQ_PITCH.get((cv.pages, state['col']), 1.0))) * PITCH0 / SQ_STEP) < SQ_MAX:
                        # SRC_LINE: a passage's source line ('- 작자 미상, 「이화전」 -') never opens a column in KICE
                        # (0 of 107 source lines 2022~2026, 15 end a column; work2/r12/srcopen.py): keep it, and ask
                        # run() to squeeze the column for it as Q_SQUEEZE does (rules only)
                        ck_ = (cv.pages, state['col'])
                        MEMO['qsq'][ck_] = max(MEMO['qsq'].get(ck_, 0.0), c - sft + need - lim())
                    elif c - sft + need > lim() and j > i:
                        if SRC_PAGES:
                            MEMO['late'].append((cv.pages, state['col']))     # the source fits more of the passage here: squeeze
                        else:   # a passage part that runs on: the page budget may squeeze this column to keep more of it
                            MEMO['dec'].append(dict(key=('p', min(s['QS']), j), late=True, margin=c - sft + need - lim(),
                                                    col=(cv.pages, state['col'])))
                        break
                    c = place(cv, us[j], x0 + INSET, x1 - INSET, c, 0, None, ys)
                    j += 1
                if not layout:
                    sh = cv.page.new_shape()
                    flat = s['PASSAGE']
                    here = {id(it) for u in us[i:j] for it in u}
                    for lab, a, b in s['BRACKETS']:
                        rows = [ys[id(flat[k])] for k in range(a, b + 1) if k < len(flat) and id(flat[k]) in ys and id(flat[k]) in here]
                        if not rows:
                            continue
                        dx = next((l.brx for l in flat[a:b + 1] if getattr(l, 'brx', None) is not None), None)
                        if dx is not None:
                            # where the source has it (kor2tr x=): ticks 8.94 toward the text, the label centred on the
                            # rule, which breaks around it (KICE 2023_9월 p14, 2028 p12)
                            bx, t, bt = x1 + dx, rows[0] - 5.52, rows[-1] - 2.28
                            tk = 8.94 if bx < (x0 + x1) / 2 else -8.94
                            whole = len(rows) == b - a + 1
                            m_ = (t + bt) / 2
                            g_ = 8.52 if whole else 0      # the break: 17.04 (KICE 2023_9월 p14 [A], [B])
                            sh.draw_polyline([(bx + tk, t), (bx, t), (bx, m_ - g_)])
                            sh.draw_polyline([(bx, m_ + g_), (bx, bt), (bx + tk, bt)])
                            sh.finish(width=0.36, closePath=False)
                            if whole:
                                lx = bx - sum(adv(ch, True, SIZE) for ch in lab) / 2
                                for ch in lab:
                                    cv.text(lx, m_ + SIZE * 0.35, ch, 'b', SIZE)
                                    lx += adv(ch, True, SIZE)
                            continue
                        # as in the source: a ']' bracket near the right edge, bold label inside it
                        bx, t, bt = x1 - INSET - 27, rows[0] - SIZE * 0.55, rows[-1] - SIZE * 0.2
                        sh.draw_polyline([(bx - 7, t), (bx, t), (bx, bt), (bx - 7, bt)]); sh.finish(width=0.45, closePath=False)
                        if len(rows) == b - a + 1:
                            lx = bx - 4 - sum(adv(ch, True, SIZE) for ch in lab)
                            for ch in lab:
                                cv.text(lx, (t + bt) / 2 + SIZE * 0.35, ch, 'b', SIZE)
                                lx += adv(ch, True, SIZE)
                    sh.commit()
                MEMO['pp'].append((min(s['QS']), round((c - c0_) / PITCH), j >= len(us)))
                state['y'] = c - sft
                if not layout:      # each column part of a passage: its line baselines (kice.measure.kor_compare)
                    yl = sorted(ys[id(it)] for u in us[i:j] for it in u if id(it) in ys)
                    report.setdefault('passages', []).append(dict(q=min(s['QS']), page=len(cv.doc), col=state['col'],
                                                                  ys=[round(v, 2) for v in yl]))
                state['last'] = 'p'
                i = j
                more = i < len(us)
                fbot = 1069.7 if more else c + TXT_RULE
                segs = [((x0, ftop), (x0, fbot)), ((x1 - 0.04, ftop), (x1 - 0.04, fbot))]
                if not more:
                    segs.append(((x0 - 0.2, fbot), (x1 + 0.1, fbot)))
                lines(segs)
                if more:
                    next_col()
            after_rule = bool(us)
            # questions
            for n in sorted(s['QS']):
                q = s['QS'][n]
                CUR['where'] = f"question {n} ({s.get('QFILE', {}).get(n, s.get('FILE'))})"
                # the source paper ran this question on into the next column (<<COLBREAK>>, e.g. choices after a
                # tall figure): set it the same way
                cb = next((j for j, it in enumerate(q) if isinstance(it, tuple) and it[0] == 'COLBREAK'), None)
                rest = None
                if cb is not None and not MATH and not SRC_PAGES:
                    q = q[:cb] + q[cb + 1:]                 # 국어 fill rules only (SRC_PAGES=0): no source breaks
                elif cb is not None:
                    q, rest = q[:cb], q[cb + 1:]
                x0, x1 = COLS[state['col']]
                gap = TXT_RULE + RULE_NUM if after_rule else Q_MIN
                MATH = styles.PROFILE['subject'] == '수학영역'
                if MATH:
                    # KICE math puts every question in a fixed column, the same in all 17 papers of 2022~2027:
                    # slot = 2 x page + column, counted from the section's first page (common 1~22, electives 23~30)
                    slot = MATH_SLOT.get(n)
                    if n == 23 and not ONE_BOOKLET:
                        # an elective opens a page with the title block and its name (KICE p9/p13/p17, '(미적분)')
                        if not (state['col'] == 0 and state['y'] is None):
                            cv.titled.add(cv.pages + 1)
                            if state['col'] == 0:
                                next_col()
                            next_col()
                        state['slot0'] = state['id']
                    elif slot is not None:
                        if state.get('slot0') is None:            # first numbered question: line the column up
                            if state['col'] != slot % 2 and state['y'] is None and state['col'] == 0:
                                next_col()
                            elif state['col'] != slot % 2:
                                next_col()
                            state['slot0'] = state['id'] - slot
                        while state['id'] - state['slot0'] < slot:
                            next_col()
                    elif state['y'] is not None and state['y'] + gap - PITCH + height(q, x0, x1, {}) > lim():
                        next_col()                                  # no number: fill as space allows
                    x0, x1 = COLS[state['col']]
                    lab = '단답형' if n in SHORT_FIRST else '5지선다형' if ((n == 23 and not ONE_BOOKLET) or (cv.pages in cv.titled and state['col'] == 0)) and state['y'] is None else None
                    if lab and state['y'] is None:
                        rule_y = 147.4 + (TITLE_SHIFT if cv.pages in cv.titled else 0)
                        math_label(cv, lab, x0, rule_y, layout)
                        state['lab_done'] = n
                        state['y'] = rule_y + 68.1 - gap      # the question's number line sits 31.8 under the label box
                        state['label'] = True
                else:
                    tq_ = s.get('QPAGE', {}).get(n)
                    to_page(tq_)
                    top_ = state['y'] + gap - PITCH if state['y'] is not None else None
                    h_ = height(q, x0, x1, {}) if top_ is not None else 0.0
                    nofit_ = top_ is not None and top_ + h_ > lim() + Q_TOL and not foot_frame(q, top_)
                    if nofit_ and not SRC_PAGES and rest is None and Q_SQUEEZE > Q_TOL and QSQ_ON[0] and styles.PROFILE['subject'] != '수학영역':
                        ck_ = (cv.pages, state['col'])
                        sc_ = min(COL_PITCH.get(ck_, 1.0), QSQ_PITCH.get(ck_, 1.0))
                        if top_ + h_ <= lim() + Q_SQUEEZE and round((1 - sc_) * PITCH0 / SQ_STEP) < SQ_MAX:
                            # Q_SQUEEZE: keep it, and ask run() for a tighter pitch in this column
                            nofit_ = False
                            MEMO['qsq'][ck_] = max(MEMO['qsq'].get(ck_, 0.0), top_ + h_ - lim())
                    flip_ = False
                    if top_ is not None and not SRC_PAGES and rest is None:
                        # the page budget (build) may turn this over too: send on a question that fits, or keep one
                        # that runs a little past the foot
                        flip_ = bool(FLIP.get(('q', n)))
                        if flip_ and nofit_ and top_ + h_ > lim() + Q_TOL + 20.0:
                            # a turn kept from another layout keeps a question at most 20 over (the search's keep bound
                            # below); with Q_SQUEEZE one kept 2026_수능 q17 471pt over (work2 q10; no change without it)
                            flip_ = False
                        MEMO['dec'].append(dict(key=('q', n), late=nofit_ != flip_, margin=abs(lim() + Q_TOL - top_ - h_),
                                                col=(cv.pages, state['col'])))
                    if flip_:
                        if not nofit_:
                            next_col()
                    elif nofit_:
                        # an elective question (35~45) that does not fit whole is split where at least SPLIT_ROOM is
                        # left: as many whole paragraphs / frames / pictures as fit stay, the rest opens the next column
                        if rest is None and n >= 35 and lim() - (state['y'] + gap) >= SPLIT_ROOM:
                            m_ = split_at(q, lambda part: top_ + height(part, x0, x1, {}) <= lim() + Q_TOL)
                            if m_:
                                q, rest = q[:m_], q[m_:]
                        if rest is None:
                            next_col()
                    is_late(tq_)
                x0, x1 = COLS[state['col']]
                MEMO['pos'][('q', n)] = (cv.pages, state['col'])
                if state['y'] is None:
                    # first question of a column: KICE math 23.06 below the head rule (170.46 / 241.32 on page 1)
                    base = (147.4 + 23.06 if MATH else COL_NUM) + (TITLE_SHIFT if cv.pages in cv.titled else 0)
                    state['nq'] = 0
                elif state.pop('label', False):
                    base = state['y'] + gap               # right under a 5지선다형/단답형 label: no shared gap
                    state['nq'] = 0
                elif MATH:
                    # equal blank under both questions (KICE, 120 two-question columns): blank under q1 = blank under q2 + ~10 (a2 - b1 = 1064.3 - b2 + 10), so
                    # q2's ink top a2 = (b1 + 1074.3 - h2) / 2; ours: b1 = q1 last baseline + 3, h2 = span + 12.5, ink top
                    # 9.5 above the number line. Page 1: KICE lines question 2 up with question 4 (2026 수능 633.1/633.0)
                    L_ = height(q, x0, x1, {})
                    a2 = ((state['y'] + 3) + 1074.3 - (L_ - PITCH + 12.5)) / 2
                    base = max(state['y'] + Q_MIN, a2 + 9.5)
                    if n in (2, 4):
                        # align the printed number baselines: the first line's own formula room comes on top of base
                        fl_ = next((x for x in q if isinstance(x, Line)), None)
                        up1 = max(0.0, line_AH(fl_.cells, fl_.size, F=13.0)[0] - 0.85 * 13.0) if fl_ is not None else 0.0     # as place() sets a number line
                        MEMO.setdefault('rule', {})[n] = base + up1
                        # page 1 since 2026학년도 9월 (4 papers): q2 and q4 share one baseline -- q4's own place, unless a
                        # tall q4 (big figure) would sit above 610, then q2's. P1_ALIGN=0 for the older style.
                        r_ = MEMO.get('p1')
                        if r_ and config.get('P1_ALIGN', '1') != '0':
                            base = max(state['y'] + Q_MIN, r_ - up1)
                else:
                    if not after_rule:
                        flex()
                    base = state['y'] + gap
                state['nq'] = state.get('nq', 0) + 1
                stats[state['id']]['nq'] = state['nq']
                MEMO['posy'][('q', n)] = (base, stats[state['id']]['g'], state['id'])
                if MATH:
                    pageq.setdefault(cv.pages, set()).add(n)    # electives are found by question number (23~)
                mark()
                cv.cur_q = n
                cv.coltop = state['y'] is None
                cv.eq_dn, cv.prev_disp = 0.0, False     # the previous question's last-line depth must not push this one
                qd = {}
                rq = None
                if not layout:
                    sl_ = MATH_SLOT.get(n) if MATH else None
                    rq = dict(q=n, file=s.get('QFILE', {}).get(n), page=len(cv.doc), col=state['col'], slot=sl_,
                              slot_set=(state['id'] - state['slot0']) if MATH and state.get('slot0') is not None else None,
                              label=EXPECT_LABEL.get(n) if MATH else None, label_set=state.get('lab_done') == n,
                              first_base=round(base + state['shift'], 2), lines=[], ink_bottom=None)
                    rq['moved'] = sl_ is not None and rq['slot_set'] != sl_
                    report['questions'].append(rq)
                    cv.rep_q = rq
                try:
                    state['y'] = place(cv, q, x0, x1, base + state['shift'] - PITCH, 0, qd) - state['shift']
                    if rq is not None:
                        rq['parts'] = [dict(page=len(cv.doc), col=state['col'], last_base=round(state['y'] + state['shift'], 2),
                                            limit=round(lim(), 2))]
                    if rest:
                        next_col()
                        x0, x1 = COLS[state['col']]
                        cv.coltop = True
                        qd['prev'] = 'colbreak'
                        state['nq'] = 1                     # (math) the tail fills one of the new column's two slots
                        # page 1 columns start below the title block (TITLE_SHIFT), as the normal start above does
                        state['y'] = place(cv, rest, x0, x1, COL_TXT - PITCH + (TITLE_SHIFT if cv.pages in cv.titled else 0), 0, qd)
                        if rq is not None:
                            rq['parts'].append(dict(page=len(cv.doc), col=state['col'], last_base=round(state['y'], 2),
                                                    limit=round(lim(), 2)))
                finally:
                    cv.rep_q = None
                state['last'] = 'q'
                after_rule = False
        close(False)
        MEMO['ctop'] = MEMO.pop('ctop_cur', {})     # math: each page's column-top push, for the next pass's both columns
        return stats

    limits = {}
    report = {}
    MEMO.clear()                         # page-1 alignment: questions 2 and 4's rule places, found by the dry run
    dry = Canvas(); dry.dry = dry.layout = True
    FLIP.clear()
    stats = run(dry, {})
    if MATH and any(MEMO.get('ctop', {}).values()):
        # the left column learns its right neighbour's column-top push only from a finished pass
        dry = Canvas(); dry.dry = dry.layout = True
        stats = run(dry, {})
    qn_ = [n for s in sets for n in s['QS']]
    budget = None
    if not SRC_PAGES and styles.PROFILE['subject'] != '수학영역' and qn_ and config.get('KOR_BUDGET', '1') != '0':
        budget = 12 if max(qn_) < 35 else 4 if min(qn_) >= 35 else None     # KOR_BUDGET note: common / an elective
        if ONE_BOOKLET:
            budget = KOR_PAGES_2028     # 2028 on: 1~45 in one booklet (provisional, values table)
    def col_extra(stats, dry):
        """each column's share of its leftover height per shared gap (the real pass's extra; the layout search's dump)"""
        extra = {}
        for cid, st in stats.items():
            if st['g']:
                # shared columns end at a median baseline of 1061.5; those ending in passage text at 1057.7
                room = (LAST_BASE - (6.6 if st.get('last') == 'p' else 2.8) - st['nb']) / st['g']
                if styles.PROFILE['subject'] == '수학영역' and st.get('nq'):
                    room = (LAST_BASE - 2.8 - st['nb']) / (st['g'] + 1)     # one more equal share under the last question
                # KICE fills its last column too; ours may hold very little, so a gap there stops at 200
                extra[cid] = max(0.0, room if st['over'] else min(200.0 - Q_MIN, room))
                if styles.PROFILE['subject'] != '수학영역' and st['g'] == 1 and room + Q_MIN > 259.0:
                    # 국어: a single gap that would grow past 259 stays near 225 and KICE leaves the foot empty
                    extra[cid] = min(extra[cid], 225.0 - Q_MIN)
        if CLOSING is not None and stats:
            last = max(stats)
            if last % 2 == 1 and stats[last]['g']:
                # the closing box takes the foot of the last right column: shared space stops 24pt above its rule
                top = Canvas.closing_box(dry, CLOSING or None)
                room = (top - 24.0 - stats[last]['nb']) / stats[last]['g']
                if styles.PROFILE['subject'] != '수학영역':
                    # 국어: KICE gives the space under the last question one more equal share, down to 26 above the box
                    # (29 section-end columns with question gaps, 15 papers 2022~2026, work2/r4/secend.py: U0 26 median;
                    # last question's place |err|<=3 2 -> 16, sum |err| 1255 -> 139)
                    room = (top - 26.0 - stats[last]['nb']) / (stats[last]['g'] + 1)
                extra[last] = max(0.0, min(extra.get(last, 0.0), room))
        return extra

    def off(st):
        # columns past (+) or short of (-) the section's last column; +0.5 when that column runs into the closing box
        o = max(st) - (2 * budget - 1)
        if o == 0 and CLOSING is not None and st[max(st)]['nb'] > Canvas.closing_box(dry, CLOSING or None) - 11.5:
            o = 0.5
        return o
    # Q_SQUEEZE is the first try; a section whose page budget the greedy turns cannot meet with it (2026_9월 common:
    # the turns go another way and end a column over) is laid out again by the plain rule (QSQ_ON off)
    for qsq_on in ((True, False) if budget and Q_SQUEEZE > Q_TOL else (True,)):
        QSQ_ON[0] = qsq_on
        if not qsq_on:
            FLIP.clear(); COL_PITCH.clear()
            dry = Canvas(); dry.dry = dry.layout = True
            stats = run(dry, {})
        tried, best = 0, None
        while budget and tried < 40:     # dry runs; 2025_9월 common needs ~30 to fit 12 pages (squeezes 11 columns, KICE 6)
            o_ = off(stats)
            if best is None or abs(o_) < best[0]:
                best = (abs(o_), dict(FLIP), dict(COL_PITCH))
            if o_ == 0:
                break
            # turn over the decision nearest its rule in the direction the section needs: send on (it ends early) or keep
            # here (it runs over). Bounds from KICE's own misses (Q_TOL note): headers held back up to 186 past the rule,
            # set up to 42 short of it; questions sent on with up to 16 to spare, kept up to 2 over (+ Q_TOL)
            late = o_ < 0
            cand = [d for d in MEMO['dec'] if d['key'][0] != 'p' and d['key'] not in FLIP and d['late'] != late and
                    d['margin'] <= ({('h', True): 190, ('h', False): 45, ('q', True): 20, ('q', False): 4}[d['key'][0], late])]
            moves = []
            if cand:
                pick = config.get('KOR_BUDGET_PICK', 'margin')
                d = min(cand, key=(lambda d: d['margin']) if pick == 'margin' else (lambda d: MEMO['dec'].index(d)))
                moves.append(({**FLIP, d['key']: True}, dict(COL_PITCH)))
            if not late:
                # squeeze the column a question or passage part was sent on from, as KICE squeezes crowded columns
                # (SQ_STEP note), by the steps its overflow needs over ~45 lines. KICE squeezes exactly the four sections
                # whose content runs over a rules-only layout (2025_6월·2026_6월·2026_수능 화작 one column each, 2025_9월
                # common six, 17.28~17.82, most of them passage columns: work2/pitchcol.py)
                sq = [d for d in MEMO['dec'] if d['key'][0] in 'qp' and d['late'] and d['key'] not in FLIP and
                      round((1 - COL_PITCH.get(d['col'], 1.0)) * PITCH0 / SQ_STEP) < SQ_MAX and d['margin'] <= 45 * SQ_STEP * SQ_MAX]
                if sq:
                    d = min(sq, key=lambda d: d['margin'])
                    k = min(SQ_MAX, round((1 - COL_PITCH.get(d['col'], 1.0)) * PITCH0 / SQ_STEP) + math.ceil(d['margin'] / (45 * SQ_STEP)))
                    moves.append((dict(FLIP), {**COL_PITCH, d['col']: (PITCH0 - SQ_STEP * k) / PITCH0}))
            if not moves:
                break
            # when running over with both a keep-here turn and a squeeze to hand, try each and keep the one that leaves
            # the least spilled (columns over, then the last column's bottom): taking the nearest turn first sent
            # 2025_6월 화작 down a chain of turns that never fit, where KICE squeezes the column of q38 (p2 right)
            tries = []
            for fl, cp in moves:
                FLIP.clear(); FLIP.update(fl); COL_PITCH.clear(); COL_PITCH.update(cp)
                dry = Canvas(); dry.dry = dry.layout = True
                st = run(dry, {})
                tries.append(((abs(off(st)), st[max(st)]['nb'] if off(st) > 0 else 0), fl, cp, st, dict(MEMO)))
                tried += 1
            _, fl, cp, stats, memo = min(tries, key=lambda t: t[0])
            FLIP.clear(); FLIP.update(fl); COL_PITCH.clear(); COL_PITCH.update(cp)
            MEMO.clear(); MEMO.update(memo)
        if best is not None and abs(off(stats)) >= best[0] and (best[1] != FLIP or best[2] != COL_PITCH):
            FLIP.clear(); FLIP.update(best[1])          # none of the later turns got closer: back to the best
            COL_PITCH.clear(); COL_PITCH.update(best[2])
            dry = Canvas(); dry.dry = dry.layout = True
            stats = run(dry, {})
        if budget and off(stats) == 0 and COL_PITCH and config.get('KOR_SQ_PRUNE', '1') != '0':
            # SQ_PRUNE: the greedy squeezes the column of whichever question is nearest its rule, and most of those
            # squeezes do not change how far the section runs over (2025_9월 common: 30 squeeze turns at the same
            # overflow, ending with 7 columns at SQ_MAX). KICE squeezes only the columns that need it, each by about
            # what its kept content needs (26 squeezed columns 2022~2026, 1~9 steps, median ~4; 2025_9월 common 5
            # columns, 4~9 steps: work2/r10/kroom.py). So once the budget is met, take each squeeze back as far as the
            # budget still holds, last column first (0 steps, else the fewest steps that keep it). Rules-only 2022~2026
            # (work2 q12b vs q11b): columns we squeeze and KICE does not 11 -> 6; within 3pt 675 -> 677, within 10pt
            # 753 -> 754 of 1047, 10 items changed (2025_9월 common, 2026_6월·2026_수능 화작: 3 better, 5 same band,
            # 2 worse), 2022~2024 unchanged; SRC and 2028 unchanged. First column first: 677 / 753
            for k_ in sorted(COL_PITCH, reverse=True):
                s_ = round((1 - COL_PITCH[k_]) * PITCH0 / SQ_STEP)
                lo, hi, keep = 0, s_, dict(COL_PITCH)
                while lo < hi:          # fewest steps for this column that keep the budget, the others as they are
                    mid = (lo + hi) // 2
                    if mid:
                        COL_PITCH[k_] = (PITCH0 - SQ_STEP * mid) / PITCH0
                    else:
                        COL_PITCH.pop(k_, None)
                    dry = Canvas(); dry.dry = dry.layout = True
                    if off(run(dry, {})) == 0:
                        hi = mid
                    else:
                        lo = mid + 1
                COL_PITCH.clear(); COL_PITCH.update(keep)
                if lo:
                    COL_PITCH[k_] = (PITCH0 - SQ_STEP * lo) / PITCH0
                else:
                    COL_PITCH.pop(k_)
            dry = Canvas(); dry.dry = dry.layout = True
            stats = run(dry, {})
        if not budget or off(stats) == 0:
            break
    if budget and config.get('KOR_SEARCH', '1') != '0' and off(stats) == 0:
        # KOR_SEARCH: beam search over sets of turned-over decisions (bounds as above, the greedy squeeze kept), among
        # the layouts that meet the page budget the best by a score of layout features; weights fitted on KICE's own
        # layouts (KOR_SEARCH_W note at SEARCH_W)
        W = json.load(open(config.get('KOR_SEARCH_W'))) if config.get('KOR_SEARCH_W') else SEARCH_W
        B_, D_ = (int(v) for v in config.get('KOR_SEARCH_BEAM', '10,4').split(','))
        cp0, t0 = dict(COL_PITCH), time.time()
        def feats(st, memo, fl):
            cs = sorted(st)
            sl = [max(0.0, LAST_BASE - 2.8 - st[c]['nb']) for c in cs[:-1]]
            dec = {d['key']: d for d in memo['dec']}
            fd = [dec[k] for k in fl if k in dec]
            first = set(); lone = tail = 0
            for q, n, end in memo['pp']:
                if q not in first:
                    first.add(q)
                    lone += not end and n <= 2
                else:
                    tail += n <= 2
            bal = [abs(st[c]['nb'] - st[c + 1]['nb']) for c in cs[:-1] if c % 2 == 0 and c + 1 in cs[:-1]]
            mu = sum(sl) / len(sl) if sl else 0.0
            return dict(slack=mu / 100, slack_var=(sum((x - mu) ** 2 for x in sl) / len(sl) if sl else 0.0) / 1e4,
                        slack_max=max(sl, default=0.0) / 100, flips_h=sum(k[0] == 'h' for k in fl),
                        flips_q=sum(k[0] == 'q' for k in fl), flip_margin=sum(d['margin'] for d in fd) / 100,
                        lone_header=lone, short_tail=tail, balance=(sum(bal) / len(bal) if bal else 0.0) / 100,
                        h_late=sum(d['key'][0] == 'h' and d['late'] for d in fd), h_keep=sum(d['key'][0] == 'h' and not d['late'] for d in fd),
                        q_late=sum(d['key'][0] == 'q' and d['late'] for d in fd), q_keep=sum(d['key'][0] == 'q' and not d['late'] for d in fd),
                        h_top=memo.get('htop', 0))
        seen = {}
        def ev(fl):
            k = frozenset(fl)
            if k not in seen:
                FLIP.clear(); FLIP.update(dict.fromkeys(fl, True)); COL_PITCH.clear(); COL_PITCH.update(cp0)
                d_ = Canvas(); d_.dry = d_.layout = True
                st = run(d_, {})
                memo = dict(MEMO)
                f = feats(st, memo, fl)
                seen[k] = dict(fl=k, st=st, memo=memo, f=f, off=off(st), s=sum(W.get(n, 0.0) * v for n, v in f.items()), cv=d_)
            return seen[k]
        beam = [ev(frozenset()), ev(frozenset(FLIP))]
        for _ in range(D_):
            nxt = []
            for b in beam:
                for d in b['memo']['dec']:
                    if d['key'][0] == 'p' or d['key'] in b['fl']:
                        continue
                    if d['margin'] > {('h', True): 45, ('q', True): 4, ('h', False): 190, ('q', False): 20}[d['key'][0], d['late']]:
                        continue
                    nxt.append(ev(b['fl'] | {d['key']}))
            if not nxt:
                break
            # the beam keeps the best-scored, a layout off its page budget counting 10 a column
            beam = sorted({id(x): x for x in nxt}.values(), key=lambda x: -x['s'] + 10 * abs(x['off']))[:B_]
        pool = [x for x in seen.values() if x['off'] == 0]
        def ys_(x):
            # the baseline each item gets in the real pass: natural place + its column's share per shared gap above it
            ex = col_extra(x['st'], x['cv'])
            return {f"{k[0]}{k[1]}": round(y + g * ex.get(c, 0.0), 2) for k, (y, g, c) in x['memo']['posy'].items()}
        if config.get('KOR_SEARCH_DUMP'):
            with open(config.get('KOR_SEARCH_DUMP'), 'a') as fh:
                for x in pool:
                    fh.write(json.dumps(dict(sec='/'.join(os.path.normpath(sys.argv[2]).split('/')[-3:-1]), f=x['f'],
                                             fl=sorted(map(list, x['fl'])),
                                             pos={f"{k[0]}{k[1]}": v for k, v in x['memo']['pos'].items()},
                                             y=ys_(x)), ensure_ascii=False) + '\n')
        b = max(pool, key=lambda x: x['s'])
        FLIP.clear(); FLIP.update(dict.fromkeys(b['fl'], True)); COL_PITCH.clear(); COL_PITCH.update(cp0)
        dry = Canvas(); dry.dry = dry.layout = True
        stats = run(dry, {})
        print(f"layout search: {len(seen)} layouts, {len(pool)} meet the budget, {time.time() - t0:.1f}s", file=sys.stderr)
    if budget and (FLIP or COL_PITCH):
        print(f"page budget {budget}: turned over {sorted(FLIP)}, squeezed {COL_PITCH}, ends in column {max(stats)}", file=sys.stderr)
    capped = set()
    while SRC_PAGES and set(MEMO.get('late', [])) - capped:
        # the first page that let a question, header or passage run on past its source column is tightened one step,
        # until all start in their source columns; a page at KICE's tightest (SQ_MAX) stays so and the next is tried
        pg = min(set(MEMO['late']) - capped)
        k = round((1 - COL_PITCH.get(pg, 1.0)) * PITCH0 / SQ_STEP) + 1
        if k > SQ_MAX:
            capped.add(pg)
            continue
        COL_PITCH[pg] = (PITCH0 - SQ_STEP * k) / PITCH0
        dry = Canvas(); dry.dry = dry.layout = True
        stats = run(dry, {})
    rr = MEMO.get('rule', {})
    if 2 in rr and 4 in rr:
        # KICE (2026_9월~2027_9월, 4 papers) puts both at q4's equal-blank place when that is at or below 610
        # (2026_수능 633.0, 2027_9월 643.2: ours 628.8 / 644.3); a tall q4 (own place above 610) sinks with q2 but
        # the pair stays above q2's own place: KICE 29.2 (2026_9월) and 15.0 (2027_6월) above our q2 place -> their
        # mean, q2's place - 22.1 (was q2's place: +29.2 / +15.0; now -7.1 / +7.1)
        MEMO['p1'] = rr[4] if rr[4] >= 610 else max(rr[4], rr[2] - 22.1)
    # KICE keeps 24pt clear above the closing box in 수학; 국어 sets text as close as 11.7 (2025_6월 p16; 15 papers
    # 2022~2026, work2/closesurvey.py), and its filled last columns end 19.6~30.9 above it
    CLOSE_CLEAR = 24.0 if styles.PROFILE['subject'] == '수학영역' else 11.5
    for _ in range(4):
        # a last right column that runs into the clearance sends its overflow on
        if CLOSING is None or not stats:
            break
        last = max(stats)
        top = Canvas.closing_box(dry, CLOSING or None)
        if last % 2 == 1 and stats[last]['nb'] > top - CLOSE_CLEAR and limits.get(last) != top - CLOSE_CLEAR:
            limits[last] = top - CLOSE_CLEAR
            dry = Canvas(); dry.dry = dry.layout = True
            stats = run(dry, {})
        else:
            break
    if CLOSING is not None and stats:
        # one question filling the last column from its top cannot move: tighten that page only, 1% at a time
        last, pg = max(stats), dry.pages
        top = Canvas.closing_box(dry, CLOSING or None)
        while last % 2 == 1 and stats[last]['nb'] > top - CLOSE_CLEAR and PAGE_PITCH.get(pg, 1.0) > 0.905:
            PAGE_PITCH[pg] = round(PAGE_PITCH.get(pg, 1.0) - 0.01, 2)
            dry = Canvas(); dry.dry = dry.layout = True
            stats = run(dry, {})
            last = max(stats)
        if PAGE_PITCH.get(pg, 1.0) < 1.0:
            print(f'last page {pg} tightened to {PAGE_PITCH[pg]} for the closing box', file=sys.stderr)
    extra = col_extra(stats, dry)
    cv = Canvas(); cv.total = dry.pages
    # KICE's elective part is questions 35~45; a page that holds only those carries the elective's name
    cv.subject = {pg: suffix for pg, qs in pageq.items() if suffix and min(qs) >= 35}
    if styles.PROFILE['subject'] == '수학영역':
        # math electives (23~30): name from argv[3] / ELECTIVE, e.g. '(미적분)'; none given -> no name
        el = ELECTIVE or ''
        cv.subject = {pg: el for pg, qs in pageq.items() if el and qs and min(qs) >= 23}
    st = run(cv, extra)
    finish_report(report, len(cv.doc))
    if CLOSING is not None:
        last = max(st)
        top = cv.closing_box(CLOSING or None)
        nb = st[last].get('nb') or 0
        if last % 2 == 1 and nb > top - 14:
            print(f'WARNING: closing box at {top:.1f} overlaps the last column (last baseline {nb:.1f})')
    if DUMP is not None:
        json.dump(DUMP, open(config.need('DUMP_LINES'), 'w'), ensure_ascii=False)
    if BREAK_PROBE is not None:
        json.dump(BREAK_PROBE, open(config.need('BREAK_PROBE'), 'w'), ensure_ascii=False)
    cv.flush()
    cv.doc.subset_fonts()          # keep only the glyphs used; the full fonts are tens of MB
    cv.doc.save(out, deflate=True, garbage=3)
    return len(cv.doc)


if __name__ == '__main__':
    if len(sys.argv) > 2:
        GOLD = sys.argv[2]
    if len(sys.argv) > 3:
        ELECTIVE = sys.argv[3] if sys.argv[3] != '-' else None
    if len(sys.argv) > 4:
        a, _, b = sys.argv[4].partition('/')
        PAGE0, TOTAL = int(a), (int(b) if b else None)
    try:
        print(build(sys.argv[1]))
    except TypesetError as e:
        if config.get('TYPESET_TRACE'):
            raise
        print(f'ERROR {e}', file=sys.stderr)        # (where, not a traceback; TYPESET_TRACE=1 for one)
        sys.exit(2)
