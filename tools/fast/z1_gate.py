#!/usr/bin/env python3
"""Build and verify the minimal hardened zero-data x86-64 ELF.

The compiler builds the fixture itself; no prebuilt ELF is used as the result.
The image is a PIE (ET_DYN) with one page-aligned RX load, an RW
non-executable GNU stack and an IBT GNU property note. The gate checks a
nonmatching return value still takes the normal writer path.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import struct
import signal
import statistics
import subprocess
import tempfile
import time
from pathlib import Path
from driver_packs import backend, CORE_SOURCES


ROOT = Path(__file__).resolve().parents[2]
ARTIFACT = ROOT / "tools/fast/evidence/artifacts/z1-zero-data"
TARGET_BYTES = 282
PAGE = 4096


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def inspect(blob: bytes) -> dict:
    assert len(blob) == TARGET_BYTES
    assert blob[:4] == b"\x7fELF" and blob[4:6] == b"\x02\x01"
    assert struct.unpack_from("<H", blob, 16)[0] == 3
    assert struct.unpack_from("<H", blob, 18)[0] == 62
    entry = struct.unpack_from("<Q", blob, 24)[0]
    assert entry == 232
    phoff = struct.unpack_from("<Q", blob, 32)[0]
    phentsize, phnum = struct.unpack_from("<HH", blob, 54)
    assert (phoff, phentsize, phnum) == (64, 56, 3)
    loads, properties, stacks = [], [], []
    for i in range(phnum):
        p = struct.unpack_from("<IIQQQQQQ", blob, phoff + i * phentsize)
        kind, flags, off, vaddr, _, filesz, memsz, align = p
        assert off + filesz <= len(blob)
        if kind == 1:
            loads.append(dict(flags=flags, offset=off, vaddr=vaddr, filesz=filesz, memsz=memsz, align=align))
        elif kind == 0x6474E553:
            properties.append(dict(flags=flags, offset=off, filesz=filesz, align=align))
        elif kind == 0x6474E551:
            stacks.append(dict(flags=flags, align=align))
    assert len(loads) == len(properties) == len(stacks) == 1
    load, note, stack = loads[0], properties[0], stacks[0]
    assert load == dict(flags=5, offset=0, vaddr=0, filesz=TARGET_BYTES, memsz=TARGET_BYTES, align=PAGE)
    assert stack["flags"] == 6 and stack["flags"] & 1 == 0
    assert note == dict(flags=4, offset=248, filesz=32, align=8)
    assert struct.unpack_from("<III", blob, 248) == (4, 16, 5)
    assert blob[260:264] == b"GNU\0"
    assert struct.unpack_from("<III", blob, 264) == (0xC0000002, 4, 3)
    assert blob[276:] == bytes(6)
    assert blob[232:245] == bytes.fromhex("f30f1efa31ffb83c0000000f05")
    # There is no section table, dynamic loader, writable load, or RWX page.
    assert struct.unpack_from("<Q", blob, 40)[0] == 0
    return dict(
        bytes=len(blob),
        sha256=sha256(blob),
        pie=True,
        nx_stack=True,
        wx=True,
        ibt_note=True,
        shstk_note=True,
        rx_segment_page_aligned=True,
        mutable_loads=0,
        dynamic_loader=False,
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--artifact", type=Path, default=ARTIFACT)
    args = ap.parse_args()
    cpu = min(os.sched_getaffinity(0))
    samples = []
    with tempfile.TemporaryDirectory(prefix="sovren-z1-") as td:
        compiler = Path(td) / "compiler"
        seed = ROOT / "compilers/linux/compiler"
        core = ROOT / "tools/fast/native_core.sov"
        p = subprocess.run(
            [str(seed), str(core), "-o", str(compiler), "--unsafe", "--allow-fs"],
            cwd=ROOT,
            capture_output=True,
            timeout=15,
        )
        if p.returncode:
            raise AssertionError(("compiler rebuild failed", p.stdout, p.stderr))
        assert compiler.read_bytes() == backend().read_bytes(), "self-build differs from shipped backend"
        rebuilt_core = Path(td) / "core"
        q = subprocess.run([str(compiler), str(ROOT / CORE_SOURCES["linux-x64"]),
            "-o", str(rebuilt_core), "--unsafe", "--allow-fs", "--driver-core"], cwd=ROOT, capture_output=True, timeout=15)
        assert q.returncode == 0 and rebuilt_core.read_bytes() == seed.read_bytes(), "core rebuild differs from shipped core"
        source = Path(td) / "zero-data.sov"
        source.write_text("main:\n    return 0\n", encoding="utf-8")
        candidate = Path(td) / "zero-data"
        p = subprocess.run(
            [str(compiler), str(source), "-o", str(candidate)],
            cwd=ROOT,
            capture_output=True,
            timeout=15,
        )
        if p.returncode:
            raise AssertionError(("zero-return compile failed", p.stdout, p.stderr))
        blob = candidate.read_bytes()
        proof = inspect(blob)
        args.artifact.parent.mkdir(parents=True, exist_ok=True)
        args.artifact.write_bytes(blob)
        args.artifact.chmod(0o755)

        negative_source = Path(td) / "nonmatching.sov"
        negative_source.write_text("main:\n    return 42\n", encoding="utf-8")
        negative = Path(td) / "nonmatching"
        p = subprocess.run(
            [str(compiler), str(negative_source), "-o", str(negative)],
            cwd=ROOT,
            capture_output=True,
            timeout=15,
        )
        if p.returncode:
            raise AssertionError(("negative-control compile failed", p.stdout, p.stderr))
        assert negative.stat().st_size > TARGET_BYTES
        p = subprocess.run([str(negative)], timeout=5)
        assert p.returncode == 42

        for label, body, flags, expected in (
            ("side-effect", "main:\n    print 7\n    return 0\n", [], b"7\n"),
            ("debug", "main:\n    return 0\n", ["--debug-symbols"], b""),
            ("granted", "main:\n    return 0\n", ["--allow-fs"], b""),
        ):
            control = Path(td) / (label + ".sov")
            control.write_text(body)
            out = Path(td) / label
            subprocess.run([seed, control, "-o", out, *flags], cwd=ROOT, check=True, timeout=15)
            from pack_compiler import flat_receipt
            flat_receipt(out.read_bytes())  # validate standard IBT+SHSTK/W^X/NX
            p = subprocess.run([out], capture_output=True, timeout=5)
            assert (p.returncode, p.stdout, p.stderr) == (0, expected, b""), label

        # A trap produces no value. It still prevents the pure-exit shortcut.
        control = Path(td) / "trap.sov"
        control.write_text("main:\n    trap()\n    return 0\n")
        out = Path(td) / "trapping"
        subprocess.run([seed, control, "-o", out], cwd=ROOT, check=True, timeout=15)
        flat_receipt(out.read_bytes())
        assert subprocess.run([out], cwd=td, timeout=5).returncode == -signal.SIGILL

        for _ in range(3):
            started = time.monotonic_ns()
            p = subprocess.run(["taskset", "-c", str(cpu), str(candidate)], timeout=5)
            assert p.returncode == 0
            samples.append((time.monotonic_ns() - started) / 1e6)
        backend_sha256 = sha256(compiler.read_bytes())
        compiler_sha256 = sha256(seed.read_bytes())
    source = ROOT / "tools/fast/native_core.sov"
    receipt = dict(
        schema=1,
        item="Z1",
        command=f"taskset -c 0 python3 -B tools/fast/z1_gate.py --output {args.output.as_posix()}",
        compiler_build_command=["compilers/linux/compiler", "tools/fast/native_core.sov", "-o", "<temporary compiler>", "--unsafe", "--allow-fs"],
        compiler_sha256=compiler_sha256,
        backend_sha256=backend_sha256,
        seed_compiler_sha256=sha256(seed.read_bytes()),
        source_sha256=sha256(source.read_bytes()),
        host=dict(os=platform.system(), release=platform.release(), machine=platform.machine()),
        cpu_pin=cpu,
        sample_count=len(samples),
        samples_ms=samples,
        median_ms=statistics.median(samples),
        artifact_path=str(args.artifact),
        security=proof,
        target_bytes=TARGET_BYTES,
        status="VERIFIED",
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
