"""Locate consecutive comment-only blocks over ten lines in allowlisted source."""
import csv
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];AUDIT=Path(__file__).resolve().parents[1]
paths=[x.strip() for x in (AUDIT/'working/index_code_paths.txt').read_text(encoding='utf-8-sig').splitlines() if x.strip()]
out=[]
for rel in paths:
    if rel.startswith('tests/'):continue
    lines=(ROOT/rel).read_text(encoding='utf-8').splitlines();start=None
    for i,line in enumerate(lines+[''],1):
        comment=line.lstrip().startswith('#')
        if comment and start is None:start=i
        if not comment and start is not None:
            if i-start>10:out.append((rel,start,i-1,i-start))
            start=None
with (AUDIT/'evidence/long_comment_blocks.csv').open('w',newline='',encoding='utf-8') as f:
    w=csv.writer(f);w.writerow(['path','start','end','lines']);w.writerows(out)
print(f'blocks_over_10_lines={len(out)}')
for x in out:print(*x)
