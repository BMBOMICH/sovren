#!/usr/bin/env python3
"""Rebuild all modular backends and cores before replacing installation files.

Every backend must reach consecutive raw-equal generated images. Both cores
must also be generated twice. A later failure leaves the original backend,
index, generated sources and cores intact. ARM64 on an x64 host requires an
explicit full-system Linux guest; QEMU user mode is not a sandbox fallback.
"""
import argparse
import json
from pathlib import Path
import platform
import shutil
import sys
import tempfile

from driver_packs import backend, INDEX, ROOT, sha
from promotion import publish
sys.path.insert(0, str(ROOT / 'tools'))
from rebuild_fleet import BuildFailure, handle_termination, positive_timeout, read_output, run_step


def e_machine(path):
    try:
        h = Path(path).read_bytes()[:20]
    except OSError:
        return None
    return int.from_bytes(h[18:20], 'little') if h[:6] == b'\x7fELF\x02\x01' else None


def chain(tag, source, shipped, machine, work, *, kernel=None, timeout=15):
    """Return a private fixed-point candidate; never replace the seed."""
    if e_machine(shipped) != machine:
        raise BuildFailure(f'{tag}: wrong seed ELF machine')
    work.mkdir(parents=True, exist_ok=False)
    previous = Path(shipped)
    generated = []
    for number in range(1, 9):
        output = work / f'gen{number}'
        if machine == 183 and platform.machine() not in ('aarch64', 'arm64'):
            if kernel is None:
                raise BuildFailure('ARM64 rebuild requires native Linux ARM64 or --arm64-kernel')
            sys.path.insert(0, str(ROOT / 'tools/verification'))
            from arm64_guest import run_guest
            inputs = {'compiler': previous, 'source.sov': source,
                      'tools/fast/rt_arm64.sov': ROOT / 'tools/fast/rt_arm64.sov',
                      'library/sys.sov': ROOT / 'library/sys.sov'}
            command = ['/job/compiler', 'source.sov', '-o', 'output', '--unsafe', '--allow-fs']
            rows, artifacts = run_guest(kernel=kernel, inputs=inputs, commands=[command],
                exports=['output'], evidence=work / f'guest{number}', command_timeout=timeout)
            if rows[0] != dict(status='exit', rc=0, stdout=b'', stderr=b'') or not artifacts[0]:
                raise BuildFailure(f'{tag} gen{number}: failed guest compiler: {rows[0]!r}')
            output.write_bytes(artifacts[0])
        else:
            run_step([str(previous), str(source), '-o', str(output), '--unsafe', '--allow-fs'],
                     cwd=ROOT, timeout=timeout)
        if output.exists() and output.stat().st_size > 64 << 20:
            raise BuildFailure(f'{tag} gen{number}: output exceeds compiler safety size limit')
        data = read_output(output)
        if e_machine(output) != machine:
            raise BuildFailure(f'{tag} gen{number}: wrong output ELF machine')
        output.chmod(0o755)
        generated.append(data)
        print(f'{tag} gen{number}: {len(data)} B {sha(output)}', flush=True)
        # A seed match alone is insufficient: require two freshly produced
        # images with independent output paths and successful compiler exits.
        if len(generated) >= 2 and generated[-2] == data:
            return output
        previous = output
    raise BuildFailure(f'{tag}: UNSTABLE after eight generations')


def rebuild(work, *, kernel=None, timeout=15):
    engines = {}
    for host, source, machine in (
            ('linux-x64', 'tools/fast/native_core.sov', 62),
            ('linux-arm64', 'tools/fast/native_core_arm64.sov', 183)):
        engines[host] = chain(host, ROOT / source, backend(host), machine, work / host,
                              kernel=kernel, timeout=timeout)
    data = json.loads(INDEX.read_bytes())
    updates = [];result={}
    for host,candidate in engines.items():
        selected=[row for row in data['images'] if row['host']==host and row['executable']==str(backend(host).relative_to(ROOT))]
        if len(selected)!=1:raise BuildFailure('missing or ambiguous standalone entry: '+host)
        selected[0].update(bytes=candidate.stat().st_size,sha256=sha(candidate))
        updates.append((backend(host),read_output(candidate),0o755))
        result[host]=dict(bytes=candidate.stat().st_size,sha256=sha(candidate),fixed_point=True)
    updates.append((INDEX,(json.dumps(data,indent=2)+'\n').encode(),0o644))
    publish(updates)
    return result



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--arm64-kernel', type=Path)
    parser.add_argument('--timeout', type=positive_timeout, default=15)
    args = parser.parse_args()
    handle_termination()
    if args.arm64_kernel and not args.arm64_kernel.is_file():
        parser.error('missing ARM64 kernel')
    if args.arm64_kernel and (args.timeout > 120 or int(args.timeout) != args.timeout):
        parser.error('guest deadline must be integral 1..120 seconds')
    try:
        with tempfile.TemporaryDirectory(prefix='sov-modular-rebuild-') as temp:
            result = rebuild(Path(temp), kernel=args.arm64_kernel, timeout=args.timeout)
        print(json.dumps(result, indent=2))
        return 0
    except (BuildFailure, OSError, ValueError, RuntimeError) as error:
        print('FAIL: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
