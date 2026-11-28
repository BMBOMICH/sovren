#!/usr/bin/env python3
"""Write or check exact SHA-256 and byte counts for the tracked repository."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = 'FINAL_SHA256_MANIFEST.md'
ROW = re.compile(r'^\| ([^|]+) \| ([0-9]+) \| ([0-9a-f]{64}) \|$')


EXCLUDED = {MANIFEST, 'security/audit/manifest.json'}


def inventory():
    names = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')
    return sorted({name for name in names if name and name not in EXCLUDED and (ROOT / name).is_file()})


def render():
    lines = ['# Final SHA-256 manifest', '',
             'Exact working-tree bytes for every tracked file except this manifest itself and the',
             'security audit manifest that pins this file (avoiding a hash cycle).',
             'No line-ending normalization is applied. Hash identity does not certify correctness.',
             'Run `python3 tools/final_manifest.py --check` to check hashes and inventory coverage.', '',
             '| Path | Bytes | SHA-256 |', '| --- | ---: | --- |']
    for name in inventory():
        raw = (ROOT / name).read_bytes()
        lines.append(f'| {name} | {len(raw)} | {hashlib.sha256(raw).hexdigest()} |')
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    path = ROOT / MANIFEST
    if not args.check:
        path.write_text(render(), encoding='utf-8', newline='\n')
        print(f'Wrote {len(inventory())} exact-byte SHA-256 entries')
        return 0
    rows = {}
    issues = []
    for line in path.read_text(encoding='utf-8').splitlines():
        match = ROW.fullmatch(line)
        if not match:
            continue
        name, count, digest = match.groups()
        if name in rows:
            issues.append(f'duplicate entry: {name}')
        rows[name] = (int(count), digest)
    wanted = set(inventory())
    for name in sorted(wanted - rows.keys()):
        issues.append(f'missing entry: {name}')
    for name in sorted(rows.keys() - wanted):
        issues.append(f'stale entry: {name}')
    for name in sorted(wanted & rows.keys()):
        raw = (ROOT / name).read_bytes()
        if rows[name] != (len(raw), hashlib.sha256(raw).hexdigest()):
            issues.append(f'byte/hash mismatch: {name}')
    for issue in issues:
        print(issue)
    print(f'{len(rows)} entries; {len(issues)} mismatches')
    return int(bool(issues))


if __name__ == '__main__':
    raise SystemExit(main())
