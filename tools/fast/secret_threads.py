#!/usr/bin/env python3
"""Execute secret cleanup-stack isolation and retirement on both native ISAs."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
WORKER = """worker:
    secret a: array(u8,1)
    a[0]: u8(42)
    unsafe:
        p: syscall(MMAP,0,4096,3,34,0 - 1,0)
        syscall(ALT,0,p,0,0,0,0)
        good: peek_i64(p,16) >= 65536
        syscall(UNMAP,p,4096,0,0,0,0)
    return good
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, default=ROOT / "compilers/linux/compiler")
    parser.add_argument("--arm64", action="store_true")
    parser.add_argument("--compiler-runner", default="")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    worker = WORKER.replace("MMAP", "222" if args.arm64 else "9").replace(
        "UNMAP", "215" if args.arm64 else "11").replace("ALT", "132" if args.arm64 else "131")
    cases = [
        ("concurrent-parent-and-workers", worker + """main:
    secret parent_key: 42
    a: spawn(worker)
    b: spawn(worker)
    c: spawn(worker)
    d: spawn(worker)
    print join(a) + join(b) + join(c) + join(d)
""", b"4\n"),
        ("repeated-retirement", worker + """main:
    secret a: 42
    total: 0
    repeat 600:
        t: spawn(worker)
        total: total + join(t)
    print total
""", b"600\n"),
    ]
    rows = []
    with tempfile.TemporaryDirectory(prefix="sov-secret-threads-") as directory:
        tmp = Path(directory)
        for name, source, want in cases:
            path = tmp / (name + ".sov")
            image = tmp / name
            path.write_text(source)
            command = [*shlex.split(args.compiler_runner), args.compiler.resolve(), path, "-o", image]
            build = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=15)
            execute = subprocess.run([*(["qemu-aarch64"] if args.arm64 else []), image],
                                     cwd=ROOT, capture_output=True, timeout=15) if build.returncode == 0 else None
            passed = execute is not None and (execute.returncode, execute.stdout, execute.stderr) == (0, want, b"")
            rows.append(dict(name=name, source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                             command=list(map(str, command)), build_rc=build.returncode,
                             build_stderr=build.stderr.decode(), execute=None if execute is None else
                             dict(rc=execute.returncode, stdout=execute.stdout.decode(), stderr=execute.stderr.decode()),
                             passed=passed))
            print(name, "PASS" if passed else "FAIL", flush=True)
    report = dict(compiler_sha256=hashlib.sha256(args.compiler.read_bytes()).hexdigest(),
                  execution="ARM64 QEMU" if args.arm64 else "Linux x86-64 native",
                  cases=rows, pass_all=all(row["passed"] for row in rows))
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    return 0 if report["pass_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
