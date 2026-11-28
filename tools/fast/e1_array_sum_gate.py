#!/usr/bin/env python3
"""Pinned E1 array_sum gate with baseline and optimized compiler lanes."""
import hashlib
import json
import os
import platform
import statistics
import subprocess
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SEED = ROOT / "compilers/linux/compiler"
COMPILER_SOURCE = ROOT / "compilers/linux/compiler.sov"
BASELINE_SOURCE = ROOT / "tests/exec/array_sum_100m_baseline.sov"
OPTIMIZED_SOURCE = ROOT / "tests/exec/array_sum_100m.sov"
EXPECTED = "49950000000\n"
SAMPLES = 3
EVIDENCE = ROOT / "tools/fast/evidence/e1-2026-11-28.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(command, cwd=ROOT):
    p = subprocess.run(
        [str(part) for part in command],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if p.returncode:
        raise RuntimeError(
            f"build failed: {command!r}\nstdout:\n{p.stdout}\nstderr:\n{p.stderr}"
        )
    return p


def sample(binary):
    command = ["taskset", "-c", "0", str(binary)]
    start = time.perf_counter_ns()
    p = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=30)
    elapsed = time.perf_counter_ns() - start
    if p.returncode or p.stdout != EXPECTED:
        raise RuntimeError(
            f"bad benchmark result: rc={p.returncode}, stdout={p.stdout!r}, stderr={p.stderr!r}"
        )
    return command, elapsed


def cpu_model():
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.lower().startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor()


def main():
    if platform.system() != "Linux":
        raise SystemExit("E1 gate requires Linux taskset")
    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    source_hashes = {
        rel: sha(ROOT / rel)
        for rel in (
            "library/array.sov",
            "compilers/shared/cx86_p1.sov",
            "compilers/shared/cx86_p3.sov",
            "compilers/shared/cx86_p6.sov",
        )
    }
    lanes = {"baseline": [], "optimized": []}
    commands = {}
    with tempfile.TemporaryDirectory(prefix="sovren-e1-") as temp:
        t = Path(temp)
        compiler = t / "compiler"
        baseline = t / "array_sum_baseline"
        optimized = t / "array_sum_optimized"
        compiler_build = [SEED, COMPILER_SOURCE, "-o", compiler]
        baseline_build = [SEED, BASELINE_SOURCE, "-o", baseline]
        optimized_build = [compiler, OPTIMIZED_SOURCE, "-o", optimized]
        build(compiler_build)
        compiler.chmod(0o755)
        build(baseline_build)
        baseline.chmod(0o755)
        build(optimized_build)
        optimized.chmod(0o755)
        images = {"baseline": baseline, "optimized": optimized}
        hashes = {
            "baseline": sha(SEED),
            "optimized": sha(compiler),
        }
        source_hashes.update(
            {
                "tests/exec/array_sum_100m_baseline.sov": sha(BASELINE_SOURCE),
                "tests/exec/array_sum_100m.sov": sha(OPTIMIZED_SOURCE),
                "compilers/linux/compiler.sov": sha(COMPILER_SOURCE),
            }
        )
        commands = {
            "build_compiler": list(map(str, compiler_build)),
            "build_baseline": list(map(str, baseline_build)),
            "build_optimized": list(map(str, optimized_build)),
        }
        run_commands = {k: ["taskset", "-c", "0", str(v)] for k, v in images.items()}
        commands["run"] = run_commands
        for index in range(SAMPLES):
            order = ("baseline", "optimized") if index % 2 == 0 else ("optimized", "baseline")
            for lane in order:
                _, elapsed = sample(images[lane])
                lanes[lane].append(elapsed)
    medians = {k: int(statistics.median(v)) for k, v in lanes.items()}
    result = {
        "item": "E1",
        "workload": "array_sum",
        "command": "python3 -B tools/fast/e1_array_sum_gate.py",
        "work_units": 100000000,
        "unit": "i64 elements across 100 x 1,000,000-element reductions",
        "logical_input_bytes_per_full_workload": 800000000,
        "scope": "full process wall time including allocation, initialization, reduction, and output",
        "compiler_sha256": hashes,
        "source_sha256": source_hashes,
        "host": {
            "platform": platform.platform(),
            "uname": list(platform.uname()),
            "cpu_model": cpu_model(),
        },
        "cpu_pin": "taskset -c 0",
        "sample_count_per_lane": SAMPLES,
        "samples_ns": lanes,
        "median_ns": medians,
        "median_ms": {k: round(v / 1000000, 3) for k, v in medians.items()},
        "commands": commands,
        "target_ms": [9, 15],
        "target_met": medians["optimized"] <= 15000000,
        "expected_stdout": EXPECTED.rstrip("\n"),
        "artifact_path": EVIDENCE.relative_to(ROOT).as_posix(),
    }
    EVIDENCE.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    if not result["target_met"]:
        raise SystemExit("E1 target failed: optimized median exceeds 15 ms")


if __name__ == "__main__":
    main()
