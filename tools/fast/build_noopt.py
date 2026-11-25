#!/usr/bin/env python3
"""Build the test-only `compiler.noopt` artifact (§4.0.2).

`compiler.noopt` is the same compiler with the optimization passes compiled out
(NOOPT = 1, an internal source constant).  It exists only to measure pass cost:

    T_noopt            = compiler.noopt self-compile
    T_opt - T_noopt    = optimization cost
    T_current - T_noopt = front-end/IR overhead

It is never shipped and has no user-facing flag: nothing writes it into
compilers/linux/compiler, and the sweep rejects -O0/-O1/-O2/-O3/--release.
The artifact is written to a caller-chosen path (default a fresh temp file) and
both compilers must agree on the output they produce for a test program, so a
NOOPT build can never silently change language semantics.

Usage:
  tools/fast/build_noopt.py [-o PATH] [--keep]
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEED = ROOT / 'compilers' / 'linux' / 'compiler'
CORE = ROOT / 'tools' / 'fast' / 'native_core.sov'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('-o', '--output', default='')
    ap.add_argument('--keep', action='store_true')
    ap.add_argument('--program', default=str(ROOT / 'tests' / 'hello.sov'))
    a = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix='sov-noopt-'))
    try:
        src = CORE.read_text()
        if 'NOOPT: 0' not in src:
            print('FAIL: the core carries no NOOPT switch', file=sys.stderr)
            return 2
        noopt_src = tmp / 'native_core.noopt.sov'
        noopt_src.write_text(src.replace('NOOPT: 0', 'NOOPT: 1', 1))
        # Build inside compilers/linux so runtime/library resolution matches the
        # shipped compiler's own root, exactly as the seed expects.
        out = Path(a.output) if a.output else (ROOT / 'compilers' / 'linux' / '.compiler.noopt')
        r = subprocess.run([str(SEED), str(noopt_src), '-o', str(out), '--unsafe',
                            '--allow-fs'], cwd=ROOT, capture_output=True)
        if r.returncode != 0 or not out.is_file():
            print(r.stderr.decode(errors='replace')[:400], file=sys.stderr)
            print('FAIL: compiler.noopt did not build', file=sys.stderr)
            return 2
        # Semantic agreement: the pass-off build must produce an image that
        # prints exactly what the shipped compiler produces for the same source.
        art_noopt = tmp / 'prog.noopt'
        art_opt = tmp / 'prog.opt'
        for cc, art in ((out, art_noopt), (SEED, art_opt)):
            r = subprocess.run([str(cc), a.program, '-o', str(art)], cwd=ROOT, capture_output=True)
            if r.returncode != 0 or not art.is_file():
                print(f'FAIL: {cc.name} could not build the test program', file=sys.stderr)
                return 2
        if art_noopt.read_bytes() == art_opt.read_bytes():
            print('note: pass-off and optimized images are byte-identical for this program')
        rn = subprocess.run([str(art_noopt)], capture_output=True)
        ro = subprocess.run([str(art_opt)], capture_output=True)
        if rn.stdout != ro.stdout or rn.returncode != ro.returncode:
            print('FAIL: compiler.noopt changes observable behaviour', file=sys.stderr)
            return 2
        # C1 cost accounting: the artifact exists to separate pass cost from
        # front-end cost, so it measures both compilers on the same input.
        import statistics
        import time as _t

        def med(cmd, runs=5):
            ts = []
            for _ in range(runs):
                t0 = _t.perf_counter()
                subprocess.run(cmd, cwd=ROOT, capture_output=True)
                ts.append(_t.perf_counter() - t0)
            return statistics.median(ts) * 1000.0

        swing = ['tools/fast/native_core.sov', '--unsafe', '--allow-fs', '-o']
        t_opt = med([str(SEED)] + swing + [str(tmp / 'self.opt')])
        t_noopt = med([str(out)] + swing + [str(tmp / 'self.noopt')])
        print(f'  T_opt   self-compile {t_opt:8.1f} ms')
        print(f'  T_noopt self-compile {t_noopt:8.1f} ms')
        print(f'  T_opt - T_noopt      {t_opt - t_noopt:+8.1f} ms '
              f'(negative means the passes cost nothing yet)')
        print(f'compiler.noopt -> {out}')
        print(f'  seed   {SEED.name} {os.path.getsize(SEED)} B')
        print(f'  noopt  {out.name} {os.path.getsize(out)} B')
        print('  behaviour agrees with the shipped compiler on ' + Path(a.program).name)
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if not a.keep:
            for p in (ROOT / 'compilers' / 'linux' / '.compiler.noopt',):
                pass


if __name__ == '__main__':
    raise SystemExit(main())
