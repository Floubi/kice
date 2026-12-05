# kice

kice typesets Korean CSAT (수능) math papers in the layout of KICE (한국교육과정평가원), the agency that writes the
exam. You write each question as a plain-text file with LaTeX formulas, and kice turns a folder of them into a
two-column exam PDF with KICE's spacing, line breaks, formula layout and figures. It needs the Hancom fonts KICE
uses, which you copy from your own Hancom Office.

The layout values were measured on KICE's 2022 to 2027 math papers. When those 17 papers (782 questions) are
converted to line files and typeset again, every question lands on the same page and in the same column as in KICE's PDF, and 79.8%
of them start within 3 pt of KICE's vertical position. Of the 9,390 formulas, 97.8% are built from the same glyphs
as KICE's, and 70.8% of those glyphs are within 0.3 pt of where KICE put them. Details are under
[Measuring against KICE](#measuring-against-kice).

It is meant for teachers and students who make practice papers and want them to look like the real exam.

kice is an unofficial, independent project. It is not made, endorsed or checked by KICE or Hancom. Papers made
with it are practice material; do not present them as official KICE papers.

## What it does

- Typesets line files into an exam PDF: header, 5지선다형 and 단답형 sections, answer choices, boxed conditions,
  tables, figures and page numbers. The math and Korean house styles are included, and the rules change with the
  year and session you choose.
- Lays out formulas with its own LaTeX engine (`kice.eq.eqtype`) and Hancom's equation font. Over the years KICE
  changed details such as fractions, limits, overlines and the spacing around `=`, and kice follows the year you
  pick.
- Draws function graphs and plane figures from a small text language (`kice figure kd`), with KICE's line
  weights, dash patterns, arrowheads and label placement.
- Checks questions you write against KICE's writing conventions (wording, point values, answer ranges). On the 782
  KICE questions it reports no errors. A second checker looks for colliding glyphs, and for drawn rules that touch
  other ink, in a finished PDF.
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

## Commands

| Task | Command |
|---|---|
| Typeset line files into a PDF | `kice typeset OUT.pdf DIR [--style kice-math\|kice-kor] [--year Y] [--session 6월\|9월\|수능] [--auto-break 2] [--report r.json]` |
| Check, typeset and inspect your own questions in one run | `kice gen DIR OUT.pdf --year 2027` |
| Check line files against KICE's writing conventions | `kice check gen FILE\|DIR` |
| Check a PDF for colliding glyphs and rules touching ink | `kice check pdf OUT.pdf` |
| Draw a figure file as SVG or PDF | `kice figure kd IN.dsl OUT.svg [--width-mm 78]` |
| Draw a figure scene (JSON) as PDF or PNG | `kice figure scene SPEC.json OUT.pdf`, `kice figure render SPEC.json OUT.png` |
| Convert a KICE PDF into line files | `kice convert kice PDF OUTDIR` |
| Measure against your KICE papers | `kice measure cmp TAG`, `kice measure gold OUT.jsonl`, `kice measure eq`, `kice measure lines TAG` |
| Show which fonts were found and whether they match | `kice fonts [--check]` |
| List every environment variable the engine reads | `kice env` |

Less common settings are environment variables; `kice env` lists them with a short description of each. The
options above cover the usual ones.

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

No KICE papers are included. The numbers at the top were measured on KICE's 2022 to 2027 math papers (17 papers,
782 questions, 9,390 formulas), typeset with the Hancom fonts:

| Measure | Result |
|---|---|
| Questions on KICE's page and column (`kice measure cmp`) | 782 of 782 |
| Of those, starting within 3 pt / 10 pt of KICE's vertical position (median 1.0 pt) | 79.8% / 98.5% |
| The same with `--auto-break 2`, where kice breaks every line itself | 782 of 782; 78.9% / 97.7% |
| Papers whose common section fills 8 pages, as KICE's does | 17 of 17 |
| Formulas built from the same glyphs as KICE's (`kice measure eq`) | 9,184 of 9,390 (97.8%) |
| Glyphs in those formulas within 0.3 pt / 1 pt of KICE's position | 70.8% / 82.4% (of 32,914) |
| Errors from the convention checker on KICE's own questions | 0 of 782 |

To run the measurements yourself, set `KICE_CORPUS` to a folder that contains:

- `kicepdf/`: your KICE PDFs
- `papers.txt`: the PDFs to use, one per line
- `all14/`: their line files, made with `kice convert kice`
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

This repository does not include KICE exam papers, Hancom fonts, or the HFT converter linked from FONTS.md.
