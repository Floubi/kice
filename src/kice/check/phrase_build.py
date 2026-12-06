"""Build the phrase lexicon that `kice check phrase` compares wording with (src/kice/data/phrase.json by default).
usage: python -m kice.check.phrase_build OUT.json PDF|DIR [...]
       python -m kice.check.phrase_build --dump OUT.jsonl PDF|DIR [...]   (the question texts, for measuring only)

Input: KICE math question papers (PDF, 2010학년도~). The paper is read from the PDF's text layer, not from line
files: the PDF keeps a space char at the end of a line when KICE set one there ('조건을 ' / '만족시킨다.'), so the
spacing across line breaks is known, which the line files do not record. Formulas (font HyhwpEQ, and Latin letters
or digits in the text font) become placeholders §V §N §F §E (kice.check.phrase.classify).

The paper name comes from the file name: year (학년도), 6월/9월/수능 and 가형/나형/A형/B형. Papers from 2022학년도 on
are 'new' (the current style), older ones 'old' (supporting evidence); counts are kept apart.
Output, per word group of 1~3 tokens: in how many questions it appears (new, old) and up to three question ids.
Groups seen in one question only are stored as a hash, not as text, so the file cannot be read back into
KICE's sentences."""
import glob, hashlib, json, os, re, sys, collections
import pymupdf
from kice.check import phrase as P

INV = None


def inv():
    global INV
    if INV is None:
        from kice.convert import kiceeq
        INV = dict(kiceeq.INV)
        INV.update({0xE01A + i: chr(0x61 + i) for i in range(26)})     # older papers: upright lower case
    return INV


SESSIONS = ('6월', '9월', '수능')


def paper_label(path):
    """'2024_수능', '2019_6월 가형' from a file name; None if the name has no year or session"""
    b = os.path.basename(path)
    y = re.search(r'(20[0-3]\d)', b); s = next((x for x in SESSIONS if x in b), None)
    if not y or not s: return None
    t = ''
    if int(y.group(1)) <= 2021:
        m = re.search(r'(가|나)형|\((가|나)\)|수리(가|나)|수학_?(가|나)|(A|B)형|수학_?(A|B)|_(A|B)_|수리_?(가|나)', b)
        if m:
            t = ' ' + next(g for g in m.groups() if g) + '형'
    return f'{y.group(1)}_{s}{t}'


def era(label):
    return 'new' if int(label[:4]) >= 2022 else 'old'


HANG = re.compile(r'[가-힣ㄱ-ㅎㅏ-ㅣ]')
TEXT_PUNCT = set(' .,?!:;~·∙•<>〈〉「」『』\'"‘’“”…[]()-')
HEAD = re.compile(r'^\s*(5지선다형|단답형|※.*)\s*$')


def page_rows(page):
    """rows of one page in reading order: (col, y, items) where items are (x0, x1, kind, char)
    kind 't' text, 'm' formula, ' ' space"""
    W = page.rect.width
    chars = []
    for b in page.get_text('rawdict')['blocks']:
        for l in b.get('lines', []):
            for sp in l['spans']:
                eq = 'HyhwpEQ' in sp['font']
                for c in sp['chars']:
                    ch = c['c']; x0, y0, x1, y1 = c['bbox']; oy = c['origin'][1]
                    if sp['size'] > 13.5 or oy > 1075 or oy < 100: continue      # headers, page numbers, copyright
                    if ch == ' ': kind = ' '
                    elif not eq and (HANG.match(ch) or ch in TEXT_PUNCT or ch in '①②③④⑤'): kind = 't'
                    else: kind = 'm'
                    chars.append((x0, x1, oy, kind, ch, sp['size']))
    rows = []
    for col in (0, 1):
        cs = [c for c in chars if (c[0] + c[1]) / 2 < W / 2] if col == 0 else [c for c in chars if (c[0] + c[1]) / 2 >= W / 2]
        base = sorted({round(c[2], 1) for c in cs if c[3] == 't' and c[5] > 9})
        lines = []                                     # text baselines, merged within 2.5pt
        for y in base:
            if lines and y - lines[-1][-1] <= 2.5: lines[-1].append(y)
            else: lines.append([y])
        ys = [sum(l) / len(l) for l in lines]
        groups = collections.defaultdict(list)
        extra = []
        for c in cs:
            if ys:
                j = min(range(len(ys)), key=lambda k: abs(ys[k] - c[2]))
                if abs(ys[j] - c[2]) <= 7.5:
                    groups[j].append(c); continue
            extra.append(c)
        # formula-only rows (display formulas, figure labels): cluster by baseline
        ex = []
        for c in sorted(extra, key=lambda c: c[2]):
            if ex and c[2] - ex[-1][0] <= 4: ex[-1][1].append(c)
            else: ex.append([c[2], [c]])
        allrows = [(ys[j], g) for j, g in groups.items()] + [(y, g) for y, g in ex]
        for y, g in sorted(allrows, key=lambda r: r[0]):
            g = sorted(g, key=lambda c: c[0])
            # fake bold: the same glyph drawn again a fraction of a point to the side
            g = [c for k, c in enumerate(g) if not any(d[4] == c[4] and abs(d[0] - c[0]) < 1.0 for d in g[max(0, k - 3):k])]
            rows.append((col, y, [(c[0], c[1], c[3], c[4]) for c in g]))
    return rows


def row_text(items):
    """a row as text with formulas wrapped in \\x01..\\x02 (their content decoded to LaTeX-like text);
    a word space KICE placed as a gap without a space char (2pt+) becomes a space"""
    out, prev, m = [], None, []
    I = inv()

    def flush():
        if m:
            out.append('\x01' + ''.join(m).strip() + '\x02'); m.clear()
    for x0, x1, k, ch in items:
        if k == 'm':
            m.append(I.get(ord(ch), ch) or ''); prev = (x1, k); continue
        if k == ' ':
            if m: m.append(' ')
            else: out.append(' ')
            prev = (x1, k); continue
        flush()
        if prev and prev[1] == 't' and x0 - prev[0] > 2.0 and out and out[-1] != ' ':
            out.append(' ')
        out.append(ch); prev = (x1, k)
    trailing = bool(items) and items[-1][2] == ' '
    flush()
    s = ''.join(out)
    s = re.sub(r'\x01\s*\x02', '', s)
    return s.rstrip(), trailing


SHORT = {'확률과통계': '확통', '미적분': '미적', '기하': '기하', '미분과적분': '미분과적분', '이산수학': '이산수학', '기하와벡터': '기벡'}
QSTART = re.compile(r'^\s*(\d{1,2})\s*\.(?![\d.])')


def raw_qstart(items):
    s = ''.join(it[3] for it in items[:6])
    m = QSTART.match(s)
    return int(m.group(1)) if m else None


def extract(pdf):
    """questions of one paper: [dict(id, paper, era, text, gluedends)] text = normalized (placeholders)"""
    label = paper_label(pdf)
    doc = pymupdf.open(pdf)
    qs, cur, section, lastno, stop = [], None, '', 0, False
    sec_n = 0
    seen_one = False
    for pn in range(len(doc)):
        page = doc[pn]
        heads = [l for b in page.get_text('dict')['blocks'] for l in b.get('lines', [])
                 if l['spans'] and max(s['size'] for s in l['spans']) > 20]
        name = None
        for l in heads:
            t = ''.join(s['text'] for s in l['spans'])
            mm = re.search(r'(?:^|\()\s*(확률과 ?통계|미적분|기하|미분과 ?적분|이산 ?수학|기하와 ?벡터)\s*(?:\)|$)', t.strip())
            if mm: name = SHORT[mm.group(1).replace(' ', '')]
        for col, y, items in page_rows(page):
            no = raw_qstart(items)
            if no is not None and abs(items[0][0] - (88 if col == 0 else page.rect.width / 2 + 15)) < 8:
                if no == 1 and seen_one: return finish(qs, cur, label)       # a second copy (짝수형) follows
                seen_one |= no == 1
                if no <= lastno:
                    sec_n += 1; section = name or f'선택{sec_n}'
                elif name:
                    section = name                                              # an elective's first page
                stop = False
                if cur: qs.append(cur)
                qid = f'{label} {section + " " if section else ""}{no}'
                cur = dict(id=qid, paper=label, era=era(label), rows=[]); lastno = no
            if cur is None or stop: continue
            txt, trail = row_text(items)
            if re.search(r'확인 ?사항|답안지의 해당란', txt):
                stop = True; continue                       # the closing notice box, not a question
            if not txt.strip() or HEAD.match(txt): continue
            cur['rows'].append((txt, trail))
    return finish(qs, cur, label)


def finish(qs, cur, label):
    if cur: qs.append(cur)
    # some older PDFs drop the space char at line ends: if almost no line that ends in a Hangul letter keeps one,
    # KICE's line breaks there fall between words (it set those papers breaking by word), so join with a space
    ends = [(t, tr) for q in qs for t, tr in q['rows'] if re.search(r'[가-힣]$', t)]
    keep = sum(tr for _, tr in ends) / max(1, len(ends))
    by_word = keep < 0.2
    for q in qs:
        q['ends'] = 'pdf' if not by_word else 'word'
        rows = q.pop('rows')
        parts = []
        for k, (t, trail) in enumerate(rows):
            t = re.sub(r'^\s*\x01?\s*\d{1,2}\s*\x02?\s*\.\s*', '', t) if k == 0 else t
            if re.match(r'^\s*[①②③④⑤]', t): continue                          # choices
            # a line end without a space char between two Hangul letters: \x03, settled by resolve() against
            # how the corpus writes the words inside lines
            parts.append(t + (' ' if trail or by_word else '\x03'))
        s = ''.join(parts).rstrip('\x03')
        s = re.sub(r'\[\s*\x01?\s*[234]\s*\x02?\s*점\s*\]', ' ', s)
        q['text'] = P.from_marked(s)
    return qs


LINE_PARTICLES = ('에서', '으로', '을', '를', '은', '는', '의', '에', '와', '과', '도')
JUNC = re.compile(r'([가-힣]+)\x03([가-힣]+)')


def resolve(questions):
    """settle each line end KICE left without a space char: glue when the corpus writes the joined word inside a
    line, a space when it writes either half as a word and never the joined one, glue otherwise (the PDF's reading).
    Some PDFs drop the space char at a few line ends ('임의로' + '나열할'), so the PDF alone is not enough."""
    inner = collections.Counter()
    for q in questions:
        t = re.sub(r'[가-힣]*\x03[가-힣]*', ' ', q['text'])
        inner.update(re.findall(r'[가-힣]+', t))
    n = collections.Counter()
    for q in questions:
        def fix(m):
            a, b = m.group(1), m.group(2)
            if inner[a + b]: n['glue'] += 1; return a + b
            if inner[a] and inner[b]: n['space'] += 1; return a + ' ' + b
            # a noun and its particle end the line ('남학생을' / '포함하여'), or one half is a word KICE writes and
            # the joined one is not (table cells '합계' / '남학생', '이' / '되어야'): a space
            pa = next((p for p in LINE_PARTICLES if a.endswith(p) and inner[a[:-len(p)]]), None)
            if (pa and inner[b] and len(a) > len(pa) + 1) or inner[a] or inner[b]:
                n['space'] += 1; return a + ' ' + b
            n['glue?'] += 1; return a + b
        t = JUNC.sub(fix, q['text'])
        q['text'] = re.sub(r' ?\x03 ?', ' ', t).strip()
    return n


def pdfs(args):
    out = []
    for a in args:
        out += sorted(glob.glob(os.path.join(a, '*.pdf'))) if os.path.isdir(a) else [a]
    return out


def choose(paths):
    """one file per paper: 홀수형 over 짝수형, question papers only"""
    by = {}
    for p in paths:
        b = os.path.basename(p)
        if re.search(r'정답|해설|답안|mo2010math', b): continue
        lab = paper_label(p)
        if not lab: continue
        if lab in by and ('짝' in b or '홀' in os.path.basename(by[lab])): continue
        by[lab] = p
    return dict(sorted(by.items()))


def h8(s):
    return hashlib.blake2b(s.encode('utf-8'), digest_size=8).hexdigest()


def count(questions):
    """gram -> [new, old, [question indexes]]"""
    C = {}
    for qi, q in enumerate(questions):
        e = 0 if q['era'] == 'new' else 1
        for g in P.question_grams(q['text']):
            v = C.get(g)
            if v is None: v = C[g] = [0, 0, []]
            v[e] += 1
            v[2].append(qi)
    return C


def order_key(q):
    """newest first for the example ids"""
    lab = q['paper']
    return (-int(lab[:4]), {'수능': 0, '9월': 1, '6월': 2}.get(lab.split('_')[1].split()[0], 3))


def build(questions, sources):
    C = count(questions)
    qorder = sorted(range(len(questions)), key=lambda i: order_key(questions[i]))
    rank = {qi: r for r, qi in enumerate(qorder)}
    used = set()
    text, hashed = {}, {}
    for g, (n, o, qi) in C.items():
        ex = sorted(set(qi), key=lambda i: rank[i])[:3]
        used.update(ex)
        if len(g) == 1 or n + o >= 2: text[' '.join(g)] = [n, o, ex]
        else: hashed[h8(' '.join(g))] = [n, o, ex]
    ids = sorted(used)
    remap = {qi: k for k, qi in enumerate(ids)}
    for d in (text, hashed):
        for v in d.values(): v[2] = [remap[i] for i in v[2]]
    papers = collections.Counter(q['paper'] for q in questions)
    return dict(
        about='kice check phrase lexicon: word groups (1~3 tokens, formulas as §V §N §F §E) of KICE math questions, '
              'counted per question; new = 2022학년도~, old = 2010~2021. Groups seen in one question only are hashed '
              '(blake2b 8 bytes of the space-joined tokens). Built by python -m kice.check.phrase_build.',
        version=P.LEX_VERSION,
        questions={'new': sum(q['era'] == 'new' for q in questions), 'old': sum(q['era'] == 'old' for q in questions)},
        papers={'new': sorted(p for p in papers if era(p) == 'new'), 'old': sorted(p for p in papers if era(p) == 'old')},
        per_paper=dict(sorted(papers.items())),
        sources=sorted(os.path.basename(s) for s in sources),
        ids=[questions[i]['id'] for i in ids],
        grams=text, hashed=hashed)


def main():
    a = sys.argv[1:]
    dump = '--dump' in a
    if dump: a.remove('--dump')
    out, srcs = a[0], choose(pdfs(a[1:]))
    qs = []
    for lab, p in srcs.items():
        got = extract(p)
        print(f'{lab:16s} {len(got):3d} questions  {os.path.basename(p)}', file=sys.stderr)
        qs += got
    print('line ends without a space char:', dict(resolve(qs)), file=sys.stderr)
    if dump:
        with open(out, 'w', encoding='utf-8') as f:
            for q in qs: f.write(json.dumps(q, ensure_ascii=False) + '\n')
    else:
        L = build(qs, list(srcs.values()))
        with open(out, 'w', encoding='utf-8') as f:
            json.dump(L, f, ensure_ascii=False, separators=(',', ':'))
        print(f"{out}: {L['questions']} questions, {len(L['grams'])} text groups, {len(L['hashed'])} hashed", file=sys.stderr)


if __name__ == '__main__':
    main()
