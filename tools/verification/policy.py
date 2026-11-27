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
    rows.append(dict(name="ci-full-sweep",passed="tools/verification/ci_sweep.py" in workflow
                     and "master_gate.py --quick" not in workflow and "continue-on-error" not in workflow))
    cache_policy=(ROOT/".github/actions/linux-deps/action.yml").read_text()
    dependency_cache=(ROOT/"tools/verification/ci_dependencies.sh").read_text()
    rows.append(dict(name="dependency-cache-only",passed="actions/cache@" in cache_policy
                     and "sovren-apt" in cache_policy and "*.deb" in dependency_cache
                     and "compiler" not in cache_policy.lower() and "evidence" not in cache_policy.lower()))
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
        ["git","diff","43018ab","--","compilers/linux/compiler.old-cport"], cwd=ROOT)))
    # The integrator assignment explicitly replaces the old ARM64 facade with
    # the maintained P5 backend. Check its original identity in Git history;
    # current driver reproducibility remains the independent backend-arm gate.
    retirement=registry.get("retired_artifacts",{}).get("compilers/linux/arm64/compiler",{})
    original=__import__("subprocess").check_output(
        ["git","show","43018ab:compilers/linux/arm64/compiler"],cwd=ROOT)
    rows.append(dict(name="arm64-explicit-driver-retirement",passed=(
        __import__("hashlib").sha256(original).hexdigest()==retirement.get("original_sha256")
        and retirement.get("original_commit")=="43018ab"
        and retirement.get("replacement_source")=="tools/fast/native_core_arm64.sov"
        and retirement.get("replacement_builder")=="tools/fast/rehost_arm64.py"
        and retirement.get("native_hardware_verified") is False),
        scope="Legacy bytes retained in Git; maintained replacement rebuilt by backend-arm"))
    reference={"sa":"e9092efb1bb03839416c9bfa798be70bd5a32dd45dc2061106d77b8fa53a7f86",
               "sa.asm":"0d3b49b778e6f271de936a887425253b59adba459a4bdbf961bac3b69a04259d"}
    from common import sha
    rows.append(dict(name="locked-assembler-reference",passed=all(
        (ROOT/"sovren-assembler"/name).is_file() and sha((ROOT/"sovren-assembler"/name).read_bytes())==expected
        for name,expected in reference.items())))
    return report("release-policy",rows,a.output,before)
if __name__=="__main__":raise SystemExit(main())
