#!/usr/bin/env python3
"""Counter values must remain volatile and survive IR lowering and user calls."""
import argparse
from pathlib import Path
import tempfile
from common import ROOT, constrain, pins, report, run, sha
SOURCE = """counter:
    return hw_cycles()
main:
    a: counter()
    i: 0
    v: 1
    as long as i < 10000
        v: wrap_add(v, i)
        i: i + 1
    b: counter()
    print a > 0
    print b > a
    print v
    return 0
"""
def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args(); constrain(); before = pins(); rows = []
    with tempfile.TemporaryDirectory(prefix="sov-counter-") as td:
        d = Path(td); source = d / "counter.sov"; source.write_text(SOURCE)
        for lane, path, runner in (
                ("x86", "compilers/linux/compiler", []),
                ("arm64", "compilers/linux/arm64/compiler.arm64", ["qemu-aarch64"])):
            image = d / lane
            build = run([*runner, ROOT / path, source, "-o", image])
            execution = run([*runner, image]) if build["rc"] == 0 and image.is_file() else None
            passed = bool(execution and (execution["rc"], execution["stdout"], execution["stderr"])
                          == (0, "1\n1\n49995001\n", ""))
            rows.append(dict(name=lane, passed=passed, build=build, execute=execution, runner=runner))
    return report("hardware-counter", rows, a.output, before, source_sha256=sha(SOURCE.encode()),
                  scope="volatile result correctness; QEMU counter readings are not native ARM performance")
if __name__ == "__main__":
    raise SystemExit(main())
