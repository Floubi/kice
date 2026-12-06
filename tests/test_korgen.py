"""kice.check.korgen: a clean KICE-style 국어 set passes, each broken convention gives an ERROR"""
import os, tempfile, shutil
from kice.check import korgen as K

Q1 = """PAGE: 1/20
COL: 0
HEADER: [1～2] 다음 글을 읽고 물음에 답하시오.
TOPCUT: no
BOTTOMCUT: no
PASSAGE:
1|독해에는 여러 요소가 영향을 미친다. ㉠__단순 관점__은 독해를
0|해독과 언어 이해로 나눈다. 해독은 ㉡__단어를 식별하는 능력__이다.¶
QUESTION:
0|1. 윗글의 내용과 일치하지 __않는__ 것은?¶
0|① 가는 나이다.¶
0|② 다는 라이다.¶
0|③ 마는 바이다.¶
0|④ 사는 아이다.¶
0|⑤ 자는 차이다.¶
BRACKETS:
"""
Q2 = """PAGE: 1/20
COL: 1
HEADER: NONE
TOPCUT: no
BOTTOMCUT: no
PASSAGE:
<<SAME x>>
QUESTION:
0|2. 윗글을 바탕으로 <보기>의 ㉠, ㉡을 이해한 내용으로 가장 적절한
0|것은? [3점]¶
<<BOX 보기>>
1|보기 글이다.¶
<<END>>
0|① ㉠은 가이다. ② ㉡은 나이다. ③ ㉠은 다이다. ④ ㉡은 라이다. ⑤ ㉠은 마이다.¶
BRACKETS:
"""


def run(q1=Q1, q2=Q2):
    d = tempfile.mkdtemp()
    try:
        open(os.path.join(d, 'q01.lines.txt'), 'w', encoding='utf-8').write(q1)
        open(os.path.join(d, 'q02.lines.txt'), 'w', encoding='utf-8').write(q2)
        return [m for lvl, f, ln, m in K.check_dir(d) if lvl == 'ERROR']
    finally:
        shutil.rmtree(d)


def test_clean():
    assert run() == []


def test_breaks():
    cases = [
        (Q1.replace('__않는__', '않는'), Q2, '밑줄'),
        (Q1.replace('⑤ 자는 차이다.¶\n', ''), Q2, '①②③④⑤'),
        (Q1.replace('것은?', '것을 고르시오.'), Q2, "'은?'"),
        (Q1, Q2.replace('[3점]', '[2점]'), '[3점]만'),
        (Q1.replace('[1～2]', '[1～3]'), Q2, '묶음 머리'),
        (Q1.replace('답하시오.', '답하라.'), Q2, '물음에 답하시오'),
        (Q1.replace('㉠__단순', '㉢__단순'), Q2, '차례로'),
        (Q1.replace('㉡__단어를 식별하는 능력__', '단어를 식별하는 능력'), Q2, '㉡'),
        (Q1.replace('㉡__단어를 식별하는 능력__', '㉡단어를 식별하는 능력'), Q2, '밑줄'),
        (Q1, Q2.replace('<<BOX 보기>>', '<<BOX>>'), '<보기>'),
        (Q1, Q2.replace('<보기>의', '자료의'), '<보기>'),
    ]
    for q1, q2, want in cases:
        got = run(q1, q2)
        assert any(want in m for m in got), (want, got)


def test_converted_forms():
    """converter output the checker must read: a box with its pitch / size, a header broken inside a word"""
    assert run(Q1, Q2.replace('<<BOX 보기>>', '<<BOX 보기 p=16.80 s=9.98>>')) == []
    assert run(Q1.replace('답하시오.', '답하⏎시오.'), Q2) == []


def test_2028_tilde():
    """the 2028 sample writes the header range with ∼ (U+223C); ～ is the 2022~2027 form (provisional)"""
    d = tempfile.mkdtemp()
    try:
        open(os.path.join(d, 'q01.lines.txt'), 'w', encoding='utf-8').write(Q1.replace('～', '∼'))
        open(os.path.join(d, 'q02.lines.txt'), 'w', encoding='utf-8').write(Q2)
        warns = lambda y: [m for lvl, f, ln, m in K.check_dir(d, y) if lvl == 'WARN' and '물결' in m]
        assert warns(2028) == [] and warns(2027)
    finally:
        shutil.rmtree(d)


def test_section_points():
    d = tempfile.mkdtemp()
    try:
        for n in range(35, 46):
            body = Q1.replace('HEADER: [1～2] 다음 글을 읽고 물음에 답하시오.', 'HEADER: NONE').replace(
                '1. 윗글의', '%d. 다음의' % n).replace('㉠__단순 관점__', '단순 관점').replace('㉡__단어를 식별하는 능력__', '능력')
            if n in (40, 45):
                body = body.replace('것은?¶', '것은? [3점]¶')
            open(os.path.join(d, 'q%d.lines.txt' % n), 'w', encoding='utf-8').write(body)
        assert [r for r in K.check_dir(d, 2027, 'speech') if r[0] == 'ERROR'] == []
        p = os.path.join(d, 'q41.lines.txt')
        txt = open(p, encoding='utf-8').read()
        open(p, 'w', encoding='utf-8').write(txt.replace('것은?¶', '것은? [3점]¶'))
        assert any('[3점]은 2문항' in r[3] for r in K.check_dir(d, 2027, 'speech'))
    finally:
        shutil.rmtree(d)


if __name__ == '__main__':      # python tests/test_korgen.py
    for name, fn in list(globals().items()):
        if name.startswith('test_'):
            fn(); print('ok', name)
    print('all passed')
