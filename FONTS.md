# Fonts

KICE prints its papers in Hancom fonts, and kice needs the same fonts to reproduce the layout. They belong to
Hancom, so this repository contains none of them and nothing a glyph could be rebuilt from. Copy them from your
own Hancom Office installation into one folder:

```
KICE_FONT_DIR   default ~/.local/share/kice/fonts
```

Then check what kice finds:

```
kice fonts            # ok / MISS for each font
kice fonts --check    # also compares each Hancom font with the copy kice was measured with
```

`--check` compares glyph and code point counts, units per em, every advance width, and the outlines of up to 2,000
sampled glyphs. The advance widths must match exactly, because the layout was measured with them; up to 1% of the
sampled outlines may differ. Two conversions of the same HFT file are never byte-identical: the timestamps differ,
and different skia-pathops versions can move a few points by a fraction of a font unit. `--check` allows for that.
A fresh conversion made with the steps below passed for all 20 fonts, and two papers typeset with it were
pixel-identical to the same papers typeset with the fonts used for the measurements.

## 1. TrueType fonts

Copy these files as they are:

| File | Hancom Office 2024 for Windows | Hancom Office for Linux | Used for |
|---|---|---|---|
| HBATANG.TTF | `HOffice130\Shared\TTF\All\` | `hoffice11/Shared/TTF/All/` | Latin letters, digits and punctuation in body text |
| HDOTUM.TTF | `HOffice130\Shared\TTF\All\` | `hoffice11/Shared/TTF/All/` | sans-serif text |
| HYMJRE.TTF | `HOffice130\Shared\TTF\Hwp\` | `hoffice11/Shared/TTF/Hwp/` | bold text, question and page numbers |
| HYGPRM.TTF | `HOffice130\Shared\TTF\Hwp\` | `hoffice11/Shared/TTF/Hwp/` | a few punctuation marks |
| HYPORM.TTF | `HOffice130\Shared\TTF\Hwp\` | `hoffice11/Shared/TTF/Hwp/` | figure scenes only (optional) |
| HYHWPEQ.TTF | `C:\Windows\Fonts\` (installed with Hancom Office) | `hoffice11/Shared/TTF/Install/` | formula glyphs |

On Windows the installation folder is usually `C:\Program Files\Hnc\Office 2024\HOffice130`, and on Linux
`/opt/hnc/hoffice11`.

## 2. HFT fonts

Most Hangul body text uses Hancom's own HFT format (`Shared/Fonts/*.HFT`), which ordinary font libraries cannot
read. Convert these files to TrueType with **hft-2-otf-ttf** by pgmrDohan, at the commit kice was tested with:

```
https://github.com/pgmrDohan/hft-2-otf-ttf   commit 4af33b6
```

That project has no license file. kice does not include or redistribute it; check its terms before you use it.

```
git clone https://github.com/pgmrDohan/hft-2-otf-ttf && cd hft-2-otf-ttf && git checkout 4af33b6
pip install fonttools skia-pathops       # without skia-pathops the outlines come out different
python3 hft2font.py <Shared/Fonts folder> -o out -f ttf --merge --code-dir <Bin/Code folder> \
  --only TEJMJHG,TEJMJEN,TEJMJHJ,TETGTHG,TETGTEN,TETGTJP,TETGTHJ,TEJGTHG,TEJGTEN,TEJGTJP,TEJGTHJ,\
TEGMJHG,TEGMJEN,TEGMJJP,TEGMJSP,TEGMJHJ,TESGRHG,TESGREN,TEDNRHG,TEDNREN,TETGRHG,TETGREN,TETGRSP,\
HGGGT,ENGGT,HGSMJ,ENSMJ,FLSMJ,JPSMJ,SPSMJ,HJSMJ,HGGMJ,ENGMJ,SPMJ,USER,\
HCHGTGT,HCENTGT,HCJPTGT,HCSPTGT,HCHJTGT,HGOLD
```

`Bin/Code` is the folder with Hancom's code tables (`u300_*.dat`): `HOffice130\Bin\Code\` on Windows,
`hoffice11/Bin/Code/` on Linux. Then copy these converted files into KICE_FONT_DIR:

| File in KICE_FONT_DIR | Converter output | Made from | Used for |
|---|---|---|---|
| 신명 중명조.ttf | out/merged/TTF/ | TEJMJHG + TEJMJEN + TEJMJHJ | Hangul body text |
| 신명 태고딕.ttf | out/merged/TTF/ | TETGTHG + TETGTEN + TETGTJP + TETGTHJ | bold words in the 확인 사항 box |
| 신명 중고딕.ttf | out/merged/TTF/ | TEJGTHG + TEJGTEN + TEJGTJP + TEJGTHJ | 확인 사항 box on the last page |
| 신명 견명조.ttf | out/merged/TTF/ | TEGMJHG + TEGMJEN + TEGMJJP + TEGMJSP + TEGMJHJ | page box numbers |
| 신명 신그래픽.ttf | out/merged/TTF/ | TESGRHG + TESGREN | subject title |
| 신명 디나루.ttf | out/merged/TTF/ | TEDNRHG + TEDNREN | header line |
| 신명 태그래픽.ttf | out/merged/TTF/ | TETGRHG + TETGREN + TETGRSP | wave dashes in set headers |
| 한양견고딕.ttf | out/merged/TTF/ | HGGGT + ENGGT | the form box (홀수형) |
| 한양신명조.ttf | out/merged/TTF/ | HGSMJ + ENSMJ + FLSMJ + JPSMJ + SPSMJ + HJSMJ | digits, Latin letters, circled choice numbers |
| 한양견명조.ttf | out/merged/TTF/ | HGGMJ + ENGMJ | bold digits |
| 명조.ttf | out/merged/TTF/ | SPMJ + USER | circled Hangul, arrows and other symbols |
| #태고딕.ttf | out/merged/TTF/ | HCHGTGT + HCENTGT + HCJPTGT + HCSPTGT + HCHJTGT | brackets in set headers |
| HGGMJ.ttf | out/TTF/ | HGGMJ | Hangul in bold headings |
| HGOLD.ttf | out/TTF/ | HGOLD | Old Hangul (Hanyang private-use code points) |

This converter places glyphs 0.05 em lower than Hancom does. kice corrects for that offset, which is another reason
to use commit `4af33b6`.

## 3. Free fonts

Install these on your system, or put them in KICE_FONT_DIR, which is searched first:

| File | Debian / Ubuntu package |
|---|---|
| UnBatang.ttf, UnBatangBold.ttf, UnDotum.ttf, UnDotumBold.ttf, UnGraphicBold.ttf | fonts-unfonts-core |
| batang.ttf | fonts-baekmuk |
| LiberationSerif-Regular.ttf, LiberationSerif-Italic.ttf, LiberationSerif-Bold.ttf, LiberationSerif-BoldItalic.ttf, LiberationSans-Bold.ttf | fonts-liberation |
| latinmodern-math.otf | fonts-lmodern (or TeX Live) |
| Gaegu-Bold.ttf (optional, figure scenes) | Google Fonts, OFL |

### 영어 (STYLE=kice-eng)

KICE sets English text in Times New Roman. kice uses Liberation Serif instead: its advance widths are the same, so
the lines break where KICE's do. The English papers also set a few titles in Arial Black. No free font has its
metrics, so it is optional: copy `ariblk.ttf` from your own Windows or Office installation into KICE_FONT_DIR, or kice
draws those titles in Liberation Sans Bold, which is narrower. `kice fonts` lists it but does not count it as missing.

## What kice keeps from the Hancom fonts

No file in this repository is a font or was extracted from one. `src/kice/data/` holds values measured on KICE's PDFs:
the advance widths of body text (`widths.json`), per-glyph position corrections (`glyphfix/`) and formula spacing
(`eq/`).

`fonts.json` is the exception. It was computed from the reference font files so that `kice fonts --check` can tell
whether your copies are the same. It holds only glyph and code point counts, units per em, one hash of all advance
widths, and a 3-hex-digit hash for each of up to 2,000 sampled outlines. The hashes are one-way, so no glyph, width
or outline can be rebuilt from them. The outlines the typesetter needs are read from your own fonts when it runs
and cached in KICE_CACHE (default `~/.cache/kice`).
