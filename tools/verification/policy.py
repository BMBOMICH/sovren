#!/usr/bin/env python3
"""Structural enforcement for single mode, zero sugar and strict release CI."""
import argparse
import json
from pathlib import Path
import re
from common import ROOT, constrain, pins, report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--output",required=True,type=Path);a=p.parse_args()
    constrain();before=pins();rows=[]
    workflow=(ROOT/".github/workflows/ci.yml").read_text()
    rows.append(dict(name="ci-full-sweep",passed="tools/verification/verify.sh" in workflow
                     and "master_gate.py --quick" not in workflow and "continue-on-error" not in workflow))
    rows.append(dict(name="no-actions-disk-cache",passed="actions/cache" not in workflow))
    registry=json.loads((ROOT/"compilers/registry.json").read_bytes())
    rows.append(dict(name="no-retired-target",passed=all("qnx" not in e["id"].lower() for e in registry["entries"])))
    violations=[]
    for path in sorted((ROOT/"compilers").rglob("*.sov")):
        text=path.read_text(errors="replace")
        if 'look(t, " -> ")' in text or re.search(r"^sg_\w+.*:",text,re.M):
            violations.append(path.relative_to(ROOT).as_posix())
    rows.append(dict(name="no-legacy-sugar-engine",passed=not violations,violations=violations))
    rows.append(dict(name="canonical-grammar-present",passed=(ROOT/"SYNTAX.md").is_file()))
    rows.append(dict(name="legacy-artifacts-untouched",passed=not __import__("subprocess").check_output(
        ["git","diff","43018ab","--","compilers/linux/compiler.old-cport","compilers/linux/arm64/compiler"],
        cwd=ROOT)))
    reference={"sa":"e9092efb1bb03839416c9bfa798be70bd5a32dd45dc2061106d77b8fa53a7f86",
               "sa.asm":"0d3b49b778e6f271de936a887425253b59adba459a4bdbf961bac3b69a04259d"}
    from common import sha
    rows.append(dict(name="locked-assembler-reference",passed=all(
        (ROOT/"sovren-assembler"/name).is_file() and sha((ROOT/"sovren-assembler"/name).read_bytes())==expected
        for name,expected in reference.items())))
    return report("release-policy",rows,a.output,before)
if __name__=="__main__":raise SystemExit(main())
