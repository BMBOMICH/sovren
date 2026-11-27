#!/usr/bin/env python3
"""Parse every workflow and require the explicit native fleet gate inventory."""
import argparse,json,re
from pathlib import Path
from common import ROOT,constrain,pins,report
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path);a=p.parse_args();constrain();before=pins()
    import yaml
    rows=[]
    for path in sorted((ROOT/".github/workflows").glob("*.yml")):
        data=yaml.safe_load(path.read_text())
        assert isinstance(data,dict) and isinstance(data.get("jobs"),dict),path
        rows.append(dict(name=path.name,passed=True,jobs=list(data["jobs"])))
    data=yaml.safe_load((ROOT/".github/workflows/verify-fleet.yml").read_text())
    jobs=data["jobs"];runners={r["runner"] for name in ("linux","desktop") for r in jobs[name]["strategy"]["matrix"]["include"]}
    assert runners=={"ubuntu-24.04","ubuntu-24.04-arm","windows-2025","windows-11-arm","macos-15","macos-15-intel"},runners
    for job in jobs.values():
        assert not job.get("continue-on-error")
        for step in job["steps"]:
            if "uses" in step:
                assert re.fullmatch(r"[^@]+@[0-9a-f]{40}",step["uses"]),step
    assert {"freebsd","openbsd","netbsd"}.issubset(jobs)
    text=(ROOT/".github/workflows/verify-fleet.yml").read_text()
    assert text.count("if-no-files-found: error")==5
    rows.append(dict(name="complete-native-fleet-ready",passed=True,
        scope="Workflow structure only; no remote execution is claimed",runners=sorted(runners),
        bsd_scope="Actual BSD guest kernels in VM actions; not physical bare-metal hardware"))
    return report("workflow-policy",rows,a.output,before)
if __name__=="__main__":raise SystemExit(main())
