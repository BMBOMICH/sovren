#!/usr/bin/env python3
"""Live default-optimization self-build throughput; every sample starts a fresh process."""
from __future__ import annotations
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import statistics
import subprocess
import tempfile
import time
from source_dependencies import relative_includes
from driver_packs import backend, tracked_inputs

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / "compilers/linux/compiler"
CORE = ROOT / "tools/fast/native_core.sov"
MINIMUM_MB_S = 30
PERMISSIONS = ["--unsafe", "--allow-fs"]
DEFAULTS = {name:1 for name in (
    "CONST_PASS", "CSE_PASS", "DCE_PASS", "SR_PASS", "BCE_PASS", "LICM_PASS",
    "UNROLL_PASS", "ESCAPE_PASS", "AFFINE_PASS", "DIV32_PASS", "LOOP_HOIST", "BREADTH_PASS")}
DEFAULTS["NOOPT"] = 0

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def measure(output, samples=11):
    if not 3 <= samples <= 101:
        raise ValueError("samples must be 3..101")
    cpu = min(os.sched_getaffinity(0))
    cpus = sorted(os.sched_getaffinity(0))
    if len(cpus) > 1:
        def ticks():
            busy = {}
            for line in Path("/proc/stat").read_text().splitlines():
                f = line.split()
                if not f or not f[0].startswith("cpu") or f[0] == "cpu" or not f[0][3:].isdigit():
                    continue
                c = int(f[0][3:])
                if c in cpus:
                    v = [int(x) for x in f[1:]]
                    busy[c] = sum(v) - v[3] - v[4]
            return busy
        first = ticks(); time.sleep(0.15); second = ticks()
        cpu = min(cpus, key=lambda c: (second[c] - first[c], c == 0, -c))
    previous_affinity = os.sched_getaffinity(0)
    os.sched_setaffinity(0,{cpu})
    inputs = [*tracked_inputs(),CORE,*[dependency for _,dependency in relative_includes(CORE)]]
    before = {str(path.relative_to(ROOT)):sha(path) for path in inputs}
    source = CORE.read_text()
    defaults = {name:int(value) for name,value in re.findall(
        r"(?m)^([A-Z][A-Z0-9_]*(?:_PASS|_HOIST)|NOOPT): ([0-9]+)$",source)}
    errors = []
    if defaults != DEFAULTS:
        errors.append("default optimizations are not enabled")
    report = dict(schema=1,item="T1",measured_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  source_commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
                  host=platform.platform(),cpu_pin=cpu,compiler_sha256=sha(CC),
                  backend_sha256=sha(backend()),backend_bytes=backend().stat().st_size,
                  source_sha256=sha(CORE),source_bytes=CORE.stat().st_size,inputs=before,
                  optimization_flags=[],self_host_permissions=PERMISSIONS,default_optimizations=defaults,
                  timing="CLOCK_MONOTONIC parent spawn-to-reap wall time; fresh process for every sample",
                  minimum_decimal_mb_s=MINIMUM_MB_S,samples_ns=[],output_sha256=[],errors=errors)
    try:
        with tempfile.TemporaryDirectory(prefix="sov-T1-") as td:
            image = Path(td)/"compiler"
            command = [str(CC),str(CORE),"-o",str(image),*PERMISSIONS]
            report["command"] = [str(CC.relative_to(ROOT)),str(CORE.relative_to(ROOT)),"-o","<scratch>/compiler",*PERMISSIONS]
            # One unmeasured warmup; each measured invocation still reparses,
            # optimizes and emits the complete source in a fresh compiler.
            for sample in range(samples+1):
                image.unlink(missing_ok=True)
                started = time.perf_counter_ns()
                result = subprocess.run(command,cwd=ROOT,capture_output=True,timeout=15)
                elapsed = time.perf_counter_ns()-started
                if result.returncode or not image.is_file():
                    errors.append(dict(sample=sample,returncode=result.returncode,
                                       stderr=result.stderr.decode(errors="replace")[-2000:]))
                    break
                digest=sha(image)
                if digest != report["backend_sha256"]:
                    errors.append(dict(sample=sample,error="self-build differs from shipped backend pack",sha256=digest))
                    break
                if sample:
                    report["samples_ns"].append(elapsed)
                    report["output_sha256"].append(digest)
    except (OSError,subprocess.TimeoutExpired) as error:
        errors.append(str(error))
    finally:
        os.sched_setaffinity(0,previous_affinity)
    after = {str(path.relative_to(ROOT)):sha(path) for path in inputs}
    report["input_drift"] = before != after
    if report["input_drift"]:
        errors.append("compiler or source changed during measurement")
    measured=report["samples_ns"]
    median_ns=statistics.median(measured) if measured else None
    rate=report["source_bytes"]*1000/median_ns if median_ns else 0
    report.update(sample_count=len(measured),median_ms=median_ns/1e6 if median_ns else None,
                  decimal_mb_s=rate,passed=not errors and len(measured)==samples and rate>=MINIMUM_MB_S)
    report["status"] = "PASS" if report["passed"] else "FAIL"
    output=Path(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report,indent=2)+"\n")
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    result=measure(args.output)
    print(json.dumps({name:result[name] for name in ("status","median_ms","decimal_mb_s","minimum_decimal_mb_s","errors")}))
    return 0 if result["passed"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
