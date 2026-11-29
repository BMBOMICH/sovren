#!/usr/bin/env python3
"""Build the test-only checked compiler (P2.1-P2.3 evidence, never shipped).

IR-1 made the row stream, the CFG and the per-task row verifier part of every
build: they are how the compiler records what it emitted, so a malformed row is
an internal failure (code 60) in the shipped artifact too.  What stays behind an
internal constant is the *SSA* verifier, which is a proof over the recorded rows
rather than a record of them:

    SSA_CHECK  run the SSA verifier (single definition, strict dominance)

This tool builds the *same* source with that constant flipped on, so the SSA
verifier runs over every program a test compiles.  Nothing else is flipped, so
the checked compiler differs from the shipped one only by the extra proof.

The artifact is written to a caller-chosen path, is never installed as
compilers/linux/compiler, and has no user-facing flag.

Usage:
  tools/fast/build_check.py [-o PATH] [--arm64]
"""
import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEED = ROOT / 'compilers' / 'linux' / 'compiler'
SEED_ARM = ROOT / 'compilers' / 'linux' / 'arm64' / 'compiler.arm64'
CORE = ROOT / 'tools' / 'fast' / 'native_core.sov'
CORE_ARM = ROOT / 'tools' / 'fast' / 'native_core_arm64.sov'


def build(out: Path, arm: bool = False, extra: dict | None = None) -> tuple[bool, str]:
    core = CORE_ARM if arm else CORE
    src = core.read_text()
    flips = {'SSA_CHECK: 0': 'SSA_CHECK: 1'}
    if extra:
        flips.update(extra)
    for k, v in flips.items():
        if k not in src:
            return False, f'{core.name}: missing switch {k!r}'
        src = src.replace(k, v, 1)
    # Keep the rewritten compiler source beside native_core.sov.  The core
    # resolves its relative helper includes from the source file's directory;
    # moving this copy to the system temp directory makes borrow_check.sov and
    # float_narrow.sov disappear and fails before the check can run.
    with tempfile.NamedTemporaryFile(
        mode='w', encoding='utf-8', newline='\n', prefix='.native_core-check-',
        suffix='.sov', dir=core.parent, delete=False,
    ) as source_file:
        source_file.write(src)
        p = Path(source_file.name)
    try:
        seed = SEED_ARM if arm else SEED
        cmd = [str(seed), str(p), '-o', str(out), '--unsafe', '--allow-fs']
        if arm:
            cmd = ['qemu-aarch64'] + cmd
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True)
        if r.returncode != 0 or not out.is_file():
            return False, (r.stderr or r.stdout).decode(errors='replace')[:300]
        return True, ''
    finally:
        p.unlink(missing_ok=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('-o', '--output', default='')
    ap.add_argument('--arm64', action='store_true')
    a = ap.parse_args()
    out = Path(a.output) if a.output else Path(tempfile.mkdtemp(prefix='sov-chk-')) / 'compiler.check'
    ok, msg = build(out, a.arm64)
    if not ok:
        print(f'FAIL: {msg}', file=sys.stderr)
        return 2
    print(f'checked compiler -> {out} ({out.stat().st_size} B)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
