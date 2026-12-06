"""KICE math page geometry and line-break allowances (pt). typeset, gencheck and the measuring tools read these.
Same number from a different measurement = a different key. New value: add it as a module global and to KEYS and PROV."""

COLS = [(87.9, 405.4), (436.6, 754.1)]      # column left/right edges (measured on 2025 수능 국어, the same in math papers)
TEXT_X = 11.3          # question text starts this far in from the column edge (number hangs left of it)
DISP_X = 40.6          # a displayed formula in a stem starts this far in from the column edge
COL_W = 317.5          # math column width (display indent 40.6 + room 276.9)
DISP_MAX_STEM = 306.2  # a wide display moves left, not past TEXT_X: the real limit in a stem (COL_W - TEXT_X)
DISP_MAX_BOX = 284.8   # the same limit in a condition frame (from 16.0)
DISP_STEM = 276.9      # room of a displayed formula in a stem (COL_W - DISP_X)
DISP_BOX = 268.8       # room inside a condition box
# line-break allowance C (pt a line may be squeezed to keep a break) for generated text (AUTO_BREAK=2), by 학년도;
# KICE's own line files (AUTO_BREAK unset / 1) keep BRK_C_KICE. by_paper(): the year, else the nearest year.
BRK_C_KICE = 2.5
BRK_C_AUTO2 = {2022: 2.5, 2023: 2.5, 2024: 2.5, 2025: 2.5, 2026: 0.5, 2027: 0.0}
# the stem's last word / [n점] kept on its line (AUTO_BREAK=2); otherwise BRK_LAST = BRK_C
BRK_LAST_AUTO2 = {2022: 7.0, 2023: 7.0, 2024: 2.5, 2025: 2.5, 2026: 5.0, 2027: 5.0}

# KICE's blue line '이 문제지에 관한 저작권은 한국교육과정평가원에 있습니다.' under the footer box, on every page of every
# paper 2022~2028 (y2028vis/cright.py: 국어 and 수학, 18 + 18 papers and both 2028 예시 files, 788 pages, all of them).
# Two forms: 2022~2025 Gulim 10pt #0000ff from x 500.01 at baseline 1115.54, Hangul pitch 10.0, space 3.33;
# 2026~2028 GulimChe 10.02pt #0c0cff from 495.48 at 1113.96, pitch 9.79, space 4.87. No 굴림 here: 신명 중고딕
# sized, placed and stroked to KICE's whole-line ink box on page 2 (1200 dpi, y2028vis/crfit.py): Gulim form
# 500.6~768.56 x 1107.44~1116.44, area 532~564 (ours 500.6~768.62 x 1107.38~1116.56, 537); GulimChe form
# 496.76~767.9 x 1106.3~1114.52, area 376~399 (ours the same box, 398). The text-layer origins above are KICE's, not
# ours. x, baseline, size, x scale, Hangul pitch, other pitch, rgb, stroke (em)
# (every year listed: by_paper gives a missing year its nearest, and a tie to the later one)
_CR_GULIM = (499.59, 1114.88, 10.0, 0.957, 10.0, 3.33, (0.0, 0.0, 1.0), 0.009)
COPYRIGHT = {2022: _CR_GULIM, 2023: _CR_GULIM, 2024: _CR_GULIM, 2025: _CR_GULIM,
             2026: (495.78, 1113.06, 9.07, 0.99, 9.818, 4.898, (0.047, 0.047, 1.0), 0.0)}

# 2028학년도 on (provisional, 잠정: one paper, KICE's 2028학년도 예시문항 국어 16 pages / 수학 12 pages, measured from its
# text layer; to be replaced when the first 2028-format 모의평가 is out)
# 수학 one booklet: question -> slot (2 x page + column), 1~30 on 12 pages
MATH_SLOT_2028 = {1: 0, 2: 0, 3: 1, 4: 1, 5: 2, 6: 2, 7: 3, 8: 4, 9: 4, 10: 5, 11: 6, 12: 7, 13: 8, 14: 9, 15: 10,
                  16: 11, 17: 12, 18: 13, 19: 14, 20: 15, 21: 16, 22: 17, 23: 17, 24: 18, 25: 18, 26: 19, 27: 20,
                  28: 21, 29: 22, 30: 23}
KOR_PAGES_2028 = 16    # 국어 page budget: 1~45 in one booklet (2022~2027: common 12 + an elective 4)
COL_NUM_2028 = 167.4   # 국어: baseline of a question opening a column (2022~2027: 168.54~168.66 -> 168.7)
# EXAM_SESSION=예시: the 예시문항 file's own furniture (both subjects the same)
SAMPLE_2028 = dict(
    page_box_dy=1.38,                         # footer box y 1083.48~1105.5 (2027: 1082.1~1104.12)
    page_no=(399.9, 6.0, 1095.12),            # page number: first x, digit pitch, baseline
    page_total=(442.14, 6.12, 1102.32),       # total: end x, digit pitch, baseline
    top_no_base=134.88,                       # top page number baseline (2027: 135.12)
    # top page number face (y2028vis/topfit.py, 600 dpi, digits 0~9 on pp. 2~16): 한양신명조 33pt at x 0.9 stroked 1.0
    # (ink width +0.12, height -0.11, area -4 of ~140); page 1 (two copies) stroked 0.5; ink 1.13 right of the origin
    top_no_face=(0.9, 1.0, 0.5, 1.13, 16.5),  # x scale, stroke, stroke on page 1, x shift, pitch
    series=(420.91, 134.1, 21.0, 18.32, 11.83, 10.47),   # centre, baseline, size, Hangul / digit / space pitch (태고딕)
    period_box=(87.9, 158.46, 187.08, 189.66),           # 교시 stadium (0.54 rule)
    period_x=(98.76, 122.82, 138.6, 157.56), period_base=181.2, period_size=(19.98, 21.0),   # glyphs, digit size
    closing=(10.98, 436.38, 754.2, 443.64, 443.64, 454.55, 18.12, 21.48, 16.56, 9.0, 745.48),
    # size, box x0 x1, '*' x, '◦' x, text x, '*' under top rule, item, wrapped line, to bottom rule, first line end
    # subject title as text in the series line's 태고딕 face (2027: a 신그래픽 picture); glyph origins, baseline, size
    # (KICE p1: 42.45 국어 / 42.41 수학, p2~: 30.32 / 30.29, the same origins in both files; x scale = pitch / size)
    title_first=((340.98, 378.30, 426.30, 463.62), 189.78, 42.45, 37.32),
    title_run=((363.78, 390.45, 424.78, 451.45), 133.86, 30.32, 26.67),
)
# question numbers from 2028학년도 (provisional): KICE sets them in its own GG_Medium at 13.8pt (2022~2027: 한양견명조
# 13.0 / 13.5), filled and outlined. Ours: 한양신명조 (the same 0.5 em digits) filled and stroked 0.4pt, which gives
# KICE's ink (y2028vis/digbox.py, 600 dpi: '1' 5.28 x 10.56 area 18.2 vs 5.40 x 10.44 18.99; '2' 6.00 x 10.80 25.2 vs
# 6.24 x 10.44 25.2; unstroked 12.3 / 16.2); digit pitch 6.87 (two-digit numbers 6.87~6.90, 36 + 21), the '.' after
# it, text from the number's x +18.48 (one digit, 16 of 18 in both files) / +25.44 (two digits, 54 of 57)
NUM_2028 = dict(face='hs', size=13.8, stroke=0.4, pitch=6.87, text=(18.48, 25.44))
# an answer blank in a dialogue from 2028 (provisional; 2028 예시 국어 p2 '학생3 : [가]'): a frame from where the next
# word would start (134.04; '학생4 :' text at 134.22) to 394.92, 12.3 above and 3.36 below the baseline 903.6 (rule
# 0.36), its mark centred in body text (ink 254.7~274.25 in 134.04~394.92); p1 '학 생 : [A]' an underline instead
# (494.64~741.66, 3.24 under the baseline, [A] centred). Right ends against our line ends: 2.0 / 3.9 short.
# 2022~2027 the same frame (8 line-end blanks in 6 papers, y2028vis/blank/kframes.py: '◦논의: [A]' 2022 9월,
# '제목: [A]' 2024 수능, '있다. [A]' 2025 수능, '학생: ㉠' x3 2024 9월, 'Ⓐ' 2023 9월, 'ⓐ' 2026 6월): top 10.84~11.18
# (median 11.1), bottom 2.98~3.36 (3.15), mark centred to 0.05; a bold '**[A]**' in 한양견명조, ㉠ ⓐ in body text
# frame top / bottom from the baseline, left before the pen, right gap of the frame, right gap of the underline, bold mark
BLANK_OLD = (11.1, 3.15, 0.18, 2.0, 3.9, True)
BLANK = {2022: BLANK_OLD, 2023: BLANK_OLD, 2024: BLANK_OLD, 2025: BLANK_OLD, 2026: BLANK_OLD, 2027: BLANK_OLD,
         2028: (12.3, 3.36, 0.18, 2.0, 3.9, False)}
# set headers from 2028 (provisional; 2028 예시 국어, 12 headers, y2028vis/hdr28.py, hdrfit.py): one face (TT83788E8E,
# 태고딕) at 11.52 (2027: 11.21 in three faces); advances Hangul 10.02 (107 of 198; a header that would run past the
# column is squeezed: p1 9.48), digit 6.46, wave 10.34, space 5.70, '[' 3.55, ']' 3.57, '(' ')' 3.55, '.' ',' 3.43;
# Hangul ink 0.92 of 신명 태고딕's width at 11.52 (답 물 오 읽: 0.914~0.933), the same top
HEADER_2028 = dict(size=11.52, hangul=10.02, digit=6.46, sx=0.92, dy=0.016,
                   adv={'[': 3.55, ']': 3.57, '(': 3.55, ')': 3.55, '.': 3.43, ',': 3.43, '～': 10.34, ' ': 5.70})
# math section labels from 2028 (provisional; 2028 예시 수학 p1 '5지선다형', p9 '단답형'): 태고딕 15.0 (2027: #태고딕
# 14.62, '5' 14.47), Hangul pitch 17.16 from col+28.98 ('5' at col+16.62) / col+15.72 ('단'), baseline rule+29.58
# (box top + 16.98 / 17.04); ink 0.93 of 신명 태고딕's width (5 glyphs 0.92~0.95, y2028vis/hdrfit.py), its left edge 0.45
# further left (lsb), the same top; the boxes as 2027
MATH_LABEL_2028 = dict(size=15.0, sx=0.93, dy=0.016, dx=-0.45, base=29.58, pitch=17.16, five=16.62, first=(28.98, 15.72))       # frame top above / bottom below the baseline, frame left before the pen

KEYS = ['COLS', 'TEXT_X', 'DISP_X', 'COL_W', 'DISP_MAX_STEM', 'DISP_MAX_BOX', 'DISP_STEM', 'DISP_BOX',
        'BRK_C_KICE', 'BRK_C_AUTO2', 'BRK_LAST_AUTO2', 'MATH_SLOT_2028', 'KOR_PAGES_2028', 'COL_NUM_2028', 'SAMPLE_2028', 'NUM_2028', 'BLANK', 'HEADER_2028', 'MATH_LABEL_2028', 'COPYRIGHT']
A = 'position audit of 16 papers'
# script: the author's measuring script, not shipped
PROV = {
    'COLS': dict(papers=['2025_수능 국어'], n='16-exam position audit', rule='mode', script=A),
    'TEXT_X': dict(papers=['2026_수능'], n='choice tab stops p1~p20 at column + 11.3 + 61.25k', rule='latest', script=A),
    'DISP_X': dict(papers=['2022~2027 (19 papers)'], n='248 of 259 stem displays 39.8~43', rule='mode',
                   script='display_measure.py'),
    'COL_W': dict(papers=['2022~2027'], n='COLS[0] width', rule='derived (405.4 - 87.9)', script=None),
    'DISP_MAX_STEM': dict(papers=['2022~2027'], n='COL_W - TEXT_X', rule='derived', script=None),
    'DISP_MAX_BOX': dict(papers=['2022~2027'], n='frame room from 16.0', rule='derived', script=None),
    'DISP_STEM': dict(papers=['2022~2027'], n='COL_W - DISP_X', rule='derived', script=None),
    'DISP_BOX': dict(papers=['2022~2027'], n='condition box room', rule='derived', script=None),
    'BRK_C_KICE': dict(papers=['2022~2027'], n='KICE line files: 67 of 499 re-broken lines hand-squeezed', rule='mode',
                       script='autobreak search'),
    'BRK_C_AUTO2': dict(papers=['2027 (latest)', '2026', '2022~2025'],
                        n='2027 0 best; 2026 0.5~0.75 51 of 61; 2022~2025 3.0 284 of 332 (2.5: 281)', rule='latest',
                        script='autobreak search'),
    'BRK_LAST_AUTO2': dict(papers=['2026~2027', '2024~2025', '2022~2023'],
                           n='31 of 31 / 41 of 42 / 29 of 32 last words', rule='latest',
                           script='lastword score.py'),
    'MATH_SLOT_2028': dict(papers=['2028 예시 수학 (provisional)'], n='30 of 30 question numbers', rule='the one paper',
                           script='y2028 furniture survey (furn.py)'),
    'KOR_PAGES_2028': dict(papers=['2028 예시 국어 (provisional)'], n='1 booklet, 45 questions on 16 pages',
                           rule='the one paper', script='y2028 sections.json'),
    'COL_NUM_2028': dict(papers=['2028 예시 국어 (provisional)'], n='13 of 13 column-top questions at 167.4',
                         rule='the one paper', script='kice.measure.kor_compare'),
    'SAMPLE_2028': dict(papers=['2028 예시 국어·수학 (provisional)'], n='every page of both files the same (16 + 12)',
                        rule='the one paper', script='y2028 furniture survey (furn.py)'),
    'COPYRIGHT': dict(papers=['2022~2025 (Gulim)', '2026~2028 (GulimChe)'], n='788 of 788 pages; 2 forms by year',
                      rule='every paper', script='y2028vis cright.py'),
    'NUM_2028': dict(papers=['2028 예시 국어·수학 (provisional)'], n='75 numbers (45 + 30), digit ink of 1~9 at 600 dpi',
                     rule='the one paper', script='y2028vis digbox.py, numtx.py'),
    'BLANK': dict(papers=['2022 9월', '2023 9월', '2024 9월', '2024 수능', '2025 수능', '2026 6월', '2028 예시 국어 (provisional)'],
                  n='8 line-end blanks (2022~2027), 2 (2028)', rule='median (2022~2027); the one paper (2028)',
                  script='y2028vis/blank/kframes.py; PDF drawings and text layer'),
    'HEADER_2028': dict(papers=['2028 예시 국어 (provisional)'], n='12 headers, 198 Hangul advances', rule='the one paper',
                        script='y2028vis hdr28.py, hdrfit.py'),
    'MATH_LABEL_2028': dict(papers=['2028 예시 수학 (provisional)'], n='2 labels (p1, p9)', rule='the one paper',
                            script='text layer; y2028vis hdrfit.py'),
}

# workbook mode: WORKBOOK_COL_W=<pt> makes column 0 that wide (a workbook page keeps its own frame; only the text inside is KICE
# typography) and the derived widths follow. Unset = KICE geometry above, byte-identical.
import os as _os
_WB = _os.environ.get('WORKBOOK_COL_W')
if _WB:
    COLS = [(COLS[0][0], COLS[0][0] + float(_WB)), COLS[1]]
    COL_W = float(_WB)
    DISP_MAX_STEM = COL_W - TEXT_X
    DISP_STEM = COL_W - DISP_X
    DISP_MAX_BOX = COL_W - 32.7
    DISP_BOX = COL_W - 48.7
