"""Roundtrip check for eng2tr line files (영어): korcheck with the English paper's marks and furniture.

usage: python -m kice.convert.engcheck PDF OUTDIR TRACE.json [--list] [--json out.json]
  OUTDIR / TRACE.json from: KTR_TRACE=TRACE.json python -m kice.convert.eng2tr PDF OUTDIR
Counts as korcheck (missing / duplicate / lost / extra / untraced must all be 0). The listening notices' face is
body text here; an answer blank '{{BLANK w}}' stands for the stand-in glyph eng2tr made of its rule."""
import re, sys
from kice.convert import korcheck as C, eng2tr as E

C.MARKS = re.compile(r'\*\*|__|\^\^|~~|~\*|!!|@@|\[\[|\]\]|\$[\^_]\{|\}\$|[¶\t ‖⏎]')
C.furniture_font = lambda fn_, size: '신그래픽' in fn_ and size >= E.NOTICE_MAX
_tokens = C.text_tokens


def text_tokens(line):
    line = re.sub(r'\{\{BLANK ([\d.]+)\}\}', lambda m: chr(E.BLANK0 + int(round(float(m.group(1)) * 10))), line)
    for k, v in E.ESC.items():
        line = line.replace('\\' + k, v)
    toks = _tokens(line)
    return toks if toks is None else [E.UNESC.get(c, c) for c in toks]


C.text_tokens = text_tokens

if __name__ == '__main__':
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    C.main(sys.argv[1:])
