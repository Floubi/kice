"""Shared by the tests: puts this checkout's src/ first on sys.path, runs kice modules in a subprocess with the same
python, and finds the optional KICE corpus (KICE_CORPUS, see README). Checks that need the corpus are skipped
when it is not set; everything else needs only the fonts (`kice fonts`)."""
import os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), 'src')
sys.path.insert(0, SRC)
PY = sys.executable


def env(**kw):
    """os.environ plus kw, with src/ on PYTHONPATH; values None are removed"""
    e = dict(os.environ)
    for k in ('KICE_FONT_DIR', 'KICE_CACHE', 'KICE_CORPUS'):    # the subprocess runs in src/
        if e.get(k):
            e[k] = os.path.abspath(os.path.expanduser(e[k]))
    e['PYTHONPATH'] = SRC + (os.pathsep + e['PYTHONPATH'] if e.get('PYTHONPATH') else '')
    for k, v in kw.items():
        if v is None:
            e.pop(k, None)
        else:
            e[k] = v
    return e


def run(args, **kw):
    """python ARGS (e.g. ['-m', 'kice.layout.typeset', out, dir]) with env(**kw); text output captured"""
    return subprocess.run([PY] + args, cwd=SRC, env=env(**kw), capture_output=True, text=True)


def typeset(out, trdir, **kw):
    return run(['-m', 'kice.layout.typeset', out, trdir], **kw)


def corpus(*parts):
    """a path in KICE_CORPUS, or None when it is not set"""
    root = os.environ.get('KICE_CORPUS')
    return os.path.join(os.path.expanduser(root), *parts) if root else None
