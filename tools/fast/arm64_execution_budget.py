#!/usr/bin/env python3
"""Compare ARM64 program execution before and after the T6 backend changes."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import struct
import subprocess
import tempfile
import time
from fixture_source import unsafe_tasks

ROOT = Path(__file__).resolve().parents[2]
ROUNDS = 3
TIMEOUT = 120


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def command(args, *, timeout=TIMEOUT):
    return subprocess.run(list(map(str, args)), cwd=ROOT, capture_output=True,
                          timeout=timeout, check=False)


def text_words(image: bytes) -> list[int]:
    phoff = struct.unpack_from("<Q", image, 32)[0]
    phentsize = struct.unpack_from("<H", image, 54)[0]
    phnum = struct.unpack_from("<H", image, 56)[0]
    for i in range(phnum):
        typ, flags, off, _, _, size, _, _ = struct.unpack_from("<IIQQQQQQ", image, phoff + i * phentsize)
        if typ == 1 and flags & 1:
            code = image[off:off + size]
            return list(struct.unpack("<" + "I" * (len(code) // 4), code[:len(code) // 4 * 4]))
    raise AssertionError("ELF has no executable PT_LOAD segment")


def callee_pairs(image: bytes) -> dict[str, int]:
    saved = restored = 0
    for word in text_words(image):
        op = word & 0xFFC00000
        rt, rn, rt2 = word & 31, (word >> 5) & 31, (word >> 10) & 31
        if rn == 31 and 19 <= rt <= 28 and 19 <= rt2 <= 28:
            if op == 0xA9000000:
                saved += 1
            elif op == 0xA9400000:
                restored += 1
    return {"stp_pairs": saved, "ldp_pairs": restored}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--baseline-compiler", required=True, type=Path)
    ap.add_argument("--candidate-compiler", type=Path, default=Path("compilers/linux/arm64/compiler.arm64"))
    ap.add_argument("--iterations", type=int, default=3000)
    ap.add_argument("--bytes", type=int, default=1048576)
    ap.add_argument("--copy-rounds", type=int, default=32)
    ap.add_argument("--require-native", action="store_true")
    ap.add_argument("--output", type=Path)
    args = ap.parse_args()
    assert args.iterations > 0 and args.bytes > 0 and args.copy_rounds > 0
    host_arch = platform.machine().lower()
    native = host_arch in ("aarch64", "arm64")
    if args.require_native:
        assert native, "native ARM64 execution gate must run on ARM64 hardware"
    runner = [] if native else ["qemu-aarch64"]
    affinity = sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else []
    assert 0 in affinity, ("pin this gate with taskset -c 0", affinity)
    baseline = args.baseline_compiler.resolve()
    candidate = (ROOT / args.candidate_compiler).resolve()
    for compiler in (baseline, candidate):
        assert compiler.read_bytes()[18:20] == b"\xb7\x00", (compiler, "not an AArch64 ELF")
    names = ["v" + str(i) for i in range(13)]
    pressure = ["opaque x:", "    if x < 0", "        print x", "    return x", "main:"]
    pressure.extend(f"    {name}: {i + 1}" for i, name in enumerate(names))
    pressure.extend(["    step: 0", f"    as long as step < {args.iterations}"])
    pressure.extend(f"        {name}: opaque({name} + 1)" for name in names)
    pressure.extend(["        step: step + 1"])
    pressure.extend("    print " + name for name in names)
    pressure_source = "\n".join(pressure) + "\n"
    memory_source = f"""main:
    n: {args.bytes}
    src: _sov_alloc(n)
    dst: _sov_alloc(n)
    _sov_mem_set(src,90,n)
    step: 0
    as long as step < {args.copy_rounds}
        _sov_mem_copy(dst,src,n)
        step: step + 1
    print peek_byte(dst,0)
    print peek_byte(dst,n - 1)
"""
    sources = {"call-pressure": pressure_source, "neon-copy-set": memory_source}
    report = {
        "schema": 1, "item": "T6", "date": "2026-11-28",
        "host_architecture": host_arch, "runner": "native ARM64" if native else "qemu-aarch64 user mode",
        "native_verified": native, "cpu_affinity": affinity, "rounds": ROUNDS,
        "baseline_compiler_sha256": sha(baseline.read_bytes()),
        "candidate_compiler_sha256": sha(candidate.read_bytes()),
        "iterations": args.iterations, "memory_bytes": args.bytes,
        "copy_rounds": args.copy_rounds, "fixtures": {}, "passed": False,
    }
    with tempfile.TemporaryDirectory(prefix="sov-t6-", dir="/tmp") as td:
        tmp = Path(td)
        images = {}
        for label, compiler in (("baseline", baseline), ("candidate", candidate)):
            images[label] = {}
            for name, source in sources.items():
                src, out = tmp / (name + ".sov"), tmp / (label + "-" + name)
                src.write_text(unsafe_tasks(source))
                p = command([*runner, compiler, src, "-o", out])
                assert p.returncode == 0, (label, name, p.returncode, p.stderr[-1000:])
                data = out.read_bytes()
                assert data[18:20] == b"\xb7\x00", (label, name, "not an AArch64 output")
                images[label][name] = out
        samples = {label: {name: [] for name in sources} for label in ("baseline", "candidate")}
        results = {label: {name: None for name in sources} for label in ("baseline", "candidate")}
        for label in ("baseline", "candidate"):
            for name, image in images[label].items():
                p = command([*runner, image])
                assert p.returncode == 0 and not p.stderr, (label, name, p.returncode, p.stderr[-1000:])
                results[label][name] = sha(p.stdout)
        for _ in range(ROUNDS):
            for label in ("baseline", "candidate"):
                for name, image in images[label].items():
                    start = time.perf_counter_ns()
                    p = command([*runner, image])
                    elapsed = (time.perf_counter_ns() - start) / 1_000_000
                    assert p.returncode == 0 and not p.stderr, (label, name, p.returncode, p.stderr[-1000:])
                    assert sha(p.stdout) == results[label][name], (label, name, "nondeterministic output")
                    samples[label][name].append(elapsed)
        for name in sources:
            assert results["baseline"][name] == results["candidate"][name], (name, results)
            medians = {label: statistics.median(samples[label][name]) for label in samples}
            record = {
                "source_sha256": sha(sources[name].encode()),
                "stdout_sha256": results["candidate"][name],
                "baseline_image_sha256": sha(images["baseline"][name].read_bytes()),
                "candidate_image_sha256": sha(images["candidate"][name].read_bytes()),
                "baseline_samples_ms": samples["baseline"][name],
                "candidate_samples_ms": samples["candidate"][name],
                "baseline_median_ms": medians["baseline"],
                "candidate_median_ms": medians["candidate"],
                "speedup": medians["baseline"] / medians["candidate"],
                "same_output": True,
                "passed": True,
            }
            if name == "call-pressure":
                record["candidate_callee_save_pairs"] = callee_pairs(images["candidate"][name].read_bytes())
            report["fixtures"][name] = record
        report["passed"] = all(row["passed"] for row in report["fixtures"].values())
    if args.output:
        out = args.output if args.output.is_absolute() else ROOT / args.output
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2), flush=True)
    assert report["passed"]


if __name__ == "__main__":
    main()
