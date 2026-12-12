#!/usr/bin/env python3
"""Reproduce and exercise the standalone ARM64 compiler in a Linux guest."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from arm64_guest import run_guest
from security_arm64 import inspect
from security_arm64_startup import clean, MAIN_STDOUT, record

ROOT = Path(__file__).resolve().parents[2]
CORE_PATH = ROOT / "compilers/linux/arm64/compiler.arm64"
EMITTER = "tools/fast/native_core_arm64.sov"
RT = "tools/fast/rt_arm64.sov"
LIB = "library/sys.sov"
FIXTURE = "tools/verification/fixtures/security/arm64_startup_failure.sov"

def digest(data):
    return hashlib.sha256(data).hexdigest()

def build(seed: Path, kernel: Path, out: Path):
    out.mkdir(parents=True, exist_ok=False)
    watched = [ROOT / name for name in (EMITTER, RT, LIB, FIXTURE)] + [seed]
    pins = {str(path): digest(path.read_bytes()) for path in watched}
    report = dict(schema=2, compiler_size_cap=False, source_inputs=pins, passed=False,
                  scope="Complete standalone compiler; full-system QEMU Linux AArch64; no native-hardware claim")
    try:
        bare = out / "bare.sov"
        bare.write_text("main:\n    return 42\n")
        inputs = {name: ROOT / name for name in (EMITTER, RT, LIB, FIXTURE)}
        inputs.update(seed=seed, **{"bare.sov": bare})
        generations = ["compiler1", "compiler2", "compiler3"]
        commands = [["/job/" + previous, EMITTER, "-o", name, "--unsafe", "--allow-fs"]
                    for previous, name in zip(["seed", *generations], generations)]
        commands.extend((["/job/compiler3", FIXTURE, "-o", "fixture"], ["/job/fixture"],
                         ["/job/compiler3", "bare.sov", "-o", "bare"], ["/job/bare"]))
        rows, blobs = run_guest(kernel=kernel, inputs=inputs, commands=commands,
                               exports=[*generations, "fixture", "bare"],
                               evidence=out / "guest", command_timeout=30)
        names = [*generations, "build-fixture", "run-fixture", "build-bare", "run-bare"]
        report["steps"] = [record(out, name, command, row)
                           for name, command, row in zip(names, commands, rows)]
        images = []
        for name, blob in zip([*generations, "fixture", "bare"], blobs):
            if blob is None:
                images.append(dict(path=name, present=False))
                continue
            path = out / name
            path.write_bytes(blob)
            path.chmod(0o755)
            images.append(dict(path=name, present=True, bytes=len(blob), sha256=digest(blob), hardening=inspect(path)))
        report["images"] = images
        report["fixed_point"] = all(map(clean, rows[:3])) and all(blobs[:3]) and blobs[0] == blobs[1] == blobs[2]
        report["raw_equal_shipped"] = report["fixed_point"] and blobs[0] == seed.read_bytes()
        if report["fixed_point"]:
            (out / "compiler.arm64").write_bytes(blobs[2])
            (out / "compiler.arm64").chmod(0o755)
        report["standalone_dispatch_confirmed"] = clean(rows[3]) and clean(rows[4], MAIN_STDOUT) and bool(blobs[3])
        report["bare_startup_ok"] = clean(rows[5]) and rows[6] == dict(status="exit", rc=42, stdout=b"", stderr=b"") and bool(blobs[4])
        report["input_drift"] = any(digest(Path(path).read_bytes()) != value for path, value in pins.items())
        report["passed"] = bool(report["raw_equal_shipped"] and report["standalone_dispatch_confirmed"] and report["bare_startup_ok"] and not report["input_drift"])
        return report
    except (OSError, ValueError, AssertionError, subprocess.SubprocessError) as error:
        report["error"] = repr(error)
        return report
    finally:
        (out / "result.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=Path, default=CORE_PATH)
    parser.add_argument("--kernel", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    result = build(args.seed.resolve(strict=True), args.kernel.resolve(strict=True), args.evidence.resolve())
    print(json.dumps({key: value for key, value in result.items() if key in ("passed", "fixed_point", "raw_equal_shipped", "standalone_dispatch_confirmed", "bare_startup_ok", "error")}, sort_keys=True))
    return 0 if result["passed"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
