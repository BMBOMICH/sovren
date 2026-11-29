#!/usr/bin/env python3
"""Exact allocator/lifetime acceptance; no result caches or timing substitutions.

The capped 10M x16 program uses a caller-imposed 192 MiB address-space limit.
Large-extent acceptance uses the unrestricted growable memory model separately.
ARM results are user-QEMU behavior, never target-kernel or physical timing proof.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import statistics
import resource
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--compiler', type=Path, required=True)
    ap.add_argument('--lane', choices=['x64', 'arm64'], default='x64')
    ap.add_argument('--only', help='run one named acceptance row')
    ap.add_argument('--output', type=Path, required=True)
    a = ap.parse_args()
    prefix = ['qemu-aarch64'] if a.lane == 'arm64' else []
    rows = []
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with tempfile.TemporaryDirectory(prefix='sov-runtime-memory-') as directory:
        scratch = Path(directory)

        def case(name, source, expected=b'', code=0, diagnostic=None, cap=None):
            if a.only is not None and name != a.only and not (
                    name == 'initial-mapping-control' and a.only == 'initial-heap-mmap-ENOMEM'):
                return None
            src, image = scratch / (name + '.sov'), scratch / name
            src.write_text(source)
            command = [*prefix, str(a.compiler.resolve()), str(src), '-o', str(image), '--unsafe', '--allow-fs']
            row = dict(id=name, source=source, source_sha256=digest(src.read_bytes()), compile_command=command,
                       expected_exit=code, expected_stdout_sha256=digest(expected), expected_diagnostic=diagnostic,
                       address_space_cap_bytes=cap)
            rows.append(row)
            try:
                compiled = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=60)
                row.update(compile_exit=compiled.returncode, compile_stderr=compiled.stderr.decode(errors='replace'))
                if compiled.returncode:
                    row['passed'] = False
                    return None
                row['image_sha256'] = digest(image.read_bytes())

                def limits():
                    if cap is not None:
                        resource.setrlimit(resource.RLIMIT_AS, (cap, cap))

                command = [*prefix, str(image)]
                row['execute_command'] = command
                run = subprocess.run(command, cwd=scratch, capture_output=True, timeout=60, preexec_fn=limits)
                row.update(exit=run.returncode, stdout_sha256=digest(run.stdout), stdout=run.stdout.decode(errors='replace'),
                           stderr=run.stderr.decode(errors='replace'), timeout=False)
                row['passed'] = (run.returncode, run.stdout) == (code, expected) and (diagnostic is None or diagnostic in run.stderr.decode(errors='replace'))
                return image
            except subprocess.TimeoutExpired:
                row.update(passed=False, timeout=True)
                return None
            finally:
                if row.get('passed'):
                    print(name, 'PASS', flush=True)
                else:
                    print(name, 'FAIL', 'exit=', row.get('exit'),
                          'stdout=', repr(row.get('stdout', '')),
                          'stderr=', repr(row.get('stderr', row.get('compile_stderr', ''))),
                          flush=True)

        case('global-free', 'target: 165\nmain:\n    _sov_free(addr_of target)\n', code=72, diagnostic='unowned pointer')
        for offset, code, message in [(1, 71, 'misaligned'), (8, 71, 'misaligned'), (16, 72, 'unowned'), (32, 72, 'unowned')]:
            case('interior-' + str(offset), f'main:\n    p: _sov_alloc(64)\n    _sov_free(p + {offset})\n', code=code, diagnostic=message)
        case('null-free', 'main:\n    _sov_free(0)\n    print 42\n', b'42\n')
        case('unmapped-free', 'main:\n    _sov_free(4096)\n', code=72, diagnostic='unowned')
        case('double-free', 'main:\n    p: _sov_alloc(32)\n    _sov_free(p)\n    _sov_free(p)\n', code=73, diagnostic='double free')
        case('nonsecret-reuse-retains-payload', '''main:
    p: _sov_heap_alloc(32)
    poke_i64(p,0,165)
    _sov_free(p)
    q: _sov_heap_alloc(32)
    print p is q
    print peek_i64(q,0)
''', b'1\n165\n')
        case('secret-free-wipes-and-retires', '''main:
    p: _sov_heap_alloc(32)
    _sov_secret_lockdown(p,32)
    poke_i64(p,0,165)
    poke_i64(p,24,165)
    _sov_free(p)
    print peek_i64(p,0)
    print peek_i64(p,24)
    print _sov_secret_active()
''', b'0\n0\n0\n') if a.lane == 'x64' else None
        for tag, stores in [('capacity', 'poke_i64(p,-32,8388608)'),
                            ('class', 'poke_i64(p,-24,19)'),
                            ('forged-consistent-class', 'poke_i64(p,-32,8388608)\n    poke_i64(p,-24,19)')]:
            case('corrupt-' + tag, 'main:\n    p: _sov_alloc(32)\n    ' + stores + '\n    _sov_free(p)\n', code=74, diagnostic='corrupt block header')
        case('forged-interior-header', '''main:
    p: _sov_alloc(128)
    poke_i64(p,0,32)
    poke_i64(p,8,1)
    poke_i64(p,24,3544415697643130707)
    _sov_free(p + 32)
''', code=72, diagnostic='unowned')
        for helper in ['_sov_alloc', '_sov_class_alloc', '_sov_bump_alloc']:
            for tag, size in [('negative', '0 - 1'), ('rounding-overflow', '9223372036854775807'), ('large-map-failure', '4611686018427387904')]:
                case(helper + '-' + tag, f'main:\n    p: {helper}({size})\n    print 999\n', code=3, diagnostic='out of memory')
        if a.lane == 'x64':
            case('exact-10M-x16-192MiB', '''main:
    i: 0
    as long as i < 10000000
        p: _sov_alloc(16)
        i: i + 1
    print i
''', code=3, diagnostic='sovren: out of memory (192 MiB)\n', cap=192 * 1024**2)
        case('nested-keep-all-ancestors', '''main:
    _sov_arena_save()
    _sov_arena_save()
    _sov_arena_save()
    p: _sov_bump_alloc(32)
    poke_i64(p,0,77)
    keep(p)
    _sov_arena_restore()
    q: _sov_bump_alloc(32)
    poke_i64(q,0,91)
    _sov_arena_restore()
    q: _sov_bump_alloc(32)
    poke_i64(q,0,92)
    _sov_arena_restore()
    q: _sov_bump_alloc(32)
    poke_i64(q,0,93)
    print peek_i64(p,0)
''', b'77\n')
        case('nonsecret-scope-retains-payload', '''main:
    _sov_arena_save()
    p: _sov_bump_alloc(32)
    poke_i64(p,0,165)
    _sov_arena_restore()
    print peek_i64(p,0)
    print _sov_arena_scopes()
''', b'165\n0\n')
        case('secret-scope-wipes', '''main:
    _sov_arena_save()
    p: _sov_bump_alloc(32)
    _sov_secret_lockdown(p,32)
    poke_i64(p,0,165)
    _sov_arena_restore()
    print peek_i64(p,0)
    print _sov_secret_active()
''', b'0\n1\n') if a.lane == 'x64' else None
        case('balanced-8193-marks', '''main:
    before: _sov_arena_depth()
    i: 0
    as long as i < 8193
        _sov_arena_save()
        _sov_bump_alloc(16)
        i: i + 1
    print _sov_arena_depth() - before
    i: 0
    as long as i < 8193
        _sov_arena_restore()
        i: i + 1
    print _sov_arena_depth() is before
    print _sov_arena_scopes()
''', b'8193\n1\n0\n')
        case('large-extent-stability-and-reclamation', '''main:
    p: _sov_bump_alloc(32)
    poke_i64(p,0,77)
    before: _sov_span_count()
    _sov_arena_save()
    q: _sov_bump_alloc(268435457)
    poke_byte(q,0,91)
    poke_byte(q,268435456,92)
    print peek_byte(q,0)
    print peek_byte(q,268435456)
    print peek_i64(p,0)
    print _sov_span_count() - before
    print _sov_arena_overflow_count()
    _sov_arena_restore()
    print _sov_span_count() is before
    print _sov_arena_overflow_count()
    print peek_i64(p,0)
''', b'91\n92\n77\n1\n1\n1\n0\n77\n')
        case('overflow-keep-all-ancestors', '''main:
    _sov_arena_save()
    _sov_arena_save()
    p: _sov_bump_alloc(268435457)
    poke_i64(p,0,77)
    keep(p)
    _sov_arena_restore()
    _sov_arena_restore()
    print peek_i64(p,0)
    print _sov_arena_overflow_count()
''', b'77\n1\n')
        # The initial heap mmap is deliberately failed after discovering its
        # syscall occurrence, rather than failing TLS or filter allocation.
        if a.lane == 'x64' and a.only in (None, 'initial-heap-mmap-ENOMEM'):
            image = case('initial-mapping-control', 'main:\n    p: _sov_alloc(16)\n    print p > 0\n', b'1\n')
            if image:
                trace = scratch / 'initial-mapping.trace'
                command = ['strace', '-qq', '-e', 'trace=mmap', '-o', str(trace), str(image)]
                observed = subprocess.run(command, capture_output=True, timeout=15)
                lines = [line for line in trace.read_text().splitlines() if line.startswith('mmap(')]
                occurrence = next(i + 1 for i, line in enumerate(lines) if ', 16777216,' in line)
                command = ['strace', '-qq', '-e', 'trace=mmap', '-e', f'inject=mmap:error=ENOMEM:when={occurrence}', '-o', str(trace), str(image)]
                failed = subprocess.run(command, capture_output=True, timeout=15)
                rows.append(dict(id='initial-heap-mmap-ENOMEM', command=command, trace=trace.read_text(), exit=failed.returncode,
                                 stderr=failed.stderr.decode(errors='replace'), passed=failed.returncode == 3 and b'out of memory' in failed.stderr and b'INJECTED' in trace.read_bytes()))
        if a.lane == 'x64' and a.only in (None, 'churn-1M-x32-timed', 'churn-1M-x32-inprocess'):
            os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
            # Independently time the exact public allocator/free workload. Use
            # a paired empty loop to subtract process startup, and report the
            # samples and RSS instead of relying on a single benchmark result.
            churn_source = '''use mem
main:
    i: 0
    as long as i < 1000000
        p: mem_new(32)
        mem_free(p)
        i: i + 1
    print i
'''
            empty_source = '''main:
    i: 0
    as long as i < 1000000
        i: i + 1
    print i
'''
            images = {}
            for name, source in [('churn-1M-x32', churn_source), ('empty-loop-1M', empty_source)]:
                src, image = scratch / (name + '.sov'), scratch / name
                src.write_text(source)
                command = [*prefix, str(a.compiler.resolve()), str(src), '-o', str(image), '--unsafe']
                compiled = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=60)
                if compiled.returncode:
                    rows.append(dict(id=name, compile_command=command, compile_exit=compiled.returncode,
                                     compile_stderr=compiled.stderr.decode(errors='replace'), passed=False))
                else:
                    images[name] = image
            if len(images) == 2:
                def samples(image, count):
                    values = []
                    for _ in range(count):
                        start = time.perf_counter_ns()
                        run = subprocess.run([str(image)], cwd=scratch, capture_output=True, timeout=60)
                        values.append(time.perf_counter_ns() - start)
                        if (run.returncode, run.stdout) != (0, b'1000000\n'):
                            raise RuntimeError((image.name, run.returncode, run.stdout, run.stderr))
                    return values

                for image in images.values():
                    for _ in range(3):
                        subprocess.run([str(image)], cwd=scratch, capture_output=True, timeout=60, check=True)
                churn_ns = samples(images['churn-1M-x32'], 11)
                empty_ns = samples(images['empty-loop-1M'], 11)
                rss_run = subprocess.run(['/usr/bin/time', '-f', 'SOVREN_RSS_KB=%M', str(images['churn-1M-x32'])],
                                         cwd=scratch, capture_output=True, timeout=60)
                match = re.search(rb'SOVREN_RSS_KB=(\d+)', rss_run.stderr)
                rss_kb = int(match.group(1)) if match else None
                churn_ms = max(statistics.median(churn_ns) - statistics.median(empty_ns), 0) / 1e6
                rows.append(dict(id='churn-1M-x32-timed',
                                 timed_command=[str(images['churn-1M-x32'])],
                                 control_command=[str(images['empty-loop-1M'])],
                                 warmups_per_image=3, samples=11,
                                 churn_elapsed_ns=churn_ns, empty_loop_elapsed_ns=empty_ns,
                                 median_churn_elapsed_ns=statistics.median(churn_ns),
                                 median_empty_loop_elapsed_ns=statistics.median(empty_ns),
                                 adjusted_churn_ms=churn_ms, target_ms=8.0, rss_kb=rss_kb,
                                 rss_target_kb=1024,
                                 passed=rss_run.returncode == 0 and rss_kb is not None and
                                        churn_ms <= 8.0 and rss_kb <= 1024))
            inprocess_source = '''use mem
now ts:
    if syscall(228,1,ts,0,0,0,0) is not 0
        return 0 - 1
    return peek_i64(ts,0) * 1000000000 + peek_i64(ts,8)
new_clock:
    return syscall(9,0,4096,3,34,0 - 1,0)
main:
    clock: new_clock()
    if clock < 0
        return 90
    start: now(clock)
    if start < 0
        return 91
    i: 0
    as long as i < 1000000
        p: mem_new(32)
        mem_free(p)
        i: i + 1
    finish: now(clock)
    if finish < 0
        return 92
    elapsed: finish - start
    print elapsed
    print i
'''
            src, image = scratch / 'churn-inprocess.sov', scratch / 'churn-inprocess'
            src.write_text(inprocess_source)
            command = [str(a.compiler.resolve()), str(src), '-o', str(image), '--unsafe']
            compiled = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=60)
            row = dict(id='churn-1M-x32-inprocess', source=inprocess_source,
                       source_sha256=digest(src.read_bytes()), compile_command=command,
                       compile_exit=compiled.returncode, compile_stderr=compiled.stderr.decode(errors='replace'))
            rows.append(row)
            if compiled.returncode:
                row['passed'] = False
            else:
                values = []
                for _ in range(11):
                    try:
                        observed = subprocess.run([str(image)], cwd=scratch, capture_output=True, timeout=15)
                    except subprocess.TimeoutExpired:
                        row.update(passed=False, timeout=True)
                        break
                    output = observed.stdout.splitlines()
                    if observed.returncode != 0 or len(output) != 2 or output[1] != b'1000000':
                        raise RuntimeError((observed.returncode, observed.stdout, observed.stderr))
                    values.append(int(output[0]))
                rss_run = subprocess.run(['/usr/bin/time', '-f', 'SOVREN_RSS_KB=%M', str(image)],
                                         cwd=scratch, capture_output=True, timeout=60)
                match = re.search(rb'SOVREN_RSS_KB=(\d+)', rss_run.stderr)
                rss_kb = int(match.group(1)) if match else None
                row.update(image_sha256=digest(image.read_bytes()), execute_command=[str(image)],
                           samples_ns=values, median_ns=statistics.median(values), target_ns=8000000,
                           timing='CLOCK_MONOTONIC inside exact 1M loop; first allocation and loop overhead included',
                           rss_kb=rss_kb, rss_target_kb=1024,
                           passed=len(values) == 11 and all(n > 0 for n in values) and statistics.median(values) <= 8000000 and
                                  rss_run.returncode == 0 and rss_kb is not None and rss_kb <= 1024)
    inputs = ['tools/fast/rt.sov', 'tools/fast/rt_arm64.sov', 'tools/fast/native_core.sov', 'tools/fast/native_core_arm64.sov', 'tools/fast/kernels_small_runtime.S', 'tools/fast/runtime_memory_acceptance.py']
    if not rows:
        raise SystemExit('no acceptance row matched --only')
    git_env = os.environ.copy()
    gitfile = ROOT / '.git'
    if gitfile.is_file():
        match = re.search(r'^gitdir:\s*(.+)$', gitfile.read_text().strip(), re.M)
        if match:
            gitdir = match.group(1).replace('\\', '/')
            winpath = re.match(r'^([A-Za-z]):/(.*)$', gitdir)
            if winpath:
                gitdir = '/mnt/' + winpath.group(1).lower() + '/' + winpath.group(2)
            git_env['GIT_DIR'] = gitdir
            git_env['GIT_WORK_TREE'] = str(ROOT)
    git_run = lambda *args: subprocess.check_output(['git', *args], cwd=ROOT, env=git_env, text=True)
    report = dict(schema=1, lane=a.lane, selected_case=a.only,
                  commit=git_run('rev-parse', 'HEAD').strip(),
                  dirty_state=git_run('status', '--porcelain'),
                  input_sha256={name: digest((ROOT / name).read_bytes()) for name in inputs}, compiler_sha256=digest(a.compiler.read_bytes()),
                  runner=dict(kernel=platform.release(), machine=platform.machine(), affinity=sorted(os.sched_getaffinity(0)),
                              cpu=next((line.split(':', 1)[1].strip() for line in Path('/proc/cpuinfo').read_text().splitlines() if line.startswith('model name')), 'unknown')),
                  timing_claim=any(row.get('id') == 'churn-1M-x32-timed' for row in rows),
                  no_persisted_result_cache=True, rows=rows, passed=all(row.get('passed', False) for row in rows),
                  limits='ARM is user-QEMU only; live mlock and dumpability require target kernels. Eight-physical-core scaling is separate.')
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=2) + '\n')
    print(f"{sum(row.get('passed', False) for row in rows)}/{len(rows)} passed")
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
