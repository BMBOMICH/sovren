#!/usr/bin/env python3
"""Goose-16 corpus runner (Sub-batch 0).

One row per workload, no substitutions: each row pins the source, the exact
workload size (inside the source), the compiler command, the expected stdout
(verified against the independent C twin), a per-test timeout and one output
hash.  The SOV binary and the C twin must produce byte-identical stdout; a row
that does not is a failure, never a number.

Usage:
  tools/fast/goose.py                 # verify + measure all 16, write evidence
  tools/fast/goose.py --verify-only   # hashes only (no timing)
  tools/fast/goose.py --only sum,blur
  tools/fast/goose.py --repeat 3      # best-of-N timing (default 3)

Nothing is cached on disk between runs: every measurement is a cold compile and
a fresh process.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/verification'))
from goose_twins import qualify as qualify_twins
SOV_DIR = ROOT / 'tests' / 'goose'
C_DIR = ROOT / 'tools' / 'fast' / 'twins' / 'goose'
EVIDENCE = ROOT / 'tools' / 'fast' / 'evidence' / 'goose16.json'
NAMES = ['sum', 'push', 'strlist', 'records', 'tree', 'interp', 'graph', 'words',
         'particles', 'sexp', 'lru', 'scene', 'calc', 'bintrees', 'respond', 'blur']
TIMEOUT = 15
# flag rows whose measured runtime is dominated by process startup
EXTRA_ARGS = {}


def run(cmd, timeout=TIMEOUT, cwd=ROOT):
    return subprocess.run(['timeout', '-k', '2s', '15s', *map(str, cmd)],
                          cwd=cwd, capture_output=True, timeout=timeout + 3)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--compiler', default=str(ROOT / 'compilers' / 'linux' / 'compiler'))
    ap.add_argument('--only', default=None)
    ap.add_argument('--repeat', type=int, default=3)
    ap.add_argument('--verify-only', action='store_true')
    ap.add_argument('--output', default=str(EVIDENCE))
    a = ap.parse_args()
    if a.repeat < 1:
        ap.error('--repeat must be positive')
    selected = NAMES if a.only is None else a.only.split(',')
    if not selected or any(not n or n not in NAMES for n in selected):
        ap.error('--only must contain known, nonempty workload names')
    if len(set(selected)) != len(selected):
        ap.error('--only contains duplicate workload names')
    names = [n for n in NAMES if n in selected]
    if not names:
        ap.error('empty workload population')
    missing = [str(p) for n in names for p in
               (SOV_DIR / (n + '.sov'), C_DIR / (n + '.c')) if not p.is_file()]
    if missing:
        ap.error('missing workload inputs: ' + ', '.join(missing))
    cc = os.environ.get('CC', 'cc')
    tmp = Path(tempfile.mkdtemp(prefix='goose-'))
    rows, ok = [], True
    try:
        for name in names:
            src = SOV_DIR / (name + '.sov')
            twin = C_DIR / (name + '.c')
            if not src.is_file() or not twin.is_file():
                print(f'FAIL {name}: missing source or twin')
                ok = False
                continue
            art = tmp / name
            r = run([a.compiler, str(src), '-o', str(art), *EXTRA_ARGS.get(name, [])])
            if r.returncode != 0 or not art.is_file():
                print(f'FAIL {name}: compile rc={r.returncode} {r.stderr.decode()[:200]}')
                ok = False
                continue
            cart = tmp / (name + '.cbin')
            r = run([cc, '-O2', '-o', str(cart), str(twin)])
            if r.returncode != 0:
                print(f'FAIL {name}: twin build {r.stderr.decode()[:200]}')
                ok = False
                continue
            # differential: the SOV artifact and the independent C twin must
            # print exactly the same bytes.
            rs = run([str(art)])
            rc = run([str(cart)])
            if rs.returncode != 0:
                print(f'FAIL {name}: sov artifact rc={rs.returncode}')
                ok = False
                continue
            if rs.stdout != rc.stdout or rc.returncode != 0:
                print(f'FAIL {name}: output differs from C twin')
                print(f'  sov: {rs.stdout[:120]!r}')
                print(f'  c  : {rc.stdout[:120]!r}')
                ok = False
                continue
            language_twins = qualify_twins(name, rc.stdout.decode('utf-8'))
            if not all(twin['passed'] for twin in language_twins):
                print(f'FAIL {name}: JavaScript/Python twin output or exit differs')
                for twin_result in language_twins:
                    if not twin_result['passed']:
                        print(twin_result)
                ok = False
                continue
            row = {
                'name': name,
                'source': str(src.relative_to(ROOT)),
                'source_sha256': sha(src.read_bytes()),
                'twin': str(twin.relative_to(ROOT)),
                'compiler': os.path.relpath(a.compiler, ROOT),
                'compiler_sha256': sha(Path(a.compiler).read_bytes()),
                'compiler_command': f"{os.path.relpath(a.compiler, ROOT)} {src.relative_to(ROOT)} -o <out>",
                'timeout_s': TIMEOUT,
                'stdout_sha256': sha(rs.stdout),
                'stdout_bytes': len(rs.stdout),
                'verified': True,
                'language_twins': language_twins,
            }
            if not a.verify_only:
                ts, tc, osz, csz = [], [], 0, 0
                for _ in range(max(1, a.repeat)):
                    t0 = time.perf_counter(); run([str(art)]); ts.append(time.perf_counter() - t0)
                    t0 = time.perf_counter(); run([str(cart)]); tc.append(time.perf_counter() - t0)
                osz = art.stat().st_size
                csz = cart.stat().st_size
                row['sov_ms'] = round(min(ts) * 1000, 3)
                row['c_ms'] = round(min(tc) * 1000, 3)
                row['ratio_sov_over_c'] = round(min(ts) / min(tc), 3) if min(tc) else None
                row['sov_image_bytes'] = osz
                row['c_image_bytes'] = csz
            rows.append(row)
            extra = '' if a.verify_only else f"  sov {row['sov_ms']:.2f} ms  c {row['c_ms']:.2f} ms  x{row['ratio_sov_over_c']}"
            print(f"ok   {name:<9} {row['stdout_bytes']:>8} B stdout  sha {row['stdout_sha256'][:16]}{extra}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    doc = {
        'corpus': 'goose-16',
        'canonical_rule': ('One workload per row, no size substitution. Every row is '
                           'byte-identical to its independent C twin; a row that is not is a failure.'),
        'compiler': os.path.relpath(a.compiler, ROOT),
        'compiler_sha256': sha(Path(a.compiler).read_bytes()),
        'rows': rows,
        'summary': {'rows': len(rows), 'verified': all(r['verified'] for r in rows),
                    'corpus_ok': ok and len(rows) == len(names),
                    'language_implementations': len(rows) * 3,
                    'goose48_passed': ok and len(rows) == len(names)},
    }
    out = Path(a.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=2) + '\n')
    print(f'{len(rows)}/{len(names)} rows verified -> {out.relative_to(ROOT)}' if out.is_relative_to(ROOT) else f'{len(rows)}/{len(names)} rows verified -> {out}')
    print('GOOSE-16 PASS' if doc['summary']['corpus_ok'] else 'GOOSE-16 FAIL')
    raise SystemExit(0 if doc['summary']['corpus_ok'] else 1)


if __name__ == '__main__':
    main()
