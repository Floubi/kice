r"""Phrase-level suggestions for a question's Korean wording, from how KICE words its math questions.
usage: python -m kice.check.phrase FILE|DIR [...]    (also run by `kice check gen`: SUGGEST lines, never errors)

FILE is a line file (QUESTION: ... with 0|/1| lines) or plain text with $..$ formulas, one paragraph per line.
Two kinds of suggestion, each with its evidence:
- 맞춤법·띄어쓰기 (SPELL below): only rules that hold in standard Korean whatever the context, each with a reason.
- 평가원 쓰임: word groups (formulas replaced by §V a letter, §N a number, §F f(x)-like, §E any other formula)
  that KICE never writes, with the nearest groups it does write, counted per question for 2022학년도~ ('new',
  the current style) and 2010~2021 ('old', supporting evidence), and up to three question ids.
  A group is reported only when KICE writes a close variant of it (one word swapped for a similar word, or the
  same words spaced differently) in at least MIN_ALT questions, or when both words are common in KICE and never
  side by side (ABSENT_*). The lexicon is src/kice/data/phrase.json (kice.check.phrase_build).
- 뜻 (MEANING): a wording whose meaning differs from a common alternative, only where the text shows it.
- 띄어쓰기 확인 (--hints only, off by default): two dictionary nouns glued into a compound that no source lists;
  often a fine compound (한글 맞춤법 제49·50항), so it is a hint, scored apart from the suggestions above."""
from collections import Counter
import hashlib, json, os, re, sys
from functools import lru_cache

LEX_VERSION = 1
FORM_TOKENS = ('§V', '§N', '§F', '§E')
# thresholds (tuned on the tuning split, see the builder's docstring for how the measure is run)
MIN_ALT = 3          # a spacing alternative must appear in at least this many KICE questions
MIN_CTX = 5          # a word with another ending: in this context in at least this many questions
ABSENT_DF = 30       # 'determiner + word never side by side': the word in at least this many questions


# ---- formulas and tokens -------------------------------------------------------------------------------------------
def classify(src):
    """V: one letter (with a subscript or primes), N: a number, F: f(x)-like, E: anything else"""
    s = re.sub(r'\\(left|right|displaystyle|mathrm|text|,|;|!|quad)\b|\s', '', src)
    s = re.sub(r'\{([^{}]*)\}', r'\1', s) if re.fullmatch(r'\{[^{}]*\}', s) else s
    if re.fullmatch(r'-?\d+(\.\d+)?', s): return 'N'
    if re.fullmatch(r"(\\[a-zA-Z]+|[A-Za-z])('+|_\{?[\w]+\}?)?", s) and not re.fullmatch(r'\\(sqrt|frac|sum|int|lim|log|ln|sin|cos|tan)', s):
        return 'V'
    if re.fullmatch(r"[A-Za-z]('+)?(_\{?\w+\}?)?(\^\{?-1\}?)?\([^()]*\)", s): return 'F'
    return 'E'


def from_marked(s):
    """text with formulas as \\x01..\\x02 -> normalized text (formulas -> ' §X ', spaces collapsed)"""
    s = re.sub(r'\x01([^\x02]*)\x02', lambda m: ' §' + classify(m.group(1)) + ' ', s)
    return re.sub(r'[ \t]+', ' ', s).strip()


def mark_dollars(s):
    return re.sub(r'\$([^$]*)\$', lambda m: '\x01' + m.group(1) + '\x02', s)


TOK = re.compile(r'§[VNFE]|[가-힣ㄱ-ㅎ]+|[^\s가-힣ㄱ-ㅎ§]')
ENDS = {'.', '?', '!'}
HANGUL = re.compile(r'[가-힣]')


def tokens(norm):
    """[(token, start, end)]"""
    return [(m.group(0), m.start(), m.end()) for m in TOK.finditer(norm)]


def sentences(toks):
    cur = []
    for t in toks:
        if t[0] in ENDS:
            if cur: yield cur
            cur = []
        else:
            cur.append(t)
    if cur: yield cur


def question_grams(norm, nmax=3):
    out = set()
    for sent in sentences(tokens(norm)):
        w = [t[0] for t in sent]
        for n in range(1, nmax + 1):
            for i in range(len(w) - n + 1):
                g = tuple(w[i:i + n])
                if any(HANGUL.match(x) for x in g): out.add(g)
    return out


# ---- the lexicon ---------------------------------------------------------------------------------------------------
def h8(s):
    return hashlib.blake2b(s.encode('utf-8'), digest_size=8).hexdigest()


JAMO_CHO = 'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ'


def jamo(w):
    out = []
    for ch in w:
        o = ord(ch) - 0xAC00
        if 0 <= o < 11172:
            out += [chr(0x1100 + o // 588), chr(0x1161 + (o % 588) // 28)] + ([chr(0x11A7 + o % 28)] if o % 28 else [])
        else:
            out.append(ch)
    return out


def edit(a, b, cap=3):
    if abs(len(a) - len(b)) > cap: return cap + 1
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, y in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y))
        if min(cur) > cap: return cap + 1
        prev = cur
    return prev[-1]


class Lex:
    """counts of word groups: get(tokens) -> (new, old, example ids)"""

    def __init__(self, grams, hashed=None, ids=None, nq=None):
        self.g, self.h, self.ids = grams, hashed or {}, ids or []
        self.nq = nq or {'new': 0, 'old': 0}
        self.N = max(1, self.nq['new'] + self.nq['old'])
        self._vocab = None

    @classmethod
    def load(cls, path=None):
        from kice import paths
        d = json.load(open(path or paths.data('phrase.json'), encoding='utf-8'))
        return cls(d['grams'], d['hashed'], d['ids'], d['questions'])

    def raw(self, key):
        v = self.g.get(key)
        if v is None and ' ' in key: v = self.h.get(h8(key))
        return v

    def get(self, toks):
        v = self.raw(' '.join(toks))
        if not v: return 0, 0, []
        return v[0], v[1], [self.ids[i] if isinstance(i, int) and i < len(self.ids) else i for i in v[2]]

    def c(self, toks):
        n, o, _ = self.get(toks)
        return n + o

    def vocab(self):
        """Hangul words by first initial consonant"""
        if self._vocab is None:
            V = {}
            for k in self.g:
                if ' ' not in k and HANGUL.match(k):
                    V.setdefault(jamo(k[0])[0], []).append((k, jamo(k)))
            self._vocab = V
        return self._vocab

    def starts(self, s):
        """some KICE word (a Hangul token, particles included) begins with s"""
        if getattr(self, '_starts', None) is None:
            self._starts = {k[:n] for ws in self.vocab().values() for k, _ in ws for n in (1, 2) if len(k) > n}
        return s in self._starts

    def containing(self, word, n=3):
        """the most frequent 2~3-token groups with this word (text groups only)"""
        out = [(k, v[0] + v[1]) for k, v in self.g.items() if ' ' in k and word in k.split(' ')]
        return [k for k, _ in sorted(out, key=lambda x: -x[1])[:n]]


@lru_cache(maxsize=1)
def default_lex():
    return Lex.load()


# ---- an optional standard dictionary -------------------------------------------------------------------------------
# headwords of 표준국어대사전 (국립국어원, CC BY-SA 2.0 KR), one per line: plain form, marked form ('-' joins the parts of
# one word, '^' a phrase written apart that may be joined, 한글 맞춤법 제49·50항), unit, part of speech.
# Not shipped: read from the file named by KICE_PHRASE_DICT, else the copy in KICE_CACHE, which `kice check phrase`
# downloads on its first run (or `--fetch-dict` again). With no local copy and no connection, or with --no-dict, these rules stay silent.
DICT_URL = ('https://huggingface.co/datasets/hac541309/stdict_kor/resolve/main/data/'
            'train-00000-of-00001-0182eadfa4250bef.parquet')
DICT_LICENSE = ('표준국어대사전(국립국어원), CC BY-SA 2.0 KR(원 저작권 정책; Hugging Face hac541309/stdict_kor 사본의 카드에는 3.0으로 적혀 있음). kice 저장소에는 들어 있지 않음. '
                '쓰거나 나눌 때 출처 표시·같은 조건 변경 허락을 지킬 것.')


def dict_path():
    """KICE_PHRASE_DICT, or the copy `kice check phrase --fetch-dict` made in KICE_CACHE"""
    p = os.environ.get('KICE_PHRASE_DICT')
    if p: return p
    try:
        from kice import config
        return os.path.join(os.path.expanduser(config.get('KICE_CACHE', '~/.cache/kice')), 'phrase', 'stdict_words.tsv')
    except Exception:
        return None


def fetch_dict():
    """download the standard dictionary (CC BY-SA 2.0 KR, not shipped) into KICE_CACHE as plain / marked / unit / POS lines"""
    import re as _re, tempfile, urllib.request
    try:
        import pyarrow.parquet as pq
    except ImportError:
        print('pyarrow가 필요함: pip install pyarrow', file=sys.stderr); return 1
    out = dict_path()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    print('표준국어대사전 받는 중:', DICT_URL, file=sys.stderr); print('라이선스:', DICT_LICENSE, file=sys.stderr)
    with tempfile.TemporaryDirectory() as td:
        raw = os.path.join(td, 'stdict.parquet')
        urllib.request.urlretrieve(DICT_URL, raw)
        words = {}
        for x in pq.read_table(raw).column('text').to_pylist():
            m = _re.match(r'어휘: (.*?), 구성 단위: (.*?), .*?품사: (.*?), ', x, _re.S)
            if not m: continue
            w = _re.sub(r'\(\d+\)$', '', m.group(1)).strip()
            if w.startswith('-') or w.endswith('-'): continue
            pos = _re.sub(r'[「」]', '', m.group(3).split('\n')[0]).strip()
            words.setdefault(w.replace('-', '').replace('^', '').replace(' ', ''), set()).add((w, m.group(2), pos))
    with open(out + '.tmp', 'w', encoding='utf-8') as f:
        for k in sorted(words):
            for w, unit, pos in sorted(words[k]): f.write(f'{k}\t{w}\t{unit}\t{pos}\n')
    os.replace(out + '.tmp', out)
    print(f'{len(words)}개 표제어 → {out}', file=sys.stderr)
    return 0


NO_DICT = False


def ensure_dict():
    """first run: fetch the dictionary into KICE_CACHE; offline or without pyarrow, carry on without it"""
    if NO_DICT or os.environ.get('KICE_PHRASE_DICT'): return
    out = dict_path()
    if not out or os.path.exists(out): return
    try:
        fetch_dict()
    except Exception as e:
        print(f'사전을 받지 못함({e.__class__.__name__}): 사전 없이 검사함. 나중에 --fetch-dict로 다시 받을 수 있음', file=sys.stderr)


@lru_cache(None)
def std_dict():
    d = {}
    path = None if NO_DICT else dict_path()
    if path and os.path.exists(path):
        for line in open(path, encoding='utf-8'):
            f = line.rstrip('\n').split('\t')
            if len(f) == 4: d.setdefault(f[0], []).append((f[1], f[2], f[3].replace('[Ⅰ]', '')))   # '[Ⅰ]명사': first of several
    return d


@lru_cache(None)
def _kiwi():
    """the kiwipiepy analyzer when it is installed (optional); None otherwise"""
    try:
        from kiwipiepy import Kiwi
    except ImportError:
        return None
    return Kiwi()


KIWI_FUNC = ('J', 'EC', 'ETM', 'ETN')
KIWI_CONTENT = ('NNG', 'NNP', 'NNB', 'NR', 'NP', 'VV', 'VA', 'MAG', 'MM')


@lru_cache(65536)
def _kiwi_cut(tok):
    """(offset where a word starts after a particle or an ending inside tok, offset of that particle or ending)
    ('남학생의수는' -> (4, 3)), by kiwi"""
    kw = _kiwi()
    if kw is None: return None
    ms = kw.tokenize(tok)
    for i in range(0, len(ms) - 1):
        m, n = ms[i], ms[i + 1]
        nnb = m.tag == 'NNB' and i == 0 and n.tag in ('VV', 'VA')          # '데걸리는': dependent noun + verb
        # an adnominal ending can not take a sentence ending: kiwi misread the next word ('않은네': '네' is '넷')
        # '-지 않다', '-게 되다' and the like: the auxiliary is written apart (only '-아/-어' + auxiliary may join, 제47항)
        aux = m.tag == 'EC' and m.form in ('지', '게', '고') and n.tag == 'VX'
        etm_ef = m.tag == 'ETM' and n.tag in ('EF', 'IC') and i + 2 == len(ms) and n.form in DET_NUM   # '만나는네': IC
        if not (m.tag.startswith(KIWI_FUNC) or nnb) or (n.tag not in KIWI_CONTENT and not etm_ef and not aux): continue
        # the particle or ending has its own letters ('내' = '나의', '닫힌' = '닫히' + 'ㄴ' share them: no cut there
        # unless the ending ends where the next word begins)
        if not nnb and i == 0: continue
        if m.tag == 'ETM' and n.tag == 'NNB' and n.form in ('데', '지') and i + 2 == len(ms): continue   # '같은데': '-은데'
        if m.start + m.len != n.start or (i and n.start <= ms[i - 1].start): continue
        if m.form == '의' and ms[i - 1].tag == 'NP' and m.start == ms[i - 1].start: continue     # '내' = '나의'
        heads = [h.form + ('@' if h.tag == 'NNP' else '') for h in ms[:i] if h.tag in KIWI_CONTENT or h.tag in ('XR', 'SL')]
        return n.start, m.start, n.form if n.tag in ('VV', 'VA') else '', n.form, tuple(heads)
    return None


def _kiwi_glued(lex, tok):
    """'남학생의수는' -> '남학생의 수는': a word after a particle or an ending inside one written word, when KICE
    writes both pieces as words and the dictionary does not list the left piece plus the next word as one"""
    cut = _kiwi_cut(tok)
    if not cut or cut[0] < 2 and not (cut[1] == 0 and lex.c([tok[:cut[0]]]) >= MIN_ALT): return None
    k, f, verb, head, lefts = cut
    x, y = tok[:k], tok[k:]
    # KICE writes the left piece, or the word before its particle / ending ('남학생' of '남학생의'), and the right one;
    # or the dictionary has them ('호르몬의양이': '호르몬', '양')
    sd = bool(std_dict())
    if not (lex.c([x]) or _word_ev(lex, x) or (f >= 2 and lex.c([tok[:f]])) or
            (sd and lefts and (dict_any(tok[:f]) or all(h.endswith('@') or dict_any(h) or dict_any(h + '다') for h in lefts)))): return None
    if not (lex.c([y]) or _word_ev(lex, y) or (sd and (dict_any(head) or dict_any(head + '다')))): return None
    # '닫힌구간', '나누어떨어진다': the dictionary lists the joined word (a verb by its stem + '다')
    if std_dict() and (any(dict_any(tok[:m]) or dict_any(tok[:m] + '다') for m in range(k + 1, len(tok) + 1))
                       or (verb and dict_any(x + verb + '다'))): return None
    return x + ' ' + y


def _verb_form(lex, y):
    """kiwi reads y as one verb plus endings, a verb KICE or the dictionary has ('작도록': '작' + '도록')"""
    kw = _kiwi()
    if kw is None: return False
    ms = kw.tokenize(y)
    if len(ms) < 2 or ms[0].tag not in ('VV', 'VA') or not all(m.tag.startswith('E') for m in ms[1:]): return False
    return dict_any(ms[0].form + '다') or lex.c([ms[0].form + '다']) >= MIN_ALT


def _after_formula(lex, tok, ph):
    """'§E 를대입하면' -> '를 대입하면', '§N 장이상일' -> '장 이상일': what KICE writes right after such a formula (a
    particle, the copula, a unit), glued to a word KICE or the dictionary has; not when the dictionary has a longer
    word at the start ('이등분하는')"""
    # first a right piece KICE writes, then one the dictionary has, then one kiwi reads as a verb ('§N 보다작도록')
    for weak in (0, 1, 2):
        r = _after_formula_pass(lex, tok, ph, weak)
        if r != '': return r
    return None


def _after_formula_pass(lex, tok, ph, weak):
    for k in range(len(tok) - 1, 0, -1):
        x, y = tok[:k], tok[k:]
        if lex.c([ph, x]) < MIN_ALT or y in DETACHED_PARTICLES: continue
        if x in ('이', '가') and y[:1] in '되돼' and len(y) >= 2 and not any(
                dict_any(tok[:m]) for m in range(k + 1, len(tok) + 1)): return x + ' ' + y      # '§N 이되었을'
        if _bound(y): continue
        if len(y) == 1 and (_tail_ok(y) or y in '면며고다지서요'): continue   # '학년일', '명이면': copula ending
        if std_dict() and any(dict_any(tok[:m]) and (_tail_ok(tok[m:]) or tok[m:m + 1] in ('해', '했', '돼', '됐')) or dict_any(tok[:m] + '다') and len(tok) - m <= 2
                              for m in range(k + 1, len(tok) + 1)):
            return None
        if (lex.c([y]) >= MIN_ALT or _word_ev(lex, y) >= MIN_ALT) if weak == 0 else \
                (std_dict() and not _fragment(y) and len(y) >= 2) if weak == 1 else _verb_form(lex, y):
            return x + ' ' + y
    return ''


def dict_word(w):
    """w is one word in the dictionary (written joined), not a phrase that may be spaced"""
    return any('^' not in raw and unit == '단어' for raw, unit, pos in std_dict().get(w, ()))


def dict_any(w):
    """w is a headword, a word or a phrase that may be written joined"""
    return w in std_dict()


def dict_noun(w):
    return any(pos in ('명사', '의존 명사', '대명사', '수사') for raw, unit, pos in std_dict().get(w, ()))


# ---- spelling and spacing (standard Korean, context-free) ----------------------------------------------------------
# (regex on normalized text, replacement, reason). Only what holds whatever the sentence.
_P = r'(?=$|[\s,.?)]|에서|에|의|은|을|만|으로|도)'
SPELL = [
    (r'(?<![가-힣])그 중' + _P, '그중', "'그중'은 한 낱말(표준국어대사전). '이 중'은 띄어 씀('이중'은 '二重')"),
    (r'(?<![가-힣])그 때' + _P, '그때', "'그때'는 한 낱말(표준국어대사전)"),
    (r'(?<![가-힣])이 때' + _P, '이때', "'이때'는 한 낱말(표준국어대사전)"),
    (r'(?<![가-힣])그 다음', '그다음', "'그다음'은 한 낱말(표준국어대사전)"),
    (r'갯수', '개수', "한자어 '개수(個數)'에는 사이시옷을 넣지 않음(한글 맞춤법 제30항)"),
    (r'최대값', '최댓값', "'최댓값'(사이시옷, 한글 맞춤법 제30항, 표준국어대사전)"),
    (r'최소값', '최솟값', "'최솟값'(사이시옷, 한글 맞춤법 제30항, 표준국어대사전)"),
    (r'극대값', '극댓값', "'극댓값'(사이시옷, 한글 맞춤법 제30항, 표준국어대사전)"),
    (r'극소값', '극솟값', "'극솟값'(사이시옷, 한글 맞춤법 제30항, 표준국어대사전)"),
    (r'절대값', '절댓값', "'절댓값'(사이시옷, 한글 맞춤법 제30항, 표준국어대사전)"),
    (r'함수값', '함숫값', "'함숫값'(사이시옷, 한글 맞춤법 제30항, 표준국어대사전)"),
    (r'기대값', '기댓값', "'기댓값'(사이시옷, 한글 맞춤법 제30항, 표준국어대사전)"),
    (r'대표값', '대푯값', "'대푯값'(사이시옷, 한글 맞춤법 제30항, 표준국어대사전)"),
    (r'근사값', '근삿값', "'근삿값'(사이시옷, 한글 맞춤법 제30항, 표준국어대사전)"),
    (r'꼭지점', '꼭짓점', "'꼭짓점'(사이시옷, 한글 맞춤법 제30항, 표준국어대사전)"),
    (r'([할일될을])(때)(?![가-힣]*[까])', None, "'때'는 명사라 앞말과 띄어 씀(한글 맞춤법 제42항)"),
    (r'([는은인한할일될된던])(것)', None, "'것'은 의존 명사라 앞말과 띄어 씀(한글 맞춤법 제42항)"),
    (r'([할될을])(수) (?=있|없)', None, "'수'는 의존 명사라 앞말과 띄어 씀(한글 맞춤법 제42항)"),
    (r'(?<![가-힣])(한|두|세|네|몇)(개|가지|번째|번|명|쌍)(?![가-힣]*[가-힣]{3})', None,
     "단위를 나타내는 명사는 앞말과 띄어 씀(한글 맞춤법 제43항)"),
    (r'([가-힣]+) (씩)', r'\1\2', "'-씩'은 접미사라 앞말에 붙여 씀"),
    (r'([가-힣]+) (마다)(?![가-힣])', r'\1\2', "'마다'는 조사라 앞말에 붙여 씀"),
    (r'([가-힣]+) (이다)(?=[\s.,)]|$)', r'\1\2', "서술격 조사 '이다'는 앞말에 붙여 씀"),
    (r'([가-힣]+) (의|을|를|은|는|에|에서|에게|에는|으로|로|와|과|까지|부터)(?=[\s,.?)]|$)', r'\1\2',
     "조사는 앞말에 붙여 씀(한글 맞춤법 제41항)"),
    (r'서로 소(?![가-힣])', '서로소', "'서로소'는 한 낱말(표준국어대사전)"),
    (r'(을|를) (?:§[VNFE] )?(?:(?:동시에|모두|항상|각각|반드시|함께|다|또한) )?만족(하는|한다|할|하도록|하고|하면)', None,
     "'만족하다'는 목적어(을/를)를 받지 않음: '…을 만족시키는'(표준국어대사전 '만족하다'는 자동사·형용사)"),
]
SPELL = [(re.compile(a), b, c) for a, b, c in SPELL]


def _spell_fix(m, rep):
    s = m.group(0)
    if rep is not None:
        return m.expand(rep)
    if s.startswith(('을 ', '를 ')) and '만족' in s:
        return s[:s.index('만족')] + '만족시키' + {'하는': '는', '한다': 'ㄴ다', '할': 'ㄹ', '하도록': '도록', '하고': '고', '하면': '면'}[m.group(2)]
    return m.group(1) + ' ' + m.group(2)


def spell(norm):
    out = []
    for rx, rep, why in SPELL:
        for m in rx.finditer(norm):
            fix = _spell_fix(m, rep)
            if fix == '만족시키ㄴ다': fix = '만족시킨다'
            fix = fix.replace('만족시키ㄴ다', '만족시킨다').replace('만족시키ㄹ', '만족시킬')
            out.append(dict(kind='spell', start=m.start(), end=m.end(), have=m.group(0).strip(), fix=fix.strip(), why=why))
    return out


# ---- KICE usage ----------------------------------------------------------------------------------------------------
# particles and copula forms: two words that differ only in these are the same word in another role, not a slip
PART = ('', '은', '는', '이', '가', '을', '를', '의', '에', '에서', '와', '과', '로', '으로', '도', '만', '에게', '까지',
        '부터', '보다', '이고', '이며', '이다', '이므로', '이면', '인', '일', '에서의', '으로의', '로의', '과의', '와의', '에는', '에도')


def _particle_swap(w, v):
    k = 0
    while k < min(len(w), len(v)) and w[k] == v[k]: k += 1
    for j in range(k, max(0, k - 2) - 1, -1):              # the stem may end before the first differing letter
        if j and w[j:] in PART and v[j:] in PART: return True
    return False


def similar(lex, w, maxn=12, swaps=False):
    """KICE words close to w: the same first two syllables (w of 3+), or at most two jamo apart from the same initial;
    never w with another particle ('원은' / '원의')"""
    if not HANGUL.match(w): return []
    jw = jamo(w)
    out = []
    for v, jv in lex.vocab().get(jw[0], ()):
        if v == w or (not swaps and _particle_swap(w, v)): continue
        # another ending of the same stem: the first syllable equal and at most the last two syllables differ;
        # a different noun ('중점' / '중심') shares less than that
        k = 0
        while k < min(len(w), len(v)) and w[k] == v[k]: k += 1
        if not k or k < len(w) - 2 or k < len(v) - 3: continue
        pre = len(w) >= 3 and len(v) >= 3 and k >= 2
        if pre or (abs(len(jv) - len(jw)) <= 2 and edit(jw, jv, 2) <= 2):
            out.append(v)
    # KICE writes the full form of a contracted ending ('대해' -> '대하여', '됐다' -> '되었다')
    for v in _expand(w):
        if v not in out and lex.c([v]): out.append(v)
    return out


CONTRACT = (('했', '하였'), ('해', '하여'), ('됐', '되었'), ('돼', '되어'), ('봐', '보아'), ('줘', '주어'), ('놨', '놓았'),
            ('놔', '놓아'), ('줬', '주었'), ('봤', '보았'))


def _kiwi_verb(w):
    """kiwi reads w as a 하다/되다 verb with the ending '-어/-었' ('향해' = '향하' + '어'; not '수해', '지난해')"""
    kw = _kiwi()
    if kw is None: return False
    ms = kw.tokenize(w)
    return any(m.tag in ('VV', 'VA', 'XSV', 'XSA') and m.form.endswith(('하', '되')) and n.tag.startswith(('EC', 'EF', 'EP'))
               and n.form[:1] in '어었여였' for m, n in zip(ms, ms[1:]))


def _full_form(lex, w, prev=''):
    """'참가했다' -> '참가하였다': a contracted 하다/되다 ending, when KICE or the dictionary has the verb
    ('참가하는' ..., '참가하다'); a bare '해' / '했다' only after an object or an adverbial ('시행을 해', '선으로 해'),
    since the noun '해' follows '의' ('방정식의 해')"""
    forms = {'하': [f for f in VERB_FORMS if f[0] in '하한할'] + ['하였다', '하였고', '하였을', '하였으며', '하였더니', '하여야'],
             '되': [f for f in VERB_FORMS if f[0] in '되된될'] + ['되었다', '되었고', '되었을', '되어야']}
    for a, b in CONTRACT[:4]:
        k = w.rfind(a)
        if k == 0 and a in ('됐', '돼') and (lex.c([b + w[1:]]) or _kiwi_verb(w)): return b + w[1:]   # '됐다' -> '되었다'
        if k == 0 and a in ('해', '했') and (w == '해' or a == '했') and prev.endswith(('을', '를', '로', '번')):
            return b + w[1:]
        if k <= 0 or not HANGUL.match(w[:k]): continue
        if a in '해돼' and w[k + 1:] not in ('', '야'): continue    # '정해지다', '해서': not this one
        stem = w[:k]
        if dict_any(w) and not lex.c([stem + b]) and not _kiwi_verb(w): continue   # a noun ('지난해', '수해'); not '향해'
        verb = b[0] + '다'
        if lex.c([stem + b]) or any(lex.c([stem + f]) for f in forms[b[0]]) or \
                (std_dict() and dict_noun(stem) and dict_any(stem + verb)):
            return stem + b + w[k + len(a):]
    return None


def _expand(w):
    out = []
    for a, b in CONTRACT:
        k = w.rfind(a)
        if k > 0: out.append(w[:k] + b + w[k + len(a):])
    return out


def _fmt_counts(n, o):
    return f'2022~ {n}·2010~2021 {o}'


def _josa(word, pair):
    """pair like '은는': the first after a final consonant, the second after none (or after a placeholder)"""
    j = _jong(word[-1]) if word else None
    return f"'{word}'" + (pair[0] if j else pair[1])


def _fmt_ids(ids):
    return ', '.join(ids[:2])


def _best_window(lex, left, alt, right, cur=False):
    """the attested window around alt tokens: (tokens, count) preferring both neighbours, then one, then alt alone;
    cur: only windows KICE writes since 2022"""
    best = None
    for L in (left, []):
        for R in (right, []):
            w = L + alt + R
            if len(w) > 3 or (not L and not R and len(alt) > 0 and best is not None): continue
            n, o, _ = lex.get(w)
            c = n + o
            if c and (n or not cur) and (best is None or (len(w), c) > (len(best[0]), best[1])):
                best = (w, c)
    return best


PARTICLES = (('으로', '로'), ('을', '를'), ('은', '는'), ('이', '가'), ('과', '와'))   # (after a final consonant, after none)
DETERMINERS = {'이', '그', '저', '이러한', '그러한', '이와', '그와'}
# nouns that mark a part of what came before ('이 중'); other nouns after '이 · 그' are ordinary reference
PART_NOUNS = {'중', '중에서', '가운데', '때', '다음', '후', '뒤', '경우'}


def _jong(ch):
    o = ord(ch) - 0xAC00
    return o % 28 if 0 <= o < 11172 else None


# ㅅ-irregular verbs end in an open syllable before '-은/-을' ('그은', '지은', '이을'), and a few nouns end in
# an open syllable + '을' ('가을', '마을', '고을', '노을')
_OPEN_EUN_OK = set('지저')               # 짓다, 젓다 also in compounds ('짝지은', '휘저은')
_OPEN_EUN_ONE = set('그나이부')         # 긋다, 낫다, 잇다, 붓다: the verb alone
_OPEN_EUL_OK = _OPEN_EUN_OK | set('가마고노')


def _ends_in_ending(w):
    """kiwi reads w as ending with a verb ending ('비하여': '비하' + '어')"""
    kw = _kiwi()
    if kw is None or not w: return False
    ms = kw.tokenize(w)
    return bool(ms) and ms[-1].tag.startswith(('EC', 'EF')) and len(ms) > 1 and ms[-2].tag in ('VV', 'VA', 'XSV', 'XSA', 'VX')


def _allomorph_need(stem, c, v):
    j = _jong(stem[-1])
    if j is None: return None
    return (v if j in (0, 8) else c) if c == '으로' else (c if j else v)      # ㄹ takes '로'


def _verb_word(tok):
    """kiwi reads tok as one dictionary verb whose stem ends in a consonant, with endings only: '닿는' and '닿은'
    are both right (present/past), so 는/은 is not an allomorph slip there. Vowel stems ('만나은') and adjectives
    ('알맞는') stay checked."""
    kw = _kiwi()
    if kw is None or not std_dict(): return False
    ms = kw.tokenize(tok)
    st = ms[0].form if ms else ''
    return len(ms) >= 2 and ms[0].tag == 'VV' and ms[0].start == 0 and dict_any(st + '다') and \
        '가' <= st[-1] <= '힣' and (ord(st[-1]) - 0xAC00) % 28 != 0 and \
        all(m.tag.startswith('E') for m in ms[1:]) and ms[-1].start + ms[-1].len == len(tok)


def _proper_noun(stem, tok):
    """kiwi reads stem as one proper noun (a name: '영희', '철수') and the dictionary has no word tok"""
    kw = _kiwi()
    if kw is None or len(stem) < 2 or dict_any(tok): return False
    ms = kw.tokenize(stem)
    return len(ms) == 1 and ms[0].tag == 'NNP' and ms[0].form == stem


def allomorph(norm, lex):
    """'조건를' -> '조건을': a particle that does not fit the final consonant before it, when KICE never writes the
    word as given. Always wrong: '를' after a final consonant, '으로' after none or ㄹ, '-은/-을' right after '하'
    or '되' (a verb takes '-ㄴ/-ㄹ'). Otherwise the right form must be what KICE writes after the same word or after
    the word's last syllables ('위치벡터을': '벡터를' in KICE, '벡터을' never), so '사이', '평가', '깎는' and the
    like are never touched"""
    out = []
    why = "받침 있는 말 뒤에는 '을·은·이·과·으로', 없는 말 뒤에는 '를·는·가·와·로'(ㄹ 받침 뒤는 '로')"
    toks = tokens(norm)
    for ti, (tok, st, en) in enumerate(toks):
        if not HANGUL.match(tok) or len(tok) < 2 or lex.c([tok]): continue
        nx = toks[ti + 1][0] if ti + 1 < len(toks) else ''
        if nx and HANGUL.match(nx) and _copula_split(lex, tok, nx, ti + 2 >= len(toks) or toks[ti + 2][0] in ENDS):
            continue                                                    # '경우이 다': the copula, split from its ending
        for c, v in PARTICLES:
            p = c if tok.endswith(c) else v if tok.endswith(v) else None
            if not p or len(tok) <= len(p): continue
            stem = tok[:-len(p)]
            need = _allomorph_need(stem, c, v)
            if need is None or need == p: break
            if p in ('이', '가') and _ends_in_ending(stem): break           # '비하여이': '비하여 이', no particle after a verb ending
            if _verb_word(tok): break                                       # '닿는', '놓은': a verb with its ending
            j = _jong(stem[-1])
            # no word ends in a final consonant + '를' or '와', or in none + '으로'; none + '은' / '을' only the
            # ㅅ-irregular verbs and the nouns in _OPEN_EU*_OK
            sure = (p in ('를', '와') and j) or (p == '으로' and j in (0, 8)) or \
                (p == '은' and not j and stem[-1] not in _OPEN_EUN_OK and stem not in _OPEN_EUN_ONE) or \
                (p == '을' and not j and stem[-1] not in _OPEN_EUL_OK and stem not in _OPEN_EUN_ONE) or \
                lex.c([stem + need]) or (len(stem) >= 2 and lex.c([stem])) or \
                (len(stem) >= 2 and dict_noun(stem) and not dict_any(tok)) or \
                _proper_noun(stem, tok) or _plural(lex, stem)                    # '영희과': a name (kiwi NNP); '전구들는'
            if not sure:
                # '사이', '평가', '결과', '경로', '깎는': the syllable may belong to the word. Sure when the word's last
                # syllables are a noun KICE writes with a particle, and never followed by this syllable
                for k in range(len(stem)):
                    s = stem[k:]
                    if lex.c([s + p]): break                       # the word does end this way somewhere
                    # particles only nouns take ('-은' also follows a verb: '깎은' says nothing about '깎는')
                    ev = sum(lex.c([s + q]) for q in ((need,) if p != '는' else ()) + ('의', '에', '에서', '도', '만', '과', '으로'))
                    if ev >= (1 if k == 0 and len(s) >= 2 else 2):
                        sure = True; break
            if sure:
                out.append(dict(kind='spell', start=st, end=en, have=tok, fix=stem + need, why=why))
            break
    return out


def usage(norm, lex, skip=()):
    """suggestions from KICE usage for one paragraph of normalized text:
    spacing (a word KICE never writes that it writes as two words, or two words it writes as one),
    a word KICE never writes whose stem it writes with another ending in this context, and a determiner with a
    common word KICE never puts after it ('이 중')"""
    out = []
    doc = {t[0] for t in tokens(norm) if HANGUL.match(t[0])}
    reps = Counter(t[0] for t in tokens(norm))
    docpairs = set()
    for sent in sentences(tokens(norm)):
        docpairs.update((x[0], y[0]) for x, y in zip(sent, sent[1:]) if HANGUL.match(x[0]) and HANGUL.match(y[0]))
    for sent in sentences(tokens(norm)):
        w = [t[0] for t in sent]
        done = set()
        for i in range(len(w) - 1):
            # the same text writes the word whole elsewhere ('응 시자의' ... '응시자'), and KICE never spaces it
            a, b = w[i], w[i + 1]
            if i in done or not (HANGUL.match(a) and HANGUL.match(b)): continue
            if any(s <= sent[i][1] < e or s <= sent[i + 1][1] < e for s, e in skip): continue
            # a particle on its own follows a formula; after a word it is a piece of the next one ('직사각형의 가 로의')
            # a particle after a word; after a particle ('§E 의 과 제를') it is no particle either
            particle = _bound(a) and not (i and HANGUL.match(w[i - 1]))
            if any(lex.get([a, b])[:2]) or particle or len(a) + len(b) < 3: continue    # '작 업': too short to tell
            head = a + b[:2]
            whole = next((t for t in doc if t.startswith(head) and len(t) > len(a)), None)
            if whole:
                out.append(dict(kind='spell', start=sent[i][1], end=sent[i + 1][2], have=a + ' ' + b, fix=a + b,
                                why=f"같은 글에 붙여 쓴 '{whole}' 있음"))
                done.update((i, i + 1)); continue
            # one word of the dictionary split in two ('응 시자의', '초 점까지', '진 행하는'); not after a determiner or
            # a numeral ('이 중' / '이중', '한 번' / '한번'), nor a phrase it lets be spaced ('신뢰 구간')
            if a in DET_NUM: continue
            # a one-letter piece may close the word before it ('성립한다 고 한다')
            if len(a) == 1 and i and HANGUL.match(w[i - 1]) and _joined_ev(lex, w[i - 1] + a): continue
            # a piece KICE does not write as a word, and KICE writes the whole ('표준편 차보다', '주 어져')
            if ((not lex.c([a]) and _fragment(a)) or (not lex.c([b]) and _fragment(b))) and _joined_ev(lex, a + b):
                out.append(dict(kind='spell', start=sent[i][1], end=sent[i + 1][2], have=a + ' ' + b, fix=a + b,
                                why=f"평가원은 '{a + b}'로 붙여 씀"))
                done.update((i, i + 1)); continue
            # a bare verb stem never ends a written word ('내려놓 지', '있으 므로'): the dictionary has the verb, and
            # kiwi reads the joined form as that verb plus endings only
            if _bare_stem(lex, a, b) or _verb_split(lex, a, b) or \
                    _copula_split(lex, a, b, i + 2 >= len(w) or w[i + 2] in ENDS):
                out.append(dict(kind='spell', start=sent[i][1], end=sent[i + 1][2], have=a + ' ' + b, fix=a + b,
                                why='어간과 어미는 붙여 씀(한글 맞춤법 제2항)'))
                done.update((i, i + 1)); continue
            term = _kice_term(lex, a, b)
            if term:
                out.append(dict(kind='spell', start=sent[i][1], end=sent[i + 1][2], have=a + ' ' + b, fix=a + b,
                                why=f"평가원은 용어 '{term}'을 늘 붙여 씀(전문 용어는 붙여 써도 됨, 한글 맞춤법 제50항)"))
                done.update((i, i + 1)); continue
            if _kiwi_join(lex, a, b):
                out.append(dict(kind='spell', start=sent[i][1], end=sent[i + 1][2], have=a + ' ' + b, fix=a + b,
                                why=f"'{a + b}'은 한 낱말로 읽힘(형태소 분석 kiwi, 한글 맞춤법 제2항)"))
                done.update((i, i + 1)); continue
            stem = _dict_split(lex, a, b)
            if stem:
                out.append(dict(kind='spell', start=sent[i][1], end=sent[i + 1][2], have=a + ' ' + b, fix=a + b,
                                why=f"'{stem}'은 한 낱말(표준국어대사전)"))
                done.update((i, i + 1))
        for i, tok in enumerate(w):
            if i in done: continue
            if not HANGUL.match(tok) or any(s <= sent[i][1] < e for s, e in skip): continue
            cut = _time_ji(tok, w[i + 1:i + 3])
            if cut:
                out.append(dict(kind='spell', start=sent[i][1], end=sent[i][2], have=tok, fix=cut,
                                why="지난 시간을 뜻하는 '지'는 의존 명사라 띄어 씀(한글 맞춤법 제42항)"))
                done.add(i); continue
            if lex.c([tok]):
                tn, to, _ = lex.get([tok])
                # an old form: papers before 2022 wrote it 10+ times, KICE since 2022 never, and KICE since 2022
                # writes the same verb's present adnominal MIN_CTX+ times ('나타낸' -> '나타내는'): a style suggestion
                alt = _present_adnominal(tok) if tn == 0 and to >= 10 else None
                if alt and lex.get([alt])[0] >= MIN_CTX:
                    an, ao, aid = lex.get([alt])
                    out.append(dict(kind='usage', start=sent[i][1], end=sent[i][2], have=tok, pair=(tn, to),
                                    alts=[(alt, an, ao, aid)], style=True))
                    done.add(i); continue
                # a contraction older papers wrote now and then, KICE since 2022 never ('의해' -> '의하여'), while
                # KICE wrote the full form at least five times as often
                full = None if tn else _full_form(lex, tok, w[i - 1] if i else '')
                if full:
                    fn, fo, _ = lex.get([full])
                    if fn + fo >= MIN_ALT and fo >= 5 * to or tok[-1] in '해돼' or '했' in tok or '됐' in tok:
                        out.append(dict(kind='spell', start=sent[i][1], end=sent[i][2], have=tok, fix=full,
                                        why="평가원은 '-하였-·-되었-·-하여'를 줄이지 않고 씀"))
                        done.add(i)
                continue
            # two nouns of the dictionary glued that it does not list as one word ('보라색카드를'), or a noun glued
            # to the dependent noun '중' ('부분중', 제42항)
            cut = _after_formula(lex, tok, w[i - 1]) if i and w[i - 1] in FORM_TOKENS else None
            if cut:
                out.append(dict(kind='spell', start=sent[i][1], end=sent[i][2], have=tok, fix=cut,
                                why='수식 뒤 조사·단위와 다음 낱말은 띄어 씀(한글 맞춤법 제2항)'))
                done.add(i); continue
            cut = _kiwi_glued(lex, tok)
            if cut:
                out.append(dict(kind='spell', start=sent[i][1], end=sent[i][2], have=tok, fix=cut,
                                why='조사·어미 뒤의 낱말은 띄어 씀(한글 맞춤법 제2항, 형태소 분석 kiwi)'))
                done.add(i); continue
            cut = _dict_merge(lex, tok, reps[tok] > 1)
            if cut:
                out.append(dict(kind='spell', start=sent[i][1], end=sent[i][2], have=tok, fix=cut[0],
                                why=cut[1]))
                done.add(i); continue
            cut = _kiwi_space(lex, tok) if reps[tok] == 1 else None
            if cut:
                out.append(dict(kind='spell', start=sent[i][1], end=sent[i][2], have=tok, fix=cut,
                                why='두 낱말로 읽힘(형태소 분석 kiwi 띄어쓰기, 한글 맞춤법 제2항)'))
                done.add(i); continue
            cut = _free_compound(lex, tok) if reps[tok] == 1 and FC_MODE else None
            if cut:
                out.append(dict(kind='hint' if FC_MODE == 'hint' else 'spell', start=sent[i][1], end=sent[i][2],
                                have=tok, fix=cut, why='사전에 없는 명사+명사 합성어: 두 낱말로 띄어 쓰는지 확인'
                                '(표준국어대사전·평가원·형태소 분석 kiwi에 붙인 꼴 없음, 한글 맞춤법 제2·49항)'))
                done.add(i); continue
            # the same text writes these two words apart elsewhere ('빨간색카드' ... '빨간색 카드가')
            cut = next(((tok[:k], tok[k:], x + ' ' + y) for k in range(2, len(tok) - 1) for x, y in docpairs
                        if x == tok[:k] and y[:2] == tok[k:k + 2] and not _bound(y) and y not in DETACHED_PARTICLES), None)
            if cut:
                out.append(dict(kind='spell', start=sent[i][1], end=sent[i][2], have=tok, fix=cut[0] + ' ' + cut[1],
                                why=f"같은 글에 띄어 쓴 '{cut[2]}' 있음"))
                done.add(i); continue
            left, right = w[max(0, i - 1):i], w[i + 1:i + 2]
            sp = []                                       # spacing
            for k in range(1, len(tok)):
                sp.append(([tok[:k], tok[k:]], left, right))
            if right and HANGUL.match(right[0]): sp.append(([tok + right[0]], left, w[i + 2:i + 3]))
            if left and HANGUL.match(left[0]): sp.append(([left[0] + tok], w[max(0, i - 2):i - 1], right))
            r = _rank(lex, sp, MIN_ALT, core=1, need_ctx=False, cur=True)
            if not r:
                # a word split in two ('동 전은', '일 치할', '부 채꼴을'): a one-syllable piece, or a second piece that
                # begins no KICE word. Spacing has not changed since 2010, so an older question counts; two
                # questions are enough, one when the other piece is unknown too ('뒤 집고'). Not two pieces that are
                # words ('주행 거리', '최단 거리': KICE writes such compounds both ways)
                frag = []
                for a, b, alt in ((tok, right[0], sp[-2] if left and HANGUL.match(left[0]) else sp[-1]) if right and HANGUL.match(right[0]) else (None, None, None),
                                  (left[0], tok, sp[-1]) if left and HANGUL.match(left[0]) else (None, None, None)):
                    if a is None: continue
                    if len(a) == 1 or len(b) == 1 or (not lex.c([b]) and not lex.starts(b[:2])):
                        frag.append((alt, 1 if not lex.c([a]) or not lex.c([b]) else 2))
                for alt, least in frag:
                    r = _rank(lex, [alt], least, core=1, cur=False, on_alt=True)
                    if r: break
            if not r:
                # two words KICE writes side by side, glued ('가장큰', '타원위에')
                # (not a one-syllable first piece: '가구' is no '가 구')
                r = _rank(lex, sp[1:len(tok) - 1], 2, core=1, cur=True, on_alt=True)
            kind = 'spacing'
            if not r:
                cut = _glued(lex, tok, bool(left) and left[0] in FORM_TOKENS)
                if cut:
                    out.append(dict(kind='spell', start=sent[i][1], end=sent[i][2], have=tok, fix=cut,
                                    why='앞말이 조사·어미로 끝나 뒷말과 띄어 씀(한글 맞춤법 제2항)'))
                    done.add(i); continue
            if not r:                                 # a contracted ending KICE writes in full ('대해' -> '대하여')
                r = _rank(lex, [([v], left, right) for v in _expand(tok) if lex.c([v])], MIN_ALT, core=1)
                kind = 'usage'
                full = None if r else _full_form(lex, tok, left[0] if left else '')
                if full:
                    out.append(dict(kind='spell', start=sent[i][1], end=sent[i][2], have=tok, fix=full,
                                    why="평가원은 '-하였-·-되었-·-하여'를 줄이지 않고 씀"))
                    done.add(i); continue
            if not r and (not right or right[0] in ENDS) and not tok.endswith('다'):
                # another ending of the sentence's last word ('구하여라.' / '구하시오.'): only there, because a word
                # KICE never wrote inside a sentence is far more often a rare word than a slip
                # a declarative '-다' is formed freely; the alternative must itself end a sentence
                r = _rank(lex, [([v], [], right) for v in similar(lex, tok) if v.endswith(('시오', '다'))],
                          MIN_CTX, core=1, cur=True)
            if r:
                out.append(dict(kind=kind, start=sent[i][1], end=sent[i][2], have=tok, alts=r, hc=(0, 0, [])))
                done.add(i)
        for i in range(len(w) - 1):
            a, b = w[i], w[i + 1]
            if i in done or i + 1 in done or not (HANGUL.match(a) and HANGUL.match(b)): continue
            if any(s <= sent[i][1] < e or s <= sent[i + 1][1] < e for s, e in skip): continue
            L, R = w[max(0, i - 1):i], w[i + 2:i + 3]
            # not when b starts the next word instead ('의 과 제를': '과제를' is attested, '제를' is no word)
            nxt = bool(R) and HANGUL.match(R[0]) and _joined_ev(lex, b + R[0]) and not lex.c([R[0]])
            if (_bound(b) or b in ('될', '된', '됨')) and not nxt and (lex.c([a]) or (len(a) >= 2 and dict_noun(a)) or _plural(lex, a)) and not any(lex.get([a, b])[:2]):
                # a particle, the copula or a verb ending split off its word ('홀수 이면', '원점 이', '이동 하는'):
                # 제41항 and the verb's own spelling; KICE writes the joined form, in any year
                r = _rank(lex, [([a + b], L, R)], 1, core=1, cur=False, on_alt=True)
                if r:
                    out.append(dict(kind='spacing', start=sent[i][1], end=sent[i + 1][2], have=a + ' ' + b,
                                    hc=(0, 0, []), alts=r))
                    done.update((i, i + 1)); continue
                why = _detached(lex, a, b)
                if why:
                    out.append(dict(kind='spell', start=sent[i][1], end=sent[i + 1][2], have=a + ' ' + b,
                                    fix=a + b, why=why))
                    done.update((i, i + 1)); continue
            pn, po, _ = lex.get([a, b])
            if not lex.c([b]): continue
            # '최댓값이라고 하자' -> '최댓값이라 하자': KICE since 2022 never writes '-라고 하자', always '-라 하자'
            if a.endswith('라고') and b == '하자' and not pn:
                nn = lex.get(['라', b])[0] + lex.get(['이라', b])[0]
                if nn >= MIN_CTX and not lex.get(['라고', b])[0] and not lex.get(['이라고', b])[0]:
                    out.append(dict(kind='usage', start=sent[i][1], end=sent[i + 1][2], have=a + ' ' + b,
                                    hc=(0, 0, []), alts=[(a[:-1] + ' ' + b, nn, 0, [])], pair=(pn, po)))
                    done.update((i, i + 1)); continue
            if not lex.c([a]):
                # a clause ending KICE never writes ('이라고 하자'): the clause-end rule below, nothing else
                if (i + 2 == len(w) or w[i + 2] in (',', '.', '?', '!')) and not pn and not po:
                    alts = [([v, b], L, R) for v in similar(lex, a, swaps=True) if _same_stem(a, v)]
                    r = [x for x in _rank(lex, alts, MIN_CTX, core=2) if x[1]]
                    if r:
                        out.append(dict(kind='usage', start=sent[i][1], end=sent[i + 1][2], have=a + ' ' + b,
                                        hc=(0, 0, []), alts=r, pair=(pn, po)))
                        done.update((i, i + 1))
                continue
            item = dict(kind='spacing', start=sent[i][1], end=sent[i + 1][2], have=a + ' ' + b, hc=(0, 0, []))
            # an older paper's form of a word that KICE since 2022 writes with another ending of the same stem
            # before the same word ('나타낸 영역' / '나타내는 영역'): the variant in 5+ 2022~ questions
            an, ao, _ = lex.get([a])
            if not an and ao and not pn and len(a) >= 2:
                ja = jamo(a)
                alts = []
                for v in similar(lex, a, swaps=True):
                    jv = jamo(v); m = 0
                    while m < min(len(ja), len(jv)) and ja[m] == jv[m]: m += 1
                    if m < len(ja) - 1 or len(jv) > len(ja) + 3 or lex.get([v])[0] < 5: continue
                    # before the same word, or the same noun with another particle ('나타내는 곡선' / '곡선을')
                    for b2 in [b] + [b[:-len(q)] for q in NOUN_PARTICLES if b.endswith(q) and len(b) > len(q) + 1]:
                        if sum(lex.get([v, b2])[:2]):
                            alts.append(([v, b2], L, [])); break
                r = [x for x in _rank(lex, alts, 1, core=2) if x[1] or x[2] >= 2]
                if r:
                    item.update(kind='usage', alts=r, pair=(pn, po))
                    out.append(item); done.update((i, i + 1)); continue
            if not pn and not po:
                least = 2 if min(len(a), len(b)) == 1 else MIN_ALT       # '부 등식': a one-syllable piece
                r = _rank(lex, [([a + b], L, R)], least, core=1, need_ctx=False, cur=True, on_alt=True)
                if not r and min(len(a), len(b)) == 1:
                    # a one-syllable piece of a word KICE wrote before 2022 ('응 시자', '진 행하는')
                    r = _rank(lex, [([a + b], L, R)], 1, core=1, need_ctx=False, cur=False, on_alt=True)
                if r:
                    item['alts'] = r; out.append(item); done.update((i, i + 1)); continue
            # determiner + a common word, never side by side; a determiner, not '이' as a particle after a formula
            if not pn and not po and a in DETERMINERS and b in PART_NOUNS and not (i and w[i - 1] in FORM_TOKENS) and lex.c([b]) >= ABSENT_DF:
                item.update(kind='absent', alts=_refer_back(lex, a, b, w[:i]))
                out.append(item); done.update((i, i + 1)); continue
            # a clause ending KICE does not write since 2022 ('라고 하자'), when it writes the same clause end with
            # another form of one of the two words ('라 하자')
            # (here another particle-like ending counts: '같은 때' / '같을 때')
            if (i + 2 == len(w) or w[i + 2] in (',', '.', '?', '!')) and not pn:
                # only the word before the clause end changes; another final word would be another sentence form
                alts = [([v, b], L, R) for v in similar(lex, a, swaps=True) if _same_stem(a, v)]
                r = [x for x in _rank(lex, alts, MIN_CTX, core=2) if x[1]]     # still written since 2022
                if r:
                    item.update(kind='usage', alts=r, pair=(pn, po))
                    out.append(item); done.update((i, i + 1))
    return out


def _tail_ok(t):
    """what may follow a noun inside one written word: nothing, particles, the copula, 하다/되다 endings, a suffix"""
    return not t or t in DETACHED_PARTICLES or _bound(t) or t.startswith(
        ('하', '되', '시키', '이', '인', '일', '적', '들', '까지', '의', '을', '를', '은', '는', '에', '과', '와', '로',
         '으로', '도', '만', '가'))


def _joined_ev(lex, t):
    """KICE writes t, or t's word before a particle ('표준편차보다': '표준편차')"""
    return lex.c([t]) or _word_ev(lex, t) or any(
        t.endswith(p) and len(t) > len(p) + 1 and lex.c([t[:-len(p)]])
        for p in DETACHED_PARTICLES)


M_JOIN = float(os.environ.get('KICE_PHRASE_MJOIN', '8'))   # kiwi log-score margin, set on dev only


def _kice_term(lex, a, b):
    """'이차 정사각행렬' -> '이차정사각행렬': a term (nouns only) KICE writes joined in MIN_ALT+ questions, with or
    without a particle, and never with this space ('정사각행렬', '연립부등식', '표본평균'). The term list is KICE's
    own text; kiwi only checks that it is nouns"""
    if len(a) < 2 or len(a) + len(b) < 4: return None
    for j in range(len(b), 0, -1):
        t, rest = a + b[:j], b[j:]
        if rest and rest not in DETACHED_PARTICLES and not _bound(rest): continue
        if lex.c([t]) < MIN_ALT or lex.c([a, b[:j]]) or lex.c([a, b]): continue
        kw = _kiwi()
        if kw is not None and not all(m.tag.startswith(('NN', 'XSN', 'XPN', 'SL')) for m in kw.tokenize(t)): continue
        return t
    return None


def _kiwi_join(lex, a, b):
    """'과 제를' -> '과제를', '연립부등 식이' -> '연립부등식이': kiwi reads the joined form as one noun across the
    space, by a clear margin over the spaced form, and KICE never writes the pair"""
    kw = _kiwi()
    if kw is None or lex.c([a, b]) or (lex.c([a]) >= MIN_ALT and lex.c([b]) >= MIN_ALT): return False
    j = kw.analyze(a + b)[0]
    if j[1] - kw.analyze(a + ' ' + b)[0][1] < M_JOIN: return False
    return any(m.tag in ('NNG', 'NNP') and m.start < len(a) < m.start + m.len and (lex.c([m.form]) or dict_any(m.form))
               for m in j[0])


def _kiwi_space(lex, tok):
    """'중가까운' -> '중 가까운': kiwi's spacing model puts exactly one space in a word KICE never writes, and KICE
    writes both pieces (or the right one with a particle / ending)"""
    kw = _kiwi()
    if kw is None or len(tok) < 3: return None
    sp = kw.space(tok)
    if sp.replace(' ', '') != tok: return None
    cuts = [k for k in range(1, len(tok)) if _cut_at(sp, k)]
    good = []
    for k in cuts:
        x, y = tok[:k], tok[k:]
        if lex.c([x]) < MIN_ALT or _bound(y) or y in DETACHED_PARTICLES: continue
        if not (lex.c([y]) >= MIN_ALT or _word_ev(lex, y) >= MIN_ALT): continue
        mx, my = kw.tokenize(x), kw.tokenize(y)
        if not my or my[0].tag.startswith(('VCP', 'J', 'E', 'XS')): continue          # '상수 일': the copula
        if len(y) == 1 and mx and mx[-1].tag == 'ETM': continue                       # '같은데': '-은데'
        if mx and mx[-1].tag.startswith('NN') and my[0].tag.startswith('NN') and mx[-1].tag != 'NNB': continue  # noun+noun
        if std_dict() and any(dict_any(tok[:m]) and _tail_ok(tok[m:]) for m in range(k + 1, len(tok) + 1)): continue
        good.append(x + ' ' + y)
    return good[0] if len(good) == 1 else None


FC_MODE = os.environ.get('KICE_PHRASE_FC', '')            # '' off, 'main', 'hint' (set by --hints)
M_FC = float(os.environ.get('KICE_PHRASE_MFC', '-10'))     # kiwi log-score margin for _free_compound, set on dev only


def _free_compound(lex, tok):
    """'전체고등학생' -> '전체 고등학생': two dictionary nouns of 2+ letters glued (with particles after), when the
    dictionary, KICE (no word of it starts with the join) and kiwi (not one noun) all lack the joined form, and kiwi's
    own reading scores within M_FC of the joined form forced as one noun (kiwi charges an unknown noun a fixed cost,
    so the margin is negative; set on dev only). Compounds are often fine (제49·50항), so this is only a hint tier,
    off by default (`kice check phrase --hints`): on KICE's own text it kept 2022~ false alarms above 0"""
    kw = _kiwi()
    if kw is None or not std_dict() or len(tok) < 4: return None
    ms = kw.tokenize(tok)                                   # '나타내고': a verb with endings, no noun at all
    if ms and ms[0].tag in ('VV', 'VA') and all(m.tag.startswith('E') for m in ms[1:]): return None
    good = []
    for j in range(len(tok), 3, -1):
        stem, tail = tok[:j], tok[j:]
        if tail and tail not in DETACHED_PARTICLES: continue
        if dict_any(stem) or _joined_ev(lex, stem) or any(v.startswith(stem) for v, _ in lex.vocab().get(jamo(stem[0])[0], ())):
            continue
        ms = kw.tokenize(stem)
        if len(ms) == 1 and ms[0].tag in ('NNG', 'NNP'): continue
        for k in range(2, len(stem) - 1):
            a, b = stem[:k], stem[k:]
            if not (dict_noun(a) and dict_noun(b)) or _bound(b) or b in DETACHED_PARTICLES: continue
            if dict_any(a + b[:1]) or any(dict_any(stem[:m]) for m in range(k + 1, len(stem))): continue
            # kiwi's own reading (two nouns) against the joined form forced as one noun
            if kw.analyze(tok)[0][1] - kw.analyze(tok, pretokenized=[(0, len(stem), 'NNG')])[0][1] < M_FC: continue
            good.append(a + ' ' + b + tail)
    return good[0] if len(good) == 1 else None


def _cut_at(sp, k):
    """kiwi's spaced string sp has a space after the k-th letter of the unspaced word"""
    n = 0
    for ch in sp:
        if ch == ' ':
            if n == k: return True
        else: n += 1
    return False


def _present_adnominal(w):
    """'나타낸' -> '나타내는': kiwi reads w as a verb with the past adnominal '-ㄴ'"""
    kw = _kiwi()
    if kw is None or not HANGUL.match(w): return None
    ms = kw.tokenize(w)
    if len(ms) < 2 or ms[-1].tag != 'ETM' or ms[-1].form != 'ᆫ' or ms[-2].tag not in ('VV', 'XSV'): return None
    o = ord(w[-1]) - 0xAC00
    if o % 28 != 4: return None
    return w[:-1] + chr(0xAC00 + o - 4) + '는'


def _verb_split(lex, a, b):
    """'구하였더 니' -> '구하였더니': kiwi reads the joined form as one verb (a stem of the dictionary) and endings,
    the cut falls inside the endings, the first piece is no word KICE or the dictionary has, and KICE never writes
    the pair"""
    kw = _kiwi()
    if kw is None or not std_dict() or lex.c([a]) or dict_any(a) or any(lex.get([a, b])[:2]) or len(a) < 2: return False
    ms = kw.tokenize(a + b)
    if len(ms) < 3 or ms[0].tag not in ('VV', 'VA') or not dict_any(ms[0].form + '다'): return False
    if not all(m.tag.startswith('E') for m in ms[1:]) or ms[-1].start + ms[-1].len != len(a + b): return False
    return ms[0].start + ms[0].len < len(a)


def _copula_split(lex, a, b, last):
    """'경우이 다' -> '경우이다': kiwi reads the joined form as a noun of the dictionary or KICE, the copula '이' and
    endings only, the second piece holds endings only, the first piece is no word, and KICE never writes the pair.
    A second piece KICE also writes as a word ('다' = 'all') counts only at the end of the sentence"""
    kw = _kiwi()
    if kw is None or not std_dict() or lex.c([a]) or dict_any(a) or any(lex.get([a, b])[:2]) or len(a) < 2: return False
    if lex.c([b]) and not last: return False
    ms = kw.tokenize(a + b)
    if len(ms) < 3 or ms[0].tag not in ('NNG', 'NNB') or ms[0].start or ms[1].tag != 'VCP': return False
    n = ms[0].form
    if not (dict_noun(n) or lex.c([n])) or ms[1].start + ms[1].len != len(a): return False
    return all(m.tag.startswith('E') for m in ms[2:]) and ms[-1].start + ms[-1].len == len(a + b)


def _bare_stem(lex, a, b):
    kw = _kiwi()
    if kw is None or not std_dict() or lex.c([a]) or dict_any(a) or len(a) < 2: return False
    st = a[:-1] if a.endswith('으') else a
    if not dict_any(st + '다'): return False
    ms = kw.tokenize(a + b)
    return bool(ms) and ms[0].form == st and ms[0].tag in ('VV', 'VA', 'VX') and \
        all(m.tag.startswith(('E', 'VX')) or m.tag == 'XSV' for m in ms[1:]) and len(ms) > 1


def _fragment(x):
    """x is no word of the dictionary, nor one with particles or endings ('표준편', '어져'; not '주행', '나누어')"""
    if not std_dict(): return False
    kw = _kiwi()
    if kw is not None:
        ms = kw.tokenize(x)        # a verb of two or more letters in the dictionary ('떨어진다': '떨어지다')
        if ms and ms[0].tag in ('VV', 'VA') and len(ms[0].form) >= 2 and dict_any(ms[0].form + '다'): return False
    return not any(dict_any(x[:m]) and (_tail_ok(x[m:]) or m == len(x)) or dict_any(x[:m] + '다')
                   for m in range(1 if len(x) == 1 else 2, len(x) + 1))


def _dict_split(lex, a, b):
    """'응 시자의' -> '응시자': a + the start of b is one dictionary word, the rest of b is what follows a noun.
    When a and b are both words KICE writes ('초 점까지', '개 이하의'), KICE must write the joined word too"""
    if not std_dict() or len(a) + len(b) < 3: return None
    for j in range(len(b), 0, -1):
        st = a + b[:j]
        # b starts with a particle ('원 이하' is no '원이'), or KICE writes the stem apart too ('열린 구간')
        if b[:j] in DETACHED_PARTICLES or lex.c([a, b[:j]]): continue
        if dict_word(st) and not any('^' in raw for raw, _, _ in std_dict()[st]) and _tail_ok(b[j:]):
            # KICE writes the word too, with some particle or ending ('가지 색' is no '가지색', '개 이하' no '개이');
            # a one-syllable piece needs no more ('진 행하는', '허 근을')
            if (len(a) > 1 or lex.c([a])) and not (lex.c([st]) or _word_ev(lex, st) or any(lex.c([st + f]) for f in VERB_FORMS)): continue
            return st
    return None


def _glues(lex, x):
    """KICE writes x glued to something other than a particle or an ending"""
    return any(v.startswith(x) and len(v) > len(x) and not _tail_ok(v[len(x):])
               for v, _ in lex.vocab().get(jamo(x[0])[0], ()))


def _dict_merge(lex, tok, repeated=False):
    """(fix, why) for a word KICE never writes that is two dictionary nouns glued, or a noun glued to '중'"""
    if not std_dict() or len(tok) < 3: return None
    # tok is a dictionary word, or one followed by particles / endings: nothing to split
    if any(dict_any(tok[:m]) and _tail_ok(tok[m:]) for m in range(len(tok), 1, -1) if len(tok[:m]) >= 3): return None
    if any(dict_any(tok[:m] + '다') for m in range(2, len(tok) + 1)): return None          # a verb ('나타내고')
    # a determiner KICE writes as a word of its own glued to a noun ('각세트에서', '어느약품', '두원판에', 제2항)
    for k in (1, 2):
        x, rest = tok[:k], tok[k:]
        if lex.c([x]) < MIN_ALT or not any(pos == '관형사' for raw, unit, pos in std_dict().get(x, ())): continue
        kw = _kiwi()
        if kw is not None:
            ms = kw.tokenize(tok)
            if not (len(ms) > 1 and ms[0].tag == 'MM' and ms[0].form == x and ms[1].start == k): continue
        elif any(dict_any(tok[:m]) or dict_any(tok[:m] + '다') for m in range(k + 1, len(tok) + 1)): continue  # '제출한'
        for j in range(len(rest), 1, -1):
            y = rest[:j]
            if dict_noun(y) and _tail_ok(rest[j:]) and not _bound(y) and not dict_any(x + y) and not lex.c([x + y]) \
                    and not lex.c([tok]):
                return x + ' ' + rest, '관형사는 뒷말과 띄어 씀(한글 맞춤법 제2항)'
    for k in range(2, len(tok)):
        x, rest = tok[:k], tok[k:]
        if not dict_noun(x): continue
        if rest.startswith('중') and _tail_ok(rest[1:]) and not dict_any(x + '중') and not lex.c([x + '중']):
            return x + ' ' + rest, "'중'은 의존 명사라 앞말과 띄어 씀(한글 맞춤법 제42항)"
        # the same text writes the glued word again: the writer's compound ('원점수가' twice), not a slip
        for j in range(len(rest), 1, -1) if not repeated else ():
            y = rest[:j]
            if not dict_noun(y) or not _tail_ok(rest[j:]) or _bound(y) or y in DETACHED_PARTICLES or \
                    y.startswith(('에서', '하', '되', '들', '별', '인', '이', '으로')): continue
            xy = x + y
            if dict_any(xy) or lex.c([xy]): break                          # one word, or KICE writes it joined
            # KICE writes x as a word of its own and never glues another noun to it ('빨간색 카드', never
            # '빨간색카드'); compounds KICE makes freely ('선택재료', '진로활동', 제49·50항) start with other words
            if lex.c([x]) < MIN_ALT or _glues(lex, x) or not _word_ev(lex, rest): break
            return x + ' ' + rest, f"'{x}'와 '{y}'는 두 낱말(표준국어대사전에 '{xy}' 없음, 한글 맞춤법 제2항)"
    return None


# a word that only follows another one: a particle, the copula, a suffix or the ending of 하다/되다/시키다
BOUND_EXACT = set('이인가은는을를의에도만와과로다') | {'으로', '에서', '끼리'}
BOUND_START = ('이면', '이므로', '이고', '이다', '이며', '이라', '이어', '이지', '으로', '에서', '에게', '끼리',
               '하는', '하고', '하여', '하려', '하기', '하면', '하지', '한다', '했', '되는', '되고', '되어', '되지',
               '되면', '된다', '시키', '만을', '만이', '부터', '보다', '까지', '처럼', '마다', '하였', '되었')


def _bound(b):
    return b in BOUND_EXACT or b.startswith(BOUND_START)


DETACHED_PARTICLES = {'이', '가', '은', '는', '을', '를', '의', '에', '와', '과', '로', '으로', '에서', '에서의', '에는',
                      '에도', '으로부터', '로부터', '끼리', '끼리는', '만을', '만이', '부터', '보다', '까지', '처럼',
                      '마다', '에게'}
COPULA_START = ('이면', '이므로', '이고', '이다', '이며', '이라', '이어', '이지')
NOUN_PARTICLES = ('의', '에', '을', '를', '이', '가', '은', '는', '과', '와', '으로', '로', '에서', '도')
VERB_FORMS = ('하는', '하고', '하여', '한다', '할', '한', '하면', '하기', '하지', '되는', '되고', '되어', '된다', '될',
              '된', '되면', '되지', '시키는', '시킨', '시키면', '시켜')


TIME_UNITS = ('주', '년', '일', '시간', '분', '개월', '달', '초')


def _time_ji(tok, nxt):
    """'심은지 §N 주가' -> '심은 지': kiwi reads '-은지' as an adnominal ending and the dependent noun '지', and a
    number with a unit of time follows (time passed since)"""
    kw = _kiwi()
    if kw is None or len(tok) < 2 or not tok.endswith('지') or len(nxt) < 2 or nxt[0] != '§N' or \
            not nxt[1].startswith(TIME_UNITS): return None
    ms = [m for m in kw.tokenize(tok + ' 3 ' + nxt[1]) if m.start < len(tok)]        # read with what follows
    if len(ms) < 3 or ms[-1].form != '지' or ms[-1].tag != 'NNB' or ms[-2].tag != 'ETM': return None
    return tok[:-1] + ' 지'


def _plural(lex, a):
    """'관람객들': a noun KICE writes or the dictionary has, with the plural suffix '-들'"""
    return len(a) >= 3 and a.endswith('들') and (lex.c([a[:-1]]) >= MIN_ALT or dict_noun(a[:-1]))


def _detached(lex, a, b):
    """'그릇 이' -> '그릇이', '참 이면' -> '참이면', '구축 하는' -> '구축하는', when KICE never writes the joined form
    either: a particle or the copula after a word KICE uses as a noun, a 하다/되다/시키다 ending after a word
    KICE uses as such a verb. None, or why"""
    if (len(a) < 2 and not lex.c([a])) or _bound(a) or a in DETACHED_PARTICLES or a in DET_NUM: return None     # '를 이', '각각 이라'
    noun = lex.c([a]) + sum(lex.c([a + q]) for q in NOUN_PARTICLES) or (len(a) >= 2 and dict_noun(a)) or _plural(lex, a)
    if b in DETACHED_PARTICLES and noun:
        for c, v in PARTICLES:
            if b in (c, v) and _allomorph_need(a, c, v) != b: return None       # '가 이': not this particle
        return '조사는 앞말에 붙여 씀(한글 맞춤법 제41항)'
    # a word KICE writes with the copula (not an adverb: '각각 이라')
    if (b in ('인', '일') or b.startswith(COPULA_START)) and (sum(lex.c([a + f]) for f in ('이다', '이고', '인', '이면', '이므로', '일', '이며', '이라', '이')) or (len(a) >= 2 and dict_noun(a))):
        return "'이다'는 앞말에 붙여 씀(한글 맞춤법 제41항)"
    if b.startswith(('하', '되', '시키', '시킨', '시켜', '될', '된', '됨')) and (sum(lex.c([a + f]) for f in VERB_FORMS) or (
            len(a) >= 2 and dict_noun(a) and dict_any(a + ('되다' if b[0] in '되될된됨' else '시키다' if b[0] == '시' else '하다')))):
        return "'-하다·-되다·-시키다'는 앞말에 붙여 씀"
    return None


# last syllables that close a particle or an ending; not '면' '서' (평면, 단면, ...: nouns end in them too)
ENDING_SYL = set('을를은는의에과와로이가도고며한된인할될던운')
PARTICLE_START = ('까지', '에서', '에게', '부터', '으로', '보다', '마다', '처럼', '만큼')


# determiners, numerals and adverbs: a word of their own before the next one
DET_NUM = {'두', '세', '네', '한', '각', '이', '그', '몇', '모든', '어느', '여러', '다섯', '여섯', '일곱', '여덟', '아홉', '열',
           '각각', '모두', '서로', '가장', '다시', '함께', '먼저', '바로'}
ENDING_TAIL = ('에서', '하여', '이면', '으면', '하면', '부터', '더니', '면서', '으며', '도록', '려고', '지만')


TAIL_PARTICLES = ('에서', '으로', '에는', '과', '와', '의', '에', '을', '를', '은', '는', '이', '가', '로', '도')


def _word_ev(lex, w):
    """questions with w, or with its noun before another particle ('숫자를': '숫자의', '숫자가')"""
    c = lex.c([w])
    if c: return c
    for p in TAIL_PARTICLES:
        if w.endswith(p) and len(w) > len(p) + (1 if len(p) == 1 else 0):
            stem = w[:-len(p)]
            return lex.c([stem]) + sum(lex.c([stem + q]) for q in NOUN_PARTICLES if q != p)
    return 0


def _glued(lex, tok, after_formula):
    """'공을주머니에' -> '공을 주머니에': two words KICE writes, glued, the first ending in a particle or an
    ending (or being a particle right after a formula: '를밑면으로'); None if no such cut"""
    best = None
    for k in range(1, len(tok)):
        x, y = tok[:k], tok[k:]
        if len(y) < (1 if k == 1 else 2): continue
        # the first word ends in a particle or an ending, is a determiner or a numeral ('두원을', '각메뉴에서'),
        # or is a particle right after a formula ('에서그림')
        if not (x in DET_NUM or (after_formula and x in DETACHED_PARTICLES) or
                (k > 1 and (x[-1] in ENDING_SYL or x.endswith(ENDING_TAIL)))): continue
        if y in PART or y.startswith(PARTICLE_START + ('라고', '라는', '라면')) or _bound(y): continue   # '평면에서' is one word plus particles
        # '이후'; '세제곱근', '네제곱근' are one word (표준국어대사전)
        if x in DET_NUM and (len(y) < 2 or y.startswith('제곱') or any(lex.c([d + y]) for d in DET_NUM if d != x)): continue
        # '검은색일': a longer first word; not one that only adds a particle ('점에서만나도록')
        if any(lex.c([tok[:j]]) and tok[k:j] not in DETACHED_PARTICLES | {'만', '도'} for j in range(k + 1, len(tok))): continue
        nx, ny = lex.c([x]), _word_ev(lex, y)
        if nx and ny and (best is None or min(nx, ny) > best[0]):
            best = (min(nx, ny), x + ' ' + y)
    return best and best[1]


def _same_stem(a, v):
    """v keeps a's stem and changes only its ending: v is not longer, and they share all of a's jamo but the
    last two ('라고' / '라', '같은' / '같을'; not '배수일' / '배일', '개' / '개가')"""
    ja, jv = jamo(a), jamo(v)
    if len(jv) > len(ja): return False
    m = 0
    while m < len(jv) and ja[m] == jv[m]: m += 1
    return m >= len(ja) - 2


def _refer_back(lex, det, noun, before):
    """'이 중' -> how KICE refers back to a set just named: it repeats the noun ('자연수 중에서'). The nearest
    preceding word (particle stripped) that KICE writes before '중' / '중에서'; [] when there is none"""
    if noun not in ('중', '중에서', '가운데'): return []
    for t in reversed(before):
        if not HANGUL.match(t) or t in DETERMINERS: continue
        stems = [t] + [t[:-len(p)] for p in PART if p and t.endswith(p) and len(t) > len(p)]
        r = _rank(lex, [([st, v], [], []) for st in stems for v in ('중에서', '중')], 1, core=2)
        if r: return r[:2]
    return []


def _rank(lex, alts, least, core=1, need_ctx=False, cur=False, on_alt=False):
    """alts: (tokens, left, right) -> best three [(phrase, new, old, ids)] seen in >= least KICE questions.
    core: the window shown must hold at least this many tokens; need_ctx: the alternative must come with a neighbour"""
    seen, out = set(), []
    for alt, L, R in alts:
        bw = _best_window(lex, L, alt, R, cur)
        if not bw: continue
        win, c = bw
        if on_alt or not need_ctx:      # the evidence is the alternative itself; the window is only what is shown
            c = max(c, lex.c(alt)) if not on_alt else lex.c(alt)
        if need_ctx and len(win) <= len(alt) and (L or R): continue     # the word alone, never in this context
        if c < least or len(win) < core: continue
        key = ' '.join(win)
        if key in seen: continue
        seen.add(key)
        n, o, ids = lex.get(win)
        if cur and not n: continue                   # KICE no longer writes it this way: not a model
        out.append((key, n, o, ids, c, len(win)))
    out.sort(key=lambda x: (-x[5], -(2 * x[1] + x[2])))
    return [x[:4] for x in out[:2]]


# ---- meaning -------------------------------------------------------------------------------------------------------
def meaning(raw):
    """notes on raw text ($..$ kept): only what the words themselves show"""
    out = []
    if '존재' not in raw: return out          # only worth a note next to '존재한다', where the two get mixed up
    for m in re.finditer(r'개수(는|가)\s*\$\s*(\d+)\s*\$\s*이상', raw):
        k = int(m.group(2))
        if k >= 2:
            out.append(dict(kind='meaning', start=m.start(), end=m.end(),
                            msg=f"'개수{m.group(1)} {k} 이상'은 적어도 {k}개라는 뜻: '존재한다'(적어도 1개)와 뜻이 다름"))
        elif k == 1:
            out.append(dict(kind='meaning', start=m.start(), end=m.end(),
                            msg="'개수가 1 이상'은 '존재한다'와 같은 뜻"))
    return out


# ---- one paragraph -------------------------------------------------------------------------------------------------
def suggest(raw, lex=None):
    """raw: text with $..$ formulas -> [(start, end, message)] (offsets into a normalized copy are mapped back
    only roughly, by the order of suggestions; callers report the paragraph's line)"""
    lex = lex or default_lex()
    norm = from_marked(mark_dollars(raw))
    return [message(s, lex) for s in analyze(norm, lex)] + [message(m, lex) for m in meaning(raw)]


def _starts_next(norm, s, lex):
    """a particle-looking piece that is the start of the next word instead ('의 과 제를': '과제를' attested, '제를'
    no word): the split / merge reading that leaves every word attested wins"""
    if '제41항' not in s['why'] or ' ' not in s['have']: return False
    a, b = s['have'].split(' ', 1)
    m = re.match(r'\s*([가-힣]+)', norm[s['end']:])
    if a in DETACHED_PARTICLES: return True                              # '의 과': no particle after a particle
    return bool(m) and _joined_ev(lex, b + m.group(1)) and not lex.c([m.group(1)])


def analyze(norm, lex):
    """suggestion dicts for normalized text, in text order"""
    sp = [s for s in spell(norm) if not _starts_next(norm, s, lex)]
    sp += [a for a in allomorph(norm, lex) if not any(a['start'] < s['end'] and s['start'] < a['end'] for s in sp)]
    for s in sp:
        if s['fix'] == '그중':                    # KICE writes neither: give its way of referring back as well
            s['alts'] = _refer_back(lex, '그', '중', [t[0] for t in tokens(norm[:s['start']])])
    us = usage(norm, lex, skip=[(s['start'], s['end']) for s in sp])
    return sorted(sp + us, key=lambda s: s['start'])


def _show(s):
    return re.sub(r'§([VNFE])', lambda m: {'V': 'ⓥ', 'N': 'ⓝ', 'F': 'ⓕ', 'E': 'ⓔ'}[m.group(1)], s)


def message(s, lex):
    alts = '; '.join(f"'{_show(p)}' {_fmt_counts(n, o)}" + (f' ({_fmt_ids(ids)})' if ids else '')
                     for p, n, o, ids in s.get('alts', []))
    if s['kind'] == 'spell':
        hn, ho, _ = lex.get(s['have'].split())
        fn, fo, fid = lex.get(s['fix'].split())
        ev = f" 평가원 '{s['fix']}' {_fmt_counts(fn, fo)}" + (f' ({_fmt_ids(fid)})' if fid else '') + \
             f", '{s['have']}' {_fmt_counts(hn, ho)}"
        if s.get('alts'): ev += f". 평가원은 앞 명사를 되풀이: {alts}"
        return f"[맞춤법] '{s['have']}' → '{s['fix']}': {s['why']}.{ev}"
    if s['kind'] == 'hint':
        return f"[띄어쓰기 확인] '{s['have']}' → '{s['fix']}'?: {s['why']}. 틀렸다는 뜻은 아님(--hints)"
    if s['kind'] in ('usage', 'spacing'):
        tag = '띄어쓰기·평가원' if s['kind'] == 'spacing' else '평가원 쓰임·요즘 꼴' if s.get('style') else '평가원 쓰임'
        n, o = s.get('pair', (0, 0))
        return f"[{tag}] '{_show(s['have'])}' 평가원 {_fmt_counts(n, o)}. 평가원은 {alts}"
    if s['kind'] == 'absent':
        head = f"[평가원 쓰임] '{s['have']}' 평가원 {_fmt_counts(0, 0)}, 틀린 말은 아님."
        return head + (f" 평가원은 앞 명사를 되풀이: {alts}" if alts else ' 평가원에는 같은 구실을 하는 예가 없음')
    if s['kind'] == 'meaning':
        return '[뜻] ' + s['msg']
    return s.get('msg', '')


# ---- files ---------------------------------------------------------------------------------------------------------
def paragraphs(path):
    """[(line number, raw text)] of the question text: a line file's 0|/1| paragraphs (choices, labels, [n점]
    and the question number dropped) or a plain file's lines"""
    L = open(path, encoding='utf-8').read().split('\n')
    out = []
    if 'QUESTION:' in L:
        end = L.index('BRACKETS:') if 'BRACKETS:' in L else len(L)
        cur, start = [], None
        for i in range(L.index('QUESTION:') + 1, end):
            m = re.match(r'^\s*\d\|(.*)$', L[i])
            if not m: continue
            t = m.group(1)
            if start is None: start = i + 1
            cur.append(t.rstrip('¶').strip())
            if t.rstrip().endswith('¶'):
                out.append((start, ' '.join(cur))); cur, start = [], None
        if cur: out.append((start, ' '.join(cur)))
    else:
        out = [(i + 1, t) for i, t in enumerate(L) if t.strip() and not t.lstrip().startswith('#')]
    res = []
    for ln, t in out:
        t = re.sub(r'^\s*\d{1,2}\.\s+', '', t)
        t = re.sub(r'\[[234]점\]', ' ', t)
        if re.match(r'^\s*[①②③④⑤]', t): continue
        t = re.sub(r'^\s*[ㄱㄴㄷㄹ]\.\s*', '', t)
        res.append((ln, t))
    return res


def check_file(path, lex=None):
    """[(line, message)]"""
    lex = lex or default_lex()
    out, seen = [], {}
    for ln, t in paragraphs(path):
        for msg in suggest(t, lex):
            if msg in seen:                       # the same advice once per file, with the other lines named
                seen[msg].append(ln); continue
            seen[msg] = []
            out.append((ln, msg))
    return [(ln, msg + (f" (같은 제안: {', '.join(map(str, seen[msg]))}줄)" if seen[msg] else '')) for ln, msg in out]


def files_of(args):
    fs = []
    for a in args:
        fs += sorted(os.path.join(a, f) for f in os.listdir(a) if f.endswith('.txt')) if os.path.isdir(a) else [a]
    return fs


def main():
    if '--fetch-dict' in sys.argv: return fetch_dict()
    global FC_MODE, NO_DICT
    NO_DICT = '--no-dict' in sys.argv
    if '--hints' in sys.argv: FC_MODE = 'hint'
    args = [x for x in sys.argv[1:] if not x.startswith('--')]
    if not args:
        print(__doc__.split('\n')[1]); return 2
    ensure_dict()
    lex = default_lex()
    n = 0
    for f in files_of(args):
        for ln, msg in check_file(f, lex):
            print(f'SUGGEST {os.path.basename(f)}:{ln} {msg}'); n += 1
    print(f"제안 {n}개 (평가원 수학 2022~ {lex.nq['new']}문항, 2010~2021 {lex.nq['old']}문항 기준)")
    return 0


if __name__ == '__main__':
    sys.exit(main())
