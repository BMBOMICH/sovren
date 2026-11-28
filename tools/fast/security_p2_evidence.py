#!/usr/bin/env python3
"""Record three pinned whole-program secret-flow runs on each available ISA."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
LANES = {
    "x86": {
        "compiler": "compilers/linux/compiler",
        "core": "tools/fast/native_core.sov",
        "runtime": "tools/fast/rt.sov",
    },
    "arm": {
        "compiler": "compilers/linux/arm64/compiler.arm64",
        "core": "tools/fast/native_core_arm64.sov",
        "runtime": "tools/fast/rt_arm64.sov",
    },
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument(
        "--output", type=Path,
        default=ROOT / "tools/fast/evidence/security-p2-2026-11-28.json",
    )
    args = parser.parse_args()
    if args.samples != 3:
        parser.error("P2 evidence requires exactly three fresh runs per lane")

    gate = ROOT / "tools/fast/runtime_contract.py"
    lanes = {}
    for lane, inputs in LANES.items():
        compiler = ROOT / inputs["compiler"]
        samples = []
        with tempfile.TemporaryDirectory(prefix="sovren-p2-evidence-") as td:
            for number in range(1, args.samples + 1):
                receipt_path = Path(td) / f"{lane}-{number}.json"
                command = [
                    "taskset", "-c", "0", "python3", "-B", str(gate),
                    "--lane", lane, "--section", "flow", "--compiler",
                    str(compiler), "--output", str(receipt_path),
                ]
                started = time.perf_counter_ns()
                result = subprocess.run(
                    command, cwd=ROOT, capture_output=True, text=True,
                    timeout=60, check=False,
                )
                elapsed_ms = (time.perf_counter_ns() - started) / 1_000_000
                if result.returncode != 0:
                    raise SystemExit(
                        f"{lane} run {number} failed ({result.returncode}):\n"
                        f"{result.stdout}\n{result.stderr}"
                    )
                receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
                if not receipt.get("passed"):
                    raise SystemExit(f"{lane} run {number} receipt failed")
                samples.append({
                    "sample": number,
                    "command": " ".join(command),
                    "elapsed_ms": round(elapsed_ms, 3),
                    "check_count": len(receipt["checks"]),
                    "passed": receipt["passed"],
                    "receipt": receipt,
                })
        lanes[lane] = {
            **inputs,
            "compiler_sha256": sha256(compiler),
            "source_sha256": {
                inputs["core"]: sha256(ROOT / inputs["core"]),
                inputs["runtime"]: sha256(ROOT / inputs["runtime"]),
                "tools/fast/runtime_contract.py": sha256(gate),
            },
            "command_template": samples[0]["command"].replace(
                samples[0]["command"].split("--output ", 1)[1],
                "<temporary-gate-receipt>",
            ),
            "cpu_pin": "taskset -c 0",
            "sample_count": len(samples),
            "median_ms": round(statistics.median(s["elapsed_ms"] for s in samples), 3),
            "samples": samples,
            "passed": True,
        }

    try:
        uname = subprocess.check_output(["uname", "-a"], text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        uname = platform.platform()
    cpu_model = "unknown"
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith(("model name", "Hardware")):
                cpu_model = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass

    output = args.output.resolve()
    evidence = {
        "schema": 1,
        "item": "P2",
        "status": "VERIFIED",
        "date": "2026-11-28",
        "host": {
            "uname": uname,
            "system": platform.system(),
            "machine": platform.machine(),
            "cpu_model": cpu_model,
            "arm_scope": "QEMU user mode; not native ARM64 qualification",
        },
        "cpu_pin": "taskset -c 0",
        "sample_count": args.samples,
        "artifact_path": str(output.relative_to(ROOT)),
        "lanes": lanes,
        "limits": [
            "This corpus verifies the declared secret-flow boundary, not arbitrary unsafe or external native code.",
            "The ARM64 lane in this evidence ran under QEMU user mode.",
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "artifact_path": str(output.relative_to(ROOT)),
        "lane_medians_ms": {name: lane["median_ms"] for name, lane in lanes.items()},
        "sample_count_per_lane": args.samples,
        "status": "VERIFIED",
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
