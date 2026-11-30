#!/usr/bin/env python3
"""R07 library I/O error and path controls; no cached build/result acceptance.

Portable controls run on x64 or ARM64 user-QEMU. Syscall injection is x64 only;
QEMU host syscalls cannot establish guest-kernel error-path enforcement.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import resource
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(command, cwd=ROOT):
    return subprocess.run(['timeout', '-k', '2s', '20s', *map(str, command)],
                          cwd=cwd, capture_output=True, timeout=23)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', required=True, type=Path)
    parser.add_argument('--lane', choices=['x64', 'arm64-qemu'], default='x64')
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    cc = args.compiler.resolve()
    prefix = [] if args.lane == 'x64' else ['qemu-aarch64']
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    rows = []
    with tempfile.TemporaryDirectory(prefix='sov-io-faults-') as temp:
        td = Path(temp)
        assert td.stat().st_mode & 0o777 == 0o700
        artifacts = {}

        def build(name, source):
            src, image = td / (name + '.sov'), td / name
            src.write_text(source)
            command = [*prefix, cc, src, '-o', image, '--unsafe', '--allow-fs']
            compiled = run(command)
            if compiled.returncode or compiled.stderr or not image.is_file():
                raise RuntimeError((name, compiled.returncode, compiled.stderr.decode(errors='replace')))
            mode = image.stat().st_mode & 0o777
            if mode != 0o755:
                raise RuntimeError((name, 'executable mode', oct(mode)))
            artifacts[name] = dict(source_sha256=sha(src.read_bytes()),
                                   image_sha256=sha(image.read_bytes()), executable_mode=mode,
                                   compile_command=list(map(str, command)))
            return image

        def check(name, image, *, expected=b'0\n', injection=None, target=None,
                  contents=None, absent=False, preserved_inode=None, cwd=ROOT,
                  require_trace=None, trace_facts=None):
            command = [*prefix, image]
            trace = td / (name + '.trace')
            if injection or require_trace:
                command = ['strace', '-qq', '-s', '120', '-o', trace,
                           '-e', 'trace=openat,read,write,close,lseek,fsync,ftruncate,unlink,fchmod',
                           *(['-e', 'inject=' + injection] if injection else []), *command]
            result = run(command, cwd=cwd)
            log = trace.read_text() if trace.exists() else ''
            observed = dict(exit=result.returncode, stdout=result.stdout.decode(errors='replace'),
                            stderr=result.stderr.decode(errors='replace'), stdout_sha256=sha(result.stdout),
                            stderr_sha256=sha(result.stderr), timeout=result.returncode in (124, 137),
                            injected_count=log.count('(INJECTED)'))
            conditions = [result.returncode == 0, result.stdout == expected, not result.stderr]
            if injection:
                conditions.append(observed['injected_count'] == 1)
            if require_trace:
                conditions.append(require_trace in log)
            if trace_facts:
                conditions.extend(fragment in log for fragment in trace_facts)
            if target is not None:
                observed['target_exists'] = target.exists()
                conditions.append(not target.exists() if absent else target.exists())
                if not absent and target.exists():
                    data = target.read_bytes()
                    observed.update(target_size=len(data), target_sha256=sha(data),
                                    target_mode=target.stat().st_mode & 0o777,
                                    target_inode=target.stat().st_ino)
                    if contents is not None:
                        conditions.append(data == contents)
                    if preserved_inode is not None:
                        conditions.append(target.stat().st_ino == preserved_inode)
            row = dict(id=name, command=list(map(str, command)), cwd=str(cwd),
                       injection=injection, expected_exit=0, expected_stdout_sha256=sha(expected),
                       expected_contents_sha256=sha(contents) if contents is not None else None,
                       expected_absent=absent, expected_preserved_inode=preserved_inode,
                       trace=log, trace_sha256=sha(log.encode()), observed=observed,
                       passed=all(conditions))
            rows.append(row)
            print(('PASS' if row['passed'] else 'FAIL'), name, flush=True)

        parents = ['plain', 'a/b', '/name', '/', 'aa/b', './name', '../name', '']
        dirname = build('dirname', 'use file\nmain:\n' + ''.join(
            '    print file_dirname("' + name + '")\n' for name in parents))
        check('dirname-boundaries', dirname, expected=b'.\na\n/\n/\naa\n.\n..\n.\n')

        for operation in ['file_write_all', 'file_append', 'file_write_secret_all',
                          'file_append_secret', 'file_shred']:
            target, link = td / (operation + '-victim'), td / (operation + '-link')
            target.write_bytes(b'preserved-private-data')
            inode = target.stat().st_ino
            link.symlink_to(target)
            call = operation + '("' + str(link) + '"' + (')' if operation == 'file_shred' else ',"bad")')
            image = build('symlink-' + operation, 'use file\nmain:\n    print ' + call + '\n')
            check('nofollow-' + operation, image, target=target, contents=b'preserved-private-data',
                  preserved_inode=inode, require_trace='ELOOP' if not prefix else None)
            rows[-1]['symlink_preserved'] = link.is_symlink()
            rows[-1]['passed'] = rows[-1]['passed'] and link.is_symlink()

        # Both relative one-character parents and root-level names require exact
        # dirname behavior; observe the directory opened by shred, not just stdout.
        (td / 'a').mkdir()
        relative = td / 'a' / 'victim'
        relative.write_bytes(b'private')
        image = build('shred-relative', 'use file\nmain:\n    print file_shred("a/victim")\n')
        check('shred-relative-parent', image, expected=b'1\n', target=relative, absent=True,
              cwd=td, require_trace='"a", O_RDONLY|O_DIRECTORY' if not prefix else None)

        if not prefix:
            if not shutil.which('strace'):
                raise RuntimeError('strace is required for x64 error-path controls')
            payload = b'private'
            target = td / 'shred-target'
            image = build('shred-errors', 'use file\nmain:\n    print file_shred("' + str(target) + '")\n')
            shred_cases = [
                ('open-fails', 'openat:error=EACCES:when=1', payload, False),
                ('seek-fails', 'lseek:error=EIO:when=1', payload, False),
                ('rewind-fails', 'lseek:error=EIO:when=2', payload, False),
                ('write-fails', 'write:error=EIO:when=1', payload, False),
                ('write-zero-progress', 'write:retval=0:when=1', payload, False),
                ('first-sync-fails', 'fsync:error=EIO:when=1', bytes(len(payload)), False),
                ('truncate-fails', 'ftruncate:error=EIO:when=1', bytes(len(payload)), False),
                ('second-sync-fails', 'fsync:error=EIO:when=2', b'', False),
                ('file-close-fails', 'close:error=EIO:when=1', b'', False),
                ('unlink-fails', 'unlink:error=EIO:when=1', b'', False),
                ('directory-open-fails', 'openat:error=EACCES:when=2', None, True),
                ('directory-sync-fails', 'fsync:error=EIO:when=3', None, True),
                ('directory-close-fails', 'close:error=EIO:when=2', None, True),
            ]
            for name, injection, contents, absent in shred_cases:
                target.write_bytes(payload)
                inode = target.stat().st_ino
                check('shred-' + name, image, injection=injection, target=target,
                      contents=contents, absent=absent, preserved_inode=None if absent else inode)
            target.write_bytes(payload)
            check('shred-write-EINTR-retries', image, expected=b'1\n', injection='write:error=EINTR:when=1',
                  target=target, absent=True)

            target = td / 'secret-target'
            image = build('secret-errors', 'use file\nmain:\n    print file_write_secret_all("' + str(target) + '","secret")\n')
            for name, injection, contents in [
                ('open-fails', 'openat:error=EACCES:when=1', None),
                ('mode-fails', 'fchmod:error=EPERM:when=1', b''),
                ('write-fails', 'write:error=EIO:when=1', b''),
                ('write-zero-progress', 'write:retval=0:when=1', b''),
                ('close-fails', 'close:error=EIO:when=1', b'secret'),
                ('write-EINTR-retries', 'write:error=EINTR:when=1', b'secret'),
            ]:
                target.unlink(missing_ok=True)
                check('secret-' + name, image, injection=injection, target=target,
                      contents=contents, absent=contents is None,
                      expected=b'1\n' if name.endswith('retries') else b'0\n')
                if target.exists():
                    rows[-1]['passed'] = rows[-1]['passed'] and target.stat().st_mode & 0o777 == 0o600

            target = td / 'read-target'
            target.write_bytes(b'input')
            image = build('read-errors', 'use file\nmain:\n    p: file_read_all("' + str(target) + '")\n    if p is 0\n        print 0\n    if not\n        print p\n')
            for name, injection in [('read-fails', 'read:error=EIO:when=1'),
                                    ('close-fails', 'close:error=EIO:when=1'),
                                    ('read-EINTR-retries', 'read:error=EINTR:when=1')]:
                check(name, image, injection=injection, target=target, contents=b'input',
                      expected=b'input\n' if name.endswith('retries') else b'0\n')

        report = dict(schema=1, lane=args.lane, kernel=platform.release(),
                      scope='WSL2 Linux x64 syscall injection' if not prefix else 'ARM64 user-QEMU portable behavior only',
                      compiler=str(cc), compiler_sha256=sha(cc.read_bytes()),
                      sources={name: sha((ROOT / name).read_bytes()) for name in
                               ['library/io/file.sov', 'library/os/sys_linux.sov', 'tools/fast/runtime_io_faults.py']},
                      temporary_directory_mode=td.stat().st_mode & 0o777,
                      artifacts=artifacts, no_persisted_result_cache=True,
                      checks=rows, total=len(rows), passed=sum(row['passed'] for row in rows))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + '\n')
        print(str(report['passed']) + '/' + str(report['total']), flush=True)
        return 0 if report['passed'] == report['total'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
