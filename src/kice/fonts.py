"""The fonts kice draws with, one table for the typesetter, the formula engine and the figures.

KICE prints its papers in Hancom faces. kice cannot ship them: you supply them in KICE_FONT_DIR under the file names
below (FONTS.md says where each comes from and how to turn Hancom's HFT faces into TTF). The free faces come from
your system. A face that is missing falls back as the code that uses it says; `kice fonts` lists what is found."""
import json, os
from kice import paths

HANCOM, HFT, FREE, OPTIONAL = 'hancom-ttf', 'hft-converted', 'free', 'optional'
# key: (file name, kind, what it sets)
TABLE = {
    'r': ('HBATANG.TTF', HANCOM, 'Haansoft Batang: Latin, digits and punctuation of the body; prime in formulas'),
    'b': ('HYMJRE.TTF', HANCOM, 'HY Gyeonmyeongjo: bold text, question numbers, page numbers'),
    'gr': ('HDOTUM.TTF', HANCOM, 'Haansoft Dotum: sans text'),
    'gp': ('HYGPRM.TTF', HANCOM, 'HY Graphic (HY그래픽): a few punctuation marks'),
    'eq': ('HYHWPEQ.TTF', HANCOM, "Hancom's equation font: every formula glyph"),
    'bh': ('HGGMJ.ttf', HFT, 'Hangul of bold headings (HGGMJ.HFT)'),
    'sm': ('신명 중명조.ttf', HFT, 'Sinmyeong Jungmyeongjo: Hangul body text (TEJMJ*.HFT merged)'),
    'tg': ('신명 태고딕.ttf', HFT, 'Sinmyeong Taegodik: bold words in the 확인 사항 box'),
    'jg': ('신명 중고딕.ttf', HFT, 'Sinmyeong Junggodik: the 확인 사항 box'),
    'pn': ('신명 견명조.ttf', HFT, 'Sinmyeong Gyeonmyeongjo: page box numbers'),
    'sg': ('신명 신그래픽.ttf', HFT, 'Sinmyeong Singraphic: the subject title'),
    'dn': ('신명 디나루.ttf', HFT, 'Sinmyeong Dinaru: the header line'),
    'tr': ('신명 태그래픽.ttf', HFT, 'Sinmyeong Taegraphic: wave dashes of set headers'),
    'hf': ('한양견고딕.ttf', HFT, 'Hanyang Gyeongodik: the form box (홀수형)'),
    'hs': ('한양신명조.ttf', HFT, 'Hanyang Sinmyeongjo: digits, Latin, circled choice numbers'),
    'hg': ('한양견명조.ttf', HFT, 'Hanyang Gyeonmyeongjo: bold digits'),
    'mj': ('명조.ttf', HFT, '명조: circled Hangul, arrows and shapes'),
    'xt': ('#태고딕.ttf', HFT, '#태고딕: brackets of set headers'),
    'oh': ('HGOLD.ttf', HFT, 'Old Hangul (Hanyang private-use code points)'),
    'po': ('HYPORM.TTF', HANCOM, 'HY Yeopseo: memo-card lettering in figure scenes (optional)'),
    'g': ('UnDotumBold.ttf', FREE, 'Un Dotum Bold (fonts-unfonts-core)'),
    'h': ('UnGraphicBold.ttf', FREE, 'Un Graphic Bold (fonts-unfonts-core)'),
    'ur': ('UnBatang.ttf', FREE, 'Un Batang: Hangul the HY faces lack (fonts-unfonts-core)'),
    'ub': ('UnBatangBold.ttf', FREE, 'Un Batang Bold (fonts-unfonts-core)'),
    'hj': ('batang.ttf', FREE, 'Baekmuk Batang (fonts-baekmuk)'),
    'ud': ('UnDotum.ttf', FREE, 'Un Dotum: fallback of figure scenes (fonts-unfonts-core)'),
    'lr': ('LiberationSerif-Regular.ttf', FREE, 'Liberation Serif: math labels in figure scenes (fonts-liberation)'),
    'li': ('LiberationSerif-Italic.ttf', FREE, 'Liberation Serif Italic (fonts-liberation)'),
    'lb': ('LiberationSerif-Bold.ttf', FREE, 'Liberation Serif Bold: 영어 bold (Times New Roman metrics; fonts-liberation)'),
    'lj': ('LiberationSerif-BoldItalic.ttf', FREE, 'Liberation Serif Bold Italic: 영어 (fonts-liberation)'),
    'lsb': ('LiberationSans-Bold.ttf', FREE, 'Liberation Sans Bold: 영어 notice titles when Arial Black is missing (fonts-liberation)'),
    'ab': ('ariblk.ttf', OPTIONAL, 'Arial Black: 영어 notice titles (optional, your own copy; FONTS.md)'),
    'gaegu': ('Gaegu-Bold.ttf', FREE, 'Gaegu Bold (OFL, Google Fonts): rounded hand lettering in figure scenes (optional)'),
    'lm': ('latinmodern-math.otf', FREE, 'Latin Modern Math: formula symbols the equation font lacks (fonts-lmodern / TeX Live)'),
}


def path(key):
    name, kind, _ = TABLE[key]
    return paths.free_font(name) if kind in (FREE, OPTIONAL) else paths.font(name)


def files(keys=None):
    return {k: path(k) for k in (keys or TABLE)}


def glyph_outlines(fontfile, chars):
    """{char: contours}: each contour a list of [x, y] in em units, y up, curves flattened 8 steps a segment"""
    from fontTools.ttLib import TTFont
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    font = TTFont(fontfile); cmap = font.getBestCmap(); gs = font.getGlyphSet(); upm = font['head'].unitsPerEm
    T = (0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875, 1.0)
    out = {}
    for ch in chars:
        pen = DecomposingRecordingPen(gs); gs[cmap[ord(ch)]].draw(pen)
        contours, cur = [], []
        for op, pts in pen.value:
            if op == 'moveTo':
                cur = [pts[0]]
            elif op == 'lineTo':
                cur.append(pts[0])
            elif op == 'qCurveTo':
                # TrueType quadratic spline: implied on-curve points between consecutive off-curve points
                ctrl = list(pts[:-1]); end = pts[-1]; p0 = cur[-1]
                for i, c in enumerate(ctrl):
                    p2 = end if i == len(ctrl) - 1 else ((c[0] + ctrl[i + 1][0]) / 2, (c[1] + ctrl[i + 1][1]) / 2)
                    for t in T:
                        cur.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * c[0] + t * t * p2[0],
                                    (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * c[1] + t * t * p2[1]))
                    p0 = p2
            elif op == 'curveTo':
                p0, (c1, c2, p3) = cur[-1], pts
                for t in T:
                    cur.append(tuple((1 - t) ** 3 * p0[k] + 3 * (1 - t) ** 2 * t * c1[k] + 3 * (1 - t) * t * t * c2[k] + t ** 3 * p3[k] for k in (0, 1)))
            elif op in ('closePath', 'endPath'):
                if len(cur) > 2:
                    contours.append([[round(x / upm, 5), round(y / upm, 5)] for x, y in cur])
                cur = []
        out[ch] = contours
    return out


def fingerprint(fontfile):
    """what kice depends on in a face, not its bytes (two conversions of the same HFT differ in dates and, through
    skia-pathops versions, in a handful of glyphs by a fraction of a font unit).
    advances: one hash over every mapped code point's advance (must match: the layout is measured in these).
    outlines: 3 hex digits per sample glyph, the samples spread evenly over the mapped code points (at most 2000)."""
    import hashlib
    from fontTools.ttLib import TTFont
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    font = TTFont(fontfile); cmap = font.getBestCmap(); hmtx = font['hmtx']; gs = font.getGlyphSet()
    adv = hashlib.md5(repr(sorted((c, hmtx[g][0]) for c, g in cmap.items())).encode()).hexdigest()[:12]
    cps = sorted(cmap); step = max(1, -(-len(cps) // 2000))
    outl = ''
    for c in cps[::step]:
        pen = DecomposingRecordingPen(gs); gs[cmap[c]].draw(pen)
        outl += hashlib.md5(repr(pen.value).encode()).hexdigest()[:3]
    return dict(glyphs=font['maxp'].numGlyphs, unicodes=len(cmap), upm=font['head'].unitsPerEm, advances=adv, outlines=outl)


def verify(key):
    """(ok, differences) of the face in KICE_FONT_DIR against the one kice was measured with (data/fonts.json).
    Outlines pass when at most 1% of the sample glyphs differ."""
    want = json.load(open(paths.data('fonts.json'), encoding='utf-8'))[key]
    got = fingerprint(path(key))
    diff = {k: (got[k], v) for k, v in want.items() if k != 'outlines' and got[k] != v}
    a, b = got['outlines'], want['outlines']
    n = len(b) // 3
    bad = sum(a[3 * i:3 * i + 3] != b[3 * i:3 * i + 3] for i in range(n)) if len(a) == len(b) else n
    if bad > n // 100:
        diff['outlines'] = (f'{bad} of {n} sample glyphs differ', 'at most 1%')
    return not diff, diff


_outlines = {}


def outlines(key, ch):
    """contours of one glyph of font `key`, cached in KICE_CACHE per font file (name and size)"""
    fontfile = path(key)
    if key not in _outlines:
        cache = os.path.join(paths.cache_dir('outlines'), '%s-%d.json' % (key, os.path.getsize(fontfile)))
        _outlines[key] = (cache, json.load(open(cache, encoding='utf-8')) if os.path.exists(cache) else {})
    cache, table = _outlines[key]
    if ch not in table:
        table.update(glyph_outlines(fontfile, ch))
        tmp = cache + '.tmp'
        json.dump(table, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False)
        os.replace(tmp, cache)
    return table[ch]
