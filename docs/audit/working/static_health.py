"""Read-only AST inventory for audit E4/E6; never imports product modules."""
import ast
import csv
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
AUDIT = Path(__file__).resolve().parents[1]
paths = (AUDIT / 'working/index_code_paths.txt').read_text(encoding='utf-8-sig').splitlines()
paths = [p.strip() for p in paths if p.strip() and not p.startswith('#')]
funcs, handlers, security, modules = [], [], [], []
calls = Counter()
for rel in paths:
    path = ROOT / rel
    src = path.read_text(encoding='utf-8')
    tree = ast.parse(src, filename=rel)
    lines = src.splitlines()
    defs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    modules.append((rel, len(lines), len(defs)))
    for n in defs:
        branches = sum(isinstance(x, (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.ExceptHandler, ast.BoolOp, ast.Match)) for x in ast.walk(n))
        length = (n.end_lineno or n.lineno) - n.lineno + 1
        funcs.append((rel, n.lineno, n.name, length, branches, len(n.args.args) + len(n.args.kwonlyargs), bool(n.returns), len(n.body) and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant) and isinstance(n.body[0].value.value, str)))
    for n in ast.walk(tree):
        if isinstance(n, ast.ExceptHandler):
            broad = n.type is None or (isinstance(n.type, ast.Name) and n.type.id in {'Exception', 'BaseException'})
            empty = all(isinstance(x, (ast.Pass, ast.Continue)) for x in n.body)
            if broad or empty:
                handlers.append((rel, n.lineno, 'bare' if n.type is None else ast.unparse(n.type), broad, empty))
        if isinstance(n, ast.Call):
            name = ast.unparse(n.func)
            calls[name] += 1
            risk = None
            if name in {'eval', 'exec', 'os.system', 'pickle.load', 'pickle.loads', 'torch.load', 'yaml.load'}:
                risk = name
            elif name.startswith('subprocess.'):
                risk = 'subprocess'
            elif name in {'open', 'Path.open', 'pd.read_csv'}:
                risk = 'file input'
            if risk:
                security.append((rel, n.lineno, risk, name))

def write(name, head, rows):
    with (AUDIT / 'evidence' / name).open('w', newline='', encoding='utf-8') as f:
        w = csv.writer(f); w.writerow(head); w.writerows(rows)

write('static_functions.csv', ['path', 'line', 'name', 'length_lines', 'branch_nodes', 'parameters', 'return_hint', 'docstring'], funcs)
write('exception_handlers.csv', ['path', 'line', 'caught_type', 'broad', 'empty'], handlers)
write('security_pattern_hits.csv', ['path', 'line', 'pattern', 'call'], security)
write('module_sizes.csv', ['path', 'lines', 'function_defs'], modules)
print(f'files={len(paths)} functions={len(funcs)} broad_handlers={sum(x[3] for x in handlers)} empty_handlers={sum(x[4] for x in handlers)} security_pattern_hits={len(security)}')
print('top_complexity:')
for x in sorted(funcs, key=lambda x: (-x[4], -x[3]))[:20]:
    print(f'{x[0]}:{x[1]} {x[2]} branches={x[4]} lines={x[3]} params={x[5]}')
print('top_modules:')
for x in sorted(modules, key=lambda x:-x[1])[:10]: print(f'{x[0]} lines={x[1]} defs={x[2]}')
