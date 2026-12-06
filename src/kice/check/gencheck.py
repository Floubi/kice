r"""Check a generated math question (TR line file, one line per paragraph) against KICE's writing format before
typesetting. Exit 1 if any ERROR. usage: python -m kice.check.gencheck file.lines.txt|dir [...] [--no-phrase]
Also prints SUGGEST lines from kice.check.phrase (wording against KICE usage); they never count as errors.

What KICE does (17 papers, their line files and PDFs) and what we check:
- every '$' closes on its line; every command is one our formula engine draws (eqtype.unknown_commands)
- the stem starts '<n>. ' and ends with '[2점]' '[3점]' or '[4점]' (before the choices / after '구하시오.')
- 5지선다: one choice line '① .. ⑤' in order; 단답형 ('구하시오') has no choices, 선다형 ('은?' '는?') has them
- <<BOX>> .. <<END>> balanced; (가)(나).. and '∙' items each start their own line
- \boxed only for blanks in a proof box ((가)(나)(다)); KICE never boxes a value in a condition or the stem
- an inline formula wider than the column, or a cases/aligned block inside a sentence, must be its own line
- no Markdown or LaTeX text markup (**, \textbf, \\ line breaks, \[ \]) outside formulas
KICE writing conventions (conventions() below):
ERROR B01 만족한다, C01 x->a+0, C02 폐구간/개구간, C06 ≦≧; WARN A01 points by number, A02 ask ending, A03 (단, …) place and
서로소 last, A04 p/q without 서로소/유리수, A05 choices not ascending, A06 integer choices not evenly spaced, A09 p/q,
A10 (라)/lone (가), B03 no count word, B04 'a, b는', B05 'y=f(x)의 그래프' without 함수, B07 미만/초과, C03 \circ outside
확통, C04 Σ index letter, C05 year-like 4-digit index, D01 f->g->h skipped, D02 bare '함수 g', D06 O undeclared,
E01 오른쪽/다음 그림. Optional answer: a line 'ANSWER: <value>' after 'DIFFS:' (typeset.parse stops reading at DIFFS:);
ERROR A08 if a short answer is not 1..999. --sn: a 수능 paper (positive choices may run descending); --kice infers it from the path."""
import os, re, sys
from kice.eq import eqtype
from kice.check import phrase

from kice.values.page import COL_W, DISP_MAX_STEM, DISP_MAX_BOX, DISP_STEM, DISP_BOX   # pt, values table
SIZE = 11.04


UNITS = r'(?:g|kg|mg|km|m|cm|mm|L|mL|s|h|cm\^2|%)'


def braced(src, cmd):
    """arguments of \\cmd{...} with nested braces"""
    out, i = [], 0
    while True:
        i = src.find(cmd + '{', i)
        if i < 0: return out
        j, d = i + len(cmd) + 1, 1
        while j < len(src) and d:
            d += {'{': 1, '}': -1}.get(src[j], 0); j += 1
        out.append(src[i + len(cmd) + 1:j - 1]); i = j


NO_POINTS = '--no-points' in sys.argv


def check(path, kice=False, sn=False):
    L = open(path, encoding='utf-8').read().split('\n')
    out = []
    def e(lvl, i, msg): out.append((lvl, i + 1, msg))
    if 'QUESTION:' not in L:
        return [('ERROR', 1, "'QUESTION:' 머리줄이 없음(엔진이 빈 문항으로 읽음)")]
    end = L.index('BRACKETS:') if 'BRACKETS:' in L else len(L)
    body = L[L.index('QUESTION:') + 1:end]
    qno = None
    depth, box_kind, stem, choices, mark, box_title = 0, None, '', [], None, ''
    in_proof = False
    for i, raw in enumerate(body):
        s = raw.strip()
        if not s: continue
        if s.startswith('<<'):
            if s.startswith('<<TABLE') or s.startswith('<<RTABLE'):
                depth += 1
            elif s.startswith('<<BOX'):
                if depth: e('ERROR', i, '상자 안에 상자')
                depth += 1; in_proof = False
            elif s == '<<END>>':
                if not depth: e('ERROR', i, '<<END>> 짝 없음')
                depth = max(0, depth - 1)
            elif s.startswith('<<FIG'):
                fp = s[5:].rstrip('>').strip()
                if fp.startswith('FIG:'): fp = fp[4:].strip()
                if fp.lower().endswith('.svg'):
                    ap = fp if os.path.isabs(fp) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(path))), fp)
                    if not os.path.exists(ap): e('ERROR', i, '그림 파일 없음: ' + fp)
            elif not re.match(r'<<(IMG|TABLE|RTABLE|SAME|BOX) ?', s) or not s.endswith('>>'):
                e('ERROR', i, '모르는 표지(엔진이 멈춤): ' + s[:24])
            if s.startswith('<<BOX'): box_title = s[5:].strip(' >')
            continue
        m = re.match(r'^(\d)\|(.*)$', s)
        if not m:
            e('ERROR', i, "줄 앞에 '0|' 또는 '1|'이 없음(엔진이 멈춤)"); continue
        t = m.group(2)
        if not kice and not t.endswith('¶'):
            e('ERROR', i, "문단 끝 '¶' 없음(다음 줄과 한 문단으로 합쳐짐)")
        if re.match(r'^[ㄱㄴㄷㄹ]\.', t.strip()) and depth and box_title != '보기':
            e('ERROR', i, "ㄱ.ㄴ.ㄷ. 항목은 '<<BOX 보기>>' 상자 안에")
        t = t.rstrip('¶').strip()
        if '$$' in t or re.search(r'\\[()]', re.sub(r'\$[^$]*\$', '', t)):
            e('ERROR', i, "수식은 '$..$' 하나로만($$ 또는 \\( \\) 금지)"); continue
        if t.count('$') % 2: e('ERROR', i, "'$' 짝이 안 맞음"); continue
        f = re.findall(r'\$([^$]+)\$', t)
        txt = re.sub(r'\$[^$]+\$', '§', t)
        for src in f:
            unk = eqtype.unknown_commands(src)
            if unk: e('ERROR', i, '엔진이 모르는 명령 %s in $%s$' % (unk, src[:30]))
        for src in f:
            if '\\boxed' in src or '\\fbox' in src:
                inner = braced(src, '\\boxed') + braced(src, '\\fbox')
                lab = r'\s*\((가|나|다|라|마|\\text\{(가|나|다|라|마)\})\)\s*'
                if not inner or not (depth and all(re.fullmatch(lab, x) for x in inner)):
                    e('ERROR', i, '평가원은 값에 네모를 치지 않음(네모는 증명 상자의 빈칸 (가)(나)만): $%s$' % src[:30])
        if re.search(r'\*\*|__|\^\^|\[\[|\{\{|\t|\\textbf|\\\\(?![a-zA-Z])|\\\[|\\\]', txt):
            e('ERROR', i, '글 꾸밈·엔진 표시(** __ ^^ [[ {{ 탭 \\textbf \\\\)가 수식 밖에 있음')
        bare = re.sub(r'\[[234]점\]|<보기>|^\d{1,2}\.\s', '', txt.strip())
        bare = re.sub(r'(?<![A-Za-z])' + UNITS + r'(?![A-Za-z])', '', bare)
        if re.search(r'[A-Za-z0-9=+<>≥≤×÷±~]', bare):
            e('ERROR', i, '숫자·영문·기호는 수식 $..$ 안에(평가원은 단위 g·km 등만 밖에 씀): ' + re.sub(r'§', '$..$', bare)[:30])
        if re.search(r'[^\s(]\s*\((가|나|다|라)\)\s', txt) and depth and not re.search(r'(가|나|다)\)\s*에 알맞은', txt):
            e('WARN', i, '(가)(나) 항목은 줄마다 따로 시작')
        if txt.count('∙') + txt.count('•') > 1:
            e('ERROR', i, "'∙' 항목은 줄마다 따로")
        # a display: the formula alone on its line, or after an item label as KICE sets (가) $g(x)=\begin{cases}..$
        alone = len(f) == 1 and re.fullmatch(r'(\((가|나|다|라|마)\)\s*)?\$[^$]+\$\s*', t) is not None
        for src in f:
            try:
                w = eqtype.layout(src, SIZE).w
            except Exception as x:
                e('ERROR', i, '수식 조판 실패 $%s$: %s' % (src[:30], x)); continue
            room = DISP_BOX if depth else DISP_STEM
            if not alone and re.search(r'\\begin\{(cases|aligned|array)', src):
                e('ERROR', i, '연립식은 따로 한 줄로: $%s$' % src[:30])
            elif not alone and w > room:
                e('ERROR', i, '문장 속 수식이 한 줄보다 넓음(나눌 수 없음, %.0fpt): 따로 한 줄로 $%s$' % (w, src[:30]))
            elif not alone and w > 200:
                e('WARN', i, '문장 속 긴 수식(%.0fpt): 평가원은 246pt까지 씀, 따로 줄이 나은지 볼 것' % w)
            mx = DISP_MAX_BOX if depth else DISP_MAX_STEM
            if alone and w > mx:
                e('ERROR', i, '한 줄 수식(%.0fpt)이 단에 안 들어감(최대 %.0fpt): 나눌 것' % (w, mx))
            elif alone and w > room + 1:
                e('WARN', i, '한 줄 수식(%.0fpt)이 평가원 자리(%.0fpt)보다 넓어 왼쪽으로 당겨짐(평가원에 없는 모양)' % (w, room))
        if len(f) > 1 and re.fullmatch(r'(\$[^$]+\$[\s,]*)+', t) and sum(eqtype.layout(x, SIZE).w for x in f) + 5.4 * (len(f) - 1) > (DISP_BOX if depth else DISP_STEM):
            e('WARN', i, '수식 여러 개 한 줄이 자리보다 넓어 쉼표에서 나뉨')
        if re.match(r'^\d{1,2}\. ', t):
            if stem: e('ERROR', i, '문항 번호가 두 번')
            stem = t; qno = int(re.match(r'^(\d{1,2})', t).group(1))
            if choices: e('ERROR', i, '선택지가 문항 앞에 있음')
            if not 1 <= qno <= (999 if NO_POINTS else 30): e('ERROR', i, '문항 번호는 1~30 (--no-points 문제집: 1~999)')
        if re.match(r'^[①②③④⑤]', t):
            choices.append((i, t))
        mk = re.findall(r'\[([234])점\]', t)
        if mk:
            if mark or len(mk) > 1: e('ERROR', i, '배점은 한 번만')
            if not re.search(r'\[[234]점\]\s*¶?\s*$', t): e('ERROR', i, '배점은 문장 끝에')
            if choices: e('ERROR', i, '배점이 선택지 뒤에 있음')
            mark = (i, mk[-1])
    if depth: e('ERROR', len(body) - 1, '<<BOX>>가 닫히지 않음')
    if not stem: e('ERROR', 0, "문항 번호 '<n>. '로 시작하는 줄이 없음")
    if not mark and not NO_POINTS: e('ERROR', 0, '배점 [2점]/[3점]/[4점] 없음')    # --no-points: a source without 배점 (workbooks) keeps none
    whole = ' '.join(re.sub(r'^\d\|', '', x).replace('¶', '') for x in body)
    short = re.search(r'구하시오\.\s*(\(단.*?\)\s*)?\[\d점\]', whole)
    if len(choices) > 2 and len(choices) != 5: e('ERROR', choices[0][0], '선택지는 한 줄(길면 두 줄), 아니면 한 줄에 하나씩 다섯 줄')
    if choices:
        nums = re.findall(r'[①②③④⑤]', ' '.join(c for _, c in choices))
        if nums != list('①②③④⑤'): e('ERROR', choices[0][0], '선택지는 ①~⑤ 다섯 개가 차례로')
    if short and choices: e('ERROR', 0, "'구하시오'(단답형)인데 선택지가 있음")
    if not short and not choices and mark: e('ERROR', 0, '선다형인데 선택지 줄이 없음')
    if qno and not kice:
        want_short = qno in range(16, 23) or qno in (29, 30)
        if want_short and choices: e('WARN', 0, '%d번은 평가원에선 단답형 자리' % qno)
        if not want_short and short: e('WARN', 0, '%d번은 평가원에선 5지선다형 자리' % qno)
    out += conventions(path, L, body, qno, choices, mark, bool(short), sn)
    return out


# ---- KICE writing conventions, measured on 17 KICE papers (ids in brackets).
# Counts in the messages are KICE 2010~2027 papers; '2022~' = the 17 papers of the current (common + elective) system.
POINTS = {**{n: 2 for n in (1, 2, 23)}, **{n: 3 for n in list(range(3, 9)) + list(range(16, 20)) + list(range(24, 28))},
          **{n: 4 for n in list(range(9, 16)) + [20, 21, 22, 28, 29, 30]}}


def choice_value(src):
    """the number a choice formula shows ('-\\frac{3}{2}', '2\\sqrt{3}', '0.6915'), or None"""
    import math
    s = re.sub(r'\\[dt]frac', r'\\frac', src).replace('\\left', '').replace('\\right', '').replace(' ', '')
    s = s.replace('\\pi', 'pi').replace('\\times', '*').replace('\\cdot', '*').replace('\\ln', 'log')
    for _ in range(8):
        t = re.sub(r'\\frac\{([^{}]*)\}\{([^{}]*)\}', r'((\1)/(\2))', s)
        t = re.sub(r'\\sqrt\{([^{}]*)\}', r'sqrt(\1)', t)
        t = re.sub(r'\^\{([^{}]*)\}', r'**(\1)', t)
        if t == s: break
        s = t
    s = re.sub(r'\^(\d)', r'**\1', s)
    s = re.sub(r'log(\d+)', r'log(\1)', s)
    s = re.sub(r'(?<=[\d)])(?=[a-z(])|(?<=pi)(?=[a-z(\d])|(?<=\))(?=\d)', '*', s)
    if not s or not re.fullmatch(r'[0-9.+\-*/()]*', re.sub(r'sqrt|pi|log|e', '', s)):
        return None
    try:
        return float(eval(s, {'__builtins__': {}}, {'sqrt': math.sqrt, 'pi': math.pi, 'log': math.log, 'e': math.e}))
    except Exception:
        return None


def _even(v):
    d = [b - a for a, b in zip(v, v[1:])]
    return all(abs(x - d[0]) <= 1e-9 * max(1, abs(d[0])) for x in d) and abs(d[0]) > 1e-12


def conventions(path, L, body, qno, choices, mark, short, sn):
    out = []
    def w(i, msg, lvl='WARN'): out.append((lvl, i + 1, msg))
    lines = [(i, re.sub(r'^\d\|', '', r.strip()).rstrip('¶').strip()) for i, r in enumerate(body) if re.match(r'^\d\|', r.strip())]
    if not lines: return out
    raw = ' '.join(t for _, t in lines)                 # the whole question, formulas kept
    F = re.findall(r'\$([^$]+)\$', raw)
    P = re.sub(r'\$[^$]+\$', '§', raw)                   # words only
    stem_i = lines[0][0]
    hwak = re.search(r'\\to [XY]\b|로의 함수|집합 \$[A-Z]', raw) is not None    # 확률과 통계: functions between finite sets
    # ERROR: forms KICE stopped using (0 since 2010~2017)
    for i, t in lines:
        tw = re.sub(r'\$[^$]+\$', '§', t)
        if re.search(r'만족(한다|하는|할 때|하도록|할\b|합니다)', tw):
            w(i, "'만족시킨다/만족시키는'으로(평가원 2010~: 만족시킨다·만족시키는 482문항, 만족한다 0) [B01]", 'ERROR')
        if re.search(r'폐구간|개구간|반닫힌', tw):
            w(i, "'닫힌구간/열린구간'으로(평가원 폐구간 2012~ 0회, 닫힌구간 50) [C02]", 'ERROR')
        for src in re.findall(r'\$([^$]+)\$', t):
            if re.search(r'\\to\s*[^\s{}$]*?\s*[+-]\s*0(?![\d.])|→[^\s$]*?[+-]0(?![\d.])', src):
                w(i, "한쪽 극한은 x→a+ / x→a- 로(평가원 x→a+0 꼴 2017~ 0회): $%s$ [C01]" % src[:30], 'ERROR')
        if re.search(r'[≦≧]|\\leqq|\\geqq', t):
            w(i, "부등호는 ≤ ≥ (\\le \\ge)로(평가원 ≦≧ 2012~ 0회) [C06]", 'ERROR')
        # WARN: single-line wording
        if re.search(r'미만|초과|몇 개|몇 가지', tw):
            w(i, "'이하/이상'과 '~의 개수'로(평가원 2022~: 미만·초과 0, 이하 33) [B07]")
        if re.search(r'오른쪽 그림|다음 그림|아래 그림|위 그림', tw):
            w(i, "'그림과 같이 …'로(평가원 '오른쪽/다음 그림' 2012~ 0회, '그림과 같이' 197) [E01]")
        if re.search(r'(?<!함수 )(?<!곡선 )\$y ?= ?[a-z]\(x\) ?\$ ?의 그래프', t):
            w(i, "'함수 y=f(x)의 그래프' 또는 '곡선 y=f(x)'로(평가원 2022~: '함수' 없이 0회, 함수 14·곡선 75) [B05]")
        m = re.search(r'(?:(?<=\s)|^)(점|상수|함수|자연수|실수|양수|정수|사건) \$[A-Za-z](_\{?\w+\}?)?(\([a-z]\))?\$ ?, ?\$[A-Za-z]', t)
        if m and not re.search(r'(두|세|네|다섯|여섯|어떤) $', t[:m.start()]) and '순서쌍' not in raw[raw.find(t):raw.find(t) + len(t) + 80]:
            w(i, "이름 둘 이상은 개수 말을 붙여 '두 %s …'로(평가원 2022~: 붙임 106, 안 붙임 12(대부분 순서쌍)) [B03]" % m.group(1))
    for src in F:
        if '\\circ' in src and not hwak:
            w(stem_i, "합성은 f(g(x))로(평가원 2022~ (f∘g)(x) 0회, ∘는 확통 X→X 함수 1회) [C03]")
        if re.search(r'\\frac\{p\}\{q\}', src):
            w(stem_i, "분수 답은 q/p 꼴(분모 p)로(평가원 2022~: \\frac{q}{p} 42, \\frac{p}{q} 0) [A09]")
        if re.search(r'[\^_]\{?(19|20)\d\d(?!\d)', src):
            w(stem_i, "연도 같은 4자리 수를 위끝·첨자에 쓰지 않음(평가원 2016~ 0회): $%s$ [C05]" % src[:30])
        for idx, up in re.findall(r'\\sum_\{?([a-z])=[^}^]*\}?\^\{?(\\infty|[a-z]|\d+)', src):
            if up == '\\infty' and idx != 'n':
                w(stem_i, "무한급수 첨자는 n으로(평가원 Σ_{n=1}^∞ 43회, 다른 글자 0) [C04]")
            elif up == idx:
                w(stem_i, "Σ 첨자가 위끝과 같은 글자: Σ_{k=1}^{n} 꼴로 [C04]")
            elif up.isdigit() and idx == 'n':
                w(stem_i, "수 위끝 유한합 첨자는 k로(평가원 2022~: k 37, n 3) [C04]")
    # (가)(나) conditions [A10]
    labs = set(re.findall(r'\((가|나|다|라|마)\)', P))
    if labs & {'라', '마'}:
        w(stem_i, "조건은 (가)(나)(다)까지(평가원 2010~ (라) 0회; 2022~ 둘 68, 셋 12) [A10]")
    if '가' in labs and '나' not in labs:
        w(stem_i, "조건이 하나면 (가) 없이 상자 하나로(평가원 2023~ 번호 없는 한 상자 22, (가)만 0) [A10]")
    # points by number [A01]
    if qno in POINTS and mark and int(mark[1]) != POINTS[qno]:
        w(mark[0], '%d번은 평가원에선 [%d점](2022~ 782문항 모두 이 표; 지금 [%s점]) [A01]' % (qno, POINTS[qno], mark[1]))
    # the ask, (단, …) and its order [A02 A03 A04]
    pm = re.search(r'\[[234]점\]', P)
    if pm:
        head = P[:pm.start()].rstrip()
        dan = None
        if head.endswith(')'):                           # a closing (단, …) right before the points
            d, j = 0, len(head) - 1
            while j >= 0:
                d += {')': 1, '(': -1}.get(head[j], 0)
                if d == 0: break
                j -= 1
            if head[j:j + 3] == '(단,': dan, head = head[j:], head[:j].rstrip()
        ask = head
        if '과정' not in P:
            if short and not re.search(r'(을|를) 구하시오\.$', ask):
                w(mark[0], "단답형 물음은 '~의 값을 구하시오.'처럼 '을/를 구하시오.'로(평가원 2022~ 234문항 모두) [A02]")
            if not short and choices and not re.search(r'[가-힣§)](은|는)\?$', ask):
                w(mark[0], "선다형 물음은 '~의 값은?'처럼 '은/는?'으로(평가원 2022~ 548문항 모두) [A02]")
        dan_at = j if dan else -1
        if any(m2.start() != dan_at for m2 in re.finditer(r'\(단,', P)) and '과정' not in P:
            w(mark[0], "(단, …)은 물음 바로 뒤, [n점] 바로 앞에(평가원 2017~ 337개 중 314) [A03]")
        if dan and '서로소인 자연수' in dan and dan.split('서로소인 자연수')[-1].strip(' .)이다') != '':
            w(mark[0], "(단, …) 안에서 'p와 q는 서로소인 자연수이다.'는 맨 끝에(평가원 12건 중 11) [A03]")
        if dan and re.search(r'(?<!§, )(?<!§ , )§ ?, ?§ ?(은|는) ', dan) and not re.search(r'§ ?, ?§ ?, ?§ ?(은|는) ', dan):
            w(mark[0], "(단, …)에서 문자 둘은 'p와 q는'으로(평가원 2022~: 와/과 53, 쉼표 6) [B04]")
    # p, q answer form needs its declaration [A04]
    if any(re.search(r'\\frac\{q\}\{p\}|\\frac\{p\}\{q\}|[pq] ?\\sqrt|[pq] ?\\pi|p ?\+ ?q ?\\', s) for s in F) \
            and not re.search(r'서로소|유리수', P):
        w(stem_i, "답 꼴에 p, q를 쓰면 (단, p와 q는 서로소인 자연수이다.) 또는 (단, p와 q는 유리수이다.)를(평가원 45문항 모두) [A04]")
    # origin O [D06]
    if any(re.search(r'O(?![_a-z])', re.sub(r'\\[A-Za-z]+', '', s)) for s in F) and '원점' not in P and not re.search(
            r'(점|중심이|중심|중점|원|외접원|내접원|원을|중점을) \$O\$|\$O\$ ?(이?라 |라고)|\$O ?\('
            r'|(부채꼴|삼각형|사각형|마름모|평행사변형|직사각형|정사각형|사면체|각뿔) \$[A-Z]*O[A-Z]*\$', raw):
        w(stem_i, "O를 쓰면 (단, O는 원점이다.) 또는 본문 '원점 O'로 밝힘(평가원 (단, O는 원점) 48, 본문 24) [D06]")
    # bare function letter [D02]
    if re.search(r'함수 \$[fgh]\$ ?(는|가|의|에|와|를|이|은)', raw) and not hwak:
        w(stem_i, "함수는 인자를 붙여 '함수 g(x)'로(평가원 맨 글자 '함수 g'는 확통 X→X 함수 개수에서만, 미적분 0회) [D02]")
    # new function letters f -> g -> h [D01]
    for m in re.finditer(r'\$([fgh])\(([a-z])\)\$ ?(이?라 하자|이?라 할 때|이?라 하고|으로 정의)', raw):
        before = ' '.join(re.findall(r'\$([^$]+)\$', raw[:m.start()]))
        used = set(re.findall(r'(?<![A-Za-z\\])([fgh])(?=\s*[(\'^_]|\s*\$|\\circ)', before)) | set(re.findall(r'함수 \$([fgh])', raw[:m.start()]))
        if m.group(1) in used: continue
        want = next((c for c in 'fgh' if c not in used), None)
        if want and m.group(1) > want:
            w(stem_i, "새 함수 글자는 안 쓴 f→g→h 차례로: %s(%s) 대신 %s(%s)(평가원 정의 73건 중 72) [D01]" % (m.group(1), m.group(2), want, m.group(2)))
    # number choices: ascending, even steps [A05 A06]
    if choices:
        cs = re.split(r'[①②③④⑤]', ' '.join(c for _, c in choices))[1:]
        vals = []
        for c in cs:
            fm = re.fullmatch(r'\s*\$([^$]+)\$\s*', c)
            vals.append(choice_value(fm.group(1)) if fm else None)
        ci = choices[0][0]
        if len(vals) == 5 and None not in vals:
            v = vals
            inc = all(a < b for a, b in zip(v, v[1:]))
            dec = all(a > b for a, b in zip(v, v[1:]))
            recip = all(x != 0 for x in v) and _even([1 / x for x in v])
            neg = all(x < 0 for x in v)
            if not inc:
                if dec and (neg or recip):
                    pass                                  # -1,-2,..,-5 ; 1, 1/2, .., 1/5 ; 68/5, 34/3, 68/7 ..
                elif dec and sn:
                    pass                                  # 수능 puts one positive descending set per paper
                else:
                    w(ci, "수 선택지는 작은 것부터(평가원 2022~: 오름 435, 내림 15(수능 한 회 1문항 정도·모두 음수·분자 같은 분수)) [A05]")
            # KICE spaces integer choices evenly (2022~ 254 of 258 integer sets); fractions and surds vary too much to check
            if all(abs(x - round(x)) < 1e-9 for x in v) and not (_even(v) or (v[0] > 0 and (
                    _even([x ** 0.5 for x in v]) or _even([__import__('math').log(x) for x in v])))):
                w(ci, "정수 선택지는 같은 간격으로(평가원 2022~ 정수 선택지 258개 중 등차 254, 등비·제곱수만 예외) [A06]")
    # answer value [A08]
    ans = [x for x in L if x.startswith('ANSWER:')]
    if ans:
        if 'DIFFS:' not in L or L.index(ans[0]) < L.index('DIFFS:'):
            w(stem_i, "'ANSWER:' 줄은 'DIFFS:' 뒤에(엔진은 DIFFS: 뒤를 읽지 않음) [ANS]", 'ERROR')
        a = ans[0][7:].strip()
        if short and not re.fullmatch(r'[1-9]\d{0,2}', a):
            w(stem_i, "단답형 정답은 1~999 자연수(평가원 2010~ 단답 841개: 1~994, 0은 0회): %s [A08]" % a[:12], 'ERROR')
        if not short and choices and not re.fullmatch(r'[1-5①②③④⑤]', a):
            w(stem_i, "선다형 정답은 1~5(또는 ①~⑤): %s [ANS]" % a[:12], 'ERROR')
    return out


def main():
    files = []
    for a in [x for x in sys.argv[1:] if not x.startswith('--')]:
        files += sorted(os.path.join(a, f) for f in os.listdir(a) if f.endswith('.txt')) if os.path.isdir(a) else [a]
    nerr = 0
    kice = '--kice' in sys.argv
    nsug = 0
    for f in files:
        for lvl, ln, msg in check(f, kice, '--sn' in sys.argv or (kice and '수능' in f)):
            print('%s %s:%d %s' % (lvl, os.path.basename(f), ln, msg))
            nerr += lvl == 'ERROR'
        # wording suggestions from KICE usage (kice.check.phrase): advice only, never an error
        for ln, msg in ([] if '--no-phrase' in sys.argv else phrase.check_file(f)):
            print('SUGGEST %s:%d %s' % (os.path.basename(f), ln, msg))
            nsug += 1
    print('files %d, errors %d, suggestions %d' % (len(files), nerr, nsug))
    sys.exit(1 if nerr else 0)


if __name__ == '__main__':
    main()
