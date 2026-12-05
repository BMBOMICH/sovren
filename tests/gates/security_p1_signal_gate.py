#!/usr/bin/env python3
"""Exercise the compiler's private-program fatal-signal cleanup path."""
from __future__ import annotations

import os
import re
import signal
import subprocess
import tempfile
import time
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEED_COMPILER = ROOT / "compilers/linux/compiler"
COMPILER_SOURCE = ROOT / "compilers/linux/compiler.sov"
SIGNALS = (signal.SIGSEGV, signal.SIGABRT, signal.SIGTERM, signal.SIGINT)
SOURCE = """main:
    private
    ts: _sov_alloc(16)
    poke_i64(ts, 0, 30)
    poke_i64(ts, 8, 0)
    syscall(35, ts, 0, 0, 0, 0, 0)
    return 0
"""


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="sovren-p1-", dir="/tmp") as td:
        source = Path(td) / "fatal.sov"
        compiler = Path(td) / "compiler"
        binary = Path(td) / "fatal"
        source.write_text(SOURCE, encoding="utf-8")
        compiler_build = subprocess.run(
            [str(SEED_COMPILER), str(COMPILER_SOURCE), "-o", str(compiler)],
            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60,
        )
        if compiler_build.returncode:
            raise SystemExit(
                "compiler rebuild failed: "
                + compiler_build.stderr.decode(errors="replace")
            )
        os.chmod(compiler, 0o700)
        built = subprocess.run(
            [str(compiler), str(source), "-o", str(binary)], cwd=ROOT,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30,
        )
        if built.returncode:
            raise SystemExit(f"compile failed: {built.stderr.decode(errors='replace')}")
        os.chmod(binary, 0o700)
        image = binary.read_bytes()
        compiler_text = COMPILER_SOURCE.read_text(encoding="utf-8")
        stack_wipe = compiler_text.split("emit_stack_wipe:\n", 1)[1].split(
            "emit_canary_seed:\n", 1
        )[0]
        if 'calln("_sov_heap_wipe")' not in stack_wipe:
            raise SystemExit("fatal cleanup is not wired to heap wiping")
        runtime_text = (ROOT / "tools/fast/rt.sov").read_text(encoding="utf-8")
        heap_wipe = runtime_text.split("_sov_heap_wipe:\n", 1)[1].split("_sov_alloc:", 1)[0]
        if "_sov_bzero" not in heap_wipe:
            raise SystemExit("fatal cleanup does not clear runtime heap extents")
        expected_gp = bytes.fromhex(
            "31c0 31c9 31d2 31db 31ed 31f6 31ff "
            "4531c0 4531c9 4531d2 4531db 4531e4 4531ed 4531f6 4531ff"
        )
        expected_xmm = b"".join(
            (b"\x66\x45" if reg > 7 else b"\x66")
            + b"\x0f\xef"
            + bytes((0xC0 + (reg % 8) * 9,))
            for reg in range(16)
        )
        avx_guard = re.compile(
            rb"\xb8\x01\x00\x00\x00\x0f\xa2"
            rb"\x81\xe1\x00\x00\x00\x18\x81\xf9\x00\x00\x00\x18"
            rb"\x0f\x85....\x31\xc9\x0f\x01\xd0\x83\xe0\x06"
            rb"\x83\xf8\x06\x0f\x85....\xc5\xfc\x77",
            re.DOTALL,
        )
        if (
            expected_gp not in image
            or expected_xmm not in image
            or b"\xfc\xf3\x48\xab" not in image
            or not avx_guard.search(image)
        ):
            raise SystemExit("fatal handler lacks memory or register erasure")
        for sig in SIGNALS:
            child = subprocess.Popen(
                [str(binary)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            )
            time.sleep(0.15)
            if child.poll() is not None:
                raise SystemExit(f"fixture exited before signal {sig}: {child.returncode}")
            os.kill(child.pid, sig)
            out, err = child.communicate(timeout=5)
            expected = 100 + sig
            if child.returncode != expected:
                raise SystemExit(
                    f"signal {sig}: exit {child.returncode}, expected {expected}; "
                    f"stdout={out!r}, stderr={err!r}"
                )
            if out != b"crash\n":
                raise SystemExit(f"signal {sig}: cleanup marker missing: {out!r}")
        compiler_sha = hashlib.sha256(compiler.read_bytes()).hexdigest()
        print(f"rebuilt_compiler_sha256={compiler_sha}")
        print("SIGSEGV/SIGABRT/SIGTERM/SIGINT cleanup path passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
