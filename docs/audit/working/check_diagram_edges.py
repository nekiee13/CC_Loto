"""Check D-04/D-05 static import arrows against current E3 edge CSV."""
import csv
import re
from pathlib import Path

AUDIT=Path(__file__).resolve().parents[1]
with (AUDIT/'evidence/module_edges.csv').open(newline='',encoding='utf-8') as f:edges=list(csv.DictReader(f))
with (AUDIT/'evidence/module_graph_nodes.csv').open(newline='',encoding='utf-8') as f:nodes=list(csv.DictReader(f))
component={r['module']:r['component'] for r in nodes}
direct={(e['source_module'],e['target_module']) for e in edges if e['target_module']}
comp_direct={(component.get(a),component.get(b)) for a,b in direct}
comp_alias={'R':'root shims and runner','E':'application entry points','C':'forecast/data core','B':'backtest and StatGrid','O':'optimizer','W':'webapp','T':'verification'}
mod_alias={'RC':'run_cli','RS':'stat','RO':'orchestrator','EC':'dynamix.entrypoints.run_cli','EO':'dynamix.entrypoints.orchestrator','DU':'dynamix.data_utils','CO':'dynamix.constants','CG':'dynamix.candidate_grid','ST':'dynamix.stat','OC':'opt.opt_config','OE':'opt.opt_engine','OF':'opt.opt_features'}
for name,aliases,actual in [('D-04',comp_alias,comp_direct),('D-05',mod_alias,direct)]:
    p=AUDIT/'diagrams'/f'{name}.md'
    lines=p.read_text(encoding='utf-8').splitlines()
    arrow_lines=[line for line in lines if '-->' in line and not line.strip().startswith('Legend:')]
    pattern=re.compile(r'^\s*(\w+)(?:\[[^]]+\])?\s*-->(?:\|[^|]+\|)?\s*(\w+)(?:\[[^]]+\])?\s*$')
    parsed=[(line,pattern.fullmatch(line)) for line in arrow_lines]
    unparsed=[line for line,match in parsed if match is None]
    arrows=[match.groups() for _,match in parsed if match is not None]
    missing=[(a,b,aliases.get(a),aliases.get(b)) for a,b in arrows if (aliases.get(a),aliases.get(b)) not in actual]
    print(f'{name} arrow_lines={len(arrow_lines)} parsed={len(arrows)} unparsed={len(unparsed)} unmatched={len(missing)}')
    for line in unparsed:print('UNPARSED',line)
    for item in missing:print('UNMATCHED',item)
    if unparsed or missing:raise SystemExit(1)
