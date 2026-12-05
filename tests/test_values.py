"""The values table (kice.values): every key has provenance; the year tables give the documented per-year values
for every 학년도 1990..2040 (by_paper: the year, else the nearest year, later on a tie); the engine modules point at
the same objects. Prints 'all passed'."""
import os, sys
import kicetest  # noqa: F401  (src/ on sys.path)
import kice.values as V
from kice.values import page, eq, figure
fails = []
check = lambda name, ok: (print(('ok   ' if ok else 'FAIL ') + name), ok or fails.append(name))
check('every key has provenance (papers, rule)', V.missing_provenance() == [])
Y = range(1990, 2041)
check('BRK_C AUTO_BREAK=2 = old rule', all(V.by_paper(page.BRK_C_AUTO2, y) == (2.5 if y <= 2025 else 0.5 if y == 2026 else 0.0) for y in Y))
check('BRK_LAST AUTO_BREAK=2 = old rule', all(V.by_paper(page.BRK_LAST_AUTO2, y) == (5.0 if y >= 2026 else 2.5 if y >= 2024 else 7.0) for y in Y))
check('OPS_WIDE = year >= 2025', all(V.by_paper(eq.OPS_WIDE, y) == (y >= 2025) for y in Y))
check('OVER_WIDE_BEFORE = year >= 2027', all(V.by_paper(eq.OVER_WIDE_BEFORE, y) == (y >= 2027) for y in Y))
check('OVER_OPEN_VAR = 0.167 to 2024, 0.045 after', all(V.by_paper(eq.OVER_OPEN_VAR, y) == (0.167 if y <= 2024 else 0.045) for y in Y))
check('SIGN_AFTER_EQ_NARROW = year == 2026', all(V.by_paper(eq.SIGN_AFTER_EQ_NARROW, y) == (y == 2026) for y in Y))
old = lambda y, n: (eq.BOXED.get((y, n)) or eq.BOXED.get(y) or eq.BOXED[min((k for k in eq.BOXED if isinstance(k, int)), key=lambda k: (abs(k - y), -k))])
check('BOXED by paper = old lookup', all(V.by_paper(eq.BOXED, y, n) == old(y, n) for y in Y for n in ('', '6', '9')))
from kice.figure import mathfig
check('mathfig.STYLE is values.figure.STYLE', mathfig.STYLE is figure.STYLE)
print('all passed' if not fails else f'{len(fails)} FAILED')
sys.exit(1 if fails else 0)
