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

KEYS = ['COLS', 'TEXT_X', 'DISP_X', 'COL_W', 'DISP_MAX_STEM', 'DISP_MAX_BOX', 'DISP_STEM', 'DISP_BOX',
        'BRK_C_KICE', 'BRK_C_AUTO2', 'BRK_LAST_AUTO2']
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
