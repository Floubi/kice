"""Command-line entry point for kice: typesetting, checking your own questions, figures, conversion and measuring.
Each subcommand runs its module in a separate process, because the engine reads its environment variables once at
import (see kice.config). Run `kice -h` or `kice <cmd> -h`; README.md lists which command does what."""
import argparse, json, os, subprocess, sys
from kice import config, paths

PY = paths.PY
M = lambda mod: [PY, '-m', mod]
TOOL = {
    'typeset': M('kice.layout.typeset'),
    'gencheck': M('kice.check.gencheck'),
    'phrase': M('kice.check.phrase'),
    'korgen': M('kice.check.korgen'),
    'collide': M('kice.check.collide'),
    'rules': M('kice.check.rules'),
    'mathfig': M('kice.figure.mathfig'),
    'kd': M('kice.figure.kdkice'),
    'kice2tr': M('kice.convert.kice2tr'),
    'kor2tr': M('kice.convert.kor2tr'),
    'eng2tr': M('kice.convert.eng2tr'),
    'eng': M('kice.layout.eng'),
    'losscheck': M('kice.convert.losscheck'),
    'compare_all': M('kice.measure.compare_all'),
    'kor_compare': M('kice.measure.kor_compare'),
    'eng_compare': M('kice.measure.eng_compare'),
    'eqaudit': M('kice.measure.eqaudit'),
    'lineaudit': M('kice.measure.lineaudit'),
    'build_gold': M('kice.measure.build_gold'),
}


def run(tool, args, env=None, cwd=None, capture=False):
    env = dict(os.environ if env is None else env)
    src = os.path.dirname(paths.PKG)          # the child imports this same kice, installed or not
    env['PYTHONPATH'] = src + (os.pathsep + env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
    return subprocess.run(TOOL[tool] + [str(a) for a in args], env=env, cwd=cwd, capture_output=capture, text=True)


def typeset_env(a, **extra):
    env = dict(os.environ)
    for k, v in (('STYLE', a.style), ('EXAM_YEAR', a.year), ('EXAM_SESSION', a.session), ('EXAM_NO', a.no),
                 ('AUTO_BREAK', a.auto_break), ('REPORT', a.report)):
        if v is not None:
            env[k] = str(v)
    env.update(extra)
    return env


def total(out):
    """last line of collide/rules output is 'total N'"""
    last = (out.strip().splitlines() or ['total ?'])[-1]
    return last.split()[-1]


def cmd_typeset(a):
    if a.style == 'kice-eng':     # 영어 has its own layout module; it keeps the line file's line breaks
        return run('eng', [os.path.abspath(a.trdir), os.path.abspath(a.out)], typeset_env(a)).returncode
    return run('typeset', [os.path.abspath(a.out), os.path.abspath(a.trdir)] + a.rest, typeset_env(a)).returncode


def cmd_gen(a):
    """generated questions: gencheck -> typeset (AUTO_BREAK=2) -> collide + rules -> fit summary"""
    sn = ['--sn'] if a.session == '수능' else []
    r = run('gencheck', [a.trdir] + sn + (['--no-points'] if getattr(a, 'no_points', False) else []))
    if r.returncode:
        print('kice gen: gencheck found ERROR, not typesetting'); return 1
    a.auto_break = a.auto_break or '2'
    rep = a.report or os.path.splitext(os.path.abspath(a.out))[0] + '.report.json'
    a.report = rep
    r = run('typeset', [os.path.abspath(a.out), os.path.abspath(a.trdir)], typeset_env(a))
    if r.returncode or not os.path.exists(a.out):
        print('kice gen: typeset failed'); return 1
    co = total(run('collide', [a.out], capture=True).stdout)
    ru = total(run('rules', [a.out], capture=True).stdout)
    R = json.load(open(rep))
    qs = R['questions']
    bad = [q['q'] for q in qs if not q.get('fits') or q.get('moved')]
    print(f'kice gen: pages {R["pages"]}/{R["pages_expected"]} | questions {len(qs)} | fits {R["fits"]} | '
          f'moved/not fitting {bad or "none"} | collide {co} | rules {ru} | warnings {len(R["warnings"])} | report {rep}')
    return 0 if R['fits'] and not bad and co == '0' and ru == '0' else 1


def cmd_check(a):
    if a.what == 'kor':
        return run('korgen', a.files).returncode
    if a.what == 'phrase':
        return run('phrase', a.files + (['--fetch-dict'] if getattr(a, 'fetch_dict', False) else [])
                   + (['--hints'] if getattr(a, 'hints', False) else []) + (['--no-dict'] if getattr(a, 'no_dict', False) else [])).returncode
    if a.what == 'gen':
        return run('gencheck', a.files + (['--sn'] if a.sn else []) + (['--kice'] if a.kice else []) + (['--no-points'] if getattr(a, 'no_points', False) else [])).returncode
    rc = 0
    for f in a.files:
        if not os.path.isfile(f):
            print(f'{f}: no such file'); rc = 1; continue
        co, ru = run('collide', [f], capture=True).stdout, run('rules', [f], capture=True).stdout
        print(f'{f}: collide {total(co)} | rules {total(ru)}')
        if a.verbose:
            print(co, ru)
        rc |= total(co) != '0' or total(ru) != '0'
    return int(rc)


def cmd_figure(a):
    if a.what == 'kd':                # IN.dsl OUT.svg|OUT.pdf [--width-mm W]
        w = a.rest[a.rest.index('--width-mm') + 1] if '--width-mm' in a.rest else '78'
        return run('kd', [a.src, a.out, w]).returncode
    return run('mathfig', [{'scene': 'pdf'}.get(a.what, a.what), a.src, a.out] + a.rest).returncode


def cmd_convert(a):
    if a.what == 'kice':          # PDF OUTDIR
        return run('kice2tr', a.args).returncode
    if a.what == 'kor':           # PDF OUTDIR: also OUTDIR.trace.json, the layout `measure kor` reads (KORDIR/<paper>/ + <paper>.trace.json)
        if len(a.args) != 2:
            print('usage: kice convert kor PDF OUTDIR'); return 2
        out = os.path.abspath(a.args[1]).rstrip(os.sep)
        env = dict(os.environ, KTR_TRACE=out + '.trace.json')
        return run('kor2tr', [os.path.abspath(a.args[0]), out], env).returncode
    if a.what == 'eng':           # PDF OUTDIR: also OUTDIR/trace.json, the layout `measure eng` reads (ENGDIR/<paper>/)
        if len(a.args) != 2:
            print('usage: kice convert eng PDF OUTDIR'); return 2
        out = os.path.abspath(a.args[1]).rstrip(os.sep)
        os.makedirs(out, exist_ok=True)
        env = dict(os.environ, KTR_TRACE=os.path.join(out, 'trace.json'))
        return run('eng2tr', [os.path.abspath(a.args[0]), out], env).returncode
    return run('losscheck', a.args).returncode      # PDF OUTDIR TRACE.json [--list]


def cmd_measure(a):
    """against your own KICE papers (KICE_CORPUS: kicepdf/, all14/, papers.txt, gold3_formulas.jsonl)"""
    env = dict(os.environ)
    cwd = paths.corpus()
    if a.what == 'cmp':           # TAG [paper ...]; ALLDIR default all14; AUTO_BREAK passes through
        env.setdefault('ALLDIR', 'all14')
        return run('compare_all', a.args, env, cwd=cwd).returncode
    if a.what == 'kor':           # TAG [paper ...]; KORDIR (default kor): kor2tr output with traces
        env.setdefault('KORDIR', 'kor')
        return run('kor_compare', a.args, env, cwd=cwd).returncode
    if a.what == 'eng':           # TAG [paper ...]; ENGDIR (default eng): eng2tr output with traces; SRC_PAGES passes through
        env.setdefault('ENGDIR', 'eng')
        return run('eng_compare', a.args, env, cwd=cwd).returncode
    if a.what == 'gold':          # OUT.jsonl: the formulas of your KICE PDFs, what `measure eq` compares with
        return run('build_gold', [os.path.abspath(x) for x in a.args], env, cwd=cwd).returncode
    if a.what == 'eq':            # [OUT.json]; the corpus formula file by default
        env.setdefault('EQGOLD', paths.corpus('gold3_formulas.jsonl'))
        return run('eqaudit', a.args, env, cwd=cwd).returncode
    env.setdefault('ALLDIR', 'all14')
    return run('lineaudit', a.args, env, cwd=cwd).returncode     # lines TAG [OUT.json]


def cmd_fonts(a):
    from kice import fonts
    miss = bad = 0
    for k, (name, kind, what) in fonts.TABLE.items():
        p = fonts.path(k); ok = os.path.exists(p)
        miss += not ok and kind not in (fonts.FREE, fonts.OPTIONAL)
        mark = 'ok  ' if ok else 'MISS'
        if ok and a.check and kind not in (fonts.FREE, fonts.OPTIONAL):
            same, diff = fonts.verify(k)
            bad += not same
            mark = 'same' if same else 'DIFF'
        print(f'{mark} {kind:13s} {name:28s} {what}' + (f'  ({p})' if ok and a.verbose else ''))
        if mark == 'DIFF':
            print('       ' + ', '.join(f'{x}: {g} (measured with {w})' for x, (g, w) in diff.items()))
    print(f'font folder {paths.font_dir()} (KICE_FONT_DIR); {miss} Hancom faces missing'
          + (f', {bad} differ from the faces kice was measured with' if a.check else '') + '. FONTS.md says where they come from.')
    return 1 if miss or bad else 0


def cmd_env(a):
    print(config.current().describe()); return 0


def main(argv=None):
    # the tools run as subprocesses in other folders: a relative folder given here must still mean the same folder there
    for k in ('KICE_FONT_DIR', 'KICE_CACHE', 'KICE_CORPUS'):
        if os.environ.get(k):
            os.environ[k] = os.path.abspath(os.path.expanduser(os.environ[k]))
    p = argparse.ArgumentParser(prog='kice', description=__doc__.split('\n')[0])
    s = p.add_subparsers(dest='cmd', required=True)

    def ts_opts(q):
        q.add_argument('--style'); q.add_argument('--year'); q.add_argument('--session'); q.add_argument('--no')
        q.add_argument('--auto-break', choices=['0', '1', '2']); q.add_argument('--report')
    q = s.add_parser('typeset', help='line files -> PDF (rest: [elect] [page range], as typeset.py)')
    q.add_argument('out'); q.add_argument('trdir'); ts_opts(q); q.add_argument('rest', nargs='*')
    q.set_defaults(f=cmd_typeset)
    q = s.add_parser('gen', help='generated questions: gencheck -> typeset AUTO_BREAK=2 -> collide+rules -> summary')
    q.add_argument('trdir'); q.add_argument('out'); q.add_argument('--no-points', action='store_true', help='source has no [n점] (workbooks): do not require it'); ts_opts(q); q.set_defaults(f=cmd_gen, style='kice-math')
    q = s.add_parser('check', help='gen FILE|DIR: KICE writing format; kor FILE|DIR: Korean question format; phrase FILE|DIR: wording against KICE usage; pdf OUT.pdf: glyph collisions + rules on ink')
    q.add_argument('what', choices=['gen', 'kor', 'phrase', 'pdf']); q.add_argument('files', nargs='*')
    q.add_argument('--fetch-dict', action='store_true', help='phrase: only download 표준국어대사전 (CC BY-SA 2.0 KR, not shipped) into KICE_CACHE again, no check; the first check does it by itself')
    q.add_argument('--no-dict', action='store_true', help='phrase: check without 표준국어대사전 (no download)')
    q.add_argument('--hints', action='store_true', help='phrase: also print [띄어쓰기 확인] hints (noun+noun compounds missing from the dictionary; may be fine)')
    q.add_argument('--sn', action='store_true'); q.add_argument('--kice', action='store_true'); q.add_argument('-v', '--verbose', action='store_true'); q.add_argument('--no-points', action='store_true')
    q.set_defaults(f=cmd_check)
    q = s.add_parser('figure', help='kd IN.dsl OUT.svg|OUT.pdf [--width-mm W] | scene SPEC.json OUT.pdf | render SPEC OUT.png')
    q.add_argument('what', choices=['kd', 'scene', 'render']); q.add_argument('src'); q.add_argument('out')
    q.add_argument('rest', nargs=argparse.REMAINDER); q.set_defaults(f=cmd_figure)
    q = s.add_parser('convert', help='kice PDF OUTDIR (KICE math PDF -> line files) | kor PDF OUTDIR (KICE 국어 PDF -> line files + trace) | eng PDF OUTDIR (KICE 영어 PDF) | loss PDF OUTDIR TRACE.json')
    q.add_argument('what', choices=['kice', 'kor', 'eng', 'loss']); q.add_argument('args', nargs=argparse.REMAINDER)
    q.set_defaults(f=cmd_convert)
    q = s.add_parser('measure', help='against your KICE papers (KICE_CORPUS): cmp TAG [paper..] | kor TAG [paper..] | eng TAG [paper..] | gold OUT.jsonl | eq [OUT] | lines TAG')
    q.add_argument('what', choices=['cmp', 'kor', 'eng', 'gold', 'eq', 'lines']); q.add_argument('args', nargs=argparse.REMAINDER)
    q.set_defaults(f=cmd_measure)
    q = s.add_parser('fonts', help='which of the fonts kice draws with are found (FONTS.md)')
    q.add_argument('-v', '--verbose', action='store_true')
    q.add_argument('--check', action='store_true', help='compare glyph counts, advances and outlines with the measured faces')
    q.set_defaults(f=cmd_fonts)
    s.add_parser('env', help='every switch the engine reads, with the values set now').set_defaults(f=cmd_env)
    # `check` takes files after its flags too (`kice check phrase --hints FILE`); plain
    # parse_args stops collecting the nargs='*' list at the first flag.
    a, extra = p.parse_known_args(argv)
    if extra and getattr(a, 'files', None) is not None and not any(x.startswith('-') for x in extra):
        a.files = list(a.files) + extra
    elif extra:
        p.error('unrecognized arguments: ' + ' '.join(extra))
    return a.f(a) or 0


if __name__ == '__main__':
    sys.exit(main())
