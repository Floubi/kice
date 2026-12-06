"""The KICE measured-values table: figure.py (mathfig STYLE), page.py (column / display geometry, break allowances),
eng.py (영어 page geometry and spacing), eq.py (formula spacing by 학년도). Each module has the values (plain Python, the engine modules point at the same
objects) and PROV: for every key the papers it was measured on (latest first), n, the rule and the measuring script.
Selection rules: reference values only from 2022학년도 on; where papers differ, the latest paper first, else
the most frequent value. tests/test_values.py fails if a key has no provenance."""


def by_paper(table, year, session=None):
    """value for a paper from a table keyed by year or (year, session): the paper itself, else its year, else the
    nearest year with a value (a tie goes to the later year, i.e. the latest paper first)"""
    if (year, session) in table:
        return table[(year, session)]
    if year in table:
        return table[year]
    return table[min((y for y in table if isinstance(y, int)), key=lambda y: (abs(y - year), -y))]


def missing_provenance():
    from kice.values import figure, page, eq, eng
    out = []
    for m in (figure, page, eq, eng):
        keys = set(m.STYLE) if m is figure else set(m.KEYS)
        out += [f'{m.__name__}:{k}' for k in sorted(keys - set(m.PROV))]
        out += [f'{m.__name__}:{k} (no papers/rule)' for k, p in m.PROV.items() if 'rule' not in p or 'papers' not in p]
    return out
