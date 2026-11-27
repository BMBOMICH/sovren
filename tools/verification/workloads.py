#!/usr/bin/env python3
"""Compile the complete 82-file retained workload inventory.

Rows with a pre-existing independent output hash are also executed and checked.
Other rows provide compile/container evidence only, explicitly marked as such.
A refusal or a missing file is fatal rather than silently skipped.
"""
import argparse
import json
from pathlib import Path
import tempfile
from common import ROOT,constrain,pins,report,run,sha
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--output",required=True,type=Path)
    ap.add_argument("--shard",default="1/1");a=ap.parse_args()
    constrain();before=pins()
    sources=sorted((ROOT/"tests").glob("*.sov"))+sorted((ROOT/"tests/exec").glob("*.sov"))
    manifest=json.loads((ROOT/"tools/fast/targets/bench_manifest.json").read_bytes())
    oracles={r["source"]:r for r in manifest["rows"] if r.get("source") and r.get("stdout_sha256")}
    part,total=map(int,a.shard.split("/"))
    if not 1<=part<=total<=len(sources):ap.error("invalid shard")
    selected=sources[len(sources)*(part-1)//total:len(sources)*part//total]
    limits={r["path"]:r for r in json.loads((ROOT/"tools/verification/legacy_sources.json").read_bytes())["rows"]}
    rows=[]
    with tempfile.TemporaryDirectory(prefix="sov-workloads-") as td:
        image=Path(td)/"program"
        for source in selected:
            image.unlink(missing_ok=True);rel=source.relative_to(ROOT).as_posix()
            build=run([ROOT/"compilers/linux/compiler",source,"-o",image])
            valid=build["rc"]==0 and image.is_file() and image.read_bytes()[:4]==b"\x7fELF"
            oracle=oracles.get(rel);execution=None
            if valid and oracle:
                execution=run([image,*oracle.get("args",[])])
                valid=(execution["rc"]==oracle["expect_rc"] and
                       sha(execution["stdout"].encode())==oracle["stdout_sha256"] and not execution["stderr"])
            rows.append(dict(name=rel,source_sha256=sha(source.read_bytes()),build=build,execute=execution,
                             scope="pinned output/exit oracle" if oracle else "compile and ELF container only",
                             passed=valid))
            limit=limits.get(rel)
            if not valid and limit and limit["current_sha256"]==sha(source.read_bytes()):
                rows[-1]["source_limit"]=dict(qualification="UNVERIFIED", reason=limit["reason"],
                    audit="tools/verification/legacy_sources.json", release_pass=False)
            if not valid:print("FAIL",rel,execution or build,flush=True)
    return report("retained-workloads",rows,a.output,before,inventory_total=len(sources),historical_count=82,
                  complete_inventory=len(sources)>=82,shard=a.shard)
if __name__=="__main__":raise SystemExit(main())
