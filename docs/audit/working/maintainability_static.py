"""AST counts for E6 maintainability; screening only."""
import ast
import csv
import re
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];AUDIT=Path(__file__).resolve().parents[1]
paths=[x.strip() for x in (AUDIT/'working/index_code_paths.txt').read_text(encoding='utf-8-sig').splitlines() if x.strip() and not x.startswith(('tests/','tools/'))]
counts=Counter();examples=[]
for rel in paths:
    tree=ast.parse((ROOT/rel).read_text(encoding='utf-8'),filename=rel)
    for n in ast.walk(tree):
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and not n.name.startswith('_'):
            counts['public_callable_defs']+=1
            args=n.args.posonlyargs+n.args.args+n.args.kwonlyargs
            args=[a for a in args if a.arg not in {'self','cls'}]
            counts['public_parameters']+=len(args)
            counts['annotated_public_parameters']+=sum(a.annotation is not None for a in args)
            counts['public_return_hints']+=n.returns is not None
            if not re.fullmatch(r'[a-z][a-z0-9_]*',n.name):
                counts['non_snake_public_names']+=1;examples.append((rel,n.lineno,'non_snake_name',n.name))
        elif isinstance(n,ast.Constant) and isinstance(n.value,(int,float)) and not isinstance(n.value,bool) and n.value not in (0,1,-1,2):
            counts['nontrivial_numeric_literals']+=1
        elif isinstance(n,ast.Compare) and any(isinstance(x,ast.Attribute) and ast.unparse(x)=='os.name' for x in ast.walk(n)):
            counts['os_name_comparisons']+=1
with (AUDIT/'evidence/maintainability_counts.csv').open('w',newline='',encoding='utf-8') as f:
    w=csv.writer(f);w.writerow(['metric','count']);w.writerows(sorted(counts.items()))
print(dict(counts));print('name examples',examples[:5])
