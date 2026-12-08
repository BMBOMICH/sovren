#!/usr/bin/env python3
"""Rebuild complete backend packs and installed cores in lockstep.

Each backend advances through a bounded self-hosted generation chain and installs only a byte-identical fixed point. The small host cores are then rebuilt against the refreshed pack hashes.

The ARM64 compiler must be an AArch64 ELF and can only be built by an AArch64
compiler running under qemu; feeding `native_core_arm64.sov` to the x86-64
compiler would silently install an x86-64 binary under the ARM64 name (that is
how a stale ARM64 driver disappears).  The header check here refuses that.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from driver_packs import backend, build as build_cores, INDEX, sha

ROOT = Path(__file__).resolve().parents[2]
QEMU = 'qemu-aarch64 '


def e_machine(path):
    try:
        with open(path, 'rb') as f:
            h = f.read(20)
    except OSError:
        return None
    if h[:4] != b'\x7fELF':
        return None
    # e_machine is a u16 at 18, little-endian for both of our targets
    return h[18] | (h[19] << 8)


def build(prefix, compiler, core, out, label):
    cmd = prefix + f'{compiler} {core} -o {out} --unsafe --allow-fs'
    r = subprocess.run(cmd, shell=True, cwd=ROOT, capture_output=True, timeout=120)
    if r.returncode != 0 or not Path(out).is_file():
        sys.stderr.write((r.stdout + r.stderr).decode(errors='replace')[-2000:])
        raise SystemExit(f'FAIL {label}')
    print(f'  {label:<10} {os.path.getsize(out):>9} B  {out}')


def chain(tag, core, shipped, want_machine, prefix):
    got = e_machine(shipped)
    if got != want_machine:
        raise SystemExit(f"FAIL {tag}: {shipped} is not the expected ELF machine "
                         f"(e_machine={got!r}, want {want_machine})")
    tmp = Path(tempfile.mkdtemp(prefix=f"sov-{tag}-"))
    try:
        current = Path(shipped)
        stable = None
        max_generations = 8
        for generation in range(1, max_generations + 1):
            out = tmp / f"gen{generation}"
            build(prefix, current, core, out, f"{tag} gen{generation}")
            machine = e_machine(out)
            if machine != want_machine:
                raise SystemExit(f"FAIL {tag}: gen{generation} has e_machine={machine!r}")
            if out.read_bytes() == current.read_bytes():
                stable = out
                print(f"  {tag:<10} reached a byte-identical fixed point at generation {generation}")
                break
            current = out
        if stable is None:
            raise SystemExit(f"FAIL {tag}: no byte-identical fixed point within {max_generations} generations")
        shutil.copyfile(stable, shipped)
        os.chmod(shipped, 0o755)
        print(f"  {tag:<10} shipped <- verified fixed point")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    x86 = backend('linux-x64')
    arm = backend('linux-arm64')
    x86_core = ROOT / 'tools' / 'fast' / 'native_core.sov'
    arm_core = ROOT / 'tools' / 'fast' / 'native_core_arm64.sov'
    if shutil.which('qemu-aarch64') is None:
        raise SystemExit('FAIL: qemu-aarch64 is required to build the ARM64 twin')
    print('rebuilding shipped compilers (x86-64 + ARM64, lockstep)')
    chain('x86-64', x86_core, x86, 62, '')
    chain('arm64', arm_core, arm, 183, QEMU)
    data = json.loads(INDEX.read_text())
    for row in data['packs']:
        path = INDEX.parent / row['file']
        row.update(bytes=path.stat().st_size, sha256=sha(path))
    INDEX.write_text(json.dumps(data, indent=2) + '\n')
    print(json.dumps(build_cores(install=True), indent=2))
    print('now run: sh bootstrap.sh')


if __name__ == '__main__':
    main()
