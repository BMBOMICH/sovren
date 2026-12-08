#!/usr/bin/env python3
"""Compare constant and variable i64 shifts with independent signed oracles."""
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MASK = (1 << 64) - 1
COUNTS = (0, 1, 31, 32, 63)
VALUES = (-1, -(1 << 63), -(1 << 63) + 1, 0, 1, (1 << 63) - 1)


def signed(value):
    value &= MASK
    return value - (1 << 64) if value >> 63 else value


def literal(value):
    if value == -(1 << 63):
        return "(0 - 9223372036854775807 - 1)"
    return f"(0 - {abs(value)})" if value < 0 else str(value)


def main():
    source, expected = [], []
    operations = {
        "bshl": lambda value, count: signed(value << (count & 63)),
        "arithmetic": lambda value, count: signed(value >> (count & 63)),
        "bshr": lambda value, count: signed((value & MASK) >> (count & 63)),
    }
    for op in operations:
        expression = "value >> count" if op == "arithmetic" else f"{op}(value,count)"
        source.append(f"dynamic_{op} value count:\n    return {expression}\n")
        for index, count in enumerate(COUNTS):
            expression = f"value >> {count}" if op == "arithmetic" else f"{op}(value,{count})"
            source.append(f"constant_{op}_{index} value:\n    return {expression}\n")
    source.append("main argc argv:\n    seed: argc - 1\n")
    for op, oracle in operations.items():
        for index, count in enumerate(COUNTS):
            for value in VALUES:
                # argc prevents compile-time folding of the shifted input.
                expression = f"wrap_add(seed,{literal(value)})"
                source.append(f"    print constant_{op}_{index}({expression})\n")
                source.append(f"    print dynamic_{op}({expression},{literal(count)})\n")
                expected.extend([oracle(value, count)] * 2)
    source.append("    return 0\n")
    with tempfile.TemporaryDirectory(prefix="sov-shifts-") as directory:
        scratch = Path(directory)
        fixture, image = scratch / "shifts.sov", scratch / "shifts"
        fixture.write_text("".join(source))
        build = subprocess.run([ROOT / "compilers/linux/compiler", fixture, "-o", image],
                               cwd=ROOT, capture_output=True, timeout=15)
        assert build.returncode == 0, (build.returncode, build.stderr)
        execution = subprocess.run([image], capture_output=True, timeout=5)
        assert execution.returncode == 0, (execution.returncode, execution.stderr)
        actual = [int(value) for value in execution.stdout.split()]
        assert actual == expected, next(((i, got, want) for i, (got, want) in
                                         enumerate(zip(actual, expected)) if got != want),
                                        (len(actual), len(expected)))
        data = image.read_bytes()
        for digit, name in ((0xE0, "bshl"), (0xF8, "bsar"), (0xE8, "bshr")):
            # REX.W and the ModRM opcode extension identify the operation;
            # register allocation can choose any of the sixteen registers.
            assert any(0x48 <= data[i] <= 0x4f and data[i + 1] == 0xc1
                       and data[i + 2] & 0xf8 == digit and data[i + 3] == 63
                       for i in range(len(data) - 3)), (name, "imm8 form missing")
    print(f"PASS {len(expected)} constant/variable signed shift answers; op 21 emits SHR")


if __name__ == "__main__":
    main()
