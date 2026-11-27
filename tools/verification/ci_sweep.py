#!/usr/bin/env python3
"""Distribute the unchanged cold gate inventory and strictly join one CI run."""
import argparse
from collections import Counter
import datetime
import json
import os
from pathlib import Path
import platform
import shlex
import subprocess
import sys
import time
from common import ROOT, pins
from full_sweep import plan


def inventory(scope):
    checks = plan()
    if scope == 'full':
        return checks
    sys.path.insert(0, str(ROOT / 'tests/gates'))
    import crypto_acceptance_gate
    jobs = crypto_acceptance_gate.jobs()
    return [dict(id=f'crypto-closeout-{group}-{index:03}',
                 command=[str(job[0]), *map(str, job[1:])], crypto=True)
            for group, group_jobs in jobs.items() for index, job in enumerate(group_jobs, 1)]


def partitions(checks, count):
    """Keep dependent measurements and their statistical reducer on one host."""
    if count < 1 or count > len(checks):
        raise ValueError('invalid shard count')
    groups = {}
    for check in checks:
        name = check['id']
        family = ('dudect' if name.startswith('security-dudect-') else
                  'domains' if name.startswith('domain-measure-') or check.get('aggregate_domains') else
                  'bootstrap' if name.startswith('bootstrap-') else name)
        groups.setdefault(family, []).append(check)
    def cost(group):
        return sum(8 if any(word in ' '.join(c['command']) for word in
                          ('p256', 'ed25519', 'x25519', 'dudect', 'scaling', 'phase3_scale'))
                   else 3 if 'arm64' in ' '.join(c['command']) else 1 for c in group)
    assigned = [set() for _ in range(count)]
    loads = [0] * count
    for _, group in sorted(groups.items(), key=lambda item: (-cost(item[1]), item[0])):
        index = min(range(count), key=lambda n: (loads[n], n))
        assigned[index].update(c['id'] for c in group)
        loads[index] += cost(group)
    return [[c['id'] for c in checks if c['id'] in names] for names in assigned]


def provenance(scope, count, index=None):
    return dict(run_id=os.environ.get('GITHUB_RUN_ID', 'local'),
                run_attempt=os.environ.get('GITHUB_RUN_ATTEMPT', '1'),
                commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                scope=scope, shard_count=count, shard_index=index,
                host=platform.platform(), runner_name=os.environ.get('RUNNER_NAME', platform.node()))


def combine(documents, checks, count, expected, current_pins):
    expected_ids = [c['id'] for c in checks]
    selected = partitions(checks, count)
    if len(documents) != count:
        raise ValueError(f'expected {count} fresh shards, received {len(documents)}')
    by_index = {}
    for doc in documents:
        meta = doc.get('ci', {})
        for key in ('run_id', 'run_attempt', 'commit', 'scope', 'shard_count'):
            if meta.get(key) != expected[key]:
                raise ValueError(f'shard provenance mismatch: {key}')
        index = meta.get('shard_index')
        if not isinstance(index, int) or not 1 <= index <= count or index in by_index:
            raise ValueError('missing, invalid or duplicate shard index')
        ids = [r['id'] for r in doc.get('checks', [])]
        if ids != selected[index - 1] or meta.get('selected_checks') != ids:
            raise ValueError(f'shard {index}: incomplete or altered inventory')
        if doc.get('required_checks') != [c['id'] for c in checks]:
            raise ValueError('full inventory changed between shards')
        if doc.get('input_drift') or doc.get('input_sha256') != current_pins:
            raise ValueError(f'shard {index}: input drift or stale inputs')
        if doc.get('git_commit') != expected['commit'] or doc.get('total') != len(ids):
            raise ValueError('commit or result count mismatch')
        if any(type(r.get('passed')) is not bool or 'rc' not in r or
               (r['passed'] and r['rc'] != 0) for r in doc['checks']):
            raise ValueError('invalid check outcome')
        by_index[index] = doc
    rows = [r for index in sorted(by_index) for r in by_index[index]['checks']]
    if Counter(r['id'] for r in rows) != Counter(expected_ids):
        raise ValueError('missing or duplicate checks')
    lookup = {r['id']: r for r in rows}
    rows = [lookup[name] for name in expected_ids]
    return dict(schema=1, started_utc=min(d['started_utc'] for d in documents),
                completed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                input_sha256=current_pins, input_drift=False,
                complete_sweep=expected['scope'] == 'full', required_checks=expected_ids,
                passed=sum(r['passed'] for r in rows), total=len(rows), checks=rows,
                pass_all=all(r['passed'] for r in rows), git_commit=expected['commit'],
                distributed_sweep=True, ci=expected,
                shard_hosts=[d['ci'] for d in documents],
                guardrails=dict(timeout_seconds=15, kill_grace_seconds=2, vm_kib=1048576,
                                result_cache=False, lock='one isolated runner per shard',
                                dependencies_and_statistics_on_same_runner=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('matrix', 'run', 'combine'))
    parser.add_argument('--scope', choices=('full', 'crypto'), default='full')
    parser.add_argument('--count', type=int, default=20)
    parser.add_argument('--index', type=int)
    parser.add_argument('--directory', type=Path, default=Path('ci-evidence'))
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    checks = inventory(args.scope)
    selected = partitions(checks, args.count)
    if args.action == 'matrix':
        print('matrix=' + json.dumps(dict(include=[dict(index=i, count=args.count)
                                                   for i in range(1, args.count + 1)]), separators=(',', ':')))
        print(f'{len(checks)} checks; {args.count} isolated shards; no omitted gates', file=sys.stderr)
        return 0
    meta = provenance(args.scope, args.count, args.index)
    if args.action == 'run':
        if args.index is None or not 1 <= args.index <= args.count:
            parser.error('--index must identify a shard')
        args.directory.mkdir(parents=True, exist_ok=True)
        output = args.directory / f'shard-{args.index:02}.json'
        if args.scope == 'full':
            command = [sys.executable, '-B', ROOT / 'tools/verification/full_sweep.py',
                       '--only', ','.join(selected[args.index - 1]), '--output', output]
        else:
            return run_crypto_shard(selected[args.index - 1], checks, args, meta, output)
        print(f'Shard {args.index}/{args.count}: {len(selected[args.index - 1])} fresh checks', flush=True)
        with (args.directory / f'shard-{args.index:02}.log').open('w') as log:
            process = subprocess.Popen(list(map(str, command)), cwd=ROOT, stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT, text=True)
            for line in process.stdout:
                print(line, end='', flush=True)
                log.write(line)
            rc = process.wait()
        if output.is_file():
            doc = json.loads(output.read_bytes())
            doc['ci'] = dict(meta, selected_checks=selected[args.index - 1])
            output.write_text(json.dumps(doc, indent=2) + '\n')
        return rc
    try:
        documents = [json.loads(p.read_bytes()) for p in sorted(args.directory.glob('shard-*.json'))]
        result = combine(documents, checks, args.count, meta, pins())
    except (ValueError, KeyError, OSError) as error:
        print('FAIL: ' + str(error), file=sys.stderr)
        return 1
    output = args.output or args.directory / 'final-suite.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + '\n')
    print(f'{result["passed"]}/{result["total"]} fresh checks; complete={result["complete_sweep"]}')
    return 0 if result['pass_all'] else 1


def run_crypto_shard(ids, checks, args, meta, output):
    """Run the actual pinned 367-job acceptance inventory, fresh and bounded."""
    lookup = {c['id']: c for c in checks}
    rows = []
    started = datetime.datetime.now(datetime.timezone.utc).isoformat()
    before = pins()
    with (args.directory / f'shard-{args.index:02}.log').open('w') as log:
        for number, name in enumerate(ids, 1):
            specification = lookup[name]
            script = ("ulimit -v 1048576; ulimit -c 0; export PYTHONDONTWRITEBYTECODE=1; "
                      + shlex.join(['timeout', '-k', '2s', '15s', sys.executable, '-B',
                                    ROOT / 'tests/gates' / specification['command'][0],
                                    *specification['command'][1:]]))
            print(f'{number}/{len(ids)} {name}', flush=True)
            began = time.monotonic()
            retries = 0
            while True:
                try:
                    process = subprocess.run(['flock', '-E', '200', '-w', '300',
                                              '/tmp/sovren_wsl.lock', 'bash', '-lc', script],
                                             cwd=ROOT, capture_output=True, timeout=320,
                                             env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
                    if process.returncode == 200:
                        retries += 1
                        continue
                    rc = process.returncode
                    text = (process.stdout + process.stderr).decode('utf-8', 'replace')
                except (OSError, subprocess.TimeoutExpired) as error:
                    rc, text = 125, str(error)
                break
            log.write(f'[{name}] rc={rc}\n{text}\n')
            row = dict(id=name, passed=rc == 0, rc=rc, command=specification['command'],
                       seconds=round(time.monotonic() - began, 4),
                       tail=text.splitlines()[-16:], lock_retries=retries)
            rows.append(row)
            print(('PASS' if row['passed'] else 'FAIL') + ' ' + name, flush=True)
    current = pins()
    required = [c['id'] for c in plan()]
    drift = current != before
    doc = dict(schema=1, started_utc=started, input_sha256=before, input_drift=drift,
               complete_sweep=False, required_checks=[c['id'] for c in checks],
               passed=sum(r['passed'] for r in rows), total=len(rows), checks=rows,
               pass_all=all(r['passed'] for r in rows) and not drift, git_commit=meta['commit'],
               crypto_inventory=True, full_inventory=required)
    doc['ci'] = dict(meta, selected_checks=ids)
    output.write_text(json.dumps(doc, indent=2) + '\n')
    return 0 if doc['pass_all'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
