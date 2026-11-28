#!/usr/bin/env python3
"""Record all three ARM64 emulator measurements, retaining every failure."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
CIPHERS = ("aes", "chacha20", "poly1305", "sha256", "x25519", "ed25519", "control")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cpu", type=int, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    os.sched_setaffinity(0, {a.cpu})
    document = dict(item="C5", date="2026-11-28",
        measured_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        base_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip(),
        cpu_pin=a.cpu, checkout=str(ROOT), runs=[],
        compiler_sha256=hashlib.sha256((ROOT / "compilers/linux/arm64/compiler.arm64").read_bytes()).hexdigest(),
        scope="Six emitted ARM64 operations under qemu-aarch64; native results are recorded separately from CI.",
        qemu_timer_note="CNTVCT_EL0 produced nonmonotonic readings under QEMU on this WSL host. Emulator measurements therefore use CLOCK_MONOTONIC nanoseconds. Native CI uses CNTVCT_EL0 timer ticks, which are not core cycles.")
    a.output.parent.mkdir(parents=True, exist_ok=True)
    for sample in range(1, 4):
        rows = []
        for cipher in CIPHERS:
            with tempfile.TemporaryDirectory(prefix="sovren-c5-", dir="/tmp") as scratch:
                output = Path(scratch) / "result.json"
                command = [sys.executable, "-B", "tests/gates/arm64_leakage_gate.py", "--cipher", cipher,
                           "--batches", "1" if cipher == "control" else "4",
                           "--samples", "512", "--cpu", str(a.cpu), "--output", str(output)]
                print(f"RUN {sample}/3 {cipher}", flush=True)
                result = subprocess.run(command, cwd=ROOT, capture_output=True,
                    env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), timeout=180)
                payload = json.loads(output.read_bytes()) if output.exists() else dict(passed=False)
                row = dict(cipher=cipher, rc=result.returncode, passed=result.returncode == 0 and payload["passed"],
                           evidence=payload, stderr=result.stderr.decode(errors="replace"))
                rows.append(row)
                print("PASS" if row["passed"] else "FAIL " + row["stderr"][-1000:], flush=True)
        document["runs"].append(dict(sample=sample, gates=rows, passed=sum(r["passed"] for r in rows), total=7))
        document["pass_all"] = all(r["passed"] == 7 for r in document["runs"])
        document["complete"] = len(document["runs"]) == 3
        a.output.write_text(json.dumps(document, indent=2) + "\n")
    return 0 if document["pass_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
