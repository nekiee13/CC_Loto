"""Static test assertion screening; no test imports or execution."""
import ast
import csv
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
AUDIT=Path(__file__).resolve().parents[1]
out=[]
for p in sorted((ROOT/'tests').rglob('test*.py')):
    rel=p.relative_to(ROOT).as_posix()
    tree=ast.parse(p.read_text(encoding='utf-8'),filename=rel)
    for n in ast.walk(tree):
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith('test_'):
            checks=[]
            for x in ast.walk(n):
                if isinstance(x,ast.Assert):checks.append('assert')
                elif isinstance(x,ast.Call):
                    name=ast.unparse(x.func)
                    if name.startswith('self.assert') or name.startswith('pytest.raises') or name.endswith('.assert_called'):
                        checks.append(name)
            out.append((rel,n.lineno,n.name,len(checks),';'.join(sorted(set(checks))), 'candidate review' if not checks else 'static check seen'))
with (AUDIT/'evidence/test_assertion_scan.csv').open('w',newline='',encoding='utf-8') as f:
    w=csv.writer(f);w.writerow(['path','line','test_name','check_nodes','check_kinds','status']);w.writerows(out)
print(f'tests={len(out)} zero_direct_checks={sum(x[3]==0 for x in out)}')
for x in out:
    if x[3]==0:print(f'{x[0]}:{x[1]} {x[2]}')
