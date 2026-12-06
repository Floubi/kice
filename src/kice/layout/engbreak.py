"""영어 AUTO_BREAK=2: break an English paper's paragraphs into lines the way KICE does, and set its choices in rows.

A paragraph is the run of a line file's text lines up to its '¶' (KICE's own files, joined again) or one source line
(your own questions; 'a/b|' gives the first line's indent a and the next lines' b, as in 국어). The rule, measured on
the 2022~2025 papers (work scripts in ebreak-20261206/work):
  - KICE does not hyphenate (2 of about 7,000 line ends are a '-'); it may break after a '―' set against a word
    (10 times). So words are cut at spaces and after such a dash only.
  - It fills each line with words at their natural widths and starts a new line at the first word that does not fit:
    with BRK_EN_ALLOW pt of give for English (tune 1734 -> 1791 lines of 3447, check 717 -> 735 of 1440 over 0 pt)
    and BRK_KO_SHRINK pt per space for Korean lines (a Korean space shrinks from 5.28; 927 of 1003 breaks).
  - A word's width: the glyph advances, the Liberation kern pairs (KICE kerns its Times New Roman the same way) and
    KICE's own corrections (BRK_TRACK, BRK_CHAR, BRK_PAIR): median error 0.004 pt per word against KICE's glyphs.
  - Some words never part: a circled ①~⑤ in running text never starts or ends a line (3574 mid-line), a label
    (a)~(e) / (A)~(E) never ends one, and '( ④ )' is one unit.
  - A question's five choices: in one row, 3+2, 2+2+1 or one a line, by the widest choice's natural width
    (CHOICE_ROWS: 429 of 445 questions 2022~2025, 179 of 185 in 2026~2027); a choice wider than the column wraps.
  - KICE's editors squeeze single lines by hand (letter tracking -0.07 to -0.33 pt) to pull back the next line's first
    word, in about half of the passage paragraphs. Where they do follows the word's length against the overflow
    (BRK_PULL_A, BRK_PULL_C): passage and box free-run lines tune 2405 -> 2609 of 4616, check 952 -> 1101 of 2003.
    Searching the whole paragraph for fewest lines, least squeeze or no short last line matched fewer (tune 2460).
Footnotes (ind R), centred lines (ind C), lines with a tab and tables keep their source lines."""
import re
from kice.values import eng as V

MARKS = re.compile(r'(\{\{BLANK [\d.]+\}\}|\\\*|\\_|\*\*|~~|~\*|!!|@@|\^\^|__|\[\[|\]\]|\$\^\{[^}]*\}\$|\$_\{[^}]*\}\$|\t)')
TOGGLE = {'**': 'b', '~~': 'i', '!!': 'a', '@@': 'n', '^^': 'g', '__': 'u'}
OPEN = [('b', '**'), ('i', '~~'), ('a', '!!'), ('n', '@@'), ('g', '^^'), ('u', '__')]
HANGUL = re.compile(r'[가-힣]')
CIRC = '①②③④⑤'
LABEL = re.compile(r'^\(([a-e]|[A-E])\)$')
NUM = re.compile(r'^(\*\*)?\d+\.(\*\*)?\s*')
WIDTH = V.COLS[0][1] - V.COLS[0][0]


# ---------------------------------------------------------------- text -> items -> words

def items(text):
    """a paragraph's TR text -> [(raw, ch, style)]: one per visible character (a blank, a raised or lowered group:
    one item); style dict as eng.cells. Marks are folded into the styles (lines are written back with their own)."""
    st = dict(b=False, i=False, a=False, n=False, g=False, u=False, f=False)
    out = []
    for part in MARKS.split(text):
        if not part:
            continue
        if part.startswith('{{BLANK'):
            out.append((part, 'BLANK', dict(st, w=float(part[8:-2]))))
        elif part in ('\\*', '\\_'):
            out.append((part, part[1], dict(st)))
        elif part in TOGGLE:
            st[TOGGLE[part]] = not st[TOGGLE[part]]
        elif part == '~*':
            st['b'] = st['i'] = not (st['b'] and st['i'])
        elif part in ('[[', ']]'):
            st['f'] = part == '[['
        elif part[0] == '$':
            out.append((part, 'SUP', dict(st, sup=part[1], chars=part[3:-2])))
        else:
            for ch in part:
                out.append((ch, ch, dict(st)))
    return out


def words(its):
    """items -> words: [dict(items, sp)] where sp = a space before it. A word also ends after a '―' set against it
    (KICE breaks there; the next word follows with no space)."""
    out, cur, sp = [], [], False
    for it in its:
        if it[1] == ' ':
            if cur:
                out.append(dict(items=cur, sp=sp))
                cur = []
            sp = True
            continue
        cur.append(it)
        if it[1] == '―':
            out.append(dict(items=cur, sp=sp))
            cur, sp = [], False
    if cur:
        out.append(dict(items=cur, sp=sp))
    if out:
        out[0]['sp'] = False
    for w in out:
        w['t'] = ''.join(i[1] if i[1] not in ('BLANK', 'SUP') else '_' for i in w['items'])
    return out


_KERN = {}


def kern(key):
    """the font's kern pairs {(a, b): em}; KICE's Times New Roman kerns as Liberation Serif does"""
    if key not in _KERN:
        d = {}
        try:
            from fontTools.ttLib import TTFont
            from kice import fonts
            f = TTFont(fonts.path(key))
            if 'kern' in f:
                upm = f['head'].unitsPerEm
                inv = {}
                for cp, gn in f.getBestCmap().items():
                    inv.setdefault(gn, []).append(cp)
                for sub in f['kern'].kernTables:
                    for (a, b), v in sub.kernTable.items():
                        for ca in inv.get(a, ()):
                            for cb in inv.get(b, ()):
                                d[(chr(ca), chr(cb))] = v / upm
        except Exception:
            d = {}
        _KERN[key] = d
    return _KERN[key]


def word_w(w, kind='en'):
    """a word's printed width as KICE sets it"""
    from kice.layout import eng as E
    cs = []
    for raw, ch, s in w['items']:
        if ch == 'BLANK':
            cs.append((ch, s['w'], None, 0))
        elif ch == 'SUP':
            ss = dict(s, sup=s['sup'])
            cs.append((ch, sum(E.advance(c, ss, kind) for c in s['chars']), None, 0))
        else:
            key, size, _ = E.face(ch, s, kind)
            cs.append((ch, E.advance(ch, s, kind), key, size))
    t = 0.0
    for i, (ch, a, key, size) in enumerate(cs):
        t += a
        if key is None or i + 1 == len(cs):
            continue
        nch, _, nkey, _ = cs[i + 1]
        t += V.BRK_CHAR.get(key + ' ' + ch, V.BRK_TRACK)
        if nkey is not None:
            t += V.BRK_PAIR.get(key + ' ' + ch + nch, 0.0)
        if nkey == key and key in ('lr', 'lb', 'li', 'lj'):
            t += kern(key).get((ch, nch), 0.0) * size
    return t


def units(ws):
    """words -> units that KICE never breaks inside: [dict(w, sp, a, b)] (a, b: word indices)"""
    glue = [False] * len(ws)
    for i, w in enumerate(ws):
        t = w['t']
        if LABEL.match(t) or t == '(':
            glue[i] = True
        if t in CIRC:
            glue[i] = True
            if i:
                glue[i - 1] = True
        if t == ')' and i:
            glue[i - 1] = True
    out, i = [], 0
    while i < len(ws):
        j = i
        while glue[j] and j + 1 < len(ws):
            j += 1
        out.append(dict(a=i, b=j + 1, sp=ws[i]['sp'], n=sum(len(ws[k]['items']) for k in range(i, j + 1))))
        i = j + 1
    return out


def space(ko):
    return V.SPACE_KO if ko else V.BRK_SPACE_EN


def fit(U, k, room, ko):
    """how many units from k fit a line of room pt (at least one)"""
    sp = space(ko)
    W, n = 0.0, 0
    for i in range(k, len(U)):
        u = U[i]
        gap = sp if (i > k and u['sp']) else 0.0
        W2 = W + gap + u['w']
        n2 = n + (i > k and u['sp'])
        ok = W2 - n2 * V.BRK_KO_SHRINK <= room + 1e-6 if ko else W2 <= room + V.BRK_EN_ALLOW + 1e-6
        if i > k and not ok:
            return i - k
        W, n = W2, n2
    return len(U) - k


def over(U, k, e, room, ko):
    """how far (pt) units k..e-1 run past the line's give: room + BRK_EN_ALLOW, or BRK_KO_SHRINK a space"""
    sp = space(ko)
    W = sum(U[i]['w'] + (sp if i > k and U[i]['sp'] else 0.0) for i in range(k, e))
    nsp = sum(1 for i in range(k + 1, e) if U[i]['sp'])
    return W - nsp * V.BRK_KO_SHRINK - room if ko else W - room - V.BRK_EN_ALLOW


def pull(U, k, e, room, ko):
    """KICE's editors squeeze a line by hand to pull back the word that would start the next one: the longer the
    word, the more they squeeze for it. Pulled when its overflow is at most BRK_PULL_A + BRK_PULL_C pt per glyph of
    the word (so never a word of 5 glyphs or fewer)."""
    return e < len(U) and over(U, k, e + 1, room, ko) <= V.BRK_PULL_A + V.BRK_PULL_C * U[e]['n']


def lay(U, rooms, ko, starts=None):
    """units -> lines [(a, b)] in unit indices; rooms[i]: room of line i (the last repeats). starts (measuring):
    begin each line at the given unit, as KICE did (teacher-forced)"""
    out, k, li = [], 0, 0
    while k < len(U):
        if starts is not None:
            if li >= len(starts):
                break
            k = starts[li]
        room = rooms[min(li, len(rooms) - 1)]
        n = fit(U, k, room, ko)
        if pull(U, k, k + n, room, ko):
            n += 1
        out.append((k, k + n))
        k += n
        li += 1
    return out


# ---------------------------------------------------------------- writing lines back

def write(its):
    """items -> TR text with its marks, opened and closed within the line"""
    st = dict(b=False, i=False, a=False, n=False, g=False, u=False, f=False)
    out = []

    def to(s):
        for k, m in OPEN:
            if st[k] != s.get(k, False):
                out.append(m)
                st[k] = not st[k]
        if st['f'] != s.get('f', False):
            out.append('[[' if s.get('f') else ']]')
            st['f'] = s.get('f', False)
    for n, (raw, ch, s) in enumerate(its):
        if ch == ' ':
            # a mark the next word drops is closed before the space ('~~unification~~ of')
            nxt = next((x[2] for x in its[n + 1:] if x[1] != ' '), {})
            to({k: st[k] and nxt.get(k, False) for k in st})
        else:
            to(s)
        out.append(raw)
    to({})
    return ''.join(out)


# ---------------------------------------------------------------- paragraphs of a line file

def split_ind(ind):
    a, _, b = ind.partition('/')
    return a, (b or None)


def is_text(ln):
    return '|' in ln and not ln.startswith(('<<', '~')) and re.match(r'^[\d./RC]+\|', ln) is not None


def paragraphs(lines, ctx):
    """raw lines -> [(kind, i, j)]: 'para' for a run of text lines [i, j) that is re-broken, 'keep' for one that is
    not. A run ends at '¶', at a non-text line, or where a later line starts with indent 1 (a passage under a stem
    whose line the file did not end)."""
    out, i, n = [], 0, len(lines)
    intable = False
    while i < n:
        ln = lines[i]
        if ln.startswith('<<TABLE'):
            intable = True
        if ln == '<<END>>':
            intable = False
        if intable or not is_text(ln):
            out.append(('keep', i, i + 1))
            i += 1
            continue
        j = i
        while j < n and is_text(lines[j]):
            if j > i and split_ind(lines[j].split('|', 1)[0])[0] == '1':
                break
            j += 1
            if lines[j - 1].endswith('¶'):
                break
        run = lines[i:j]
        inds = [split_ind(l.split('|', 1)[0])[0] for l in run]
        texts = [l.split('|', 1)[1] for l in run]
        # footnotes keep their lines: 'R' ones, and the '\*word: 뜻' lines some files place by a measured indent
        if any(x in ('R', 'C') for x in inds) or any('\t' in t or '‖' in t for t in texts) or texts[0].startswith('\\*'):
            out.append(('keep', i, j))
        else:
            out.append(('para', i, j))
        i = j
    return out


def join(texts):
    """a paragraph's lines -> one text: a space between lines, none after a '―' or '-' set against a word; a mark
    closed at a line's end and opened again on the next is dropped (the line files close every mark per line)"""
    t = ''
    for k, x in enumerate(texts):
        x = x.rstrip('¶')
        if k:
            prev = re.sub(r'(\*\*|~~|~\*|!!|@@|\^\^|__|\]\])+$', '', t)
            sep = '' if re.search(r'\S[―-]$', prev) else ' '
            m1 = re.search(r'(\*\*|~~|~\*|!!|@@|\^\^|__)+$', t)
            m2 = re.match(r'(\*\*|~~|~\*|!!|@@|\^\^|__)+', x)
            if m1 and m2 and m1.group(0) == m2.group(0):
                t, x = t[:m1.start()], x[m2.end():]
            t += sep
        t += x
    return t


def rooms_of(ind_a, ind_b, inbox, notice, num_digits=None, frame=False):
    """room (pt) of a paragraph's first line and of its next lines"""
    def room(ind, first):
        if frame:
            return V.FRAME_X[1] - V.FRAME_X[0] - ind * V.IND
        if notice:
            left = V.NOTICE_X[0] + V.NOTICE_TEXT + ind * V.IND
            return V.NOTICE_X[1] - V.NOTICE_TEXT - left
        left, right = V.TEXT_X + ind * V.IND, WIDTH
        if first and num_digits:
            left = V.NUM_TEXT[num_digits]
        if inbox:
            left += V.BOX_IN
            right -= V.BOX_IN_R
        return right - left
    return [room(ind_a, True), room(ind_b, False)]


def num_ind(x):
    try:
        return float(x)
    except ValueError:
        return 0.0


class Para:
    """one paragraph ready to break: its units with widths and its rooms"""

    def __init__(self, run, ctx, first_q_line, inbox, frame=False):
        a0, b0 = split_ind(run[0].split('|', 1)[0])
        texts = [l.split('|', 1)[1] for l in run]
        self.end = texts[-1].endswith('¶')
        self.prefix = ''
        num_digits = None
        if first_q_line:
            m = NUM.match(texts[0])
            if m:
                self.prefix = m.group(0)
                num_digits = 2 if len(re.sub(r'\D', '', m.group(0))) > 1 else 1
                texts[0] = texts[0][m.end():]
        if b0 is None:
            b0 = split_ind(run[1].split('|', 1)[0])[0] if len(run) > 1 else '0'
        self.ind = (a0, b0)
        self.text = join(texts)
        its = items(self.text)
        self.ko = any(HANGUL.match(i[1]) for i in its)
        self.notice = '@@' in self.text
        self.ws = words(its)
        for w in self.ws:
            w['w'] = word_w(w)
        self.U = units(self.ws)
        sp = space(self.ko)
        for u in self.U:
            u['w'] = sum(self.ws[k]['w'] for k in range(u['a'], u['b'])) + sum(
                sp for k in range(u['a'] + 1, u['b']) if self.ws[k]['sp'])
        self.rooms = rooms_of(num_ind(a0), num_ind(b0), inbox, self.notice, num_digits, frame)

    def lines(self, spans=None):
        """-> raw lines"""
        spans = spans or lay(self.U, self.rooms, self.ko)
        if not spans:           # a number line with nothing after it ('36.' over a set's passage)
            return [f"{self.ind[0]}|{self.prefix.rstrip()}{'¶' if self.end else ''}"]
        out = []
        for li, (a, b) in enumerate(spans):
            its = []
            for k in range(self.U[a]['a'], self.U[b - 1]['b']):
                w = self.ws[k]
                if its and w['sp']:
                    its.append((' ', ' ', {}))
                its += w['items']
            t = write(its)
            if li == 0:
                t = self.prefix + t
            if li == len(spans) - 1 and self.end:
                t += '¶'
            out.append(f"{self.ind[0] if li == 0 else self.ind[1]}|{t}")
        return out


# ---------------------------------------------------------------- choices

CHOICE_START = re.compile(r'^(?:\*\*|~~|__)*[①②③④⑤]')


def choice_block(lines, i):
    """the end j of a choice block starting at line i (each line one or more whole choices ①~⑤ in order, every
    line a paragraph of its own, or one choice running over lines), else None"""
    from kice.layout import engtr
    marks, j = [], i
    while j < len(lines) and is_text(lines[j]):
        t = lines[j].split('|', 1)[1]
        p = engtr.plain(t)
        if not CHOICE_START.match(p) or '‖' in t:
            break
        # a choice running over lines: its next lines start without a mark
        k = j
        while not lines[k].endswith('¶') and k + 1 < len(lines) and is_text(lines[k + 1]) \
                and not CHOICE_START.match(engtr.plain(lines[k + 1].split('|', 1)[1])):
            k += 1
        seg = ' '.join(engtr.plain(lines[x].split('|', 1)[1]) for x in range(j, k + 1))
        ms = re.findall(r'(?:^|\s)([①②③④⑤])', seg)
        if k > j and len(ms) != 1:
            return None         # statements run on in one paragraph (a chart question): an ordinary paragraph
        marks += ms
        j = k + 1
        if marks == list(CIRC):
            return j
    return None


def choices(run, ctx):
    """a choice block's raw lines -> the five choices [(mark, items)]"""
    text = ' '.join(l.split('|', 1)[1].rstrip('¶') for l in run)
    its = items(text.replace('\t', ' '))
    out, cur = [], None
    for it in its:
        if it[1] in CIRC:
            cur = [it[1], []]
            out.append(cur)
        elif cur is not None:
            cur[1].append(it)
    for c in out:
        while c[1] and c[1][0][1] == ' ':
            c[1].pop(0)
        while c[1] and c[1][-1][1] == ' ':
            c[1].pop()
        # several spaces in a row (a tab replaced) count as one
        k = 1
        while k < len(c[1]):
            if c[1][k][1] == ' ' and c[1][k - 1][1] == ' ':
                c[1].pop(k)
            else:
                k += 1
    return out


def natural(its):
    from kice.layout import eng as E
    t = 0.0
    sp = V.SPACE_KO if any(HANGUL.match(i[1]) for i in its) else V.SPACE_EN
    for raw, ch, s in its:
        if ch == ' ':
            t += sp
        elif ch == 'BLANK':
            t += s['w']
        elif ch == 'SUP':
            t += sum(E.advance(c, dict(s), 'choice') for c in s['chars'])
        else:
            t += E.advance(ch, s, 'choice')
    return t


def set_choices(run, ctx, q=None):
    cs = choices(run, ctx)
    w = max(natural(its) for m, its in cs)
    a, b, c = V.CHOICE_ROWS
    per = 5 if w <= a else 3 if w <= b else 2 if w <= c else 1
    per = min(per, V.CHOICE_ROWS_MIN.get(q, 5))
    rows = {5: [[0, 1, 2, 3, 4]], 3: [[0, 1, 2], [3, 4]], 2: [[0, 1], [2, 3], [4]], 1: [[0], [1], [2], [3], [4]]}[per]
    out = []
    room = WIDTH - V.TEXT_X
    for r in rows:
        if len(r) == 1 and natural(cs[r[0]][1]) > V.CHOICE_WRAP:
            # a choice too wide to squeeze runs on under its mark's left edge
            m, its = cs[r[0]]
            p = Para.__new__(Para)
            p.prefix, p.end, p.ind = m + ' ', True, ('0', '0')
            p.ko = any(HANGUL.match(i[1]) for i in its)
            p.notice = False
            p.ws = words(its)
            for x in p.ws:
                x['w'] = word_w(x)
            p.U = units(p.ws)
            sp = space(p.ko)
            for u in p.U:
                u['w'] = sum(p.ws[k]['w'] for k in range(u['a'], u['b'])) + sum(
                    sp for k in range(u['a'] + 1, u['b']) if p.ws[k]['sp'])
            p.rooms = [room - V.CHOICE_GAP, room]
            out += p.lines()
            continue
        out.append('0|' + ' '.join(cs[k][0] + ' ' + write(cs[k][1]) for k in r) + '¶')
    return out


# ---------------------------------------------------------------- a line file's part

def rebreak(lines, ctx, q, frame=False):
    """raw lines of a passage ('P') or question ('Q') -> the same with KICE's line breaks made by rule. frame: the
    passage is set in the frame of the [41~42] and [43~45] sets (its lines have no <<BOX>> in the files)"""
    out, depth, i = [], 0, 0
    first = ctx == 'Q'
    parts = paragraphs(lines, ctx)
    pi = 0
    while pi < len(parts):
        kind, i, j = parts[pi]
        ln = lines[i]
        if kind == 'keep':
            if ln.startswith('<<BOX'):
                depth += 1
            elif ln == '<<END>>' and depth:
                depth -= 1
            out += lines[i:j]
            if is_text(ln):
                first = False
            pi += 1
            continue
        if ctx == 'Q' and not first:
            e = choice_block(lines, i)
            if e is not None and all(parts[x][0] == 'para' for x in range(pi, len(parts)) if parts[x][1] < e):
                out += set_choices(lines[i:e], ctx, q)
                while pi < len(parts) and parts[pi][1] < e:
                    pi += 1
                continue
        p = Para(lines[i:j], ctx, first, depth > 0, frame)
        out += p.lines()
        first = False
        pi += 1
    return out
