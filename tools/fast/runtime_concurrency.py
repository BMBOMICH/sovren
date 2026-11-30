#!/usr/bin/env python3
"""Runtime concurrency correctness; timing and physical scaling are separate.

Eight public spawn workers each perform exactly 100,000 operations. Channels
hold every worker live before release. A Python oracle checks the complete
atomic ticket sum and independent allocator/TLS state. Lock races use eight
independent OS processes and a private directory. ARM is user-QEMU evidence.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import selectors
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
WORKERS = 8
OPERATIONS = 100000


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', required=True)
    parser.add_argument('--lane', choices=['x86', 'arm'], required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    compiler = (ROOT / args.compiler).resolve()
    prefix = [] if args.lane == 'x86' else ['qemu-aarch64']
    checks = []
    builds = []

    def run(command, **kwargs):
        return subprocess.run(['timeout', '-k', '2s', '45s', *map(str, command)],
                              cwd=ROOT, capture_output=True, timeout=48, **kwargs)

    with tempfile.TemporaryDirectory(prefix='sov-runtime-concurrency-') as directory:
        tmp = Path(directory)

        def build(name, source, flags=()):
            src, image = tmp / (name + '.sov'), tmp / name
            src.write_text(source)
            command = [*prefix, compiler, src, '-o', image, *flags]
            result = run(command)
            assert result.returncode == 0, (name, result.returncode, result.stderr)
            builds.append(dict(name=name, source_sha256=sha(src.read_bytes()),
                               image_sha256=sha(image.read_bytes()),
                               command=list(map(str, command))))
            return image

        def execute(name, source, expected):
            image = build(name, source)
            command = [*prefix, image]
            result = run(command)
            assert result.returncode == 0, (name, result.returncode, result.stderr)
            expected = expected(result.stdout) if callable(expected) else expected
            assert result.stdout == expected, (name, result.stdout, expected)
            checks.append(dict(id=name, operations_per_worker=OPERATIONS,
                               workers=WORKERS, run_command=list(map(str, command)),
                               exit=result.returncode, stdout_sha256=sha(result.stdout),
                               expected_stdout_sha256=sha(expected), passed=True))

        spawn = '\n'.join(f'    t{i}: spawn(worker,p,{i},ready,release)' for i in range(WORKERS))
        barrier = ('    repeat 8:\n        value: recv(ready)\n'
                   '    repeat 8:\n        send(release,1)\n')
        joins = ' + '.join(f'join(t{i})' for i in range(WORKERS))
        atomic = '''worker p id ready chan[i64] release chan[i64]:
    send(ready,id)
    value: recv(release)
    unsafe:
        total: 0
        repeat 100000:
            total: total + atomic_add(p,1)
        return total
main:
    unsafe:
        p: _sov_heap_alloc(8)
        atomic_store(p,0)
    ready: chan(i64,8)
    release: chan(i64,8)
''' + spawn + '\n' + barrier + f'''    print {joins}
    unsafe:
        print atomic_load(p)
        _sov_free(p)
'''
        count = WORKERS * OPERATIONS
        execute('public-eight-x100k-atomic-tickets', atomic,
                f'{count * (count - 1) // 2}\n{count}\n'.encode())
        checks[-1].update(expected_atomic_count=count,
                          expected_ticket_sum=count * (count - 1) // 2)

        gettid = 186 if args.lane == 'x86' else 178
        allocator = '''worker p id ready chan[i64] release chan[i64]:
    unsafe:
        tls: _sov_tls_base()
        base: _sov_heap_base()
        anchor: _sov_heap_alloc(32)
        poke_i64(anchor,0,id + 100)
        poke_i64(p,id * 32,tls)
        poke_i64(p,id * 32 + 8,base)
        poke_i64(p,id * 32 + 16,anchor)
        poke_i64(p,id * 32 + 24,syscall(GETTID,0,0,0,0,0,0))
    send(ready,id)
    value: recv(release)
    unsafe:
        i: 0
        as long as i < 100000
            block: _sov_heap_alloc(32)
            poke_i64(block,0,id)
            poke_i64(block,24,i)
            if peek_i64(block,0) is not id or peek_i64(block,24) is not i
                return 0 - 1
            _sov_free(block)
            i: i + 1
        if peek_i64(anchor,0) is not id + 100
            return 0 - 2
        if _sov_tls_base() is not tls or _sov_heap_base() is not base
            return 0 - 3
        _sov_free(anchor)
        return i
main:
    unsafe:
        p: _sov_heap_alloc(256)
    ready: chan(i64,8)
    release: chan(i64,8)
'''.replace('GETTID', str(gettid)) + spawn + '\n' + barrier + f'''    print {joins}
    unsafe:
        i: 0
        as long as i < 32
            print peek_i64(p,i * 8)
            i: i + 1
        _sov_free(p)
'''

        identities = {}

        def allocator_oracle(stdout):
            values = list(map(int, stdout.splitlines()))
            assert len(values) == 33 and values[0] == count, values
            for field in range(4):
                cells = values[1 + field::4]
                assert len(cells) == 8 and min(cells) > 0 and len(set(cells)) == 8, (field, cells)
                identities[('tls', 'heap_base', 'live_anchor', 'linux_thread_id')[field]] = cells
            return stdout

        execute('public-eight-x100k-allocator-tls', allocator, allocator_oracle)
        checks[-1].update(expected_allocation_count=count, independent_worker_state=identities)
        lock = tmp / 'owner.lock'
        locker = build('lock-race', f'''use lock
main:
    unsafe:
        signal: _sov_heap_alloc(1)
        if sys_read(0,signal,1) is not 1
            return 91
        held: lock_take("{lock}")
        if held is 0
            sys_write(1,"0\\n",2)
            return 0
        sys_write(1,"1\\n",2)
        if sys_read(0,signal,1) is not 1
            return 92
        if lock_drop("{lock}") is 1
            sys_write(1,"1\\n",2)
        if not
            sys_write(1,"0\\n",2)
        return 0
''', ('--allow-fs',))
        dropper = build('foreign-lock-drop', f'use lock\nmain:\n    print lock_drop("{lock}")\n', ('--unsafe', '--allow-fs'))

        def read_line(process):
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                assert selector.select(20), 'lock child stdout timeout'
                value = os.read(process.stdout.fileno(), 2)
                assert value in (b'0\n', b'1\n'), value
                return value

        for replacement in (False, True):
            processes = []
            try:
                for _ in range(WORKERS):
                    processes.append(subprocess.Popen([*prefix, str(locker)], cwd=ROOT,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE))
                for process in processes:
                    process.stdin.write(b'x')
                    process.stdin.flush()
                outcomes = [read_line(process) for process in processes]
                assert outcomes.count(b'1\n') == 1, outcomes
                owner = processes[outcomes.index(b'1\n')]
                before = lock.stat()
                token = lock.read_bytes()
                assert token.strip() == str(owner.pid).encode(), (token, owner.pid)
                foreign = run([*prefix, dropper])
                assert (foreign.returncode, foreign.stdout) == (0, b'0\n')
                assert (lock.stat().st_ino, lock.read_bytes()) == (before.st_ino, token)
                if replacement:
                    lock.rename(tmp / 'held-original.lock')
                    lock.write_bytes(token)
                    replaced = lock.stat().st_ino
                    assert replaced != before.st_ino
                owner.stdin.write(b'x')
                owner.stdin.flush()
                dropped = read_line(owner)
                assert dropped == (b'0\n' if replacement else b'1\n'), dropped
                for process in processes:
                    assert process.wait(timeout=10) == 0
                    assert process.stderr.read() == b''
                if replacement:
                    assert lock.stat().st_ino == replaced and lock.read_bytes() == token
                    lock.unlink()
                else:
                    assert not lock.exists()
                checks.append(dict(id='owner-lock-replacement' if replacement else 'owner-lock-eight-process-race',
                                   contenders=WORKERS, successful_acquisitions=1,
                                   owner_pid=owner.pid, foreign_drop_refused=True,
                                   replacement_preserved=replacement, passed=True))
            finally:
                for process in processes:
                    if process.poll() is None:
                        process.kill()
                    process.wait(timeout=10)

    report = dict(schema=1, lane=args.lane, compiler_sha256=sha(compiler.read_bytes()),
                  gate_sha256=sha(Path(__file__).read_bytes()), builds=builds, checks=checks,
                  runner=dict(platform=platform.platform(), kernel=platform.release()),
                  scope='Correctness only; public spawn lifecycle and O_EXCL process races. ARM is Linux user-QEMU, not native/kernel qualification. New exact-count fixtures do not recover historical missing source or certify scaling.',
                  passed=True, no_persisted_result_cache=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(f'{len(checks)}/{len(checks)} runtime concurrency controls passed ({args.lane})', flush=True)


if __name__ == '__main__':
    main()
