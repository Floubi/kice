"""build_gold.py OUT.jsonl : every formula of the papers in KICE_CORPUS/papers.txt (first 20 pages; list 홀수형 only),
read back from the PDFs in KICE_CORPUS/kicepdf by kice.convert.kiceeq. One JSON record per formula: latex, bbox, size,
n, glyphs (code, x, y, size), pdf, page, k. `kice measure eq` compares eqtype with these."""
import json, sys
import pymupdf
from kice import paths
from kice.convert import kiceeq

out = sys.argv[1]
papers = [l.strip() for l in open(paths.corpus('papers.txt'), encoding='utf-8') if l.strip()]
with open(out, 'w', encoding='utf-8') as fo:
    for name in papers:
        d = pymupdf.open(paths.corpus('kicepdf', name))
        for pno in range(min(len(d), 20)):
            for k, fm in enumerate(kiceeq.formulas(d[pno])):
                fm.update(pdf=name, page=pno, k=k)
                fo.write(json.dumps(fm, ensure_ascii=False) + '\n')
        print('done', name, flush=True)
