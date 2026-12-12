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
        for job in data["jobs"].values():
            if job.get("continue-on-error") not in (None, False):
                raise ValueError(f"{path.name}: a job allows verification failures")
            for step in job.get("steps", []):
                if step.get("continue-on-error") not in (None, False):
                    raise ValueError(f"{path.name}: a step allows verification failures")
                run = step.get("run", "")
                shell = (step.get("shell") or job.get("defaults", {}).get("run", {}).get("shell")
                         or data.get("defaults", {}).get("run", {}).get("shell"))
                if re.search(r"\s\|\s", run) and shell not in ("bash", "pwsh", "powershell"):
                    if not re.search(r"(?m)^\s*set\s+-[a-z]*o\s+pipefail\b", run):
                        raise ValueError(f"{path.name}: a shell pipe can hide a failed command")
                if step.get("uses", "").startswith("actions/checkout@"):
                    assert step.get("with", {}).get("ref") == "${{ github.event.pull_request.head.sha || github.sha }}", (path, step)
        rows.append(dict(name=path.name,passed=True,jobs=list(data["jobs"]),
                         checkout_scope="PR head SHA; event SHA for push or dispatch"))
    ci = yaml.safe_load((ROOT/".github/workflows/ci.yml").read_text())["jobs"]
    if set(ci["release"].get("needs", [])) != set(ci) - {"release"}:
        raise ValueError("The tag publication job must depend on every CI acceptance job")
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
    assert text.count("if-no-files-found: error")==8
    assert jobs["macos-execution"]["needs"] == "macos-emit"
    assert {x["runner"] for x in jobs["macos-execution"]["strategy"]["matrix"]["include"]} == {
        "macos-15", "macos-15-intel"}
    hw = yaml.safe_load((ROOT/".github/workflows/verify-hardware.yml").read_text())["jobs"]
    guest = yaml.safe_load((ROOT/".github/workflows/verify-guest-os.yml").read_text())["jobs"]
    assert hw["arm64"]["runs-on"] == "ubuntu-24.04-arm"
    assert set(hw["arm64"]["strategy"]["matrix"]["case"]) == {"timing", "bti"}
    for job in ("cet", "eight-physical-cores"):
        assert "self-hosted" in hw[job]["runs-on"] and "dedicated_hardware" in hw[job]["if"]
        assert "default_branch" in hw[job]["if"]
    for job in ("dragonfly", "haiku", "illumos"):
        steps = guest[job]["steps"]
        assert any(step.get("uses", "").startswith("vmactions/") and
                   step["with"]["disable-cache"] in (True, "true") for step in steps)
        assert any("guest_fixture.sh check" in step.get("run", "") for step in steps)
    assert any("redox_native_ci.py" in step.get("run", "") for step in guest["redox"]["steps"])
    for job, gate in (("serenity", "inputs.serenity"), ("sovrenos", "inputs.sovrenos")):
        assert gate in guest[job]["if"]
    assert {"IMAGE_URL", "IMAGE_SHA256"} <= guest["sovrenos"]["env"].keys()
    for job in (*hw.values(), *guest.values()):
        assert not job.get("continue-on-error")
        for step in job["steps"]:
            if "uses" in step:
                assert re.fullmatch(r"[^@]+@[0-9a-f]{40}", step["uses"]), step
    rows.append(dict(name="external-hardware-and-guest-workflows", passed=True,
        scope="Configuration checks only; external qualification requires a completed run and matching evidence artifact"))
    rows.append(dict(name="complete-native-fleet-ready",passed=True,
        scope="Workflow structure only; no remote execution is claimed",runners=sorted(runners),
        bsd_scope="Actual BSD guest kernels in VM actions; not physical bare-metal hardware"))
    return report("workflow-policy",rows,a.output,before)
if __name__=="__main__":raise SystemExit(main())
