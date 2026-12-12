#!/usr/bin/env python3
"""DWARF v4 locals and statement stepping from current compiler locations."""
import argparse
import hashlib
import os
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from common import ROOT, pins, report
sys.path.insert(0, str(ROOT / "bin"))
from sov_debug import append_debug, parse_metadata

SOURCES = {
    "locals": """calculate value:
    first: value + 2
    second: first * 3
    print second
    return second
main:
    input: 5
    answer: calculate(input)
    print answer
    return 0
""",
    "branches": """walk limit:
    total: 0
    index: 0
    as long as index < limit
        if index % 2 is 0
            total: total + index
        if not
            total: total + 1
        index: index + 1
    print total
    return total
main:
    answer: walk(5)
    print answer
    return 0
""",
    "stack": """combine a b c d e f g:
    sum: a + b + c + d + e + f + g
    print sum
    return sum
main:
    answer: combine(1,2,3,4,5,6,7)
    print answer
    return 0
""",
    "integers": """main:
    maximum: u64(18446744073709551615)
    small: u8(255)
    negative: i8(0 - 3)
    print maximum is u64(18446744073709551615)
    print i64(small)
    print i64(negative)
    return 0
""",
    "float": """use f64
average value f64:
    number: value
    result: number / f64(2)
    print f64_to_i64(f64_to_bits(result))
    return 0
main:
    answer: average(f64(7))
    return 0
""",
}

def run(command):
    p = subprocess.run(list(map(str, command)), cwd=ROOT, capture_output=True, timeout=60)
    if p.returncode:
        raise RuntimeError((list(map(str, command)), p.returncode, p.stdout[-3000:], p.stderr[-3000:]))
    return p


def loads(data):
    offset = struct.unpack_from("<Q", data, 32)[0]
    size, count = struct.unpack_from("<HH", data, 54)
    return data[offset:offset + size * count]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--compiler", type=Path, default=ROOT / "compilers/linux/compiler")
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    before, rows = pins(), []
    with tempfile.TemporaryDirectory(prefix="sov-dwarf-") as td:
        directory = Path(td)
        for name, text in SOURCES.items():
            source, image = directory / (name + ".sov"), directory / name
            source.write_text(text)
            # GDB compares whole seconds; keep source older than images even
            # when a filesystem rounds the executable timestamp down.
            source_ns = source.stat().st_mtime_ns - 2_000_000_000
            os.utime(source, ns=(source_ns, source_ns))
            if name == "locals":
                default, symbolic = directory / "default", directory / "symbolic"
                run([args.compiler, source, "-o", default])
                legacy = run([args.compiler, source, "-o", symbolic, "--debug-symbols"]).stdout
                assert legacy.startswith(b"SOVDBG1\n")
                parse_metadata(legacy)
                assert default.read_bytes() == symbolic.read_bytes()
                append_debug(symbolic, source, legacy, ROOT)
                assert run([symbolic]).stdout == b"21\n21\n"
            metadata = run([args.compiler, source, "-o", image, "-g", "-j", "4"]).stdout
            csz, symbols, statements, variables = parse_metadata(metadata)
            original = image.read_bytes()
            append_debug(image, source, metadata, ROOT)
            decorated = image.read_bytes()
            assert loads(original) == loads(decorated), "debug sections changed program headers"
            assert original[64:] == decorated[64:len(original)], "debug sections changed load bytes"
            expected = {"locals": b"21\n21\n", "branches": b"8\n8\n", "stack": b"28\n28\n", "float": b"3\n", "integers": b"1\n255\n-3\n"}[name]
            executed = run([image])
            assert executed.stdout == expected and not executed.stderr, (name, executed.stdout, executed.stderr)
            decoded = run(["readelf", "--debug-dump=info,decodedline,loc", image])
            assert b"Version:       4" in decoded.stdout and b"DW_OP_fbreg" in decoded.stdout
            assert not decoded.stderr, decoded.stderr
            line = {"locals": 3, "branches": 6, "stack": 3, "float": 5, "integers": 5}[name]
            commands = ["set pagination off", "set disable-randomization off", f"break {source}:{line}", "run", "info args", "info locals"]
            if name == "locals":
                commands += ["print first", "next", "print second", "next", "bt", "continue"]
                required = ["value = 5", "first = 7", "$1 = 7", "$2 = 21", "4\t    print second", "5\t    return second", "second = <optimized out>", "in main"]
            elif name == "branches":
                commands += ["print index", "print total", "next", "continue", "print index", "print total", "next", "print total"]
                required = ["$1 = 0", "$2 = 0", "$3 = 2", "$4 = 1", "$5 = 3"]
            elif name == "stack":
                commands += ["print g", "print sum", "bt", "continue"]
                required = ["a = 1", "g = 7", "sum = 28", "$1 = 7", "$2 = 28", "in main"]
            elif name == "integers":
                commands += ["print maximum", "print small", "print negative", "continue"]
                required = ["maximum = 18446744073709551615", "small = 255", "negative = -3", "$1 = 18446744073709551615", "$2 = 255", "$3 = -3"]
            else:
                commands += ["print number", "print result", "next", "continue"]
                required = ["number = 7", "result = 3.5", "$1 = 7", "$2 = 3.5"]
            command = ["gdb", "-q", "-nx", "--batch", image]
            for item in commands:
                command += ["-ex", item]
            debugger = run(command)
            transcript = debugger.stdout.decode(errors="replace")
            assert not debugger.stderr, debugger.stderr
            assert all(token in transcript for token in required), (name, required, transcript)
            rows.append(dict(name=name, passed=True, code_bytes=csz,
                program_headers_preserved=True, allocated_bytes_preserved=True,
                statement_records=sum(map(len, statements.values())),
                local_records=sum(map(len, variables.values())),
                compiler_sha256=hashlib.sha256(args.compiler.read_bytes()).hexdigest(),
                metadata_sha256=hashlib.sha256(metadata).hexdigest(),
                stdout=executed.stdout.decode(), debugger=transcript,
                dwarf_version=4, debug_mode="serial parser emission with stack homes"))
            print("ok DWARF", name, "locals, locations, relaxed statement stepping", flush=True)
    return report("debug-dwarf-v4", rows, args.output, before)

if __name__ == "__main__":
    raise SystemExit(main())
