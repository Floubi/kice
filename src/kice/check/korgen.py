r"""Check 국어 line files (one file per question) against KICE's writing conventions. Exit 1 if any ERROR.
usage: python -m kice.check.korgen DIR|FILE [...] [--year Y] [--section common|speech|language|all]

Measured on KICE's 15 papers 2022~2026 (840 questions, 0 ERROR); 2027 (3 papers) was the held-out test.
ERROR (KICE does it in every question):
- stem '<n>. …은?' with an optional ' [3점]' at its end; [3점] is the only point mark (2점 is unmarked)
- negative words in the stem (않은 않는 아닌 없는 틀린) underlined: __않은__
- choices ①②③④⑤ once each in order (a picture in the question may hold all of them or the first few)
- every titled box (<<BOX 보기>>, <<BOX 학습 활동>>) is named '<보기>' in the stem or another box, and back
- markers the stem/choices point to (㉠ ⓐ ㉮, ranges ㉠～㉤, [A], (가)) exist in the passage, a box or BRACKETS:
- set header '[n～m] 다음 …/ (가)는 … 물음에 답하시오.', range = the set's questions; members carry <<SAME x>>
- passage markers: each family from ㉠/ⓐ/㉮ in order, once each, the marked words underlined;
  (가)(나)… parts in order; markers drawn in pictures (no text) are allowed where a picture stands in the gap
- a whole section (dir named common/speech/language or --section): numbers 1-34 / 35-45 and [3점] 8 / 2
  (76 / 24 points); from --year 2028 one booklet 'all': 1-45 and [3점] 10 (provisional, from the 2028 sample)
WARN: '～' in the header (KICE used '~' three times), '? [3점]' spacing, choices mixing end punctuation."""
import os, re, sys, json

CIRC = '㉠㉡㉢㉣㉤㉥㉦㉧㉨㉩'
SMALL = 'ⓐⓑⓒⓓⓔⓕⓖⓗⓘⓙ'
CHOICE = '①②③④⑤'
GANA = '가나다라마바사'
TILDE = '[～~∼]'                   # KICE: ～ (U+FF5E); ~ three times (2022_6월, 2024_6월); ∼ in the 2028 sample
MARK = re.compile(r'\*\*|__|\^\^|\[\[|\]\]')


def plain(t):
    """a TR line without its marks (bold, sans, underline, word frame)"""
    return MARK.sub('', t)


def read(path):
    """one line file -> dict(meta, header, passage, question, brackets); body entries are (lineno, indent, text, end)"""
    L = open(path, encoding='utf-8').read().split('\n')
    d = {'path': path, 'meta': {}, 'passage': [], 'question': [], 'brackets': [], 'same': False, 'raw': L}
    part = None
    for i, s in enumerate(L):
        if part is None or re.match(r'^(PAGE|COL|HPAGE|HCOL|HEADER|TOPCUT|BOTTOMCUT|BRACKETS|DIFFS|ANSWER):', s) or s in ('PASSAGE:', 'QUESTION:'):
            m = re.match(r'^([A-Z]+):\s?(.*)$', s)
            if m:
                k = m.group(1)
                if k == 'PASSAGE': part = 'passage'; continue
                if k == 'QUESTION': part = 'question'; continue
                if k == 'BRACKETS': part = 'brackets'; continue
                if k in ('DIFFS', 'ANSWER'): part = 'tail'
                d['meta'][k] = m.group(2)
                continue
        if part == 'brackets':
            m = re.match(r'^\[([A-Z])\]:\s*(\d+)-(\d+)', s.strip())
            if m: d['brackets'].append((m.group(1), int(m.group(2)), int(m.group(3))))
            continue
        if part not in ('passage', 'question'):
            continue
        st = s.strip()
        if not st:
            continue
        if st.startswith('<<'):
            if st.startswith('<<SAME'): d['same'] = True
            d[part].append((i + 1, '<<', st, True))
            continue
        m = re.match(r'^([\d.]+|[A-Z])\|(.*)$', st)
        if not m:
            d[part].append((i + 1, '?', st, True))
            continue
        t = m.group(2)
        end = t.endswith('¶')
        d[part].append((i + 1, m.group(1), t.rstrip('¶'), end))
    h = d['meta'].get('HEADER', 'NONE').replace('⏎', ' ').strip()
    d['header'] = None if h in ('NONE', '') else h
    return d


def paragraphs(lines):
    """join a body's lines into paragraphs: list of (first lineno, text) ; markers '<<..>>' stay paragraphs of their own"""
    out, cur, at = [], [], None
    for ln, ind, t, end in lines:
        if ind == '<<':
            if cur: out.append((at, ' '.join(cur))); cur = []
            out.append((ln, t)); continue
        if not cur: at = ln
        cur.append(t)
        if end:
            out.append((at, ' '.join(cur))); cur = []
    if cur: out.append((at, ' '.join(cur)))
    return out


def qno(d):
    for ln, ind, t, end in d['question']:
        if ind == '<<': continue
        m = re.match(r'^(\d{1,2})\.\s', plain(t))
        return int(m.group(1)) if m else None
    return None


def split_question(d):
    """question body -> stem text (paragraph with the number), boxes [(title, paragraphs)], choices [(ln, mark, text)], other"""
    stem, boxes, choices, other = None, [], [], []
    stack = []                                   # open BOX / TABLE blocks; text goes to the innermost box
    open_stem = False
    for ln, t in paragraphs(d['question']):
        box = next((b for b in reversed(stack) if b is not None), None)
        if t.startswith('<<BOX'):
            # the box name without the converter's pitch / size (<<BOX 보기 p=17.60 s=10.45>>, 2028 sample); a label beside
            # the frame (<<BOX 처음 side=29.0>>) sorts the choices and is not a title the stem names, so it counts as none
            nb = ('' if re.search(r'\bside=', t) else re.sub(r'\s*\b[ps]=[\d.]+', '', t[5:].strip(' >')).strip(), []); boxes.append(nb); stack.append(nb); open_stem = False; continue
        if t.startswith('<<TABLE') or t.startswith('<<RTABLE'):
            stack.append(None); open_stem = False; continue
        if t.startswith('<<END'):
            if stack: stack.pop()
            continue
        if t.startswith('<<'):
            (box[1] if box else other).append((ln, t)); open_stem = False; continue
        p = plain(t)
        if box is not None:
            box[1].append((ln, t)); continue
        if stack:                                # a table outside any box
            other.append((ln, t)); continue
        if stem is None and re.match(r'^\d{1,2}\.\s', p):
            stem = (ln, t); open_stem = not re.search(r'[?？]\s*(\[\d점\])?\s*$', p); continue
        if open_stem and not re.match(r'^\s*[①-⑤]', p):
            stem = (stem[0], stem[1] + ' ' + t)  # a stem the converter cut into two paragraphs
            open_stem = not re.search(r'[?？]\s*(\[\d점\])?\s*$', p); continue
        open_stem = False
        if re.match(r'^\s*[①-⑤]', p):
            for m in re.finditer(r'([①-⑤])([^①-⑤]*)', p):
                choices.append((ln, m.group(1), m.group(2).strip()))
            continue
        other.append((ln, t))
    return stem, boxes, choices, other


def load_dir(dirpath):
    """all question files in a dir, sorted by question number, grouped into sets by their [n～m] header"""
    files = sorted(f for f in os.listdir(dirpath) if f.endswith('.txt'))
    qs = [read(os.path.join(dirpath, f)) for f in files]
    for q in qs: q['no'] = qno(q)
    qs.sort(key=lambda q: (q['no'] is None, q['no'] or 0))
    return qs


def sets(qs):
    """[(header question, [member questions])]: a header '[n～m]' opens a set; questions outside any set stand alone"""
    out, cur, end = [], None, None
    for q in qs:
        m = re.match(r'^\[(\d+)' + TILDE + r'(\d+)\]', q['header'] or '')
        if m:
            cur = (q, [q]); end = int(m.group(2)); out.append(cur); continue
        if cur and q['no'] and end and (q['no'] <= end or q['same']):
            cur[1].append(q); continue          # '<<SAME>>' past the header's range: still this set (the range is wrong)
        cur = None
        out.append((None, [q]))
    return out


# ---- rules. Measured on the 15 KICE papers 2022~2026 (840 questions); an ERROR is a form KICE follows in all of them.
HANG = '㉮㉯㉰㉱㉲㉳㉴'
FAMS = (CIRC, SMALL, HANG)
NEG = r'(않은|않는|아닌|없는|틀린|않았던|않다고)'
SECTIONS = {'common': (1, 34, 8), 'speech': (35, 45, 2), 'language': (35, 45, 2), 'all': (1, 45, 10)}


def norm(s):
    return s.replace('＜', '<').replace('＞', '>')


def refs(s):
    """circled markers a text points to; ranges like ㉠～㉤ count every marker in between"""
    out = set(re.findall('[%s]' % ''.join(FAMS), s))
    for a, b in re.findall('([%s])%s([%s])' % (''.join(FAMS), TILDE, ''.join(FAMS)), s):
        fam = next(f for f in FAMS if a in f)
        if b in fam and fam.index(a) < fam.index(b):
            out |= set(fam[fam.index(a):fam.index(b) + 1])
    return out


def bracket_refs(s):
    out = set(re.findall(r'\[([A-Z])\]', s))
    for a, b in re.findall(r'\[([A-Z])\]' + TILDE + r'\[([A-Z])\]', s):
        out |= {chr(c) for c in range(ord(a), ord(b) + 1)}
    return out


def body_text(lines):
    return ' '.join(t for _, ind, t, _ in lines if ind != '<<')


def has_img(lines):
    return any(ind == '<<' and t.startswith('<<IMG') for _, ind, t, _ in lines)


def pic_markers(mem):
    """markers that may be drawn inside a passage picture: missing from the text where a picture stands in the gap"""
    out = set()
    for fam in FAMS:
        toks = []
        for q in mem:
            for _, ind, t, _ in q['passage']:
                if ind == '<<':
                    if t.startswith('<<IMG'): toks.append('I')
                else:
                    toks += re.findall('[%s]' % fam, plain(t))
        prev, pics = -1, 0
        for x in toks + ['END']:                                 # END: markers after the last text one, in a picture
            if x == 'I': pics += 1; continue
            i = fam.index(x) if x != 'END' else len(fam)
            if pics and i > prev + 1:
                out |= set(fam[prev + 1:i])
            if i > prev: prev = i
            pics = 0
    return out


def check_question(q, ctx):
    """one question; ctx: passage text (marks kept), passage has a picture, bracket labels of its set"""
    out = []
    def e(lvl, ln, msg): out.append((lvl, q['path'], ln, msg))
    stem, boxes, choices, other = split_question(q)
    if not stem:
        e('ERROR', 1, "문항 번호 '<n>. '로 시작하는 발문이 없음")
        return out
    sl, st = stem
    s = norm(plain(st)).strip()
    # number and ending [Q01 Q02]
    if not re.match(r'^\d{1,2}\. \S', s):
        e('ERROR', sl, "발문은 '번호. 발문' 꼴로(번호 뒤 마침표와 한 칸)")
    pts = re.findall(r'\[(\d)점\]', s)
    ask = re.sub(r'\s*\[\d점\]\s*$', '', s)
    if not re.search(r'은\?$', ask):
        e('ERROR', sl, "발문은 '~ 것은?'처럼 '은?'으로 끝냄(평가원 2022~2026 840문항 모두): …%s" % ask[-14:])
    # points [Q03]
    if any(p != '3' for p in pts):
        e('ERROR', sl, "국어 배점 표시는 [3점]만(2점은 표시 없음; 평가원 2022~2026 [3점] 180, 다른 표시 0)")
    if len(pts) > 1:
        e('ERROR', sl, '배점은 한 번만')
    if pts and not re.search(r'\[\d점\]$', s):
        e('ERROR', sl, '배점은 발문 끝, 물음표 뒤에')
    elif pts and not re.search(r'\? \[\d점\]$', s):
        e('WARN', sl, "물음표와 [3점] 사이는 한 칸(평가원 180개 중 179, 1개는 변환 때 붙음)")
    if re.search(r'\[\d점\]', norm(plain(' '.join(t for _, _, t in choices)))):
        e('ERROR', sl, '배점이 선택지에 있음')
    # negatives underlined [Q04]
    for m in re.finditer(NEG, norm(st)):
        a, b = st[:m.start()], st[m.end():]
        if not (a.endswith('__') and b.startswith('__')):
            e('ERROR', sl, "발문의 부정어 '%s'에 밑줄을(평가원 2022~2026 부정 발문 443개 모두 밑줄): __%s__" % (m.group(1), m.group(1)))
    # five choices [Q05]
    qimg = has_img(q['question'])
    allq = body_text(q['question'])
    seq = re.findall('[①-⑤]', plain(allq)[len(plain(st)):] if plain(allq).startswith(plain(st)) else plain(allq))
    if seq != list(CHOICE):
        # choices drawn in a picture: KICE's pictures hold all of them or the first few (2022~2026: 11 all, 2 the first few)
        if not (qimg and len(seq) < 5 and seq == list(CHOICE)[5 - len(seq):]):
            e('ERROR', choices[0][0] if choices else sl, "선택지는 ①②③④⑤ 다섯 개가 차례로 한 번씩(지금 %s)" % (''.join(seq) or '없음'))
    if len(choices) == 5:
        ends = {bool(re.search(r'[.?!]$', t.strip())) for _, _, t in choices}
        if len(ends) > 1:
            e('WARN', choices[0][0], "선택지 끝 문장부호가 섞임(모두 마침표로 끝내거나 모두 없이; 평가원 819문항 중 817, 2개는 변환 찌꺼기)")
    # <보기> and other titled boxes [Q07]
    titles = [b[0] for b in boxes if b[0]]
    qtext = norm(plain(' '.join([t for b in boxes for _, t in b[1]] + [t for _, t in other])))
    img_any = qimg or ctx['img']
    for t in titles:
        if '<%s>' % t not in s and '<%s>' % t not in qtext:
            e('ERROR', sl, "<%s> 상자가 있는데 발문이 '<%s>'를 가리키지 않음(평가원 이름 붙은 상자 225개 모두 발문·상자 안에서 가리킴)" % (t, t))
    out_img = any(t.startswith('<<IMG') for _, t in other)        # a picture outside any box can be the <보기>
    for t in set(re.findall(r'<([^<>]{1,8})>', s)):
        if t not in titles and '<%s>' % t not in norm(plain(ctx['passage'])) and '<%s>' % t not in qtext and not out_img:
            e('ERROR', sl, "발문이 <%s>를 가리키는데 '<<BOX %s>>' 상자가 없음" % (t, t))
    # markers referred to must exist [Q08 Q09 Q10]
    where = norm(plain(ctx['passage'])) + ' ' + qtext          # passage, boxes, tables: where a marker can be defined
    pic = ctx['pic'] if not qimg else set(''.join(FAMS))          # a picture in the question itself can hold any
    for m in sorted(refs(s)):
        if m not in where and m not in pic:
            e('ERROR', sl, "발문이 가리키는 %s가 지문·<보기>에 없음" % m)
    for m in sorted({x for _, _, t in choices for x in refs(plain(t))} - refs(s)):
        if m not in where and m not in s and m not in pic:
            e('ERROR', choices[0][0], "선택지가 가리키는 %s가 지문·발문·<보기>에 없음" % m)
    for lab in sorted(bracket_refs(s)):
        if lab not in ctx['brackets'] and '[%s]' % lab not in where and not (img_any and not ctx['brackets']):
            e('ERROR', sl, "발문이 가리키는 [%s]가 지문(BRACKETS: 줄)·문항에 없음" % lab)
    for lab in sorted(set(re.findall(r'\(([가-마])\)', s))):
        if '(%s)' % lab not in where and not img_any:
            e('ERROR', sl, "발문이 가리키는 (%s)가 지문에 없음" % lab)
    if not ctx['set'] and '윗글' in s:
        e('ERROR', sl, "묶음 머리 [n～m] 없는 단독 문항인데 '윗글'을 가리킴")
    return out


def check_set(hq, mem, year=None):
    """header wording and range, passage markers (order, once each, underlined), (가)(나) parts"""
    out = []
    def e(lvl, ln, msg, q=hq): out.append((lvl, q['path'], ln, msg))
    hl = next((i + 1 for i, x in enumerate(hq['raw']) if x.startswith('HEADER:')), 1)
    h = hq['header']
    m = re.match(r'^\[(\d+)(' + TILDE + r')(\d+)\] (.*)$', h)
    if not m:
        e('ERROR', hl, "묶음 머리는 '[n～m] 다음 글을 읽고 물음에 답하시오.' 꼴로")
        return out
    a, tl, b, body = int(m.group(1)), m.group(2), int(m.group(3)), m.group(4)
    if year and year >= 2028:
        if tl != '∼':                            # provisional: the 2028 sample, 11 of 11
            e('WARN', hl, "범위 물결은 '∼'(2028 예시 11개 모두, 잠정)")
    elif tl != '～':
        e('WARN', hl, "범위 물결은 '～'(평가원 207개 중 204; '~' 3개)")
    # a header broken inside a word ('답하⏎시오.', 2028 sample 28) reads as one word
    if not re.sub(r'\s', '', body).endswith('물음에답하시오.'):
        e('ERROR', hl, "묶음 머리는 '물음에 답하시오.'로 끝냄(평가원 2022~2026 207개 모두)")
    if not re.match(r'(다음|\(가\))', body):
        e('ERROR', hl, "묶음 머리는 '다음 …' 또는 '(가)는 …'으로 시작(평가원 2022~2026 207개 모두)")
    nos = [q['no'] for q in mem]
    if nos != list(range(a, b + 1)):
        e('ERROR', hl, "묶음 머리 [%d～%d]와 묶음 문항 번호 %s가 다름" % (a, b, nos))
    for q in mem[1:]:
        if not q['same'] and not any(ind != '<<' for _, ind, _, _ in q['passage']):
            e('ERROR', 1, "묶음 [%d～%d] 안 문항인데 지문 자리에 '<<SAME x>>'가 없음(단독 문항이면 묶음 범위가 틀림)" % (a, b), q)
    P = ' '.join(body_text(q['passage']) for q in mem)
    pic = pic_markers(mem)
    for fam in FAMS:
        seq = re.findall('[%s]' % fam, plain(P))
        if not seq: continue
        first = list(dict.fromkeys(seq))
        # a marker drawn inside a cropped picture is not in the text: a gap is fine only where a picture stands
        top = max(fam.index(x) for x in first)
        gap_ok = set(fam[:top]) - set(first) <= pic
        inorder = all(fam.index(a) < fam.index(b) for a, b in zip(first, first[1:]))
        if not (inorder and gap_ok):
            e('ERROR', hl, "지문 표지는 %s부터 빠짐없이 차례로(지금 %s; 평가원 2022~2026 지문 %s 모두)" % (fam[0], ''.join(first), '212개'))
        dup = sorted({x for x in seq if seq.count(x) > 1}, key=fam.index)
        if dup:
            e('ERROR', hl, "지문 표지 %s가 두 번 이상(평가원 지문 표지는 한 번씩)" % ''.join(dup))
    for q in mem:
        body = [x for x in q['passage'] if x[1] != '<<']
        for k, (ln, ind, t, end) in enumerate(body):
            for mm in re.finditer('[%s%s]' % (CIRC, SMALL), t):
                rest = t[mm.end():]
                if not rest.strip() and end:
                    continue                                             # a blank to fill (framed box the converter writes as a tab)
                if not rest.strip() and k + 1 < len(body):
                    rest = body[k + 1][2]                                # the marked words start on the next line
                rest = re.sub(r'^(\*\*|\^\^|[\s‘’“”\'"])+', '', rest)
                head = t[:mm.start()]
                framed = head.rstrip().endswith('[[') and rest.startswith(']]')   # a framed blank [[㉠]] / [[ ㉠ ]] to fill in
                if not (rest.startswith('__') or rest.startswith('[[') or head.rstrip().endswith('__') or rest == '' or framed):
                    e('ERROR', ln, "지문 표지 %s 뒤 구절에 밑줄을(평가원 2022~2026 지문 표지 655개 모두)" % mm.group(0), q)
    parts = re.findall(r'(?:^|\s)\*\*\(([가-마])\)', ' '.join(t for q in mem for _, ind, t, _ in q['passage'] if ind != '<<'))
    if parts and parts != list(GANA[:len(parts)]):
        e('ERROR', hl, "지문 (가)(나)… 는 차례로(지금 %s)" % ''.join(parts))
    return out


def check_dir(dirpath, year=None, section=None):
    qs = load_dir(dirpath)
    out = []
    for hq, mem in sets(qs):
        P = ' '.join(body_text(q['passage']) for q in mem)
        ctx = {'passage': P, 'img': any(has_img(q['passage']) for q in mem), 'set': hq is not None, 'pic': pic_markers(mem),
               'brackets': {b[0] for q in mem for b in q['brackets']}}
        if hq: out += check_set(hq, mem, year)
        for q in mem: out += check_question(q, ctx)
    if section:
        lo, hi, n3 = SECTIONS[section]
        first = qs[0]['path'] if qs else dirpath
        nos = [q['no'] for q in qs]
        if nos != list(range(lo, hi + 1)):
            out.append(('ERROR', first, 1, "%s 구역 문항 번호는 %d~%d 차례로(지금 %d문항: %s)" % (section, lo, hi, len(nos), short(nos))))
        k = sum(1 for q in qs if q['no'] and re.search(r'\[3점\]', plain(body_text(q['question']))))
        if k != n3:
            tot = 2 * len(qs) + k
            out.append(('ERROR', first, 1, "%s 구역 [3점]은 %d문항(배점 합 %d점), 지금 %d문항(%d점)" % (section, n3, 2 * (hi - lo + 1) + n3, k, tot)))
    return out


def short(nos):
    return ','.join(str(x) for x in nos[:6]) + (',…' if len(nos) > 6 else '')


def guess_section(dirpath, year):
    parts = os.path.abspath(dirpath).split(os.sep)
    for p in reversed(parts[-3:]):
        if p in SECTIONS: return p
    return None


def guess_year(path):
    m = re.search(r'(?<!\d)(20[2-3]\d)_', os.path.abspath(path))
    return int(m.group(1)) if m else None


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    opt = lambda k: argv[argv.index(k) + 1] if k in argv else None
    year = int(opt('--year')) if opt('--year') else None
    section = opt('--section')
    skip = {opt('--year'), opt('--section')}
    paths = [a for a in argv if not a.startswith('--') and a not in skip]
    nerr = nwarn = nfile = 0
    for p in paths:
        y = year or guess_year(p)
        if os.path.isdir(p):
            sec = section or guess_section(p, y)
            if sec and y and y >= 2028 and sec != 'all':
                sec = 'all'                         # 2028~: one booklet, 45 questions, no electives
            res = check_dir(p, y, sec)
            nfile += len([f for f in os.listdir(p) if f.endswith('.txt')])
        else:
            q = read(p); q['no'] = qno(q)
            hq = q if q['header'] else None
            ctx = {'passage': body_text(q['passage']), 'img': has_img(q['passage']), 'set': hq is not None, 'pic': pic_markers([q]),
                   'brackets': {b[0] for b in q['brackets']}}
            res = (check_set(q, [q], y) if hq and re.match(r'^\[(\d+)' + TILDE + r'\1\]', q['header']) else []) + check_question(q, ctx)
            nfile += 1
        for lvl, f, ln, msg in res:
            print('%s %s:%d %s' % (lvl, os.path.relpath(f) if not os.path.isabs(p) else f, ln, msg))
            nerr += lvl == 'ERROR'; nwarn += lvl == 'WARN'
    print('files %d, errors %d, warnings %d' % (nfile, nerr, nwarn))
    return 1 if nerr else 0


if __name__ == '__main__':
    sys.exit(main())
