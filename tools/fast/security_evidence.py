#!/usr/bin/env python3
"""Run fresh, CPU-pinned security gates from a /tmp checkout and retain results."""
import argparse
import datetime
import fcntl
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


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inputs():
    result = {}
    for base in ("library", "tests/gates", "tools/verification", "tools/fast"):
        paths = sorted(p for p in (ROOT / base).rglob("*") if p.is_file()
                       and not {"evidence", "__pycache__"}.intersection(p.parts))
        result[base] = sha("\n".join(p.relative_to(ROOT).as_posix() + ":" + sha(p.read_bytes())
                                    for p in paths).encode())
    for name in ("compilers/linux/compiler", "compilers/linux/arm64/compiler.arm64",
                 "tools/no_cache_policy.py", "tools/no_cache_inventory.json",
                 ".github/workflows/crypto-tls.yml"):
        result[name] = sha((ROOT / name).read_bytes())
    return result


def limit_child():
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile", choices=("web", "pkix", "crypto"), required=True)
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    if not ROOT.is_relative_to(Path("/tmp")) or not 1 <= a.runs <= 3:
        p.error("use a checkout under /tmp and 1..3 complete runs")
    sys.path.insert(0, str(ROOT / "tests/gates"))
    import crypto_acceptance_gate
    if a.profile == "web":
        jobs = [["tools/verification/web.py", "--case", case]
                for case in ("parser", "transport", "https", "deadlines")]
    else:
        groups = crypto_acceptance_gate.jobs()
        selected = groups["pkix"] if a.profile == "pkix" else [j for g in groups.values() for j in g]
        jobs = [[str(Path("tests/gates") / j[0]), *j[1:]] for j in selected]
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0, {cpu})
    # A complete crypto sweep holds the same shared lock as the release
    # verifier. It neither competes with a running release check nor starts
    # hundreds of fresh compilers between another sweep's individual checks.
    suite_lock = None
    if a.profile == "crypto":
        suite_lock = open("/tmp/sovren_wsl.lock", "a")
        print("WAIT: acquiring the shared verification lock for the complete crypto sweep", flush=True)
        fcntl.flock(suite_lock, fcntl.LOCK_EX)
        print("LOCK: complete crypto sweep acquired the shared verification lock", flush=True)
    before = inputs()
    doc = dict(schema=1, item={"web": "C3", "pkix": "C4", "crypto": "R6"}[a.profile],
               date="2026-11-28", measured_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
               base_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip(),
               profile=a.profile, checkout=str(ROOT), scratch_parent="/tmp", cpu_pin=cpu,
               host=dict(platform=platform.platform(), machine=platform.machine()),
               input_sha256=before, runs=[], gates_per_run=len(jobs),
               process_timeout_seconds=15, memory_limit_bytes=1024 ** 3,
               shared_lock="/tmp/sovren_wsl.lock", lock_wait_seconds=55,
               lock_timeout_counts_as_test=False,
               shared_lock_scope="complete crypto sweep" if suite_lock else "gate",
               scope="local fresh processes; ARM64 jobs use QEMU unless explicitly executed on native ARM64")
    a.output.parent.mkdir(parents=True, exist_ok=True)
    for sample in range(1, a.runs + 1):
        rows = []
        started = time.monotonic()
        for i, job in enumerate(jobs, 1):
            with tempfile.TemporaryDirectory(prefix="sovren-security-evidence-", dir="/tmp") as scratch:
                command = ["taskset", "-c", str(cpu), "timeout", "-k", "2s", "15s", sys.executable, "-B", *job]
                print(f"RUN {sample}/{a.runs} GATE {i}/{len(jobs)} " + " ".join(job), flush=True)
                env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", TMPDIR=scratch)
                tick = time.monotonic()
                lock_command = command if suite_lock else ["flock", "-E", "200", "-w", "55", "/tmp/sovren_wsl.lock", *command]
                lock_retries = 0
                while True:
                    completed = subprocess.run(lock_command, cwd=ROOT, env=env, capture_output=True,
                                               timeout=18 if suite_lock else 75, preexec_fn=limit_child)
                    if completed.returncode != 200:
                        break
                    lock_retries += 1
                    print(f"WAIT: shared lock expired; retry {lock_retries}. Gate has not run.", flush=True)
                row = dict(index=i, command=command, rc=completed.returncode,
                           passed=completed.returncode == 0, seconds=time.monotonic() - tick,
                           lock_command=lock_command, lock_retries=lock_retries,
                           seconds_include_lock_wait=True)
                for name, data in (("stdout", completed.stdout), ("stderr", completed.stderr)):
                    row[name] = data.decode(errors="replace").replace(scratch, "<scratch>")
                rows.append(row)
                print("PASS" if row["passed"] else "FAIL " + str(row["rc"]), flush=True)
                # Keep interrupted sweeps reviewable without reusing a result
                # in any later run. Evidence is excluded from the input hash.
                checkpoint=dict(doc, runs=[*doc["runs"],dict(sample=sample,
                    seconds=time.monotonic()-started,passed=sum(r["passed"] for r in rows),
                    total=len(rows),gates=rows)],complete=False,pass_all=False)
                a.output.write_text(json.dumps(checkpoint,indent=2)+"\n")
        doc["runs"].append(dict(sample=sample, seconds=time.monotonic() - started,
                                passed=sum(r["passed"] for r in rows), total=len(rows), gates=rows))
        doc.update(input_drift=inputs() != before, pass_all=all(
            r["passed"] == r["total"] for r in doc["runs"]) and inputs() == before,
                   complete=len(doc["runs"]) == a.runs)
        a.output.write_text(json.dumps(doc, indent=2) + "\n")
    doc["median_seconds"] = statistics.median(r["seconds"] for r in doc["runs"])
    a.output.write_text(json.dumps(doc, indent=2) + "\n")
    print(f'{doc["item"]}: {sum(r["passed"] for r in doc["runs"])}/'
          f'{len(jobs) * a.runs} gates passed', flush=True)
    return 0 if doc["pass_all"] and doc["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
