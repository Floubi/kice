"""All environment variables the engine reads, listed in one place. Modules read them through get(), which returns
the same value as os.environ.get but rejects names that are not listed here, so a typo raises an error instead of
quietly falling back to the default. `kice env` prints the list with the current values. Module-level constants in
typeset, eqtype and styles read the environment once, at import."""
import os
from dataclasses import dataclass, field

# name: (group, meaning). Defaults live next to the reading code, not here (one source for each default).
VARS = {
    'KICE_FONT_DIR': ('paths', 'folder with the fonts you supply (FONTS.md); default ~/.local/share/kice/fonts'),
    'KICE_CACHE': ('paths', 'glyph outline cache and figure failure log; default ~/.cache/kice'),
    'KICE_CORPUS': ('paths', 'optional measuring workspace: kicepdf/, all14/, papers.txt, gold3_formulas.jsonl'),
    'STYLE': ('typeset', 'house style: kice-math (default) | kice-kor | kice-eng (styles.py; kice-eng is set by kice.layout.eng)'),
    'EXAM_YEAR': ('typeset', '학년도; picks the year rules in typeset/eqtype (default 2027)'),
    'EXAM_SESSION': ('typeset', '6월 | 9월 | 수능 | 예시 (the 2028 예시문항 file furniture, provisional)'),
    'EXAM_NO': ('typeset', 'series number shown in the header line; also picks boxed-blank geometry'),
    'AUTO_BREAK': ('typeset', '0 = keep the line breaks in the file, 1 = re-break, 2 = break each paragraph automatically (for your own questions; 국어: a paragraph on one source line, "a/b|" giving the next lines\' indent b; 영어: each paragraph up to its ¶, and the choices set in rows)'),
    'KOR_BRK_S': ('typeset', '국어 AUTO_BREAK: pt a line may run over per word space (default 0, the measured best)'),
    'KOR_SQ_S': ('typeset', '국어 AUTO_BREAK: per-space allowance (pt) for a paragraph squeezed to save a line (default 0 = off; 0.25 measured)'),
    'KOR_SQ_F': ('typeset', '국어 AUTO_BREAK: a paragraph is squeezed when its last line fills less than this share of its room (default 0.2)'),
    'KOR_PULL': ('typeset', '국어 AUTO_BREAK: "A,C": the straddling word is pulled back when it overflows by at most A + C pt per syllable (default -6,3.75; off = never)'),
    'PITCH_SCALE': ('typeset', 'line pitch factor to fit a page budget'),
    'PAGE_PITCH': ('typeset', 'per-page pitch, "3:18.5,4:18.7"'),
    'SRC_PAGES': ('typeset', '국어: 0 = ignore the line files\' source places (PAGE:/COL:, HPAGE:/HCOL:, <<COLBREAK>>; default 1: start questions, set headers and passage parts in those columns, squeezing a page that overflows)'),
    'KOR_BUDGET': ('typeset', "국어 with SRC_PAGES=0: 0 = no page budget (default 1: common 12 pages, an elective 4, decisions turned over until the section ends in its last column)"),
    'KOR_SEARCH': ('typeset', "국어 page budget: 0 = keep the greedy turns; default 1 = beam search over decision sets, scored (KOR_SEARCH note in typeset)"),
    'KOR_SEARCH_W': ('typeset', "국어 layout search: a JSON file of feature weights replacing the built-in ones (experiments)"),
    'KOR_SEARCH_DUMP': ('typeset', "국어 layout search: append every layout it tried (features, places) to this JSON-lines file (fitting)"),
    'KOR_SEARCH_BEAM': ('typeset', "국어 layout search: 'beam,depth' (default '10,4'; search <= 6.9s per section on 2022~2026, work2/r8/timing104.txt)"),
    'KOR_QSQ': ('typeset', "국어 rules-only: keep a question that runs past the foot by up to this many pt and squeeze its column (default 18, 0 = off; Q_SQUEEZE note in typeset)"),
    'KOR_SQ_PRUNE': ('typeset', "국어 page budget: 0 = keep every greedy squeeze; default 1 = take back the squeezes the budget does not need (SQ_PRUNE note in typeset)"),
    'KOR_BUDGET_PICK': ('typeset', "국어 page budget: which decision to turn over first, 'margin' (nearest its rule, default) or 'first'"),
    'SERIES_LINE': ('typeset', 'header series line (default from the style profile)'),
    'WORKBOOK_COL_W': ('typeset', 'workbook mode: one wide column of this width in pt (values/page.py); unset = KICE two-column page'),
    'SUBJECT_TITLE': ('typeset', 'title glyphs (default from the style profile)'),
    'COPYRIGHT': ('typeset', "KICE's blue copyright line under the footer box: 0 = off (default; practice papers are not KICE's and must not claim its ownership), 1 = draw it, only when reproducing a KICE paper"),
    'CLOSING': ('typeset', "closing notice box: '' = last-page notice, '화법과 작문' = notice naming the next elective, unset = none"),
    'P1_ALIGN': ('typeset', "first-page alignment rule (compare_all sets '1' from 2026 9월)"),
    'FRAC_NUM_AL': ('typeset', 'fraction numerator alignment (default 0.04)'),
    'BRK_C': ('typeset', 'line-break allowance (default by year, values.page)'),
    'BRK_B': ('typeset', 'per glyph-pair break allowance (0 off, measuring only)'),
    'BRK_LAST': ('typeset', "allowance for keeping the question's last word / [n점] on the line (default by year)"),
    'EQ_OPS': ('eq', "'narrow' forces the pre-2025 operator spacing"),
    'REPORT': ('output', 'file.json: per-question fit report'),
    'REPORT_ROWS': ('output', '영어 (kice.layout.eng): 1 = REPORT also lists every row (question, kind, page, column, baseline)'),
    'DUMP_LINES': ('output', 'file.json: every typeset line and figure'),
    'BREAK_PROBE': ('output', 'file.json: fit measurements for every line'),
    'TYPESET_TRACE': ('output', 'traceback on engine errors'),
    'CHECK_PREFIX': ('output', 'test hook: check that running sums equal direct measurements'),
    'KDKICE_NAMES': ('figure', 'testing: final positions of point names (json)'),
    'KDKICE_JOBS': ('figure', 'debugging: where each label is drawn'),
    'KDKICE_LABELS': ('figure', 'testing: final label ink boxes (json)'),
    'KDKICE_GEOM': ('figure', 'debugging: restyled geometry before labels (svg)'),
    'KDKICE_FIELD': ('figure', 'debugging: obstacle field image'),
    'KTR_OLD': ('convert', '1 = 2010-2021 paper support in kice2tr/kiceeq/losscheck'),
    'KTR_SECTIONS': ('convert', 'section page ranges for old papers'),
    'KTR_TRACE': ('convert', 'TRACE.json: which PDF glyphs each line came from (losscheck input)'),
    'MTAB_DEBUG': ('convert', 'debug print of math tables'),
    'ALLDIR': ('measure', 'line-file set to measure (all14)'),
    'EQGOLD': ('measure', 'eqaudit gold formulas jsonl (gold3)'),
    'EQCAPS': ('measure', 'eqaudit: 0 = lay formulas out without their question\'s capital roles (line files)'),
    'KORDIR': ('measure', '국어 line-file set to measure with `kice measure kor` (kor2tr output; default kor)'),
    'ENGDIR': ('measure', '영어 line-file set to measure with `kice measure eng` (eng2tr output folders <paper>/trace.json + common/tr; default eng)'),
    'KOR_AUTO_BREAK': ('measure', "kor_compare: AUTO_BREAK for the papers it sets (KORDIR line files with one paragraph per line; unset = off)"),
    'KICE_NO_TYPESET': ('measure', '1 = kor_compare reuses the PDFs and reports of an earlier run with the same TAG'),
}


def get(name, default=None):
    if name not in VARS:
        raise KeyError(f'kice.config: unknown switch {name!r} (add it to VARS)')
    return os.environ.get(name, default)


def need(name):
    """os.environ[name] for a listed switch (KeyError if unset, as before)"""
    get(name)
    return os.environ[name]


@dataclass(frozen=True)
class Config:
    values: dict = field(default_factory=dict)      # only the switches that are set

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        return cls({k: env[k] for k in VARS if k in env})

    def to_env(self, base=None):
        return dict(os.environ if base is None else base, **self.values)

    def describe(self):
        return '\n'.join(f'{g:8s} {k:18s} {self.values.get(k, "-"):14s} {m}' for k, (g, m) in VARS.items())


def current():
    return Config.from_env()
