"""KICE figure style values (mathfig.STYLE, also used by kdkice): strokes, dots, heads, label gaps;
mathfig.STYLE is this same dict object.
Measured on 2022~2027 KICE math papers (latest paper with a sample first). New value: add the key with a comment,
its PROV entry (papers, n, rule, script), and run tests/test_values.py."""
STYLE = dict(
    # strokes, ink width integrated across the line (pixel counts gave 3px/7px = 0.36/0.84)
    axis_w=0.39, aux_w=0.39,         # axes 2027 9월 0.39 (2 figs); every paper since 2025 9월 0.39
    line_w=0.81, curve_w=0.81,       # figure lines and curves 2027 9월 0.81 (122 straight runs); 2026 수능 0.81 (181)
    heavy_w=1.52,                    # emphasised segment (thick line of a figure); median of 23 runs in 9 papers 2022~2027 9월
                                     # (1.22~2.04, 2023 6월 1.92, 2026 9월 1.52); 169 figures searched
    thin_w=0.45,                     # thin strokes of ball figures: ink-integral 0.43 (2026 9월 28번), 0.43 (2025 9월 28번), 0.46
                                     # (2024 수능 28번), measured on 600 dpi originals (estimator reads ~12% low on 0.81 lines)
                                     # -> 0.45 (= mathfig i_sphere 2026 수능). Every ball-only figure is thin; set with '# kdkice: thin'
    # hidden-edge dash weight by paper (600 dpi, ink integral of 1,200+ dash pieces): 2022 수능 0.81, 2023 수능 0.62,
    # 2025 수능 0.51, 2025 9월~2026 0.36~0.39 (= aux_w). Default (latest paper) is aux_w; an older paper: '# kdkice: paper 2022_수능'
    dash_w_paper={'2022_수능': 0.81, '2023_수능': 0.62, '2025_수능': 0.51},
    # ball shading (600 dpi radial gray profiles, '# kdkice: ball'; papers and counts in PROV): default radial, centre 254 ->
    # rim 218. A ball lit from the upper left is set per ball: '# kdkice: ball X Y R center=.. rim=.. light=ul'.
    ball_gray=(254, 218),
    dash=[1.50, 1.02],             # guide dashes (graph drops to the axes) 2027 6월 1.50/1.02 (6 lines; 2026 9월 same)
    dash_hidden=[2.04, 0.99],        # hidden edges of solids 2027 9월 2.04/0.99 (4 lines; 2026 수능, 2025 수능 2.04/0.96)
    label_size=11.04, math_size=11.04,
    # filled-dot diameter by paper (600 dpi, 150 dots in 25 papers; median per paper: 2022~ papers 2.88..3.53, older
    # 2.57..4.66); the default is dot_r below (3.30). Use '# kdkice: dot D' to reproduce one paper.
    dot_d_paper={'2012_9월': 3.54, '2013_6월': 4.08, '2013_9월': 3.63, '2013_수능': 4.51, '2017_6월': 3.45, '2018_수능': 3.14,
                 '2019_수능': 2.57, '2020_수능': 3.30, '2021_6월': 2.64, '2021_수능': 4.66, '2022_6월': 2.88, '2022_수능': 2.89,
                 '2023_6월': 3.12, '2023_수능': 3.33, '2024_9월': 3.48, '2024_수능': 2.88, '2025_9월': 3.44, '2026_9월': 3.53},
    # right-angle mark (KICEDraw AngleAnnotation markKind="right"): DSL radius R draws a mark of 0.193*R pt, independent of the
    # print width. KICE: 23 marks matched by eye on 2022~2026 figures: radius 24 (9x), 30..36 (9x), 41..48 (5x) = 4.6..9.3 pt,
    # median 30 = 5.8 pt = STYLE right 5.64 below. Standard value for new figures: radius 29. (kdlint W9 flags radius < 20.)
    right_radius_dsl=29,
    dot_r=1.65,                      # filled dot diameter 3.30: 2027 9월 3.30 (2), all 38 dots median 3.30
    odot_r=1.71, odot_w=0.42,        # hollow dot: outer diameter 3.84 = 2 x 1.71 + 0.42 ring, 2027 6월 (3); 2026 9월 3.83 (3)
    # axis head, measured from the axis end (the shaft's ink tip): wing 4.77 back at +-1.44, notch 3.87 back; the head's
    # apex is 0.58 behind the axis end (the thin axis pokes out past it). 2027 9월 (6 heads): 4.77/1.44/3.87, apex 0.58;
    # 2027 6월 (9): 4.73/1.44/3.86, 0.56; all 17 papers 121 heads apex 0.47 (fit of both edges
    # per side, no bias on MuPDF-drawn heads of known shape).
    arrow=4.77, arrow_half=1.44, arrow_notch=3.87, arrow_apex=0.58,
    # vector head (0.81 shaft), apex on the vector's end point: 2027 6월 B arrow (1 head; the only vector figure in
    # the 2027 papers) wing 6.83 at +-2.79, notch 5.25.
    vec_arrow=6.83, vec_half=2.79, vec_notch=5.25,
    right=5.64,                      # right-angle mark: vertex -> mark line centre; white square 5.04, 2026 수능 (1, no
                                     # mark in 2027 papers), all papers 19 marks median hole 5.29
    angle_r=5.93,                    # angle arc radius 2027 9월 (1); 2026 수능 6.23 (1), 11 arcs 2022~ 5.3..8.3
    # point -> point-name ink box (nearest point of the box; diagonals: its corner), by direction, measured from the
    # dot centre (filled and hollow dots, letters only). Latest paper with a sample per
    # direction (21 named dots, all papers median 3.96): s 2027 9월 3.96 (2; 2027 6월 3.72); n 2025 9월 3.84 (3: 4.20,
    # 3.84, 3.72); e 2026 수능 4.08 (1); w 2026 9월 2.76 (1); nw 2025 9월 4.75 (1); se 2024 9월 4.24 (1; 2022 6월
    # 4.67); sw 2025 6월 6.03 (1); ne no sample in any paper -> median of the 21, 3.96
    label_gap=dict(n=3.84, s=3.96, e=4.08, w=2.76, ne=3.96, nw=4.75, se=4.24, sw=6.03),
    # an undotted vertex (lines meeting, no dot): vertex -> name ink box 2027 9월 3.60 (3: 3.30, 3.60, 4.02);
    # 2027 6월 2.52, 3.36; 2026 수능 2.76, 2.76, 3.00; 166 vertex names all papers median 2.16
    vertex_gap=3.60,
    knock=4.38,                      # a line ending at a label stops this far from the label ink straight ahead:
                                     # 2026 수능 4.32 (q7 x=2), 4.44 (q29 x=-p); 2025 6월 4.08, 2023 수능 3.84
    # axis names (ink boxes; pt): 2027 9월 (2 figs); 2027 6월 (3) agrees except the x right edge (0.00)
    x_right_from_tip=-0.36, x_bottom_below_axis=8.13,
    y_right_from_axis=-2.37, y_top_below_tip=0.00,     # 2026 수능 had 0.96 below the tip; 2027 6월, 9월 at the tip
    o_right_from_axis=-2.43, o_top_below_axis=2.25, o_ink_h=8.28,
    # numbers / letters on the axes (KICE draws no tick marks; the 'tick' is where a guide or curve meets the axis),
    # axis ink edge -> label ink, over the 47 axis figures: x axis below 77, above 8
    # (2027 6월: 4 numbers below at 3.36; latest number above 2024 9월 2.76); y axis left 48, right 13 (2027 6월:
    # left 2.40, right 2.52). Ink centre on the tick (median offset 0.06). O off its corner when a curve takes it:
    # below-right 4 (2026 6월: 2.16 right of the y axis ink), above-left 1 (2022 수능: 2.40 left, 2.52 above).
    tick_below=3.36, tick_above=2.76, tick_left=2.40, tick_right=2.52,
    o_alt_right=2.16, o_alt_left=2.40, o_alt_above=2.52,
    # label ink -> nearest stroke (1,171 KICE labels): p5 1.28, median 2.52 (2027 9월 min 1.41).
    # A label closer than label_touch touches; a moved label gets label_clear, the median clearance of the 83 KICE
    # axis numbers slid off a guide or curve (2027 6월: 2.09~2.64).
    label_touch=1.28, label_clear=2.17,
    # curve names (y=f(x) ...), 2-D figures 2022~2027: 49 of 55 beside an END of their
    # curve, 6 mid-curve; vertical lines x=k: 5 of 6 below the bottom end. Label ink -> its curve's ink: median 3.17
    # (29 names at an end; p25 2.76, p75 4.08; 2027 6월 2.71~3.77). A steep end (curve leaving at the top/bottom): name
    # beside it, right 13 / left 3, ink top 1.6 above the end (2026 6월 1.6, 2026 9월 1.7); a flat end: above 6 /
    # below 7, far edge at the end (median 3.0 past it; 2025 6월~2026 6월 -1.1~0.1).
    curve_name_gap=3.17, curve_name_top=1.6, curve_name_far=0.0,
    fill=0.85,                       # gray 217: 2027 9월 math shading 217 (2 figs); 203/220 were illustrations
    margin=10.0)

# Provenance of every STYLE key: papers (학년도_시험, latest first), n (samples on the paper the value is taken from /
# in all papers), rule ('latest' = the latest paper with a sample, 'mode'/'median' = the most frequent / middle value
# of all 2022~ papers), script (the author's measuring script, not shipped; named so the value can be traced).
PROV = {
    'axis_w': dict(papers=['2027_9월'], n='2 figs; every paper since 2025_9월', rule='latest', script='measure.py'),
    'aux_w': dict(papers=['2027_9월'], n='2 figs (as axis_w)', rule='latest', script='measure.py'),
    'line_w': dict(papers=['2027_9월', '2026_수능'], n='122 straight runs (2026 수능 181)', rule='latest', script='measure.py'),
    'curve_w': dict(papers=['2027_9월', '2026_수능'], n='122 (as line_w)', rule='latest', script='measure.py'),
    'heavy_w': dict(papers=['2026_9월', '2025_수능', '2023_6월', '2022_6월'], n='23 runs, 9 papers (169 figs, 600 dpi)', rule='median',
                    script='heavy600.py'),
    'thin_w': dict(papers=['2026_9월', '2025_9월', '2024_수능'], n='3 ball figures (all ball-only figures)', rule='median',
                   script='winteg.py'),
    'dash_w_paper': dict(papers=['2022_수능', '2023_수능', '2025_수능'], n='67 / 12 / 107 dash pieces', rule='per paper',
                         script='wdash.py'),
    'ball_gray': dict(papers=['2026_9월', '2025_수능'], n='2 shaded balls (3 unshaded)', rule='latest',
                      script='radial gray profile, 600 dpi'),
    'dash': dict(papers=['2027_6월', '2026_9월'], n='6 lines', rule='latest', script='measure.py'),
    'dash_hidden': dict(papers=['2027_9월', '2026_수능', '2025_수능'], n='4 lines', rule='latest', script='measure.py'),
    'label_size': dict(papers=['2026_수능'], n='text layer HyhwpEQ body glyphs 11.01~11.04', rule='mode', script='formula size of the body text'),
    'math_size': dict(papers=['2026_수능'], n='as label_size', rule='mode', script='formula size of the body text'),
    'dot_d_paper': dict(papers=['2026_9월', '2025_9월', '2024_9월'], n='150 dots in 25 papers', rule='per paper', script='wdots.py'),
    'right_radius_dsl': dict(papers=['2022~2026'], n='23 marks, matched by eye', rule='median', script='redrawn figures, markKind right'),
    'dot_r': dict(papers=['2027_9월'], n='2 (all 38 dots median 3.30)', rule='latest', script='figure marks script'),
    'odot_r': dict(papers=['2027_6월', '2026_9월'], n='3', rule='latest', script='figure marks script'),
    'odot_w': dict(papers=['2027_6월', '2026_9월'], n='3', rule='latest', script='figure marks script'),
    'arrow': dict(papers=['2027_9월', '2027_6월'], n='6 heads (all 17 papers 121)', rule='latest', script='heads.py'),
    'arrow_half': dict(papers=['2027_9월', '2027_6월'], n='6', rule='latest', script='heads.py'),
    'arrow_notch': dict(papers=['2027_9월', '2027_6월'], n='6', rule='latest', script='heads.py'),
    'arrow_apex': dict(papers=['2027_9월'], n='6 (121 heads all papers 0.47)', rule='latest', script='heads.py'),
    'vec_arrow': dict(papers=['2027_6월'], n='1 head (only vector figure in 2027)', rule='latest', script='heads.py'),
    'vec_half': dict(papers=['2027_6월'], n='1', rule='latest', script='heads.py'),
    'vec_notch': dict(papers=['2027_6월'], n='1', rule='latest', script='heads.py'),
    'right': dict(papers=['2026_수능'], n='1 (no mark in 2027; all papers 19 marks)', rule='latest', script='figure marks script'),
    'angle_r': dict(papers=['2027_9월', '2026_수능'], n='1 (11 arcs 2022~ 5.3..8.3)', rule='latest', script='figure marks script'),
    'label_gap': dict(papers=['2027_9월', '2026_수능', '2026_9월', '2025_9월', '2025_6월', '2024_9월'],
                      n='21 named dots; per direction latest paper with a sample, ne none -> median of 21', rule='latest',
                      script='names.py'),
    'vertex_gap': dict(papers=['2027_9월'], n='3 (166 vertex names all papers median 2.16)', rule='latest', script='names.py'),
    'knock': dict(papers=['2026_수능', '2025_6월', '2023_수능'], n='2 (q7 x=2 4.32, q29 x=-p 4.44)', rule='latest', script='figure marks script'),
    'x_right_from_tip': dict(papers=['2027_9월', '2027_6월'], n='2 figs (+3)', rule='latest', script='figure marks script'),
    'x_bottom_below_axis': dict(papers=['2027_9월', '2027_6월'], n='2 figs', rule='latest', script='figure marks script'),
    'y_right_from_axis': dict(papers=['2027_9월', '2027_6월'], n='2 figs', rule='latest', script='figure marks script'),
    'y_top_below_tip': dict(papers=['2027_9월', '2027_6월'], n='2 figs (2026 수능 0.96)', rule='latest', script='figure marks script'),
    'o_right_from_axis': dict(papers=['2027_9월', '2027_6월'], n='2 figs', rule='latest', script='figure marks script'),
    'o_top_below_axis': dict(papers=['2027_9월', '2027_6월'], n='2 figs', rule='latest', script='figure marks script'),
    'o_ink_h': dict(papers=['2027_9월', '2027_6월'], n='2 figs', rule='latest', script='figure marks script'),
    'tick_below': dict(papers=['2027_6월'], n='4 numbers (x axis below 77 of 85, 47 axis figures)', rule='latest', script='axnums.py'),
    'tick_above': dict(papers=['2024_9월'], n='latest number above (8 above in all)', rule='latest', script='axnums.py'),
    'tick_left': dict(papers=['2027_6월'], n='y axis left 48 in all', rule='latest', script='axnums.py'),
    'tick_right': dict(papers=['2027_6월'], n='y axis right 13 in all', rule='latest', script='axnums.py'),
    'o_alt_right': dict(papers=['2026_6월'], n='below-right 4', rule='latest', script='axnums.py'),
    'o_alt_left': dict(papers=['2022_수능'], n='above-left 1', rule='latest', script='axnums.py'),
    'o_alt_above': dict(papers=['2022_수능'], n='above-left 1', rule='latest', script='axnums.py'),
    'label_touch': dict(papers=['2022~2027'], n='1,171 labels, p5', rule='percentile', script='clear.py'),
    'label_clear': dict(papers=['2022~2027', '2027_6월'], n='83 axis numbers slid off a line, median', rule='median', script='clear.py'),
    'curve_name_gap': dict(papers=['2022~2027', '2027_6월'], n='29 names at a curve end, median', rule='median', script='ends.py'),
    'curve_name_top': dict(papers=['2026_6월', '2026_9월'], n='steep ends: right 13 / left 3', rule='latest', script='ends.py'),
    'curve_name_far': dict(papers=['2025_6월~2026_6월'], n='flat ends above 6 / below 7', rule='median', script='ends.py'),
    'fill': dict(papers=['2027_9월'], n='2 figs (gray 217)', rule='latest', script='measure.py'),
    'margin': dict(papers=[], n=0, rule='layout choice (not a KICE measurement)', script=None),
}
