"""kice check phrase: spelling rules, KICE-usage suggestions on known slips, no suggestion on KICE-like sentences,
the shipped lexicon holds no KICE sentence (groups of one question are hashed), `kice check phrase` and the SUGGEST
lines of `kice check gen` (never counted as errors). With KICE_CORPUS: 0 suggestions on the 782 KICE line files.
Run: python tests/test_phrase.py (prints 'all passed' at the end)"""
import glob, json, os, re, shutil, sys, tempfile

import kicetest
from kice import paths
from kice.check import phrase as P
fails, done = [], []


def check(name, ok, info=''):
    done.append(name)
    print(('ok    ' if ok else 'FAIL  ') + name + ('' if ok else f'  {info}'))
    if not ok: fails.append(name)


lex = P.default_lex()

# ---- the shipped lexicon -------------------------------------------------------------------------------------------
L = json.load(open(paths.data('phrase.json'), encoding='utf-8'))
check('lexicon: 2022~ and 2010~2021 questions', L['questions']['new'] >= 800 and L['questions']['old'] >= 2000, L['questions'])
check('lexicon: text groups are 1~3 tokens', all(1 <= len(k.split(' ')) <= 3 for k in L['grams']), '')
check('lexicon: a text group of 2~3 tokens is in 2+ questions',
      all(v[0] + v[1] >= 2 for k, v in L['grams'].items() if ' ' in k), '')
check('lexicon: hashed keys are 8-byte hex', all(re.fullmatch(r'[0-9a-f]{16}', k) for k in L['hashed']), '')
check('lexicon: at most 3 example ids per group', all(len(v[2]) <= 3 for v in list(L['grams'].values()) + list(L['hashed'].values())), '')


# ---- spelling ------------------------------------------------------------------------------------------------------
def fixes(text):
    return [(s['have'], s['fix']) for s in P.spell(P.from_marked(P.mark_dollars(text)))]


for text, want in (('$f(x)$ 의 최대값을 구하시오.', ('최대값', '최댓값')), ('실근의 갯수는?', ('갯수', '개수')),
                   ('일렬로 배열할때, 경우의 수는?', ('할때', '할 때')), ('그 중 하나를 고른다.', ('그 중', '그중')),
                   ('다음 조건을 만족하는 함수', ('을 만족하는', '을 만족시키는')), ('두 개 씩 꺼낸다.', ('개 씩', '개씩')),
                   ('정수인것의 개수', ('인것', '인 것')), ('점 사이 의 거리', ('사이 의', '사이의'))):
    check(f'spell: {want[0]} -> {want[1]}', want in fixes(text), fixes(text))

# a particle that does not fit the final consonant
sug = P.analyze(P.from_marked(P.mark_dollars('다음 조건를 만족시키는 함수 $f(x)$ 에 대하여')), lex)
check("allomorph: '조건를' -> '조건을'", any(s.get('fix') == '조건을' for s in sug), sug)

# spacing: a word split in two, two words glued
for text, want in (('처음에 $3$ 개의 동 전은 앞면이 보이도록 놓여 있다.', "동전은"),
                   ('이 타원위에 있는 점 $\\mathrm{P}$', "타원 위에"),
                   ('공을주머니에 남김없이 나누어 넣는다.', "공을 주머니에")):
    got = P.suggest(text, lex)
    check(f'spacing: {text[:14]} -> {want}', any(want in m for m in got), got)

# a particle, the copula or a 하다 ending split off; the same text writing a word whole or apart; a numeral glued;
# a contracted ending
for text, want in (('수직선 위를 이동 하는 점 $\\mathrm{P}$', "'이동하는'"), ('$n$ 이 홀수 이면 $a_n=1$ 이다.', "홀수이면"),
                   ('시험 응시자는 모두 $10$ 명이고, 응 시자의 점수를 조사한다.', "'응시자의'"),
                   ('빨간색 카드가 $3$ 장, 빨간색카드를 꺼낸다.', "'빨간색 카드를'"),
                   ('지름으로 하는 두원을 그린다.', "'두 원을'"), ('학생 $3$ 명이 대회에 참가했다.', "'참가하였다'")):
    got = P.suggest(text, lex)
    check(f'spacing/ending: {text[:14]} -> {want}', any(want in m for m in got), got)

# KICE's full forms and clause endings
for text, want in (('함수 $f(x)$ 에 대해 다음 조건을 만족시킨다.', "'에 대하여"), ('이 값을 $k$ 라고 하자.', "라 하자'"),
                   ('두 값이 같은 때, $a$ 의 값은?', "'같을 때")):
    got = P.suggest(text, lex)
    check(f'usage: {text[:16]} -> {want}', any(want in m for m in got), got)
# round 5: a word glued after a formula, a unit noun, '동시에 만족하는', '의해', an old-only form
for text, want in (('점 $\\mathrm{P}$ 의 좌표가 $3$ 이되었을 때', "'이 되었을'"), ('주사위를 세번 던진다.', "'세 번'"),
                   ('두 조건을 동시에 만족하는 함수', "'을 동시에 만족시키는'"), ('두 원판에 의해 생기는 그림자', "'의하여'"),
                   ('점 $\\mathrm{P}$ 가 나타낸 도형의 길이는?', "나타내는")):
    got = P.suggest(text, lex)
    check(f'round 5: {text[:16]} -> {want}', any(want in m for m in got), got)
# round 6: a term KICE always writes joined, a verb '향해' (not the noun '해'), a particle then a word; no dictionary needed
for text, want in (('이차 정사각행렬 $A$ 에 대하여', "'이차정사각행렬'"), ('점 $\\mathrm{P}$ 가 원점을 향해 움직인다.', "'향하여'"),
                   ('$f(x)$ 의 값이 $3$ 보다작도록 하는', "'보다 작도록'")):
    got = P.suggest(text, lex)
    check(f'round 6: {text[:16]} -> {want}', any(want in m for m in got), got)
for text in ('방정식의 해의 개수는?', '지난해 매출이 늘었다.', '두 수가 같은데 합은 다르다.'):
    got = P.suggest(text, lex)
    check(f'round 6 quiet: {text[:16]}', not got, got)
check('round 6: dictionary path is KICE_PHRASE_DICT or under KICE_CACHE', str(P.dict_path()).endswith('.tsv'), P.dict_path())
# with the optional dictionary (KICE_PHRASE_DICT) and kiwipiepy: glued dependent noun '중', determiner, bare stem
if P.std_dict() and P._kiwi() is not None:
    for text, want in (('이 세 부분중 색칠된 부분의 넓이는?', "'부분 중'"), ('전체 고등학생중에서 뽑은 학생', "'고등학생 중에서'"),
                       ('어느약품 회사가 생산하는 약품', "'어느 약품'"), ('카드를 내려놓 지 않은 학생', "'내려놓지'"),
                       ('개를 선택하는 데걸리는 시간', "'데 걸리는'")):
        got = P.suggest(text, lex)
        check(f'dictionary+kiwi: {text[:16]} -> {want}', any(want in m for m in got), got)
    for text, want in (('이를 알아보기위하여 조사하였다.', "'알아보기 위하여'"), ('카드를 내려놓지않은 학생', "'내려놓지 않은'")):
        got = P.suggest(text, lex)
        check(f'dictionary+kiwi round 6: {text[:16]} -> {want}', any(want in m for m in got), got)
    got = P.suggest('점 $\\mathrm{P}$ 가 나타낸 도형의 길이는?', lex)
    check('dictionary+kiwi round 6: old-only form is a style suggestion', any(m.startswith('[평가원 쓰임·요즘 꼴]') for m in got), got)
    # round 7: a name, '-들', a verb or the copula split from its ending, '-은 지' (time), a numeral after '-는'
    for text, want in (('영희과 철수는 가운데 줄에 앉는다.', "'영희와'"), ('이 전구들는 규칙에 따라 켜진다.', "'전구들은'"),
                       ('관람객들 이 입장한다.', "'관람객들이'"), ('값을 구하였더 니 $3$ 이었다.', "'구하였더니'"),
                       ('길이를 측정 하였다.', "'측정하였다'"), ('조건을 만족시키는 경우이 다.', "'경우이다'"),
                       ('나무를 심은지 $3$ 주가 지났다.', "'심은 지'"), ('원이 좌표축과 만나는네 점을 구한다.', "'만나는 네'")):
        got = P.suggest(text, lex)
        check(f'dictionary+kiwi round 7: {text[:16]} -> {want}', any(want in m for m in got), got)
    for text in ('공이 바닥에 닿는 순간', '두 점이 만나은 점'):     # a consonant-stem verb keeps '-는'; a vowel stem never takes '-은'
        got = P.suggest(text, lex)
        check(f'dictionary+kiwi round 7: {text}', ('닿는' in text) == (not got), got)
    # the 띄어쓰기 확인 hint tier: off by default, on with --hints, never mixed into the suggestions
    check('hints off by default', P.FC_MODE == '', P.FC_MODE)
    check('hints off: no hint', not any('띄어쓰기 확인' in m for m in P.suggest('이 회사의 생산공장에서 만든 제품', lex)), '')
    P.FC_MODE = 'hint'
    got = P.suggest('이 회사의 생산공장에서 만든 제품', lex)
    check('--hints: free noun+noun compound is a hint', any(m.startswith("[띄어쓰기 확인] '생산공장에서' → '생산 공장에서'?")
                                                             and '틀렸다는 뜻은 아님' in m for m in got), got)
    check('--hints: a verb is no compound', not P.suggest('함수를 나타내고 있다.', lex), P.suggest('함수를 나타내고 있다.', lex))
    P.FC_MODE = ''
    htmp = tempfile.mkdtemp(prefix='kice_test_hint_'); hf = os.path.join(htmp, 'hint.txt')
    open(hf, 'w', encoding='utf-8').write('이 회사의 생산공장에서 만든 제품\n')
    r0 = kicetest.run(['-m', 'kice.cli', 'check', 'phrase', hf]); r1 = kicetest.run(['-m', 'kice.cli', 'check', 'phrase', hf, '--hints'])
    check('cli --hints prints the hint, default does not', '띄어쓰기 확인' not in r0.stdout and '띄어쓰기 확인' in r1.stdout,
          r0.stdout[-300:] + r1.stdout[-300:] + r1.stderr[-300:])
    shutil.rmtree(htmp, ignore_errors=True)
else:
    print('skip  dictionary+kiwi rules (KICE_PHRASE_DICT or kiwipiepy missing)')
check('one short line: at most 2 alternatives, 2 ids each',
      all(m.count("2022~") <= 3 and not re.search(r'\([^()]*,[^()]*,[^()]*\)', m) for m in P.suggest('이 값을 $k$ 라고 하자.', lex)), '')

# KICE-like sentences: nothing to say
for text in ('함수 $f(x)$ 가 다음 조건을 만족시킬 때, $f(2)$ 의 값을 구하시오.',
             '$x$ 에 대한 방정식 $f(x)=0$ 의 서로 다른 실근의 개수는?',
             '두 점 $\\mathrm{A}$, $\\mathrm{B}$ 사이의 거리가 최소일 때, 선분 $\\mathrm{AB}$ 의 길이는?'):
    got = P.suggest(text, lex)
    check(f'no suggestion: {text[:20]}', not got, got)

# ---- the three example sentences -----------------------------------------------------------------------------------
tmp = tempfile.mkdtemp(prefix='kice_test_phrase_')
ex = os.path.join(tmp, 'ex.txt')
open(ex, 'w', encoding='utf-8').write(
    '$f(n)>0$ 인 자연수 $n$ 이 존재하고, 이 중 홀수인 것은 존재하지 않는다.\n'
    '$f(n)>0$ 인 자연수 $n$ 이 존재하고, 그 중 홀수인 것은 존재하지 않는다.\n'
    '$f(n)>0$ 인 자연수 $n$ 의 개수는 $2$ 이상이고, 이 중 홀수인 것은 존재하지 않는다.\n')
got = P.check_file(ex, lex)
by = {}
for ln, msg in got: by.setdefault(ln, []).append(msg)
check("line 1: '이 중' not in KICE, not wrong, KICE repeats the noun",
      any("'이 중' 평가원 2022~ 0·2010~2021 0, 틀린 말은 아님" in m and "'자연수 중에서'" in m for m in by.get(1, [])), by.get(1))
check("line 3: the same advice not repeated, line 1 names it", not any("'이 중'" in m for m in by.get(3, []))
      and any('같은 제안: 3줄' in m for m in by.get(1, [])), by)
check("line 2: '그 중' -> '그중' (one word)", any("'그 중' → '그중'" in m for m in by.get(2, [])), by.get(2))
check("line 3: '개수는 2 이상' differs from '존재한다'", any(m.startswith('[뜻]') and '적어도 2개' in m for m in by.get(3, [])), by.get(3))
check('messages name KICE questions', any(re.search(r'\(20\d\d_', m) for m in by.get(1, [])), by.get(1))

r = kicetest.run(['-m', 'kice.cli', 'check', 'phrase', ex])
check('kice check phrase runs', r.returncode == 0 and 'SUGGEST ex.txt:2' in r.stdout and '제안 3개' in r.stdout, r.stdout[-400:] + r.stderr[-400:])

# ---- gencheck: SUGGEST lines, never errors -------------------------------------------------------------------------
good = open(os.path.join(kicetest.HERE, 'gencheck_cases', 'good.lines.txt'), encoding='utf-8').read()
d = os.path.join(tmp, 'tr'); os.makedirs(d)
open(os.path.join(d, 'Q17_01.lines.txt'), 'w', encoding='utf-8').write(good.replace('의 값을', '의 최대값을'))
r = kicetest.run(['-m', 'kice.check.gencheck', d])
check('gencheck: phrase SUGGEST printed, exit 0', r.returncode == 0 and 'SUGGEST Q17_01.lines.txt' in r.stdout
      and 'errors 0, suggestions 1' in r.stdout, r.stdout[-400:] + r.stderr[-400:])
r = kicetest.run(['-m', 'kice.check.gencheck', d, '--no-phrase'])
check('gencheck --no-phrase: no SUGGEST', r.returncode == 0 and 'SUGGEST' not in r.stdout, r.stdout[-300:])
shutil.rmtree(tmp, ignore_errors=True)

# ---- KICE's own line files: nothing to say -------------------------------------------------------------------------
root = kicetest.corpus('all14')
if root:
    fs = sorted(glob.glob(os.path.join(root, '*', '*', 'tr', '*.lines.txt')))
    n = sum(len(P.check_file(f, lex)) for f in fs)
    check(f'KICE {len(fs)} line files: 0 suggestions', len(fs) == 782 and n == 0, n)
else:
    print('skip  KICE line files (KICE_CORPUS not set)')

for x in fails: print('FAIL', x)
print('all passed' if not fails else f'{len(fails)} of {len(done)} failed', f'({len(done)} checks)')
sys.exit(1 if fails else 0)
