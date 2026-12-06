"""House styles: KICE (평가원) 국어, 수학 and 영어 (kice-eng: kice.layout.eng). Select with STYLE=<id> (default kice-math)."""
import os
from kice import config   # every environment switch is listed in kice/config.py

# '수학영역' glyphs sit on the 국어 title places; their ink lands this far right of KICE's (2026 수능 수학, 600 dpi):
# running head p2/p3 and the page-1 title picture, per glyph 수 학 영 역 (pt)
MATH_TITLE = dict(title_dx_run=(2.64, 1.44, 1.20, 0.84), title_dx_first=(2.28, 0.96, 1.20, 1.20))
PROFILES = {
    'kice-kor': dict(publisher='kice', subject='국어영역', series_line='{year}학년도 대학수학능력시험 문제지',
                     cover='kice', period='제1교시'),
    'kice-math': dict(publisher='kice', subject='수학영역', series_line='{year}학년도 대학수학능력시험 문제지',
                      cover='kice', period='제2교시', **MATH_TITLE),
    'kice-eng': dict(publisher='kice', subject='영어영역', series_line='{year}학년도 대학수학능력시험 문제지',
                     cover='kice', period='제3교시'),
}
STYLE_ID = config.get('STYLE', 'kice-math')
if STYLE_ID not in PROFILES:
    raise SystemExit('unknown STYLE %r; choose from %s' % (STYLE_ID, ', '.join(PROFILES)))
PROFILE = PROFILES[STYLE_ID]
YEAR = config.get('EXAM_YEAR', '2027')
NO = (' ' + config.need('EXAM_NO') + '회') if config.get('EXAM_NO') else ''
