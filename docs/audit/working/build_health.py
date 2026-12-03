"""Read-only audit graph/health synthesis from current Git and E3 AST CSVs."""
import csv
import subprocess
from collections import Counter, defaultdict, deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
AUDIT = Path(__file__).resolve().parents[1]
def rows(name):
    with (AUDIT / 'evidence' / name).open(newline='', encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))
def write(name, head, data):
    with (AUDIT / 'evidence' / name).open('w', newline='', encoding='utf-8') as f:
        w=csv.writer(f);w.writerow(head);w.writerows(data)

edges=rows('module_edges.csv')
nodes=rows('module_graph_nodes.csv')
funcs=rows('static_functions.csv')
graph=defaultdict(set); indegree=Counter()
for e in edges:
    if e['target_module']:
        graph[e['source_module']].add(e['target_module']); indegree[e['target_module']]+=1
module_path={n['module']:n['file'] for n in nodes}
path_module={v:k for k,v in module_path.items()}
roots={m for m in module_path if m in {'app','gui','orchestrator','run_cli','stat','stat_report','run_tests','dynamix.entrypoints.run_cli','dynamix.entrypoints.orchestrator','dynamix.entrypoints.stat_report','dynamix.entrypoints.gui','dynamix.stat','dynamix.webapp.app','dynamix.webapp.launch','dynamix.darts_core','dynamix.dynamix_core'}}
def closure(seeds):
    seen=set(seeds);q=deque(seeds)
    while q:
        for x in graph[q.popleft()]:
            if x not in seen:seen.add(x);q.append(x)
    return seen
prod=closure(roots)
tests=closure({m for m in module_path if m.startswith('tests.')})
reach=[]
for m,p in sorted(module_path.items()):
    status='entry/product import reachable' if m in prod else ('test import reachable' if m in tests else 'no static import path')
    reach.append((m,p,status))
write('static_reachability.csv',['module','path','status'],reach)

git=subprocess.run(['git','log','--format=COMMIT:%H','--name-only','HEAD'],cwd=ROOT,capture_output=True,text=True,check=True)
churn=Counter();seen=set()
for line in git.stdout.splitlines():
    if line.startswith('COMMIT:'):
        churn.update(seen);seen=set()
    elif line.strip():seen.add(line.strip().replace('\\','/'))
churn.update(seen)
complexity=defaultdict(int)
for f in funcs: complexity[f['path']]=max(complexity[f['path']],int(f['branch_nodes']))
hot=[]
for m,p in module_path.items():
    if p.startswith('tests/') or p.startswith('tools/'):continue
    hot.append((m,p,indegree[m],complexity[p],churn[p]))
hot.sort(key=lambda x:(-(x[2]*2+x[3]+x[4]*3),x[1]))
write('health_hotspots.csv',['module','path','incoming_import_sites','max_branch_nodes','git_commits'],hot)
print('reachability',Counter(x[2] for x in reach))
print('top_hotspots:')
for x in hot[:10]:print(*x)
