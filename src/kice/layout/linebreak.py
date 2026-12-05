"""Rule-based line breaking in the style of the Hangul word processor, fitted on gold line endings.

Rule family (one decision per line):
  1. Keep adding whole words while the line's natural width stays within T1 x column width
     (the surplus is absorbed by squeezing word spaces).
  2. When the next word does not fit: if the gap left on the line is at most S (a share of the
     column width, to be spread over the word spaces), end the line before that word.
  3. Otherwise split the word: take as many of its characters as fit within T2 x column width,
     leaving at least MIN_PART characters on each side (seen in all 43 mid-word breaks of the
     fitting sets: 2 to 4 characters before the break, 2 or more after).
A line never starts with closing punctuation and never ends with an opening bracket.
"""
import itertools, json, os, sys
from kice.layout import typeset as T

ROOM = (T.COLS[0][1] - T.COLS[0][0]) - 2 * T.PAD
NO_START = set('.,!?)]}」』〕”’…·:;%')
NO_END = set('([{「『〔“‘')
MIN_PART = 2


def stream(par):
    """Paragraph as one list of (char, bold) with the spaces the source had between lines."""
    cells, ends = [], []
    for i, ln in enumerate(par['lines']):
        cells += list(zip(ln['text'], ln['bold']))
        ends.append(len(cells))
        if i + 1 < len(par['lines']) and ln['brk'] == 'space':
            cells.append((' ', False))
    return cells, ends


def est(cell):
    """Estimated advance of one cell via typeset.adv (measured KICE widths / font advances)."""
    return T.adv(cell[0], cell[1], T.SIZE)


def width(cells, wf=est):
    return sum(wf(c) for c in cells)


def next_end(cells, start, W, t1, s, t2, wf=est):
    """Index just past the last character of the line that starts at `start`."""
    n, i, nat, end = len(cells), start, 0.0, start
    while i < n:
        j = i
        while j < n and cells[j][0] == ' ':
            j += 1
        k = j
        while k < n and cells[k][0] != ' ':
            k += 1
        w = width(cells[i:k], wf)                    # leading space(s) + word
        if nat + w <= t1 * W or end == start:
            nat += w; end = k; i = k
            continue
        if (W - nat) / W <= s:
            return end
        # split the word at character level
        take, wd = j, nat + width(cells[i:j], wf)
        while take < k and wd + wf(cells[take]) <= t2 * W:
            wd += wf(cells[take]); take += 1
        take = min(take, k - MIN_PART)
        while take > j and (cells[take][0] in NO_START or cells[take - 1][0] in NO_END):
            take -= 1
        return take if take - j >= MIN_PART else end
    return n


def score(paras, t1, s, t2):
    """Teacher-forced: every line starts where the gold line starts. Returns (hits, total, hits on mid-word lines, mid total)."""
    hit = tot = mh = mt = 0
    for p in paras:
        cells, ends = stream(p)
        start = 0
        for li, (ln, e) in enumerate(zip(p['lines'], ends)):
            W = ROOM - ln['indent'] * T.HAN
            ok = next_end(cells, start, W, t1, s, t2) == e
            hit += ok; tot += 1
            if ln['brk'] == 'mid' and li + 1 < len(p['lines']):
                mh += ok; mt += 1
            start = e + (1 if e < len(cells) and cells[e][0] == ' ' else 0)
    return hit, tot, mh, mt


def free_run(paras, t1, s, t2):
    """Break whole paragraphs with no help and count lines whose ending matches gold."""
    hit = tot = 0
    for p in paras:
        cells, ends = stream(p)
        start, got, li = 0, [], 0
        while start < len(cells):
            ind = p['lines'][0]['indent'] if li == 0 else p['lines'][min(li, len(p['lines']) - 1)]['indent']
            e = next_end(cells, start, ROOM - ind * T.HAN, t1, s, t2)
            got.append(e); li += 1
            start = e + (1 if e < len(cells) and cells[e][0] == ' ' else 0)
        hit += len(set(got) & set(ends)); tot += len(ends)
    return hit, tot


if __name__ == '__main__':
    paras = json.load(open(sys.argv[1], encoding='utf-8'))
    test_pages = set(sys.argv[2].split(','))
    train = [p for p in paras if p['page'] not in test_pages]
    test = [p for p in paras if p['page'] in test_pages]
    grid = itertools.product([1.02 + 0.005 * i for i in range(0, 6)],
                             [0.03 + 0.005 * i for i in range(0, 15)],
                             [1.0 + 0.01 * i for i in range(0, 6)])
    best = max(((score(train, *g)[0], g) for g in grid), key=lambda x: x[0])
    g = best[1]
    print('fit on train: T1=%.3f S=%.2f T2=%.2f' % g)
    for name, ps in (('train', train), ('test', test)):
        h, t, mh, mt = score(ps, *g)
        fh, ft = free_run(ps, *g)
        print(f'{name}: line endings right {h}/{t} ({h/t:.1%}) | mid-word lines right {mh}/{mt} | unaided run {fh}/{ft} ({fh/ft:.1%})')
    # baseline: the earlier word-only rule (threshold 1.031, never split a word)
    for name, ps in (('train', train), ('test', test)):
        h, t, mh, mt = score(ps, 1.031, 9.0, 1.0)
        print(f'baseline word-only 1.031 {name}: {h}/{t} ({h/t:.1%})')
    json.dump(dict(T1=g[0], S=g[1], T2=g[2], fit_on=os.path.basename(sys.argv[1]) + ' minus pages ' + sys.argv[2]),
              open(os.path.join(os.path.dirname(sys.argv[1]), 'rule.json'), 'w'))
