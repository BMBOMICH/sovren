#!/usr/bin/env python3
"""Native Linux M16 profile for complete standalone compiler images.

All generated compiler outputs and trace files are created under /tmp. The
report path is supplied separately and should be on the native Linux disk.
This records timings even when a fixed-point/hash comparison fails; a failed
comparison is evidence, never a benchmark pass.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import shutil
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
TEMP_ROOT = Path(os.environ.get("SOVREN_TMPDIR", "/tmp"))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(command: list[str], *, stdout=subprocess.PIPE) -> subprocess.CompletedProcess:
    return subprocess.run(command, cwd=ROOT, stdout=stdout, stderr=subprocess.PIPE,
                          timeout=90, check=False)


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--repeat", type=int, default=31)
    ap.add_argument("--compiler", type=Path, default=ROOT / "compilers/linux/compiler")
    ap.add_argument("--backend", type=Path, default=ROOT / "compilers/linux/compiler")
    ap.add_argument("--backend-source", type=Path, default=ROOT / "tools/fast/native_core.sov")
    ap.add_argument("--core-source", type=Path, default=ROOT / "tools/fast/native_core.sov")
    a = ap.parse_args()
    if a.repeat < 3 or not a.output.is_absolute():
        ap.error("--repeat must be >=3 and --output must be absolute")
    if platform.system() != "Linux" or platform.machine() not in ("x86_64", "amd64"):
        raise SystemExit("M16 native profile requires Linux x86-64")
    cpus = sorted(os.sched_getaffinity(0))
    cpu = cpus[0]
    os.sched_setaffinity(0, {cpu})
    core = a.compiler.resolve()
    backend = a.backend.resolve()
    backend_source = a.backend_source.resolve()
    core_source = a.core_source.resolve()
    cases = {
        "hello": [str(core), str(ROOT / "tests/hello.sov")],
        "backend-self": [str(core), str(backend_source), "--unsafe", "--allow-fs"],
        "core-self": [str(backend), str(core_source), "--unsafe", "--allow-fs"],
    }
    expected = {
        "backend-self": sha(backend),
        "core-self": sha(core),
    }
    rows = {name: {"samples_ns": [], "cpu_samples_ns": [], "output_sha256": [],
                   "output_bytes": []} for name in cases}
    traces: dict[str, dict] = {}
    report = {
        "schema": 1,
        "item": "M16",
        "host": {"platform": platform.platform(), "uname": list(platform.uname()),
                 "cpu_pin": cpu, "affinity_before": cpus,
                 "target": "native Linux x86-64"},
        "compiler_sha256": sha(core), "backend_sha256": sha(backend),
        "measurement": "serial fresh compiler processes, monotonic wall and child CPU time; output unlinked before each invocation; warm source page cache; no compiler result cache",
        "repeat": a.repeat, "rows": rows,
    }
    with tempfile.TemporaryDirectory(prefix="sovren-m16-", dir=TEMP_ROOT) as td:
        temp = Path(td)
        for i in range(a.repeat):
            order = list(cases)
            order = order[i % len(order):] + order[:i % len(order)]
            for name in order:
                output = temp / f"{name}-{i}"
                output.unlink(missing_ok=True)
                command = [*cases[name], "-o", str(output)]
                before = resource.getrusage(resource.RUSAGE_CHILDREN)
                start = time.perf_counter_ns()
                p = run(command)
                wall = time.perf_counter_ns() - start
                after = resource.getrusage(resource.RUSAGE_CHILDREN)
                if p.returncode != 0 or p.stdout or p.stderr or not output.is_file():
                    rows[name].setdefault("failures", []).append({
                        "iteration": i, "returncode": p.returncode,
                        "stderr": p.stderr.decode("utf-8", "replace")[-2000:],
                    })
                    continue
                if name == "hello":
                    witness = run([str(output)])
                    if (witness.returncode, witness.stdout, witness.stderr) != (0, b'Hello from Sovren! Fully self-hosted!\n30\nz is big\nloop\nloop\nloop\n', b''):
                        rows[name].setdefault("failures", []).append({"iteration": i, "reason": "complete hello oracle"})
                        continue
                digest = sha(output)
                rows[name]["samples_ns"].append(wall)
                rows[name]["cpu_samples_ns"].append(round(
                    ((after.ru_utime + after.ru_stime) -
                     (before.ru_utime + before.ru_stime)) * 1e9))
                rows[name]["output_sha256"].append(digest)
                rows[name]["output_bytes"].append(output.stat().st_size)
                if name in expected and digest != expected[name]:
                    rows[name].setdefault("identity_mismatch", []).append({
                        "iteration": i, "expected": expected[name], "actual": digest,
                    })

        tracer = shutil.which("strace")
        if tracer:
            for name in cases:
                output = temp / f"trace-{name}.out"
                trace = temp / f"trace-{name}.txt"
                command = [*cases[name], "-o", str(output)]
                p = run([tracer, "-f", "-c", "-o", str(trace), *command])
                if trace.exists():
                    traces[name] = {"returncode": p.returncode,
                                    "summary": trace.read_text(errors="replace"),
                                    "sha256": sha(trace)}
    for name, row in rows.items():
        samples = row["samples_ns"]
        row["median_ms"] = statistics.median(samples) / 1e6 if samples else None
        row["median_child_cpu_ms"] = statistics.median(row["cpu_samples_ns"]) / 1e6 if samples else None
        row["median_source_MB_per_second"] = None
        row["output_stable"] = len(set(row["output_sha256"])) == 1 and len(samples) == a.repeat
        if name == "backend-self" and samples:
            row["source_bytes"] = backend_source.stat().st_size
            row["median_source_MB_per_second"] = (row["source_bytes"] /
                (statistics.median(samples) / 1e9) / 1e6)
            row["matches_promoted_backend"] = row["output_sha256"][-1] == expected[name]
        if name == "core-self" and samples:
            row["source_bytes"] = core_source.stat().st_size
            row["matches_promoted_core"] = row["output_sha256"][-1] == expected[name]
        if name == "hello" and samples:
            row["source_bytes"] = (ROOT / "tests/hello.sov").stat().st_size
    report["targets"] = {"source_MB_per_second_min": 50.0}
    report["latency_role"] = "diagnostic_only"
    report["strace"] = traces
    report["passed"] = bool(
        rows["hello"]["output_stable"] and rows["backend-self"]["output_stable"] and
        rows["core-self"]["output_stable"] and
        rows["backend-self"].get("matches_promoted_backend") and
        rows["core-self"].get("matches_promoted_core") and
        rows["backend-self"]["median_source_MB_per_second"] >= 50.0)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"passed": report["passed"], "rows": {
        k: {x: v.get(x) for x in ("median_ms", "median_child_cpu_ms", "median_source_MB_per_second",
                                  "output_bytes", "output_stable", "matches_promoted_backend",
                                  "matches_promoted_core") if x in v}
        for k, v in rows.items()}, "report": str(a.output)}, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
