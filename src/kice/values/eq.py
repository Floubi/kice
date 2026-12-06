"""KICE formula spacing values that depend on the paper (학년도) or were measured as single numbers (em).
eqtype reads these; the year rules go through kice.values.by_paper (the year, else the nearest year, later on a tie).
The long measurement notes stay next to the code in eq/eqtype.py. New value: add it to KEYS and PROV."""

WIDE_STEP = 0.125                     # wide operator convention: gaps after relations / around + - x widen by 1/8 em
OPS_WIDE = {2022: False, 2023: False, 2024: False, (2025, '6'): False, 2025: True, 2026: True, 2027: True}   # wide from 2025학년도 9월 (EQ_OPS overrides)
NARROW_PAIR = {'E045,2264': 0.2}      # ')' -> '<=' in narrow papers
OVER_WIDE_BEFORE = {2022: False, 2023: False, 2024: False, 2025: False, 2026: False, 2027: True}  # +WIDE_STEP before an overline
OVER_OPEN_VAR = {2022: 0.167, 2023: 0.167, 2024: 0.167, 2025: 0.045, 2026: 0.045, 2027: 0.045}  # '(' before \overline{X}
OVER_LEAD = 0.048                     # a formula opening with an overline starts this much further from the text
OVER_AFTER = {0xE047: 0.257, 0xE04F: 0.265, 0xE048: 0.267, 0xE055: 0.254, 0xE056: 0.254, 0xE046: 0.194, 0xD7: 0.163}
SIGN_AFTER_EQ_NARROW = {2025: False, 2026: True, 2027: False}   # '=' then '-': narrow 0.180 em only in 2026학년도
WIDE_IT_REL = 0.0                     # italic letter before '=' in wide formulas (measured +0.036, not applied)
WIDE_REL_IT = False                   # wide papers keep a relation -> italic letter gap ('=x') narrow (2027: 24 of 68 wide)
# n-th root index size, em of the body (11.04 pt): KICE PDFs, glyph size of the index (mathtune/rootidx2.py):
# 5.52 pt = 0.5 em in 2022_9월, 2024_6월, 2024_수능 (2), 2025_6월, 2025_9월, 2025_수능 (7 indices); 2026 has none;
# 6.0 pt in 2027_6월 (2), 2027_9월, 2027_수능 (2) = 5 of 5 (2027_수능 is outside the measured set) -> 6.0 / 11.04 from
# 2027 (latest paper rule); 2026 keeps 0.5 (no sample)
ROOT_INDEX = {2022: 0.5, 2026: 0.5, 2027: 6.0 / 11.04}
# blank boxes (side padding, top above baseline, bottom below; em) by paper: medians of 3~8 boxes each
BOXED = {2022: (0.552, 0.992, 0.273), 2024: (0.824, 0.949, 0.231), 2026: (0.508, 0.948, 0.231),
         (2027, '6'): (0.953, 1.055, 0.340), 2027: (0.570, 1.058, 0.336)}

KEYS = ['WIDE_STEP', 'OPS_WIDE', 'NARROW_PAIR', 'OVER_WIDE_BEFORE', 'OVER_OPEN_VAR', 'OVER_LEAD', 'OVER_AFTER',
        'SIGN_AFTER_EQ_NARROW', 'WIDE_IT_REL', 'WIDE_REL_IT', 'BOXED', 'ROOT_INDEX']
# script: the author's measuring script, not shipped
PROV = {
    'WIDE_STEP': dict(papers=['2025_9월~2027_9월'], n="measured formulas: 'p+' step 0.614 -> 0.739 em, '=2' 0.181 -> 0.304", rule='mode', script='widecls.py'),
    'OPS_WIDE': dict(papers=['2027_9월', '2027_6월', '2026', '2025_9월', '2025_6월'], n='share of wide formulas 45~60 % from 2025_9월, majority in 2027; 2025_6월 narrow: operator gaps (rel->digit/open/cap/fn, digit/it->bin) 57 of 57 narrow (mathtune/pairs2.py)', rule='latest; a paper before the change keeps narrow', script='wideper.py'),
    'NARROW_PAIR': dict(papers=['2023_수능', '2023_6월', '2022_수능'], n='2+2+1 steps', rule='mode', script='pairdiff.py'),
    'OVER_WIDE_BEFORE': dict(papers=['2027'], n='rel 7 of 7 (+1.32~1.39 pt); 2022~2026 rel 47 / bin 29 all 0', rule='latest', script='overgap.py'),
    'OVER_OPEN_VAR': dict(papers=['2025_9월', '2024_9월', '2022_9월'], n='2 (latest) / 1 / 2', rule='latest', script='overgap.py'),
    'OVER_LEAD': dict(papers=['2022~2027 9월'], n='7 of 10 lines -0.53 / -0.54 pt', rule='mode', script='fracedge2.py'),
    'OVER_AFTER': dict(papers=['2022~2027'], n='measured formulas: overline then glyph, median per glyph', rule='median', script='overgap.py'),
    'SIGN_AFTER_EQ_NARROW': dict(papers=['2027', '2026'], n='2027 wide 12 of 12; 2026 narrow 8 of 8', rule='latest', script='signgap.py (numbers in eq/eqtype.py notes)'),
    'WIDE_IT_REL': dict(papers=['2025_9월~2027'], n='45 pairs +0.036 em, not applied (eqaudit 69.0 -> 68.5 %)', rule='not applied', script='relgap.py'),
    'WIDE_REL_IT': dict(papers=['2027_9월', '2027_6월', '2026', '2025_9월'], n="measured formulas: rel->it pairs wide: 2027_9월 5/21, 2027_6월 19/47, 2026 25/78, 2025_9월 13/28 (rel->digit 2027 61/102, it->bin 34/49 stay wide)", rule='latest', script='cls.py'),
    'ROOT_INDEX': dict(papers=['2027_수능', '2027_9월', '2027_6월', '2025', '2024', '2022_9월'], n='2027: 5 of 5 at 6.0 pt; 2022~2025: 7 of 7 at 5.52 pt', rule='latest', script='rootidx2.py'),
    'BOXED': dict(papers=['2027_9월', '2027_6월', '2026', '2024', '2022'], n='32 boxes, 7 papers, 3~8 each', rule='median per paper', script='kice.convert.losscheck.blank_boxes'),
}
