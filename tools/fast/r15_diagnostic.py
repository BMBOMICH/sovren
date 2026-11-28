#!/usr/bin/env python3
"""Three pinned probes for the missing closing-parenthesis diagnostic."""
from __future__ import annotations

import argparse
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
SOURCE = b"main:\n    print (((1\n"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "tools/fast/evidence/r15-2026-11-28.json")
    parser.add_argument("--samples", type=int, default=3)
    args = parser.parse_args()
    if args.samples < 3:
        parser.error("--samples must be at least 3")

    compiler = ROOT / "compilers/linux/compiler"
    cc_hash = sha256(compiler.read_bytes())
    source_hash = sha256(SOURCE)
    implementation_hash = sha256((ROOT / "tools/fast/native_core.sov").read_bytes())
    elapsed_ms = []
    observed = []
    with tempfile.TemporaryDirectory(prefix="sovren-r15-", dir="/tmp") as directory:
        temp = Path(directory)
        for index in range(args.samples):
            source = temp / f"probe-{index + 1}.sov"
            output = temp / f"probe-{index + 1}.elf"
            source.write_bytes(SOURCE)
            command = ["taskset", "-c", "0", str(compiler), str(source), "-o", str(output)]
            started = time.perf_counter_ns()
            result = subprocess.run(command, cwd=ROOT, capture_output=True, check=False)
            elapsed_ms.append((time.perf_counter_ns() - started) / 1_000_000)
            diagnostic = result.stderr.decode("utf-8", "replace").strip()
            expected = f"{source}:2:15: error: expected ')'"
            ok = result.returncode == 2 and not result.stdout and diagnostic == expected and not output.exists()
            observed.append({
                "sample": index + 1,
                "return_code": result.returncode,
                "diagnostic": diagnostic,
                "passed": ok,
                "elapsed_ms": elapsed_ms[-1],
            })
            if not ok:
                raise SystemExit(f"R15 probe failed: {observed[-1]!r}")

    report = {
        "item": "R15",
        "date": "2026-11-28",
        "result": "VERIFIED",
        "command": "taskset -c 0 python3 -B tools/fast/r15_diagnostic.py --output tools/fast/evidence/r15-2026-11-28.json --samples 3",
        "probe_command": "taskset -c 0 compilers/linux/compiler <source> -o <output>",
        "compiler_sha256": cc_hash,
        "source_sha256": source_hash,
        "implementation_source": "tools/fast/native_core.sov",
        "implementation_source_sha256": implementation_hash,
        "host": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "uname": list(os.uname()),
        },
        "cpu_pin": "taskset -c 0",
        "sample_count": len(elapsed_ms),
        "samples_ms": elapsed_ms,
        "median_ms": statistics.median(elapsed_ms),
        "fixture": SOURCE.decode("ascii"),
        "expected_diagnostic": "source:2:15: error: expected ')'",
        "samples": observed,
        "artifact_path": "tools/fast/evidence/r15-2026-11-28.json",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"R15 missing-close diagnostic {len(observed)}/{len(observed)}; median {report['median_ms']:.3f} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
