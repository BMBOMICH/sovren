#!/usr/bin/env python3
"""Independently model OS entropy I/O against emitted, unchanged ELF images."""
import argparse
import json
from pathlib import Path
import shlex

from rand_bounds import ROOT, run, sha, simulate


BUFFER = """use rand
main:
    unsafe:
        data: _sov_alloc(15)
        poke_byte(data, 0, 171)
        poke_byte(data, 14, 205)
        print rand_bytes_into(data + 1, 13)
        i: 0
        as long as i < 15
            print peek_byte(data, i)
            i: i + 1
    return 0
"""


def call(expr):
    return f"use rand\nmain:\n    unsafe:\n        print {expr}\n    return 0\n"


DATA = bytes.fromhex("00112233445566778899aabbcc")
SUCCESS = b"".join(f"{x}\n".encode() for x in [13, 171, *DATA, 205])
ERROR = b"FATAL: getrandom failed\n"
CASES = (
    ("partial-with-interrupt", BUFFER, [(13, -4, b""), (13, 3, DATA[:3]), (10, -4, b""),
                                        (10, 10, DATA[3:])], [0, 0, 3, 3], 0, SUCCESS),
    ("partial-then-zero", BUFFER, [(13, 3, DATA[:3]), (10, 0, b"")], [0, 3], 1, ERROR),
    ("error", BUFFER, [(13, -38, b"")], [0], 1, ERROR),
    ("oversize", BUFFER, [(13, 14, b"")], [0], 1, ERROR),
    ("eight-interrupts", BUFFER, [(13, -4, b"")] * 8, [0]*8, 1, ERROR),
    ("nil-empty", call("rand_bytes_into(0, 0)"), [], [], 0, b"0\n"),
    ("nil-nonempty", call("rand_bytes_into(0, 1)"), [], [], 1, ERROR),
    ("negative-length", call("rand_bytes_into(0, 0 - 1)"), [], [], 1, ERROR),
    ("allocation-add-overflow", call("rand_bytes(9223372036854775807)"), [], [], 1, ERROR),
)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--lane", choices=("x64", "arm64"), required=True)
    p.add_argument("--compiler", required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    rows = []
    for name, source, steps, offsets, expect_rc, expected in CASES:
        out = args.output.resolve() / name
        out.mkdir()
        src = out / "probe.sov"
        src.write_text(source)
        candidate = out / "probe"
        compiled, _ = run([*shlex.split(args.compiler), src, "-o", candidate], out, "build")
        observed = None
        artifact = None
        raw = b""
        if compiled["rc"] == 0 and candidate.is_file():
            image = candidate.read_bytes()
            artifact = sha(image)
            raw, observed = simulate(image, args.lane, [], reads=steps)
            (out / "emulated.stdout").write_bytes(raw)
        expected_stdout = expected if expect_rc == 0 else b""
        expected_stderr = expected if expect_rc != 0 else b""
        passed = (observed is not None and observed["exit_status"] == expect_rc and not observed["failures"]
                  and observed["draws"] == len(steps) and observed["relative_addresses"] == offsets
                  and raw == expected_stdout and observed["stderr"].encode() == expected_stderr)
        rows.append({"name": name, "passed": passed, "compile": compiled, "observed": observed,
                     "simulated_syscall_replies": [[n, rc, chunk.hex()] for n, rc, chunk in steps],
                     "expected_stdout": expected_stdout.decode(), "expected_stderr": expected_stderr.decode(),
                     "expected_rc": expect_rc, "expected_offsets": offsets,
                     "source_sha256": sha(src.read_bytes()), "artifact_sha256": artifact,
                     "stdout_sha256": sha(raw)})
    result = {"lane": args.lane, "scope": "emitted instructions, injected entropy replies; no native target claim",
              "library_sha256": sha((ROOT / "library/core/rand.sov").read_bytes()), "rows": rows,
              "total": len(rows), "passed": sum(r["passed"] for r in rows),
              "pass_all": all(r["passed"] for r in rows)}
    (args.output / "receipt.json").write_text(json.dumps(result, indent=2) + "\n")
    print(f"{args.lane}: {result['passed']}/{len(rows)} entropy I/O cases")
    return 0 if result["pass_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
