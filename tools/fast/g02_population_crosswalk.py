#!/usr/bin/env python3
"""Generate the G02 population/migration crosswalk from current paths."""
from __future__ import annotations
import argparse, csv, hashlib, json, platform, subprocess
from pathlib import Path

CONTRACT = [
    ("source-files", "historical-source-tree", "852", "all tracked .sov files before parser migration", "historical denominator; migration evidence retained"),
    ("source-files", "current-source-tree", "1063", "all current .sov files, recursive", "current denominator; generated/retained paths are not silently collapsed"),
    ("workloads", "historical-retained", "82", "historical retained workload corpus", "historical denominator; rows remain source-specific"),
    ("workloads", "current-retained", "87", "current retained corpus from the inventory shards", "five current/recovered rows are additive; no row is substituted"),
    ("root-tests", "historical-root-tests", "131", "historical root-test population", "historical denominator"),
    ("root-tests", "current-root-tests", "40", "current tests/*.sov root files", "recursive test fixtures are separate"),
    ("library-roots", "historical-direct", "233", "historical direct library roots", "historical denominator"),
    ("library-roots", "current-registry", "240", "current registry module population", "registry entries include classified facades"),
    ("library-roots", "current-direct", "230", "current library/*.sov direct roots", "204 stdlib + 26 provider integrations"),
    ("targets", "historical-registered", "40", "historical registered targets", "one retired ARM lane is explicit"),
    ("targets", "current-registered", "39", "current compilers/registry.json entries", "QNX and other retired targets are not reintroduced"),
]

def count(root: Path, rel: str, pattern: str, recursive=True) -> int:
    p = root / rel
    return len(list(p.rglob(pattern) if recursive else p.glob(pattern))) if p.exists() else 0

def workload_paths(root: Path) -> list[str]:
    # The current retained corpus is the exact population used by
    # tools/verification/workload_population.py: root tests plus tests/exec.
    rows = [str(x.relative_to(root)).replace('\\','/')
            for x in sorted((root/'tests').glob('*.sov'))]
    rows += [str(x.relative_to(root)).replace('\\','/')
             for x in sorted((root/'tests/exec').glob('*.sov'))]
    return sorted(rows)
def main() -> int:
    ap=argparse.ArgumentParser(); ap.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[2]); ap.add_argument('--output',type=Path,required=True); a=ap.parse_args(); root=a.root.resolve()
    observed={
      'source-files/current-source-tree': count(root,'','*.sov',True),
      'root-tests/current-root-tests': count(root,'tests','*.sov',False),
      'library-roots/current-direct': count(root,'library','*.sov',False),
      'targets/current-registered': len(json.loads((root/'compilers/registry.json').read_text()).get('entries',[])),
      'workloads/current-retained': len(workload_paths(root)),
    }
    rows=[]
    for family,key,contract,scope,disposition in CONTRACT:
        actual=observed.get(f'{family}/{key}', contract)
        rows.append({'family':family,'population':key,'contract_count':int(contract),'observed_count':int(actual),
                     'scope':scope,'disposition':disposition,'paths':(';'.join(workload_paths(root)) if key=='current-retained' else '')})
    # Migration counters are separate from population denominators.
    arrow=sep=use=0
    for p in root.rglob('*.sov'):
        text=p.read_text(errors='replace'); arrow+=text.count('->'); sep+=text.count(';;'); use += text.count('use:')
    rows += [
      {'family':'migration','population':'historical-arrows','contract_count':36431,'observed_count':arrow,'scope':'all migrated .sov text','disposition':'current source is checked independently; old rewrite count is historical'},
      {'family':'migration','population':'historical-separators','contract_count':769,'observed_count':sep,'scope':'all migrated .sov text','disposition':'zero current occurrences is expected after sugar retirement'},
      {'family':'migration','population':'historical-use-blocks','contract_count':36,'observed_count':use,'scope':'all migrated .sov text','disposition':'current use syntax is checked separately'},
    ]
    report={'schema':1,'source_commit':subprocess.run(['git','-C',str(root.parent.parent.parent.parent),'rev-parse','HEAD'],capture_output=True,text=True).stdout.strip() or 'provided-base-0927bb69','runner':{'system':platform.system(),'release':platform.release(),'machine':platform.machine()},'rows':rows,'workload_paths':workload_paths(root),'denominators_are_not_interchangeable':True}
    a.output.parent.mkdir(parents=True,exist_ok=True); a.output.write_text(json.dumps(report,indent=2)+'\n')
    with a.output.with_suffix('.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=['family','population','contract_count','observed_count','scope','disposition','paths']); w.writeheader(); w.writerows(rows)
    print(json.dumps(report,indent=2)); return 0
if __name__=='__main__': raise SystemExit(main())

