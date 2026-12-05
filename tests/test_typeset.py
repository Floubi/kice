"""Typesetter cases A1, A4, A6~A11, D and N. Each case is a small line-file folder set by the
engine in a subprocess (STYLE=kice-math, AUTO_BREAK=2 as for generated problems), checked on the PDF, DUMP_LINES and
REPORT. Case N and part of D use KICE papers from KICE_CORPUS (skipped when it is not set).
Run: python tests/test_typeset.py [CASE ...]   (about a minute; prints 'all passed' at the end)"""
import json, os, re, shutil, sys, tempfile
import pymupdf as f
import kicetest
ONLY = sys.argv[1:]
fails, done = [], []
TMP = tempfile.mkdtemp(prefix='kicetest-')
HEAD = 'PAGE: ?\nHEADER: NONE\nTOPCUT: no\nBOTTOMCUT: no\nPASSAGE:\n<<SAME x>>\nQUESTION:\n'
FOOT = '\nBRACKETS:\n(none)\nDIFFS:\n(none)\n'


def check(name, got, want):
    done.append(name)
    if got != want:
        fails.append(f'{name}: got {got!r}, want {want!r}')


def plain(n, pts=3):
    return (f'0|{n}. 함수 $f(x)=x^{{2}}+{n}$ 에 대하여 $f(1)$ 의 값은? [{pts}점]¶\n'
            '0|① $1$ ② $2$ ③ $3$ ④ $4$ ⑤ $5$¶')


def short(n):
    return f'0|{n}. $f(1)$ 의 값을 구하시오. [3점]¶'


def run(name, qs, env=None, raw=None):
    """qs: {number: body lines}; raw: {file name: whole file text}. -> (pdf, report, dump, stderr, rc)"""
    d = os.path.join(TMP, name, 'tr')
    os.makedirs(d, exist_ok=True)
    for n, body in (qs or {}).items():
        open(f'{d}/Q{n:02d}_01.lines.txt', 'w', encoding='utf-8').write(HEAD + body + FOOT)
    for fn, txt in (raw or {}).items():
        open(f'{d}/{fn}', 'w', encoding='utf-8').write(txt)
    o = os.path.join(TMP, name, 'out.pdf')
    e = dict(os.environ, STYLE='kice-math', EXAM_YEAR='2026', AUTO_BREAK='2', REPORT=o[:-4] + '.json',
             DUMP_LINES=o[:-4] + '.lines.json')
    e.update(env or {})
    r = kicetest.run(['-m', 'kice.layout.typeset', o, d], **e)
    rep = json.load(open(o[:-4] + '.json')) if os.path.exists(o[:-4] + '.json') else {}
    dump = json.load(open(o[:-4] + '.lines.json')) if os.path.exists(o[:-4] + '.lines.json') else []
    return (f.open(o) if os.path.exists(o) and r.returncode == 0 else None), rep, dump, r.stderr, r.returncode


def qrep(rep, n):
    return next((q for q in rep.get('questions', []) if q['q'] == n), {})


def want(case):
    return not ONLY or case in ONLY


def lines_of(dump, q):
    return [x for x in dump if x[0] == 'line' and x[1] == q]


# ---- A1: a one-line paragraph 0~50pt over its room is broken by the KICE rule (BRK_C: 0.5pt for 2026, AUTO_BREAK=2), not crushed ----------------
if want('A1'):
    t = "0|1. 다항함수 $f(x)=x^{3}-3x+1$ 에 대하여 $f'(2)+f(1)$ 의 값은? [3점]¶\n0|① $1$ ② $2$ ③ $3$ ④ $4$ ⑤ $5$¶"
    pdf, rep, dump, err, rc = run('A1', {1: t})
    ys = sorted({x[4] for x in lines_of(dump, 1)})
    check('A1 slightly overfull one-line stem is broken into two lines (+ the choice row)', len(ys), 3)
    check('A1 no line squeezed past KICE (pair squeeze <= 0.3pt)', qrep(rep, 1).get('max_squeeze_pair', 9) <= 0.3, True)

# ---- A4: display formulas -------------------------------------------------------------------------------------------
if want('A4'):
    wide = r'$f(x)=x^{4}+2x^{3}-5x^{2}+7x-11+\frac{1}{x}+\frac{3}{x^{2}}+\frac{5}{x^{3}}+\frac{7}{x^{4}}+\frac{9}{x^{5}}$'
    many = r'$f(1)=2x+3y+4z$, $f(2)=5x+6y+7z$, $f(3)=8x+9y+10z$, $f(4)=11x+12y$'
    t = (f'0|2. 함수 $f(x)$ 가 다음과 같다.¶\n1|{wide}¶\n1|이 함수와 다음 식을 보자.¶\n1|{many}¶\n'
         '1|따라서 두 함수 $f(x)$ 와 $g(x)$ 에 대하여 다음 등식이 모두 성립함을 알 수 있다. $f(1)=2$, $g(1)=3$, $h(1)=4$, '
         '$k(1)=5$, $p(1)=6$, $q(1)=7$¶\n1|$f(3)$ 의 값은? [4점]¶\n0|① $1$ ② $2$ ③ $3$ ④ $4$ ⑤ $5$¶')
    pdf, rep, dump, err, rc = run('A4', {2: t})
    ls = lines_of(dump, 2)
    w = [x for x in ls if x[5].startswith('$f(x)=x^{4}')]
    check('A4 wide display set (one line)', len(w), 1)
    rq = qrep(rep, 2)
    wl = [l for l in rq.get('lines', []) if l['text'].startswith('$f(x)=x^{4}')]
    check('A4 wide display stays in the column (over <= 0)', bool(wl) and wl[0]['over'] <= 0.0 and wl[0]['hs'] == 1.0, True)
    m = [x for x in ls if x[5].startswith('$f(') and 'x+' in x[5] and 'y' in x[5]]
    check('A4 multi-formula display too wide for the room is broken at a comma (2 display lines)', len(m), 2)
    ml = [l for l in rq.get('lines', []) if re.match(r'\$f\(\d\)=', l['text'])]
    check('A4 broken display lines fit (over <= 0)', bool(ml) and max(l['over'] for l in ml) <= 0.0, True)
    check('A4 broken display lines start at 40.6', sorted({round(x[3] - 87.9, 1) for x in m}), [40.6])
    # a wrapped tail made of formulas and commas only is not promoted to a display
    tail = [x for x in ls if 'q(1)=7' in x[5]]
    check('A4 (setup) the paragraph wraps before its last formulas', bool(tail) and not tail[0][5].startswith('따라서'), True)
    check('A4 wrapped formula-only tail stays at the text edge (not 40.6)', [round(x[3] - 87.9, 1) for x in tail][:1] in ([11.3], [11.85]), True)
    # DISP_COMMA is in natural(): a displayed 'a, b' measures what draw_line sets
    os.environ['STYLE'] = 'kice-math'
    from kice.layout import typeset as T
    a = T.Line(0, '$f(1)=2$, $g(1)=3$', True); b = T.copy.copy(a); b.disp = True
    check('A4 natural() of a display counts its comma room (5.4)', round(b.natural() - a.natural(), 2), round(T.DISP_COMMA, 2))

# ---- A6: right-floated 표준정규분포표 ---------------------------------------------------------------------------------
if want('A6'):
    tbl = '\n'.join(['<<RTABLE>>', '0|$z$‖$P(0\\le Z\\le z)$¶', '0|$0.5$‖$0.191$¶', '0|$1.0$‖$0.341$¶', '0|$1.5$‖$0.433$¶',
                     '0|$2.0$‖$0.477$¶', '0|$2.5$‖$0.494$¶', '0|$3.0$‖$0.499$¶', '<<END>>'])
    t = ('0|29. 어느 공장에서 생산하는 제품의 무게는 평균이 $m$, 표준편차가 $4$ 인 정규분포를 따른다고 한다.¶\n' + tbl +
         '\n1|이 공장에서 생산한 제품 중에서 임의추출한 $16$ 개의 제품의 무게의 표본평균이 $m-2$ 이상이고 $m+3$ 이하일 확률을'
         ' 오른쪽 표준정규분포표를 이용하여 구한 값이 $k$ 일 때, $1000\\times k$ 의 값을 구하시오. [4점]¶')
    t27 = ('0|1. 확률변수 $X$ 가 정규분포 $N(10,4)$ 를 따를 때,¶\n' + tbl +
           '\n1|$P(X\\ge 13)$ 의 값을 오른쪽 표준정규분포표를 이용하여 구한 것은? [3점]¶\n'
           '0|① $0.0062$ ② $0.0228$ ③ $0.0668$ ④ $0.1587$ ⑤ $0.3085$¶')
    pdf, rep, dump, err, rc = run('A6', {1: t27, 2: short(2), 29: t})
    res = {}
    if pdf is not None:
        for pn, pg in enumerate(pdf):
            hs = [(it[1].y, min(it[1].x, it[2].x)) for d_ in pg.get_drawings() for it in d_['items']
                  if it[0] == 'l' and abs(it[1].y - it[2].y) < .1 and 90 < abs(it[1].x - it[2].x) < 140]
            if not hs:
                continue
            top, bot, left = min(h[0] for h in hs), max(h[0] for h in hs), min(h[1] for h in hs)
            col = (87.9, 405.4) if left < 420 else (436.6, 754.1)
            words = [w for w in pg.get_text('words') if col[0] - 2 < w[0] < col[1]]
            # words of the stem (not the table's own cells) that reach into the table's x range on its rows
            into = [w[4] for w in words if w[2] > left - 2 and w[0] < left - 2 and w[1] < bot and w[3] > top]
            num = [w for w in words if re.fullmatch(r'(1|2|29)\.', w[4])]
            ch1 = [w for w in words if w[4].startswith('①')]
            res[pn] = dict(into=into, bot=bot, choice=(ch1[0][3] - 2.6 - bot) if ch1 else None,
                           nums=[(w[4], round(w[1] - bot, 1)) for w in num])
    rc_out = kicetest.run(['-m', 'kice.check.rules', os.path.join(TMP, 'A6', 'out.pdf')]).stdout
    co_out = kicetest.run(['-m', 'kice.check.collide', os.path.join(TMP, 'A6', 'out.pdf')]).stdout
    check('A6 RTABLE: no stem word runs into the table', [r['into'] for r in res.values() if r['into']], [])
    check('A6 RTABLE: rules vs glyphs 0, glyph overlaps 0', (rc_out.strip().splitlines()[-1:], co_out.strip().splitlines()[-1:]), (['total 0'], ['total 0']))
    check('A6 RTABLE: choice row baseline 28~31pt under the table bottom (KICE 28.7~29.9)',
          [r['choice'] is not None and 28 <= r['choice'] <= 31 for r in res.values() if r['choice'] is not None], [True])
    check('A6 RTABLE: the next question starts below the table', all(dy > 0 for r in res.values() for t_, dy in r['nums'] if t_ == '2.'), True)
    check('A6 (setup) both tables found', len(res), 2)

# ---- A7: questions that do not fit their slot are reported -----------------------------------------------------------
if want('A7'):
    long_ = '0|1. ' + ' '.join(['함수 $f(x)=x^{2}+1$ 에 대하여 곡선 $y=f(x)$ 위의 점을 생각한다.'] * 40) + ' [2점]¶\n0|① $1$ ② $2$ ③ $3$ ④ $4$ ⑤ $5$¶'
    pdf, rep, dump, err, rc = run('A7a', {1: long_, 2: plain(2), 3: plain(3), 4: plain(4)})
    low = max([x[4] for x in dump if x[0] == 'line' and x[2] == 0] or [0])
    check('A7 (setup) a 40-sentence question 1 runs off page 1', low > 1067.3, True)
    check('A7 overflow reported for question 1 (fits False, overflow > 0)', (qrep(rep, 1).get('fits'), qrep(rep, 1).get('overflow_pt', 0) > 0), (False, True))
    check('A7 question 2 moved to the next column (no room under 1) reported', (qrep(rep, 2).get('moved'), qrep(rep, 2).get('slot_set')), (True, 1))
    check('A7 overflow and move warned on stderr', 'WARNING question 1' in err and 'past the column foot' in err and 'WARNING question 2' in err, True)
    # question 3 runs on into the next column (<<COLBREAK>>): question 4 is pushed out of its slot (1 -> 2)
    q3 = plain(3).replace('\n0|①', '\n<<COLBREAK>>\n0|①')
    q15 = plain(15).replace('\n0|①', '\n<<COLBREAK>>\n0|①')
    q22 = '0|22. $f(1)$ 의 값을 구하시오.¶\n<<COLBREAK>>\n0|(단, $f$ 는 함수이다.) [4점]¶'
    qs = {n: plain(n) for n in range(1, 16)}
    qs.update({3: q3, 15: q15, 22: q22, **{n: short(n) for n in range(16, 22)}})
    pdf, rep, dump, err, rc = run('A7b', qs)
    check('A7 question pushed out of its KICE slot reported (moved)', (qrep(rep, 4).get('moved'), qrep(rep, 4).get('slot_set')), (True, 2))
    has16 = pdf is not None and any('단답형' in pg.get_text().replace(' ', '') for pg in pdf)
    check('A7 (setup) the 단답형 label is missing when 15 runs into 16\'s column', has16, False)
    check('A7 skipped 단답형 label reported', qrep(rep, 16).get('label_skipped'), True)
    check('A7 (setup) pages grow past 8', pdf is not None and len(pdf) > 8, True)
    check('A7 page count against KICE reported', (rep.get('pages'), rep.get('pages_expected'), rep.get('fits')), (len(pdf) if pdf else None, 8, False))

# ---- A8: crashes name the file and line / question -----------------------------------------------------------------
if want('A8'):
    for case, body, needle in (
            ('nobar', plain(1).replace('0|①', '①'), 'Q01_01.lines.txt:9'),
            ('marker', plain(1) + '\n<<ENDD>>', 'Q01_01.lines.txt:10'),
            ('svg', plain(1) + '\n<<IMG nofig.svg>>', 'question 1'),
            ('imgarg', plain(1) + '\n<<IMG whatever>>', 'question 1')):
        pdf, rep, dump, err, rc = run('A8' + case, {1: body})
        last = err.strip().splitlines()[-1] if err.strip() else ''
        check(f'A8 {case}: fails with a message naming where', (rc != 0, needle in last), (True, True))
    pdf, rep, dump, err, rc = run('A8spaced', {1: '0|1. 다음 조건을 만족시킨다.¶\n<< BOX >>\n1|(가) $a=1$¶\n<< END >>\n0|① $1$ ② $2$ ③ $3$ ④ $4$ ⑤ $5$¶'})
    bx = [l for l in qrep(rep, 1).get('lines', []) if l['text'].startswith('(가)')]
    check("A8 '<< BOX >>' / '<< END >>' read as a frame (its line at the frame's text edge)", (rc, [l['x0'] for l in bx]), (0, [109.8]))

# ---- A9: duplicate question numbers, a file without its QUESTION: header ---------------------------------------------
if want('A9'):
    pdf, rep, dump, err, rc = run('A9dup', {1: plain(1)}, raw={'Q01_02.lines.txt': HEAD + plain(1).replace('$f(1)$', '$f(2)$') + FOOT})
    check('A9 duplicate question number reported', any(w['kind'] == 'duplicate' and w['q'] == 1 for w in rep.get('warnings', [])), True)
    check('A9 duplicate warned on stderr', 'Q01_02 dropped' in err, True)
    pdf, rep, dump, err, rc = run('A9nohdr', {1: plain(1)}, raw={'Q02_01.lines.txt': plain(2) + '\n'})
    check('A9 file without QUESTION: header is an error naming the file', (rc != 0, 'Q02_01.lines.txt:1' in err), (True, True))

# ---- A10: five choices written one per line ---------------------------------------------------------------------------
if want('A10'):
    t = '0|5. $f(1)$ 의 값은? [3점]¶\n' + '\n'.join(f'0|{m} ${v}$¶' for m, v in zip('①②③④⑤', (1, 2, 3, 4, 5)))
    tw = '0|6. $f(1)$ 의 값은? [3점]¶\n' + '\n'.join(f'0|{m} $\\frac{{{v}\\sqrt{{3}}}}{{2}}+\\frac{{{v}}}{{7}}$¶' for m, v in zip('①②③④⑤', (1, 2, 3, 4, 5)))
    tl = ('0|7. 옳은 것은? [3점]¶\n' + '\n'.join(f'0|{m} 함수 $f(x)$ 는 실수 전체의 집합에서 연속이고 미분가능한 함수이다 {v}¶' for m, v in zip('①②③④⑤', range(5))))
    pdf, rep, dump, err, rc = run('A10', {5: t, 6: tw, 7: tl})
    ys = lambda n: sorted({x[4] for x in lines_of(dump, n)})[1:]       # rows under the one stem line
    check('A10 five short one-per-line choices set in one row', len(ys(5)), 1)
    check('A10 five mid-width one-per-line choices set 3 + 2', len(ys(6)), 2)
    check('A10 long choices stay one per line', len(ys(7)), 5)

# ---- A11: question tables ------------------------------------------------------------------------------------------
if want('A11'):
    t = ('0|24. 확률변수 $X$ 의 확률분포를 표로 나타낸 것이다.¶\n<<TABLE>>\n'
         '0|$X$‖$1$‖$2$‖$3$‖$4$¶\n0|$P(X=x)$‖$\\frac{1}{10}+a+b+c+d+e$‖$\\frac{2}{10}$‖$\\frac{3}{10}$‖$b$¶\n<<END>>\n'
         '1|$E(X)$ 의 값은? [3점]¶\n0|① $1$ ② $2$ ③ $3$ ④ $4$ ⑤ $5$¶')
    t2 = ('0|25. 다음 표를 보자.¶\n<<TABLE>>\n'
          '0|확률변수 $X$ 가 가지는 값 전체를 나타낸 첫째 칸으로 아주 긴 이름‖$1$‖$2$‖$3$¶\n0|$P$‖$a$‖$b$‖$c$¶\n<<END>>\n'
          '1|$a$ 의 값은? [3점]¶\n0|① $1$ ② $2$ ③ $3$ ④ $4$ ⑤ $5$¶')
    t3 = ('0|26. 다음 조건을 만족시킨다.¶\n<<BOX>>\n1|(가) 표는 다음과 같다.¶\n<<TABLE>>\n0|$X$‖$1$‖$2$¶\n0|$P$‖$a$‖$b$¶\n<<END>>\n<<END>>\n'
          '1|$a$ 의 값은? [3점]¶\n0|① $1$ ② $2$ ③ $3$ ④ $4$ ⑤ $5$¶')
    pdf, rep, dump, err, rc = run('A11', {24: t, 25: t2, 26: t3})
    cells = lambda n: [l for l in qrep(rep, n).get('lines', []) if l['kind'] == 'cell']
    check('A11 a cell wider than its column does not spill (over <= 0)', bool(cells(24)) and max(l['over'] for l in cells(24)) <= 0.0, True)
    check('A11 a very wide first cell keeps every column positive and inside the frame',
          bool(cells(25)) and max(l['over'] for l in cells(25)) <= 0.0 and min(l['x1'] - l['x0'] for l in cells(25)) > 10, True)
    gray = pdf is not None and any(d_.get('fill') and abs(d_['fill'][0] - 0.9) < 0.01 for pg in pdf for d_ in pg.get_drawings())
    check('A11 a table in a frame has no gray header', gray, False)
    check('A11 table in a frame: cells drawn', len(cells(26)) >= 6, True)

# ---- D: determinism, prefix sums, speed hooks ----------------------------------------------------------------------
if want('D'):
    gold = os.path.join(TMP, 'Dgold', 'tr')
    os.makedirs(gold)
    for n in range(1, 9):
        open(f'{gold}/Q{n:02d}_01.lines.txt', 'w', encoding='utf-8').write(HEAD + plain(n) + FOOT)
    a_, b_, dj = (os.path.join(TMP, x) for x in ('det_a.pdf', 'det_b.pdf', 'det.json'))
    code = ("import os,sys; sys.argv=['x']; os.environ.update(STYLE='kice-math', EXAM_YEAR='2026', CLOSING='');"
            f"from kice.layout import typeset as T; T.GOLD={gold!r};"
            f"import pymupdf as f; a=T.build({a_!r}); b=T.build({b_!r});"
            f"A,B=f.open({a_!r}),f.open({b_!r});"
            "print('SAME' if len(A)==len(B) and all(A[i].get_text('words')==B[i].get_text('words') for i in range(len(A))) else 'DIFF', a, b, T.PITCH, T.PAGE_PITCH)")
    r = kicetest.run(['-c', code], PAGE_PITCH='12:0.95', AUTO_BREAK='1')
    check('D two builds in one process give the same pages', (r.stdout.split() or ['?'])[0], 'SAME')
    code2 = (f"import sys,json; sys.argv=['x']; from kice.layout import typeset as T; T.GOLD={gold!r};"
             f"T.build({a_!r}); a=len(json.load(open({dj!r}))); T.build({b_!r});"
             f"print(a, len(json.load(open({dj!r}))))")
    r = kicetest.run(['-c', code2], STYLE='kice-math', EXAM_YEAR='2026', DUMP_LINES=dj)
    nn = r.stdout.split()[-2:]
    check('D DUMP_LINES of a second build holds only that build', len(nn) == 2 and nn[0] == nn[1], True)
    raw, want_q = {}, [1, 2]
    if kicetest.corpus():   # two long KICE questions as well (2026 수능 20 and 22)
        kq = lambda n: open(kicetest.corpus('all14', '2026_수능', 'common', 'tr', f'Q{n}_01.lines.txt'), encoding='utf-8').read()
        raw = {'Q03_01.lines.txt': kq(22), 'Q04_01.lines.txt': kq(20).replace('0|20.', '0|4.')}
        want_q = [1, 2, 4, 22]
    pdf, rep, dump, err, rc = run('Dprefix', {n: plain(n) for n in (1, 2)}, env={'CHECK_PREFIX': '1'}, raw=raw)
    check('D running sums in auto_split = direct measure (CHECK_PREFIX)', (rc, err.count('AssertionError')), (0, 0))
    check('D REPORT written with one record per question', [q['q'] for q in rep.get('questions', [])], want_q)

# ---- '∙' hang, '…… ㉠' stop, '=' under '=' (KICE 2026_수능 20, from KICE_CORPUS) ---------------------------------
if want('N') and not kicetest.corpus():
    print('skip  N (KICE_CORPUS not set)')
elif want('N'):
    src = open(kicetest.corpus('all14', '2026_수능', 'common', 'tr', 'Q20_01.lines.txt'), encoding='utf-8').read()
    for ab in ('0', '1'):
        pdf, rep, dump, err, rc = run('N' + ab, None, env={'AUTO_BREAK': ab}, raw={'Q20_01.lines.txt': src})
        L = qrep(rep, 20).get('lines', [])
        xs = lambda pre: [round(l['xs'] - 436.6, 1) for l in L if l['text'].startswith(pre)]
        check(f'N{ab} bullet continuation under the item text (KICE 36.0)', xs('이다.')[:1], [36.0])
        check(f'N{ab} display in a bullet item hangs 16.0 more (KICE 52.5)', xs('$\\sum_{k=1}^{n} a_{k}')[:1], [52.5])
        check(f'N{ab} both …… markers at the frame edge + 172.2 (KICE 194.1)', xs('……'), [194.1, 194.1])
        if pdf is not None:
            pg = pdf[len(pdf) - 1] if len(pdf) == 1 else [p_ for p_ in pdf if '(다)' in p_.get_text()][0]
            eq = sorted((round(c['origin'][1]), round(c['origin'][0], 1)) for b in pg.get_text('rawdict')['blocks'] for l in b.get('lines', [])
                        for s_ in l['spans'] for c in s_['chars'] if c['c'] == '\ue047' and s_['size'] >= 10)
            ys = sorted({y for y, x in eq})
            dl = [l for l in L if l['text'].startswith('$=')]
            prev = [x for y, x in eq if dl and 20 < dl[0]['y'] - y < 40]
            cur = [x for y, x in eq if dl and abs(dl[0]['y'] - y) < 2]
            check(f"N{ab} '$=\\boxed{{(다)}}$' sets its '=' under the line above's '='", bool(prev) and bool(cur) and abs(cur[0] - prev[0]) < 0.2, True)

shutil.rmtree(TMP, ignore_errors=True)
print(f'{len(done)} checks')
print('FAIL\n' + '\n'.join(fails) if fails else 'all passed')
sys.exit(1 if fails else 0)
