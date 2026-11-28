#!/usr/bin/env python3
"""Refresh all 12 Apple profiles without treating a Linux harness as Apple execution."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/fast"))
import build_macho
import agent8_macho_gate as gate

FIELDS = ("emit", "custom_signature_hashes_verified", "apple_codesign_executed",
          "apple_loader_load", "apple_os_execute", "native_verified")

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def invoke(args):
    started = time.monotonic()
    cmd = ["timeout", "-k", "2s", "15s", *map(str, args)]
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=18)
        return dict(command=cmd, rc=p.returncode,
                    stdout=p.stdout.decode(errors="replace")[-4000:],
                    stderr=p.stderr.decode(errors="replace")[-4000:],
                    seconds=time.monotonic()-started)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return dict(command=cmd, rc=124 if isinstance(exc, subprocess.TimeoutExpired) else 127,
                    stdout="", stderr=str(exc), seconds=time.monotonic()-started)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--samples", type=int, default=3)
    a=ap.parse_args()
    a.output=a.output.resolve()
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if hasattr(os, "sched_setaffinity"):
        allowed=sorted(os.sched_getaffinity(0))
        os.sched_setaffinity(0, {2 if 2 in allowed else allowed[0]})
    directory=a.output.with_suffix("")
    (directory/"runs").mkdir(parents=True,exist_ok=True)
    (directory/"artifacts").mkdir(exist_ok=True)
    entries=[e for e in json.loads((ROOT/"compilers/registry.json").read_bytes())["entries"]
             if e["id"].startswith("apple/")]
    assert len(entries)==12 and set(e["id"].split("/")[-1] for e in entries)==set(build_macho.TARGETS)
    now=datetime.datetime.now(datetime.timezone.utc).isoformat()
    commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    result=dict(schema=2,item="R17",date="2026-11-28",created_at=now,source_commit=commit,
                run_id="local-r17-"+now.replace(":","").replace("+","-"),sample_count=a.samples,
                host=dict(system=platform.system(),release=platform.release(),machine=platform.machine()),
                cpu_pin=sorted(os.sched_getaffinity(0)),profile_count=len(entries),rows=[],
                source_hashes={str(p.relative_to(ROOT)):sha(p) for p in [
                    ROOT/"compilers/registry.json",ROOT/"compilers/linux/compiler",
                    Path(__file__),ROOT/"tools/fast/build_macho.py",ROOT/"tools/fast/agent8_macho_gate.py",
                    ROOT/"tools/fast/fixtures/rollout_hello.sov"]},
                tools={name:invoke([name,"--version"]) for name in ["python3","qemu-aarch64","taskset"]},
                scope="Source-derived drivers; four fixtures per profile. Custom Mach-O structure and signature-page hashing are separate from the trap-rewritten Linux/QEMU instruction harness. No Apple codesign, loader, OS or device is present on this Linux host.",
                apple_ci_lane_scope="verify-fleet tests only macos and macos-arm64; no result is inferred for the other ten Apple profiles.")
    fixtures=[
        ("empty","main:\n    return 0\n",""),
        ("hello",(ROOT/"tools/fast/fixtures/rollout_hello.sov").read_text(),"42\n"),
        ("mutable","g: 0\nmain:\n    g: 42\n    print g\n    return 0\n","42\n"),
        ("argv","main argc argv:\n    print argc\n    unsafe:\n        print as text peek_ptr(argv,1)\n    return 0\n","2\nalpha\n")]
    for entry in entries:
        target=entry["id"].split("/")[-1]
        row=dict(id=entry["id"],target=target,installed_driver_sha256=sha(ROOT/entry["executable"]),
                 samples=[],proven_lane="linux-x64-wsl2-apple-structure; ARM64 differential harness uses qemu-aarch64",
                 run_id=result["run_id"],**dict.fromkeys(FIELDS,False))
        for iteration in range(1,a.samples+1):
            started=time.monotonic()
            sample=dict(iteration=iteration,fixtures=[],**dict.fromkeys(FIELDS,False))
            with tempfile.TemporaryDirectory(prefix="sov-r17-refresh-") as td:
                work=Path(td);driver=work/"compiler"
                try:
                    sample["build_receipt"]=build_macho.build(target,driver)
                    for name,text,expected in fixtures:
                        src=work/(name+".sov");src.write_text(text);image=work/name
                        detail=dict(fixture=name,source_sha256=sha(src),emit=False,
                                    custom_signature_hashes_verified=False,linux_harness_passed=False)
                        detail["build"]=invoke([driver,src,"-o",image])
                        if detail["build"]["rc"]==0 and image.exists():
                            blob=image.read_bytes()
                            detail.update(emit=blob[:4] in (bytes.fromhex("cffaedfe"),bytes.fromhex("cefaedfe")),
                                          image_sha256=sha(image),image_bytes=len(blob))
                            if iteration==1:
                                artifact=directory/"artifacts"/(target+"-"+name+".macho")
                                artifact.write_bytes(blob)
                                detail["artifact_path"]=str(artifact.relative_to(ROOT))
                            detail["repeat_build"]=invoke([driver,src,"-o",image])
                            detail["deterministic"]=(detail["repeat_build"]["rc"]==0 and image.read_bytes()==blob)
                            try:
                                detail["inspection"]=gate.inspect(blob,build_macho.TARGETS[target])
                                detail["custom_signature_hashes_verified"]=True
                                payload=work/(name+"-linux")
                                arch=build_macho.TARGETS[target][3]
                                detail["linux_harness_traps_replaced"]=gate.posix_payload(blob,detail["inspection"],payload,arch)
                                command=[payload] if arch=="x64" else ["qemu-aarch64",payload]
                                if name=="argv":command+=["alpha"]
                                detail["linux_harness"]=invoke(command)
                                detail["linux_harness_passed"]=(detail["linux_harness"]["rc"]==0 and
                                    detail["linux_harness"]["stdout"]==expected)
                                detail["linux_harness_expected_stdout"]=expected
                            except Exception as exc:
                                detail["inspection_or_harness_error"]=repr(exc)
                        sample["fixtures"].append(detail)
                except Exception as exc:
                    sample["build_error"]=repr(exc)
            for key in ("emit","custom_signature_hashes_verified"):
                sample[key]=len(sample["fixtures"])==4 and all(f[key] for f in sample["fixtures"])
            sample["linux_harness_passed"]=len(sample["fixtures"])==4 and all(f["linux_harness_passed"] for f in sample["fixtures"])
            sample["seconds"]=time.monotonic()-started
            output=directory/"runs"/("run-"+str(iteration)+"-"+target+".json")
            output.write_text(json.dumps(sample,indent=2)+"\n")
            row["samples"].append(dict(iteration=iteration,artifact_path=str(output.relative_to(ROOT)),
                sha256=sha(output),seconds=sample["seconds"],linux_harness_passed=sample["linux_harness_passed"],
                **{key:sample[key] for key in FIELDS}))
        for key in FIELDS:
            row[key]=all(s[key] for s in row["samples"])
        row["median_gate_seconds"]=statistics.median(s["seconds"] for s in row["samples"])
        row["linux_harness_passed"]=all(s["linux_harness_passed"] for s in row["samples"])
        result["rows"].append(row)
        a.output.write_text(json.dumps(result,indent=2)+"\n")
        print(target,{k:row[k] for k in FIELDS},"linux_harness_passed",row["linux_harness_passed"],flush=True)
    result["counts"]={key:sum(row[key] for row in result["rows"]) for key in FIELDS}
    result["counts"]["linux_differential_harness"]=sum(row["linux_harness_passed"] for row in result["rows"])
    result["status"]="COMPLETE_12_PROFILE_INVENTORY_APPLE_EXECUTION_UNVERIFIED"
    a.output.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result["counts"]),flush=True)

if __name__=="__main__":
    main()
