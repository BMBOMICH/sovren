#!/usr/bin/env python3
"""Replay the historical 82-workload Part 1 corpus from its pinned inventory.

The inventory is the 82 `workload: true` rows of
`git 9f4bb9e:tools/verification/population_manifest.json`, copied verbatim into
`tools/fast/targets/corpus82_historical.json`.  Every row is a real retained
source; no source is synthesized, renamed, or replaced.  Seven retained legacy
programs intentionally refuse with a positioned diagnostic after the removed
fragment provider/unsafe-block syntax; the other seventy-five images compile
and run.  The runner uses the existing CLI `run --allow-fs` path so programs
that exercise files and subprocesses get the same sanctioned filesystem scope
as the CLI, and disables ASLR so a program that prints a heap address is
reproducible.

--write records the expected values after a live run; --check reproduces them.
"""
from __future__ import annotations
import argparse, hashlib, json, os, platform, re, resource, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / 'tools/verification') not in sys.path:
    sys.path.insert(0, str(ROOT / 'tools/verification'))
from common import pins  # noqa: E402

COMPILER = ROOT / 'compilers/linux/compiler'
MANIFEST = ROOT / 'tools/fast/targets/corpus82.json'
INVENTORY = ROOT / 'tools/fast/targets/corpus82_historical.json'
EVIDENCE = ROOT / 'evidence/final-completion/corpus-82.json'
LEGACY = {
    'tests/addons.sov', 'tests/all.sov', 'tests/fast.sov', 'tests/kacpi_test.sov',
    'tests/macos-check.sov', 'tests/macos-run.sov', 'tests/run.sov',
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def inventory():
    doc = json.loads(INVENTORY.read_text())
    rows = doc['rows']
    assert doc['count'] == 82 and len(rows) == 82, 'historical inventory must have 82 rows'
    paths = [r['path'] for r in rows]
    assert len(set(paths)) == 82, 'duplicate historical path'
    for row in rows:
        assert (ROOT / row['path']).is_file(), row['path']
    return rows


def run(argv, timeout, cwd=None):
    started = time.monotonic()
    before = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    try:
        p = subprocess.run([str(x) for x in argv], capture_output=True, timeout=timeout,
                           cwd=cwd, env={**os.environ, 'LC_ALL': 'C'})
        rc, out, err = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired as exc:
        rc, out, err = 124, exc.stdout or b'', b'timeout'
    after = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    return rc, out, err, round((time.monotonic() - started) * 1000, 3), max(after - before, 0)


def build(src, image, timeout=180):
    return run([COMPILER, src, '-o', image], timeout)


def cli_run(src, cwd, timeout):
    # Existing CLI behavior; --allow-fs is the sanctioned scope, not a new flag.
    argv = ['setarch', platform.machine(), '-R', COMPILER, 'run', '--allow-fs', src]
    return run(argv, timeout, cwd=cwd)


def normalize(text, src):
    return text.decode('utf-8', 'replace').replace(str(src), '<source>').strip()


def make_row(src, cwd):
    rel = src.relative_to(ROOT).as_posix()
    current = src.read_bytes()
    hist = next(r for r in inventory() if r['path'] == rel)
    base = dict(name=rel, source=rel, source_sha256=sha(current), bytes=len(current),
                historical_sha256=hist['historical_sha256'], historical_bytes=hist['historical_bytes'])
    if rel in LEGACY:
        with tempfile.TemporaryDirectory(prefix='corpus82-r-') as td:
            image = Path(td) / 'program'
            rc, out, err, ms, rss = build(src, image)
            text = normalize(err, src)
            line = text.splitlines()[-1] if text else ''
            good = (rc == 2 and not image.exists() and not out
                    and bool(re.search(r':\d+:\d+: error: ', text)))
            return dict(base, kind='refuse', mode='build', flags=[], expect_rc=2,
                        compile_ms=ms, rss_kb=rss, error_line=line,
                        command=[str(COMPILER), rel, '-o', '<image>'],
                        reason='retained legacy source after removed fragment provider/unsafe-block syntax',
                        passed=good), (None if good else f'{rel}: refusal not positioned: {line}')
    with tempfile.TemporaryDirectory(prefix='corpus82-e-') as td:
        image = Path(td) / 'program'
        rc, out, err, cms, crss = build(src, image)
        if rc != 0 or not image.is_file():
            return dict(base, kind='fault', mode='build', flags=[], expect_rc=0,
                        compile_rc=rc, compile_ms=cms, rss_kb=crss,
                        error_line=normalize(err, src).splitlines()[-1] if err.strip() else '',
                        command=[str(COMPILER), rel, '-o', '<image>'],
                        passed=False), f'{rel}: compile rc={rc}'
        first = sha(image.read_bytes())
        rc2, _, err2, _, _ = build(src, image)
        if rc2 != 0 or sha(image.read_bytes()) != first:
            return dict(base, kind='fault', mode='build', flags=[], expect_rc=0,
                        compile_rc=rc2, compile_ms=cms, rss_kb=crss,
                        error_line='image is not deterministic',
                        command=[str(COMPILER), rel, '-o', '<image>'],
                        passed=False), f'{rel}: image is not deterministic'
        rc, stdout, stderr, rms, rrss = cli_run(src, cwd, 180)
        row = dict(base, kind='execute', mode='run', flags=['--allow-fs'], expect_rc=0,
                   compile_ms=cms, run_ms=rms, rss_kb=max(crss, rrss),
                   image_sha256=first, run_rc=rc, stdout_sha256=sha(stdout),
                   stdout_bytes=len(stdout), stderr_bytes=len(stderr), stderr_sha256=sha(stderr),
                   command=['setarch', platform.machine(), '-R', str(COMPILER), 'run',
                            '--allow-fs', rel],
                   passed=(rc == 0))
        return row, (None if rc == 0 else f'{rel}: run rc={rc} {normalize(stderr, src)[:120]}')


def write_manifest():
    os.environ.setdefault('LC_ALL', 'C')
    rows, why = [], []
    with tempfile.TemporaryDirectory(prefix='corpus82-cwd-') as td:
        cwd = Path(td)
        # fuzzlib invokes ./sovren exactly as the installed CLI launcher does.
        wrapper = cwd / 'sovren'
        wrapper.write_text('#!/bin/sh\nexec ' + str(COMPILER) + ' "$@"\n')
        wrapper.chmod(0o755)
        for hist in inventory():
            row, problem = make_row(ROOT / hist['path'], cwd)
            rows.append(row)
            if problem:
                why.append(problem)
    counts = {k: sum(r['kind'] == k for r in rows) for k in ('execute', 'refuse', 'fault')}
    manifest = dict(schema=1, kind='corpus-82', inventory=INVENTORY.relative_to(ROOT).as_posix(),
                    composition=counts, rows=rows)
    MANIFEST.write_text(json.dumps(manifest, indent=2) + '\n')
    print(f'corpus82: wrote {len(rows)} rows ({counts})', file=sys.stderr)
    for problem in why:
        print('FAIL ' + problem, file=sys.stderr)
    return 0 if len(rows) == 82 and not why else 1


def execution_matches(fresh, expected):
    """Require the entire deterministic execution oracle, including quiet stderr."""
    keys = ('kind', 'image_sha256', 'stdout_sha256', 'stdout_bytes',
            'stderr_sha256', 'stderr_bytes', 'run_rc')
    return (fresh.get('passed') is True and fresh.get('kind') == 'execute'
            and all(key in fresh and key in expected and fresh[key] == expected[key]
                    for key in keys))


def validate_population(rows):
    expected = {r['path'] for r in inventory()}
    if len(rows) != 82 or {r['source'] for r in rows} != expected:
        raise SystemExit('corpus inventory mismatch or duplicate source')
    for r in rows:
        kind = 'refuse' if r['source'] in LEGACY else 'execute'
        if r['name'] != r['source'] or r['kind'] != kind:
            raise SystemExit('corpus identity or result class mismatch')


def refusal_matches(fresh, expected, problem):
    return (problem is None and fresh.get('passed') is True
            and fresh.get('kind') == expected['kind'] == 'refuse'
            and fresh.get('error_line') == expected['error_line'])


def check_manifest(output=None, shard=None):
    manifest = json.loads(MANIFEST.read_text())
    rows = manifest['rows']
    if len(rows) != 82:
        raise SystemExit(f'manifest has {len(rows)} rows, expected 82')
    validate_population(rows)
    selected = list(enumerate(rows))
    if shard:
        index, count = (int(x) for x in shard.split('/'))
        if index < 1 or index > count:
            raise SystemExit('shard must be i/n')
        selected = [(i, row) for i, row in selected if i % count == index - 1]
    if not selected:
        raise SystemExit('empty corpus shard')
    results = []
    with tempfile.TemporaryDirectory(prefix='corpus82-cwd-') as td:
        cwd = Path(td)
        wrapper = cwd / 'sovren'
        wrapper.write_text('#!/bin/sh\nexec ' + str(COMPILER) + ' "$@"\n')
        wrapper.chmod(0o755)
        for _, row in selected:
            src = ROOT / row['source']
            detail = ''
            if sha(src.read_bytes()) != row['source_sha256']:
                passed, detail = False, 'source changed'
            elif row['kind'] == 'refuse':
                fresh, problem = make_row(src, cwd)
                passed = refusal_matches(fresh, row, problem)
                detail = fresh['error_line'] if passed else (problem or 'diagnostic drift')
            else:
                fresh, problem = make_row(src, cwd)
                passed = execution_matches(fresh, row)
                detail = (problem or ('image expected=' + row['image_sha256'][:12]
                          + ' actual=' + fresh.get('image_sha256', '<none>')[:12]
                          + '; stdout_equal=' + str(fresh.get('stdout_sha256') == row['stdout_sha256'])
                          + '; returncode_equal=' + str(fresh.get('run_rc') == row['run_rc'])))
            results.append(dict(name=row['name'], kind=row['kind'], passed=passed, detail=detail,
                                source_sha256=row['source_sha256'], flags=row['flags']))
    counts = {k: sum(r['kind'] == k for r in results) for k in ('execute', 'refuse', 'fault')}
    report = dict(schema=1, kind='corpus-82', manifest=MANIFEST.relative_to(ROOT).as_posix(),
                  shard=shard, manifest_total=len(rows),
                  total=len(results), passed=sum(r['passed'] for r in results),
                  composition=counts, rows=results,
                  compiler_sha256=sha(COMPILER.read_bytes()), input_sha256=pins())
    report['pass_all'] = (report['passed'] == report['total']
                          and (shard is not None or report['total'] == 82)
                          and counts['fault'] == 0)
    for row in results:
        if not row['passed']:
            print('FAIL ' + json.dumps(row, sort_keys=True)[:1200], file=sys.stderr)
    print('corpus82: ' + str(report['passed']) + '/' + str(report['total']), file=sys.stderr)
    if output:
        path = Path(output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    return 0 if report['pass_all'] else 1



def refresh_images():
    """Adopt deterministic image bytes only after preserving every output oracle."""
    manifest = json.loads(MANIFEST.read_text())
    assert len(manifest['rows']) == 82
    validate_population(manifest['rows'])
    updates, failures = [], []
    with tempfile.TemporaryDirectory(prefix='corpus82-verify-') as td:
        cwd = Path(td)
        wrapper = cwd / 'sovren'
        wrapper.write_text('#!/bin/sh\nexec ' + str(COMPILER) + ' "$@"\n')
        wrapper.chmod(0o755)
        for expected in manifest['rows']:
            fresh, problem = make_row(ROOT / expected['source'], cwd)
            keys = ['source_sha256', 'kind', 'error_line'] if expected['kind'] == 'refuse' else [
                'source_sha256', 'kind', 'stdout_sha256', 'stdout_bytes', 'stderr_bytes', 'stderr_sha256', 'run_rc']
            drift = [key for key in keys if fresh.get(key) != expected.get(key)]
            if problem or drift or not fresh.get('passed'):
                failures.append(dict(source=expected['source'], problem=problem, changed=drift))
            updates.append(fresh)
    if failures:
        for row in failures:
            print('REFUSED refresh: ' + json.dumps(row), file=sys.stderr)
        return 1
    # Keep the existing semantic oracle and source metadata. Only independently
    # reproduced image identities and measured build/run costs are derived.
    for expected, fresh in zip(manifest['rows'], updates):
        for key in ('image_sha256', 'compile_ms', 'run_ms', 'rss_kb'):
            if key in fresh:
                expected[key] = fresh[key]
    MANIFEST.write_text(json.dumps(manifest, indent=2) + '\n')
    print('corpus82: verified all 82 existing output/refusal oracles before image refresh')
    return 0

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write', action='store_true')
    ap.add_argument('--refresh-images', action='store_true')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--output')
    ap.add_argument('--shard')
    a = ap.parse_args()
    if a.refresh_images:
        return refresh_images()
    if a.write:
        return write_manifest()
    return check_manifest(a.output, a.shard)


if __name__ == '__main__':
    raise SystemExit(main())
