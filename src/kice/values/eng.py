"""KICE 영어 page geometry and vertical rhythm (pt), measured on the 2022~2025 papers (12 papers, pages 1~8 of the
홀수형). kice.layout.eng reads these. Same rules as the other value modules: a module global per value, listed in
KEYS, with its provenance in PROV. Baselines are y down from the page top; gaps are baseline to baseline (a picture:
its top or bottom edge) unless noted."""

COLS = [(87.9, 405.4), (436.6, 754.1)]       # column edges (the same as 국어 and 수학)
TEXT_X = 11.24        # English text, stems and choice marks start this far in from the column edge
IND = 10.32           # one indent unit of the line files (ind 1 = a paragraph's first-line indent)
NUM_TEXT = {1: 18.84, 2: 25.64}   # text after a question number 'n.' (one or two digits) starts here
HDR2_X = 10.0         # a set header's second line
BOX_X = (11.1, 317.6)              # a passage frame's left and right edges
BOX_IN, BOX_IN_R = 8.56, 8.6       # text inset in a frame, left (from TEXT_X + box) and right
BOX_PAD_TOP, BOX_PAD_BOT = 15.46, 7.38   # frame top above its first baseline, bottom below its last one
BOX_RULE = 0.36
FRAME_X = (8.5, 308.9)             # the [41~42] and [43~45] passages (framed, no <<BOX>> in the files): text left and right
NOTICE_X = (0.0, 317.45)           # the listening notice frames span the column
NOTICE_TEXT = 7.08                 # notice text starts this far in from the frame (ind adds IND units)
NOTICE_PAD_TOP, NOTICE_PAD_BOT = 18.74, 8.92
CHOICE_STOPS = {5: [0.0, 61.25, 122.5, 183.7, 244.9], 3: [0.0, 102.1, 204.1], 2: [0.0, 159.0]}
CHOICE_STOPS_AFTER3 = [0.0, 102.1]  # the second row of a three-and-two choice block
CHOICE_GAP = 16.32                  # choice mark to its text
UNDER_DY, UNDER_W = 3.32, 0.48      # underline depth below the baseline, rule width
BLANK_DY = 1.94                     # an answer blank's rule depth below the baseline
TAB = 20.0
ROW_LINE = 14.8                     # a table cell's further lines
ROW_TOP, ROW_BOT = 12.0, 6.0        # a table's top rule above its first baseline, bottom rule below its last

SIZE = dict(en=12.18, foot=11.04, label=11.52, ko=10.93, foot_ko=9.88, num=12.82, hdr=11.22, hdr_digit=11.22,
            notice=10.8, arial=11.08)
HAN_ADV = 10.56                     # Hangul advance at SIZE['ko'] (신명 중명조 10.93)
SPACE_KO = 5.28
SPACE_EN = 3.045                    # Times space 0.25 em at 12.18
SPACE_FOOT = 2.76

# line breaking (AUTO_BREAK=2, kice.layout.engbreak)
BRK_EN_ALLOW = 0.75                 # an English line may hold words this much (pt) over its room
BRK_KO_SHRINK = 2.3                 # a Korean line: each word space may shrink this much (pt) to hold a word
BRK_SPACE_EN = 3.03                 # an English word space at its natural width (last lines of paragraphs)
BRK_PULL_A = -8.0                   # pull the next line's first unit back when it overflows at most A + C pt per glyph
BRK_PULL_C = 1.4                    #   of that unit (KICE's hand squeeze: longer words are pulled from further)
BRK_TRACK = -0.01                   # KICE's letter tracking on an unsqueezed line, per glyph but the word's last
BRK_CHAR = {'r －': 3.117, 'lr [': -0.276, 'lr 3': -0.81, 'lb e': -0.151, 'lb o': -0.33, 'lb t': -0.406,
            'lb r': -0.361, 'r ―': 2.756, 'lr …': -1.26, 'lr ～': 4.77, 'lb a': -0.69, 'lb n': -0.569, 'lb d': -0.414,
            'r ④': 2.967, 'li f': 0.806}    # 'font char': the advance KICE gives it over ours (the word's last glyph not)
BRK_PAIR = {'lr 30': 0.78, 'lr 35': 0.78, 'lr mu': -0.104, 'lr my': -0.104, 'lr mb': -0.104, 'lr mp': -0.104,
            'lr mo': -0.104, 'lr ml': -0.104, 'lr rr': 0.574, 'lr ry': 0.574, 'lr rt': 0.574, 'lr rm': 0.564,
            'lr rn': 0.574, 'lr fi': 0.574, 'lr ft': 0.574, 'lr fl': 0.574, 'lr s―': 2.46, 'r ―t': 0.18,
            'lr s?': -0.11, 'lr …c': 1.44}  # 'font ab': KICE's space between a and b over ours and the kern pair
CHOICE_ROWS = (26.4, 76.0, 141.0)   # widest choice (natural, pt) up to: five in a row / 3+2 / 2+2+1; wider: one a line
CHOICE_ROWS_MIN = {31: 2}           # question 31's words go no more than two to a row (13 of 13 rowed blocks 2+2+1)
CHOICE_WRAP = 405.0                 # a choice runs over two lines only past this natural width (KICE squeezes up to 404.3)

# vertical rhythm
PITCH = 17.25          # KICE's English line pitch; columns are squeezed in steps of PITCH / 30
P_DEFAULT = {31: 16.675, 32: 16.675, 33: 16.675, 34: 16.675}   # a question's own default pitch (else PITCH)
G_MIN = 29.0           # the least shared space before a question; a column under it is squeezed one step
STEP_MAX = 8
STEP_RULES = 6         # rules-only: a column split that needs more steps than this is not taken
TABLE_RULE = 0.72      # a table's top, heading-bottom and bottom rules (0.84 in 2022 6월·9월, 2023 6월); rows and columns BOX_RULE
TABLE_FILL = 0.898     # grey of the heading row
SAME = dict(en=17.25, choice=17.25, stem=17.25, foot=16.45, notice=19.2, row=17.6)   # line to line of one kind (at PITCH)
GAP = {                # first baseline after the previous row at the default pitch, by (previous kind / markers between / next kind)
    'num//stem': 17.9, 'en//foot': 23.03, 'num//en': 23.93, 'en//choice': 23.13, 'stem//choice': 22.9,
    'num//choice': 24.2, 'foot//choice': 23.59, 'stem//en': 22.8, 'num/boxtop/en': 28.03, 'en//lpara': 23.13,
    'label//en': 22.59, 'en/boxend/en': 29.14, 'img//choice': 19.55, 'num//img': 13.64, 'hdr//num': 25.4,
    'hdr//hdr2': 17.15, 'hdr2//num': 24.02, 'en/boxend/lpara': 28.92, 'en//label': 29.41, 'stem//img': 11.96,
    'en/tabletop/row': 19.25, 'notice//num': 43.6, 'stem/boxtop/en': 30.23, 'en/boxtop/en': 23.64, 'hdr//en': 29.7,
    'hdr//label': 23.55, 'choice//en': 17.15, 'foot/boxend/en': 23.36, 'en//ko': 17.15, 'ko//foot': 22.32,
    'img//en': 20.96, 'num/boxtop/img': 18.46, 'img/boxend/en': 26.07, 'row/tableend/en': 21.64,
    'choice//foot': 24.53,
}
GAP_DEFAULT = 22.0
VIA = {'boxtop': 5.0, 'boxend': 6.0, 'tabletop': 2.0, 'tableend': 4.0}
# the shared space before a start, over the column's common one, by (previous kind, next kind)
FLEX_EXTRA = {'en/num': 2.65, 'img/num': 3.16, 'row/num': 3.25, 'choice/notice': 4.15, 'foot/num': -3.1}
TOP = {'num': 170.5, 'hdr': 170.5, 'label': 169.9, 'en': 169.9}   # a column's first baseline, by the first row's kind
TOP1 = {'notice': 248.3, 'num': 239.9}                           # page 1 (under the title block)
FOOT = 1064.5          # a full column's last baseline
FOOT_LAST = 977.65     # page 8 right column, above the closing box
TAIL = {'foot': 1.1, 'en': 8.35, 'notice': 6.2}                 # the last row's baseline sits this much higher
PAGE_OF_Q = {**{q: 0 for q in range(1, 13)}, **{q: 1 for q in range(13, 21)}, **{q: 2 for q in range(21, 25)},
             **{q: 3 for q in range(25, 29)}, **{q: 4 for q in range(29, 33)}, **{q: 5 for q in range(33, 37)},
             **{q: 6 for q in range(37, 41)}, **{q: 7 for q in range(41, 46)}}

KEYS = ['COLS', 'TEXT_X', 'IND', 'NUM_TEXT', 'HDR2_X', 'FRAME_X', 'BOX_X', 'BOX_IN', 'BOX_IN_R', 'BOX_PAD_TOP', 'BOX_PAD_BOT',
        'BOX_RULE', 'NOTICE_X', 'NOTICE_TEXT', 'NOTICE_PAD_TOP', 'NOTICE_PAD_BOT', 'CHOICE_STOPS',
        'CHOICE_STOPS_AFTER3', 'CHOICE_GAP', 'UNDER_DY', 'UNDER_W', 'BLANK_DY', 'TAB', 'ROW_LINE', 'ROW_TOP',
        'ROW_BOT', 'SIZE', 'HAN_ADV', 'SPACE_KO', 'SPACE_EN', 'SPACE_FOOT', 'PITCH', 'P_DEFAULT', 'G_MIN',
        'STEP_MAX', 'STEP_RULES', 'TABLE_RULE', 'TABLE_FILL', 'SAME', 'GAP', 'GAP_DEFAULT', 'VIA', 'FLEX_EXTRA', 'TOP', 'TOP1', 'FOOT',
        'FOOT_LAST', 'TAIL', 'PAGE_OF_Q', 'BRK_EN_ALLOW', 'BRK_KO_SHRINK', 'BRK_PULL_A', 'BRK_PULL_C', 'BRK_SPACE_EN', 'BRK_TRACK', 'BRK_CHAR',
        'BRK_PAIR', 'CHOICE_ROWS', 'CHOICE_ROWS_MIN', 'CHOICE_WRAP']
P12 = ['2022~2025 (12 papers, 6월 9월 수능)']
TR = 'eng2tr traces (positions of every line of the line files)'
PROV = {
    'COLS': dict(papers=P12, n='every page', rule='the same in all', script='survey.py'),
    'TEXT_X': dict(papers=P12, n='466 stem lines 11.24, 1852 choice marks 11.25', rule='median', script='geom.py on ' + TR),
    'IND': dict(papers=P12, n='line files: indent unit of kor2tr', rule='kor2tr HAN unit', script='kor2tr'),
    'NUM_TEXT': dict(papers=P12, n='108 one-digit / 384 two-digit number lines', rule='median', script='geom.py'),
    'HDR2_X': dict(papers=P12, n='24 two-line set headers', rule='median', script='misc.py (PDF text layer)'),
    'BOX_X': dict(papers=['2025 수능'], n='frames on pp. 6~7 (x 99.0~405.5)', rule='the paper', script='PDF drawings'),
    'BOX_IN': dict(papers=['2025 수능'], n='frame text at 19.8 from the column', rule='the paper', script='PDF text layer'),
    'BOX_IN_R': dict(papers=['2025 수능'], n='justified frame lines end at 309.0', rule='the paper', script='PDF text layer'),
    'BOX_PAD_TOP': dict(papers=['2025 수능'], n='5 frame tops 15.42~15.48 above the first baseline', rule='median', script='PDF drawings'),
    'BOX_PAD_BOT': dict(papers=['2025 수능'], n='6 frame bottoms 7.37~7.40', rule='median', script='PDF drawings'),
    'BOX_RULE': dict(papers=P12, n='914 frame sides', rule='mode (913 of 914)', script='frames.py'),
    'NOTICE_X': dict(papers=P12, n='24 notice frames', rule='mode', script='frames.py'),
    'NOTICE_TEXT': dict(papers=P12, n='24 notice frames: 7.08 (12) / 8.51 (10)', rule='mode', script='frames.py'),
    'NOTICE_PAD_TOP': dict(papers=P12, n='23 of 24 frames 18.74', rule='mode', script='frames.py'),
    'NOTICE_PAD_BOT': dict(papers=P12, n='24 frames 8.92~10.3', rule='mode', script='frames.py'),
    'CHOICE_STOPS': dict(papers=P12, n='five in a row 36 lines, three 24, two 142', rule='mode', script='geom.py'),
    'CHOICE_STOPS_AFTER3': dict(papers=P12, n='24 second rows of three-and-two blocks', rule='mode', script='geom.py'),
    'CHOICE_GAP': dict(papers=P12, n='1852 choice lines', rule='median', script='geom.py'),
    'UNDER_DY': dict(papers=P12, n='320 underlines (0.48)', rule='median', script='misc.py'),
    'UNDER_W': dict(papers=P12, n='2780 of 3697 short rules', rule='mode', script='geom.py'),
    'BLANK_DY': dict(papers=P12, n='2395 rules with no glyph over them', rule='median', script='misc.py'),
    'TAB': dict(papers=[], n='not measured (no tab in English line files so far)', rule='placeholder', script=None),
    'ROW_LINE': dict(papers=P12, n='row//row 73 table rows', rule='median of KICE rows (one-line rows 17.6)', script='learn.py'),
    'ROW_TOP': dict(papers=[], n='not measured yet', rule='placeholder', script=None),
    'ROW_BOT': dict(papers=[], n='not measured yet', rule='placeholder', script=None),
    'SIZE': dict(papers=P12, n='font sizes of the text layer, every line', rule='mode', script='survey.py'),
    'HAN_ADV': dict(papers=P12, n='10634 Hangul pairs at 10.93', rule='mode', script='PDF text layer'),
    'SPACE_KO': dict(papers=P12, n='3815 spaces at 10.93', rule='mode', script='PDF text layer'),
    'SPACE_EN': dict(papers=[], n='Times New Roman space advance 0.25 em', rule='font metric', script=None),
    'SPACE_FOOT': dict(papers=[], n='0.25 em at 11.04', rule='font metric', script=None),
    'PITCH': dict(papers=P12, n='en//en 4158 pairs, 17.22/17.28 alternating', rule='median', script='learn.py'),
    'P_DEFAULT': dict(papers=P12, n='questions 31~34 at 17.25 x 29/30 in 10~11 of 12 papers', rule='mode', script='learn.py'),
    'G_MIN': dict(papers=P12, n='squeezed columns: choice -> start p10 29.9', rule='p10 (tuned)', script='learn.py'),
    'STEP_MAX': dict(papers=P12, n='deepest squeeze 13.6 = 17.25 x (1 - 6.3/30)', rule='bound', script='learn.py'),
    'STEP_RULES': dict(papers=P12, n='as STEP_MAX', rule='bound', script='learn.py'),
    'TABLE_RULE': dict(papers=P12, n='listening table (10), 12 tune papers: 0.72 in 9, 0.84 in 3 (2022 6월·9월, 2023 6월)', rule='latest papers / most frequent', script='tables.py'),
    'TABLE_FILL': dict(papers=P12, n='heading row cells of the listening table, 12 of 12 tune papers', rule='every paper', script='tables.py'),
    'SAME': dict(papers=P12, n='en 4158, choice 1394, stem 250 (17.22/17.28 alternating: their mean), foot 13, notice 36, row 73', rule='median', script='learn.py'),
    'GAP': dict(papers=P12, n='transition counts in learn.py output (n >= 1 each)', rule='median of gap x 17.25 / column pitch', script='learn.py (NORMALISED GAPS)'),
    'GAP_DEFAULT': dict(papers=P12, n='median of all gaps that are not line to line', rule='median', script='learn.py'),
    'VIA': dict(papers=[], n='fallback for a transition never seen', rule='placeholder', script=None),
    'FLEX_EXTRA': dict(papers=P12, n='columns with 3+ starts: en/num 16, img/num 12, row/num 12, choice/notice 12, foot/num 8', rule='median of (gap - column median)', script='learn.py'),
    'TOP': dict(papers=P12, n='132 column-top numbers 170.5, 24 headers 170.5, 11 labels 169.9', rule='median', script='learn.py'),
    'TOP1': dict(papers=P12, n='12 page-1 notices 248.3, 12 page-1 right columns 239.9', rule='median', script='learn.py'),
    'FOOT': dict(papers=P12, n='133 columns ending on a choice', rule='median', script='learn.py'),
    'FOOT_LAST': dict(papers=P12, n='12 page-8 right columns', rule='median', script='learn.py'),
    'TAIL': dict(papers=P12, n='columns ending on a footnote 21, English 14, notice 12', rule='FOOT - median', script='learn.py'),
    'FRAME_X': dict(papers=P12, n='set passage lines starting 8.5 (543) / 8.4 (403) from the column; justified ends 308.9', rule='mode', script='ebreak-20261206/work/ana2.py, ana3.py'),
    'BRK_EN_ALLOW': dict(papers=P12, n='passage and frame paragraphs: free-run lines 1734 (0 pt) -> 1791 of 3447; check 2026~2027 717 -> 735 of 1440', rule='grid 0~2.5, best on both halves', script='ebreak-20261206/work/grid1.py'),
    'BRK_KO_SHRINK': dict(papers=P12, n='Korean stem and listening lines on KICE widths: 927 of 1003 breaks', rule='best per-space allowance', script='ebreak-20261206/work/koana.py'),
    'BRK_PULL_A': dict(papers=P12, n='passage and box paragraphs: free-run lines 2405 -> 2609 of 4616; check 2026~2027 952 -> 1101 of 2003; choice wraps 60 -> 77 of 91', rule='grid a -9~-4, c 0.8~1.8, best on tune (a logistic on overflow and word glyphs gives 1.37 n - 7.0)', script='ebreak-20261206/work/exp5.py, exp6.py, exp9.py'),
    'BRK_PULL_C': dict(papers=P12, n='as BRK_PULL_A', rule='as BRK_PULL_A', script='ebreak-20261206/work/exp5.py'),
    'BRK_SPACE_EN': dict(papers=P12, n='spaces in paragraphs\' last lines 3.02~3.03', rule='median', script='ebreak-20261206/work/ana1.py'),
    'BRK_TRACK': dict(papers=P12, n='glyph residuals on unsqueezed lines', rule='median', script='ebreak-20261206/work/charres.py'),
    'BRK_CHAR': dict(papers=P12, n='15 characters (Hangul out) whose residual stands out', rule='median residual', script='ebreak-20261206/work/learnkern.py'),
    'BRK_PAIR': dict(papers=P12, n='20 pairs; word widths then median error 0.004 pt (p5 -0.076, p95 0.47)', rule='median residual', script='ebreak-20261206/work/learnkern.py, wcmp.py'),
    'CHOICE_ROWS': dict(papers=P12, n='438 choice blocks: 422 right (check 2026~2027: 176 of 181); plateau 76~82 / 141~153', rule='best thresholds on engbreak.natural', script='ebreak-20261206/work/chfit.py, chfit2.py'),
    'CHOICE_ROWS_MIN': dict(papers=P12, n='question 31: 2+2+1 in 8, one a line in 4 (check 5 of 5 2+2+1); with it 428 of 438, check 180 of 181', rule='every paper', script='ebreak-20261206/work/chfit2.py'),
    'CHOICE_WRAP': dict(papers=P12, n='no choice of a choice block wraps; widest on one line 345.7 (English) / 404.3 (Korean)', rule='bound', script='ebreak-20261206/work/chfit.py'),
    'PAGE_OF_Q': dict(papers=P12, n='45 of 45 questions on the same page in every paper', rule='every paper', script='survey.py'),
}
