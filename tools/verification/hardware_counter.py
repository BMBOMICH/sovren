#!/usr/bin/env python3
"""Counter values must remain volatile and survive IR lowering and user calls."""
import argparse
from pathlib import Path
import tempfile
from common import ROOT, constrain, pins, report, run, sha
from case_batch import arguments,run_batch,native_arm64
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
    arguments(p)
    a = p.parse_args(); constrain(); before = pins(); rows = []
    artifacts=a.artifacts or a.output.with_suffix('.artifacts')
    for lane,path in (('x86','compilers/linux/compiler'),('arm64','compilers/linux/arm64/compiler.arm64')):
        captured=run_batch(compiler=ROOT/path,cases=[dict(name='volatile-counter',source=SOURCE)],
                           lane=lane,evidence=artifacts/lane,kernel=a.arm64_kernel)[0]
        build,execution=captured['build'],captured['execute']
        passed=bool(execution and (execution['rc'],execution['stdout'],execution['stderr']) ==
                    (0,'1\n1\n49995001\n',''))
        rows.append(dict(name=lane,passed=passed,build=build,execute=execution,
                         execution_scope='Linux ARM64 guest under QEMU TCG' if lane=='arm64' and not native_arm64() else 'Native Linux '+lane))
    return report("hardware-counter", rows, a.output, before, source_sha256=sha(SOURCE.encode()),artifacts=str(artifacts),
                  scope="volatile result correctness; QEMU counter readings are not native ARM performance")
if __name__ == "__main__":
    raise SystemExit(main())
