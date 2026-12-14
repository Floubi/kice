# kice

kice typesets Korean CSAT (수능) math, Korean-language (국어) and English (영어) papers in the layout of KICE
(한국교육과정평가원), the agency that writes the exam. You write each question as a plain-text file with LaTeX formulas, and kice turns
a folder of them into a two-column exam PDF with KICE's spacing, line breaks, formula layout and figures. It needs the Hancom fonts KICE
uses, which you copy from your own Hancom Office.

The layout values were measured on KICE's papers from 2022 on; a few papers were kept back and measured only at
the end. When the 17 math papers from the 2022 June to the 2027 September exam (782 questions) are
converted to line files and typeset again, every question lands on the same page and in the same column as in
KICE's PDF, and 93.2% of them start within 3 pt of KICE's vertical position. Of the 9,390 formulas, 99.8% are built
from the same glyphs as KICE's, and 76.5% of those glyphs are within 0.3 pt of where KICE put them. For the 18
Korean papers (1,008 questions and 249 passage headers), with kice choosing every page and column break itself,
96.7% of them land on KICE's page and column and 65.2% start within 3 pt. For the 18 English papers (810 questions
and 144 set headers and notices), the same figures are 99.6% and 65.9%. Details are under
[Measuring against KICE](#measuring-against-kice).

It is meant for teachers and students who make practice papers and want them to look like the real exam.

kice is an unofficial, independent project. It is not made, endorsed or checked by KICE or Hancom. Papers made
with it are practice material; do not present them as official KICE papers.

## What it does

- Typesets line files into an exam PDF: header, 5지선다형 and 단답형 sections, answer choices, boxed conditions,
  tables, figures and page numbers. The math, Korean and English house styles are included, and the math and Korean
  rules change with the year and session you choose.
- Korean papers: passages with their [n～m] headers, questions, 〈보기〉 boxes, underlines and markers such as ㉠
  and ⓐ, tables, the elective sections (화법과 작문, 언어와 매체), and pictures inserted as SVG, PDF or PNG.
- English papers: the 8-page A3 paper with its listening section, notices, tables, answer blanks and pictures.
  Without `--auto-break 2` English keeps the line breaks of the line file (for papers converted with
  `kice convert eng`); with it, kice breaks English lines and arranges the answer choices itself.
- The 2028 format (one 45-question Korean paper and one 30-question math paper) from KICE's sample papers;
  `--session 예시` gives the sample-paper look. These values are provisional until KICE gives the first 2028 mock
  exam.
- Lays out formulas with its own LaTeX engine (`kice.eq.eqtype`) and Hancom's equation font. Over the years KICE
  changed details such as fractions, limits, overlines and the spacing around `=`, and kice follows the year you
  pick.
- Draws function graphs and plane figures from a small text language (`kice figure kd`), with KICE's line
  weights, dash patterns, arrowheads and label placement.
- Checks questions you write against KICE's writing conventions (wording, point values, answer ranges). On those 782
  KICE math questions it reports no errors. `kice check kor` does the same for Korean question files
  (numbering, passage headers, markers such as ㉠ and their underlines, references to 〈보기〉, point values) and
  reports no errors on the 1,008 question files of KICE's 2022 to 2027 Korean papers. A third checker looks for colliding glyphs, and for drawn rules that touch other ink, in a finished PDF.
- Suggests wording for math questions (`kice check phrase`): spacing and spelling such as 그 중 → 그중, and the
  phrasing KICE has used since 2022, with how often and in which questions. It only suggests. On the 828 questions of
  KICE's 18 math papers from 2022 to 2027, each checked against usage counted without its own paper, it suggests
  nothing. Spacing follows 표준국어대사전 (국립국어원, CC BY-SA 2.0 KR). The dictionary is not shipped: the first check
  downloads it (about 15 MB) from the Hugging Face dataset `hac541309/stdict_kor`, a third party's copy of it, into the
  cache folder (`KICE_CACHE`, default `~/.cache/kice`), and later checks work offline. If it is not cached yet and
  there is no connection, or with `--no-dict`, the dictionary checks are skipped.
- Converts KICE PDFs you have into line files, and measures kice's output against them.

## Install

Python 3.10 or newer.

```
git clone https://github.com/Floubi/kice.git && cd kice
pip install .
```

The Hancom fonts are not in this repository. Copy them from your Hancom Office installation and convert the HFT
files as described in [FONTS.md](FONTS.md), then run:

```
kice fonts --check
```

The free fonts (Un fonts, Baekmuk, Liberation, Latin Modern Math) come from your system. On Debian or Ubuntu:
`apt install fonts-unfonts-core fonts-baekmuk fonts-liberation fonts-lmodern`.

## Quick start

```
kice check gen examples/paper/tr
kice typeset paper.pdf examples/paper/tr --style kice-math --year 2027 --session 수능 --auto-break 2
kice figure kd examples/figure.dsl figure.pdf
```

Each question is one file, `Qnn_01.lines.txt`:

```
PAGE: ?
HEADER: NONE
TOPCUT: no
BOTTOMCUT: no
PASSAGE:
<<SAME x>>
QUESTION:
0|1. 함수 $f(x)=x^{2}-4x+5$ 에 대하여 $f(3)$ 의 값은? [2점]¶
0|① $1$ ② $2$ ③ $3$ ④ $4$ ⑤ $5$¶
BRACKETS:
(none)
DIFFS:
(none)
ANSWER: 2
```

Body lines have the form `indent|text¶`, with formulas between `$` signs. For questions you write yourself, use
`--auto-break 2` so kice breaks the lines. Without it, kice keeps the line breaks in the file, which is what you
want for files converted from KICE PDFs.

Korean lines are broken by a rule measured on KICE's 2022 to 2025 papers and only checked on the 2026 and 2027
papers. Re-breaking every paragraph of the 2026 and 2027 papers, kice breaks 76.6% of lines at the same place as
KICE, and puts every break of 82.8% of paragraphs where KICE does (75.6% and 82.6% on 2022 to 2025). Most misses
are lines KICE's editors tightened by hand to fit a word; kice pulls a word back only when its overflow is small
for its length, and cannot see the rest. Because of them kice makes a few more lines than KICE, so on the 2022 to
2027 papers 91.9% of items land on KICE's page and column with kice's own line breaks, against 96.7% with KICE's
line breaks.

English lines are broken by a rule of the same kind, also measured on 2022 to 2025: no hyphenation, words at their
natural width except where a line is tightened to pull back a long word that overflows by a small amount for its
length, and the answer choices set five, 3+2, 2+2+1 or one to a row by the widest choice. On the 2026 and 2027
papers kice breaks 60.2% of lines at the same place as KICE, and 89.1% when each line starts where KICE's did; one
early miss carries through the rest of a paragraph. On the same papers kice arranges the answer choices as KICE
does in 180 of the 181 questions it arranges (428 of 438 on 2022 to 2025). On the 17 papers from 2022 to the 2027
September paper (all but the 2027 수능 paper), 99.2% of items land on KICE's page and column with kice's own line breaks, and 57.2% / 80.7% start
within 3 pt / 10 pt, against 99.6% and 65.5% / 89.5% with KICE's line breaks.

## Commands

| Task | Command |
|---|---|
| Typeset line files into a PDF | `kice typeset OUT.pdf DIR [--style kice-math\|kice-kor\|kice-eng] [--year Y] [--session 6월\|9월\|수능\|예시] [--auto-break 2] [--report r.json]` |
| Check, typeset and inspect your own questions in one run | `kice gen DIR OUT.pdf --year 2027` |
| Check line files against KICE's writing conventions | `kice check gen FILE\|DIR` (math), `kice check kor FILE\|DIR` (Korean) |
| Suggest KICE wording and spacing for math questions | `kice check phrase FILE\|DIR [--no-dict] [--hints]`; `kice check phrase --fetch-dict` only downloads the dictionary again |
| Check a PDF for colliding glyphs and rules touching ink | `kice check pdf OUT.pdf` |
| Draw a figure file as SVG or PDF | `kice figure kd IN.dsl OUT.svg [--width-mm 78]` |
| Draw a figure scene (JSON) as PDF or PNG | `kice figure scene SPEC.json OUT.pdf`, `kice figure render SPEC.json OUT.png` |
| Convert a KICE PDF into line files | `kice convert kice PDF OUTDIR` (math), `kice convert kor PDF OUTDIR` (Korean), `kice convert eng PDF OUTDIR` (English) |
| Measure against your KICE papers | `kice measure cmp TAG`, `kice measure kor TAG`, `kice measure eng TAG`, `kice measure gold OUT.jsonl`, `kice measure eq`, `kice measure lines TAG` |
| Show which fonts were found and whether they match | `kice fonts [--check]` |
| List every environment variable the engine reads | `kice env` |

Less common settings are environment variables; `kice env` lists them with a short description of each. The
options above cover the usual ones. KICE's copyright line under the footer is off by default, because practice
papers are not KICE's; `COPYRIGHT=1` draws it, for reproducing a KICE paper only.

## The figure language

`kice figure kd` reads the figure language of KICEDraw / ClassGeo (`FreePoint`, `Segment`, `Function`,
`Intersect`, `Annotation`, ...) and draws the result in KICE's style. The parser, solver and renderer were written
from the public description of the language and from black-box runs of the KICEDraw command line. No KICEDraw code
is included. Conics and solid geometry (ellipses, hyperbolas, 3D scenes) are not supported.

Compared with KICEDraw (the first two sets are randomly generated):

- Points: in 1,120 figures with 12,874 points, every point kice computes is within 0.01 units of KICEDraw's, or
  both programs leave it undefined.
- Drawing: of 560 figures (lines, circles, curves, angles, points, fills, segment labels, figures without a
  frame), 508 come out the same and 49 differ on purpose (items 8, 12 and 13 below). The other 3 differ at the cusp
  of `sqrt(abs(x))`, which KICEDraw subdivides more finely.
- Real figures: 280 inputs were run through both kice and an earlier KICEDraw-based pipeline. 274 are figures
  redrawn from KICE papers; 269 of them match (less than 0.05% of the ink is more than 0.5 pt off) and 5 differ on
  purpose (items 7 to 11 below). The remaining 6 are test files that should stop with an error, and they do.

Where kice deliberately differs from KICEDraw:

1. If an arc's end point is even 0.0001 off its circle, KICEDraw finds no intersections with it. kice uses the
   radius to the start point and the direction of the end point.
2. On transformed curves (`RotateCurve`, `TranslateCurve`, `DilateCurve`, `ReflectCurve`), KICEDraw finds no
   intersections. kice finds them and places `PointOnPath` by the original curve's parameter.
3. For `QuadTangent` / `QuadParallelTangent` with an inline `Quadratic[...]`, and for `PolyTangent` /
   `PolyParallelTangent`, KICEDraw returns no tangent points. kice computes them.
4. A point built on an undefined point, such as an intersection that does not exist, stays undefined. KICEDraw
   draws it at a stand-in position such as (0, 0).
5. Using a polygon as a path (for intersections or `PointOnPath`) is an error. KICEDraw quietly uses its first
   edge.
6. A numeric argument that contains a name, such as `tMax=2pi`, or a color written in hex is an error. Write
   `${2*pi}`, and give colors as decimal integers. KICEDraw quietly uses the default or 0.
7. A numeric argument made only of numbers and arithmetic, such as `1.71/1.023`, is evaluated. KICEDraw reads only the leading
   number.
8. A style on a polygon's annotation (opacity, dashes) applies to every edge. KICEDraw applies it to the first
   edge only.
9. Circles have no seam, so labels are never placed as if the circle ended at 0°.
10. Point names written as plain Hangul follow KICE's spacing rules, the same as names written in TeX.
11. Parametric curves are always sampled in 1,200 steps. In KICEDraw the step count depends on the page size.
12. A fill around a shape with several faces inside leaves the inner shape as a hole. KICEDraw fills it.
13. A figure too flat for automatic page sizing (height under twice the margin) fails with an error asking
    for `@frame`. KICEDraw shrinks it to a point.

## Measuring against KICE

No KICE papers are included. All numbers were measured with the Hancom fonts.

Math, KICE's papers from the 2022 June mock exam to the 2027 September mock exam (17 papers, 782 questions, 9,390
formulas), and the 2027 수능 paper, which came out after the rest was measured. The last round of corrections was
tuned on the 2022 to 2025 papers; on the five 2026 and 2027 papers among the 17 the 3 pt figure is 94.3%.

| Measure | Result |
|---|---|
| Questions on KICE's page and column (`kice measure cmp`) | 782 of 782 |
| Of those, starting within 3 pt / 10 pt of KICE's vertical position (median 0.65 pt) | 93.2% / 98.6% |
| The same with `--auto-break 2`, where kice breaks every line itself | 782 of 782; 92.8% / 98.2% |
| Papers whose common section fills 8 pages, as KICE's does | 17 of 17 |
| Formulas built from the same glyphs as KICE's (`kice measure eq`) | 9,375 of 9,390 (99.8%) |
| Glyphs in those formulas within 0.3 pt / 1 pt of KICE's position | 76.5% / 86.4% (of 33,357) |
| Errors from the convention checker on KICE's own questions | 0 of 782 |
| The 2027 수능 paper, measured once after all tuning: page and column / 3 pt / 10 pt | 46 of 46; 91.3% / 93.5% |

Korean, KICE's 2022 to 2027 papers (18 papers; 1,257 items: 1,008 question starts and 249 passage headers such as
[1～3]).
The main numbers are for kice choosing every page and column break itself, the same test as for math. A line file
converted from a KICE PDF also records KICE's page and column for each question; following those gives the second
column. Both keep the line breaks of the converted file; the figures with kice's own line breaks are above, in
the Korean line-breaking paragraph. The values were tuned on 2022 to 2026; the three 2027 papers were measured
only at the end.

| Measure (`kice measure kor`) | kice's own breaks | KICE's breaks |
|---|---|---|
| Items on KICE's page and column | 96.7% | 98.6% |
| Starting within 3 pt / 10 pt of KICE's vertical position (of all items; an item in another column counts as a miss) | 65.2% / 72.6% | 76.3% / 86.2% |
| Median distance, over the items on KICE's page and column | 0.6 pt | 0.3 pt |
| Sections with KICE's page count | 50 of 54 | 49 of 54 |
| The 2027 papers alone: page and column / 3 pt / 10 pt | 95.2% / 66.2% / 72.9% | 91.9% / 74.8% / 81.0% |
| Errors from `kice check kor` on KICE's own question files | 0 of 1,008 | |

The 10 pt figure is lower than for math because a Korean column holds a few long passages: when kice ends a
column one line earlier or later than KICE, every question below it in that column moves by a line. Most of the
remaining difference is where KICE leaves space at the foot of a column, which varies from paper to paper even for
columns filled the same way, and follows no rule we could measure.

English, KICE's 2022 to 2027 papers (18 papers; 954 items: 810 question starts, 108 set headers such as [16～17]
and 36 listening notices). The values were tuned on 2022 to 2025 and the 2026 and 2027 papers were used only to
check them; the 2027 수능 paper was measured once, on the final code: 53 items, all on KICE's page and column,
73.6% within 3 pt and 92.5% within 10 pt, the same in both columns.

These figures keep the line breaks of the converted file (`kice convert eng`), so they measure page and column
breaks and vertical spacing only. Under "kice's own breaks" kice chooses the page and column breaks itself; under
"KICE's breaks" it follows the page and column recorded in the converted file.

| Measure (`kice measure eng`) | kice's own breaks | KICE's breaks |
|---|---|---|
| Items on KICE's page and column | 99.6% | 100% |
| Starting within 3 pt / 10 pt of KICE's vertical position (of all items) | 65.9% / 89.6% | 70.3% / 94.3% |
| Median distance, over the items on KICE's page and column | 1.4 pt | 1.2 pt |
| The 2026 and 2027 papers alone: page and column / 3 pt / 10 pt | 99.7% / 68.6% / 92.5% | 100% / 71.7% / 95.9% |

The four items kice puts in another column are all question 6, which KICE ends the first column with in 13 papers
and starts the second with in 5 of the 18. As in Korean, most of the remaining distance is spacing that changes from paper
to paper without a rule we could measure.

2028, provisional: KICE's sample papers for the 2028 exam (one paper each, 45 Korean and 30 math questions), which
were also used to set the 2028 values. Korean: 16 of 16 pages, all 56 items (45 questions and 11 passage headers)
on KICE's page and column, 60.7% / 75.0% within 3 pt / 10 pt with kice's own breaks (76.8% / 89.3% with KICE's). Math: 12 of 12 pages, 30 of 30 on
KICE's page and column, 73.3% within 3 pt. These will be measured again on the first 2028 mock exam.

To run the measurements yourself, set `KICE_CORPUS` to a folder that contains:

- `kicepdf/`: your KICE PDFs
- `papers.txt`: the PDFs to use, one per line
- `all14/`: their line files, made with `kice convert kice`
- `eng/`: for `kice measure eng`, one folder per English paper made with `kice convert eng PDF eng/<paper>`
- `kor/`: for `kice measure kor`, one folder per Korean paper made with `kice convert kor PDF kor/<paper>` (it
  also writes `kor/<paper>.trace.json`)
- `gold3_formulas.jsonl`: the LaTeX and glyph positions of each formula, made with `kice measure gold`

The numbers will not match without the Hancom fonts.

Each value in `src/kice/values/` notes the papers it was measured on, the sample size, how the value was chosen,
and the name of the script that measured it. Those scripts live in a separate research workspace and are not in
this repository. Their results are in `src/kice/values/` and `src/kice/data/`.

## Tests

```
python tests/test_values.py
python tests/test_eq_rules.py
python tests/test_layout.py
python tests/test_lastword.py
python tests/test_gencheck.py
python tests/test_typeset.py
python tests/test_korgen.py
python tests/test_phrase.py
python -m kice.figure.selftest
```

Each script ends with `all passed` (the figure self-test with `ALL PASS`) or lists what failed. The tests need the
fonts. Checks that need KICE papers are skipped unless `KICE_CORPUS` is set.

## Layout of the repository

| Path | Contents |
|---|---|
| `src/kice/layout/` | Page layout: line breaking, columns, questions, choices, tables, house styles |
| `src/kice/eq/` | Formula engine |
| `src/kice/figure/` | Figure language (`kdsl.py` parser and solver, `render.py`, `kdkice.py` KICE styling) and figure scenes |
| `src/kice/values/` | Year-dependent values, each with the papers and rule it came from |
| `src/kice/check/` | Convention and PDF checks |
| `src/kice/convert/`, `src/kice/measure/` | Converting KICE PDFs into line files, and measuring against KICE |
| `src/kice/data/` | Measured data: character widths, glyph corrections, formula spacing, font fingerprints |

## License

Copyright (C) 2026 Floubi. Licensed under AGPL-3.0-only (see [LICENSE](LICENSE)). kice uses PyMuPDF, which is
also AGPL-3.0.

This repository does not include KICE exam papers, Hancom fonts, or the HFT converter linked from FONTS.md. It does not
include 표준국어대사전 (국립국어원, CC BY-SA 2.0 KR) either: `kice check phrase` downloads it into your cache on first use,
and its terms (credit, same license for changes) apply to your copy.
