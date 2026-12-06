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
    series=(420.91, 134.1, 21.0, 18.32, 11.83, 10.47),   # centre, baseline, size, Hangul / digit / space pitch (태고딕)
    period_box=(87.9, 158.46, 187.08, 189.66),           # 교시 stadium (0.54 rule)
    period_x=(98.76, 122.82, 138.6, 157.56), period_base=181.2, period_size=(19.98, 21.0),   # glyphs, digit size
    closing=(10.98, 436.38, 754.2, 443.64, 443.64, 454.55, 18.12, 21.48, 16.56, 9.0, 745.48),
    # size, box x0 x1, '*' x, '◦' x, text x, '*' under top rule, item, wrapped line, to bottom rule, first line end
    copyright=(495.48, 1113.96, 10.02, 9.79, 4.87, (0.047, 0.047, 1.0)),   # x, baseline, size, Hangul / other pitch, rgb
)

KEYS = ['COLS', 'TEXT_X', 'DISP_X', 'COL_W', 'DISP_MAX_STEM', 'DISP_MAX_BOX', 'DISP_STEM', 'DISP_BOX',
        'BRK_C_KICE', 'BRK_C_AUTO2', 'BRK_LAST_AUTO2', 'MATH_SLOT_2028', 'KOR_PAGES_2028', 'COL_NUM_2028', 'SAMPLE_2028']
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
