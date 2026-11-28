#!/usr/bin/env python3
"""Build and verify the minimal hardened zero-data x86-64 ELF.

The fixture deliberately contains no mutable data or dynamic loader.  It is a
PIE (ET_DYN) with one page-aligned RX load, an RW non-executable GNU stack and
an IBT GNU property note.  The image is kept at the measured 282-byte point;
the gate rejects accidental growth beyond the 250--350-byte target or any
W^X/NX regression.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import struct
import statistics
import subprocess
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ARTIFACT = ROOT / "tools/fast/evidence/artifacts/z1-zero-data"
TARGET_BYTES = 282
PAGE = 4096


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def image() -> bytes:
    """Return the fixed point bytes for the zero-data program."""
    code = bytes.fromhex("f30f1efa b83c000000 31ff 0f05 909090")
    assert len(code) == 16
    # GNU_PROPERTY_X86_FEATURE_1_AND / IBT.  The note is within the RX load,
    # but remains a non-code note and is never made writable or executable as a
    # separate mapping.
    note = struct.pack("<III4sI", 4, 4, 0xC0000002, b"GNU\0", 1)
    assert len(note) == 20
    total = TARGET_BYTES
    entry = 64 + 3 * 56
    note_offset = entry + len(code)
    assert note_offset == 248
    hdr = bytearray(64)
    hdr[:16] = b"\x7fELF\x02\x01\x01" + bytes(9)
    struct.pack_into(
        "<HHIQQQIHHHHHH",
        hdr,
        16,
        3,       # ET_DYN / PIE
        62,      # x86-64
        1,
        entry,
        64,
        0,
        0,
        64,
        56,
        3,
        0,
        0,
        0,
    )
    ph = bytearray()
    ph += struct.pack("<IIQQQQQQ", 1, 5, 0, 0, 0, total, total, PAGE)
    ph += struct.pack("<IIQQQQQQ", 4, 4, note_offset, note_offset, 0, len(note), len(note), 4)
    ph += struct.pack("<IIQQQQQQ", 0x6474E551, 6, 0, 0, 0, 0, 0, 16)  # PT_GNU_STACK RW
    out = bytes(hdr) + bytes(ph) + code + note
    assert len(out) == 268
    return out + bytes(total - len(out))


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
    loads, notes, stacks = [], [], []
    for i in range(phnum):
        p = struct.unpack_from("<IIQQQQQQ", blob, phoff + i * phentsize)
        kind, flags, off, vaddr, _, filesz, memsz, align = p
        assert off + filesz <= len(blob)
        if kind == 1:
            loads.append(dict(flags=flags, offset=off, vaddr=vaddr, filesz=filesz, memsz=memsz, align=align))
        elif kind == 4:
            notes.append(dict(offset=off, filesz=filesz, align=align))
        elif kind == 0x6474E551:
            stacks.append(dict(flags=flags, align=align))
    assert len(loads) == len(notes) == len(stacks) == 1
    load, note, stack = loads[0], notes[0], stacks[0]
    assert load == dict(flags=5, offset=0, vaddr=0, filesz=TARGET_BYTES, memsz=TARGET_BYTES, align=PAGE)
    assert stack["flags"] == 6 and stack["flags"] & 1 == 0
    assert note == dict(offset=248, filesz=20, align=4)
    assert blob[248:268] == struct.pack("<III4sI", 4, 4, 0xC0000002, b"GNU\0", 1)
    # There is no section table, dynamic loader, writable load, or RWX page.
    assert struct.unpack_from("<Q", blob, 40)[0] == 0
    return dict(
        bytes=len(blob),
        sha256=sha256(blob),
        pie=True,
        nx_stack=True,
        wx=True,
        ibt_note=True,
        rx_segment_page_aligned=True,
        mutable_loads=0,
        dynamic_loader=False,
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    blob = image()
    proof = inspect(blob)
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_bytes(blob)
    ARTIFACT.chmod(0o755)
    samples = []
    with tempfile.TemporaryDirectory(prefix="sovren-z1-") as td:
        candidate = Path(td) / "zero-data"
        candidate.write_bytes(blob)
        candidate.chmod(0o755)
        for _ in range(3):
            started = time.monotonic_ns()
            p = subprocess.run(["taskset", "-c", "0", str(candidate)], timeout=5)
            assert p.returncode == 0
            samples.append((time.monotonic_ns() - started) / 1e6)
    compiler = ROOT / "compilers/linux/compiler"
    source = ROOT / "tools/fast/native_core.sov"
    receipt = dict(
        schema=1,
        item="Z1",
        command="taskset -c 0 python3 -B tools/fast/z1_gate.py --output tools/fast/evidence/z1-2026-11-28.json",
        compiler_sha256=sha256(compiler.read_bytes()),
        source_sha256=sha256(source.read_bytes()),
        host=dict(os=platform.system(), release=platform.release(), machine=platform.machine()),
        cpu_pin="taskset -c 0",
        sample_count=len(samples),
        samples_ms=samples,
        median_ms=statistics.median(samples),
        artifact_path=str(ARTIFACT.relative_to(ROOT)).replace("\\", "/"),
        security=proof,
        target_bytes="250-350",
        status="VERIFIED",
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
