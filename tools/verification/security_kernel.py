#!/usr/bin/env python3
"""Observe ELF ASLR and actual RX/RW/stack enforcement on target kernels.

Only a named helper is replaced for the permission-fault probes. Each denied
case has an otherwise identical image with that one permission relaxed as a
positive control. These mutants are test inputs, never promoted artifacts.
"""
import argparse
import gzip
import hashlib
from pathlib import Path
import platform
import resource
import shutil
import stat
import struct
import subprocess
import tempfile

from kernel_seccomp import newc
from security_common import ROOT, file_at, floor, receipt, run, sha
from security_image_probe import LANES, observer

NAMES = ('aslr', 'unmodified', 'write-rx-denied', 'write-rx-control',
         'exec-stack-denied', 'exec-stack-control', 'exec-rw-denied', 'exec-rw-control')
SECRET_CAPABILITIES = {
    'secret-default': (False, False),
    'secret-net-only': (True, False),
    'secret-fs-only': (False, True),
    'secret-allowed': (True, True),
}
SECRET_NAMES = tuple(SECRET_CAPABILITIES)
SOURCE = '''counter: 41
probe x:
    unsafe:
        return syscall(9999,x,0,0,0,0,0)
main argc argv:
    counter: counter + argc
    unsafe:
        ignored: probe(argc)
    print counter
    return 0
'''
ASLR = '''anchor:
    return 42
main:
    unsafe:
        print addr_of anchor
        return 0
'''


def arm_code(d, name, text):
    source, obj, raw = d/(name+'.S'), d/(name+'.o'), d/(name+'.bin')
    source.write_text('.text\n.global probe\nprobe:\n' + text)
    run(['aarch64-linux-gnu-gcc', '-c', source, '-o', obj])
    run(['aarch64-linux-gnu-objcopy', '-O', 'binary', '-j', '.text', obj, raw])
    return raw.read_bytes()


def permission(data, kind, address, flags):
    phoff = struct.unpack_from('<Q', data, 32)[0]
    stride, count = struct.unpack_from('<HH', data, 54)
    found = []
    for index in range(count):
        at = phoff + index*stride
        typ, _, _, va, _, _, size, _ = struct.unpack_from('<IIQQQQQQ', data, at)
        if typ == kind and (address is None or va <= address < va+size):
            found.append(at)
    assert len(found) == 1, (kind, address, found)
    struct.pack_into('<I', data, found[0]+4, flags)
    return found[0]+4


def build(d, arch):
    cc_path, core_path, prefix = LANES[arch]
    cc = ROOT/cc_path
    source = d/'permission.sov'; source.write_text(SOURCE)
    build_image = observer(d, arch, ['probe', 'main'])
    image = d/'unmodified'
    symbols = build_image(source, image)
    info = floor(image); data = image.read_bytes()
    at = file_at(info, info['entry']) + symbols['probe']
    probe_va = info['entry'] + symbols['probe']
    rw = next(s for s in info['segments'] if s['type'] == 1 and s['flags'] == 6)
    assert rw['size'] > 408, ('writable segment too small for permission probe', rw)
    data_va = rw['addr'] + 400
    data_at = file_at(info, data_va)
    if arch == 'x64':
        write = bytes.fromhex('f30f1efa488d0506000000c6000031c0c390')
        stack = bytes.fromhex('f30f1efa4883ec10c60424c34889e0ffd04883c41031c0c3')
        execute_rw = bytes.fromhex('f30f1efa488d05') + struct.pack('<i', data_va-(probe_va+11)) + bytes.fromhex('ffe0')
        landing = bytes.fromhex('f30f1efac3')
    else:
        write = arm_code(d, 'write-rx', ' bti c\n adr x9,target\n str wzr,[x9]\n mov x0,#0\n ret\ntarget: .word 0\n')
        stack = arm_code(d, 'exec-stack', ' bti c\n sub sp,sp,#16\n str x30,[sp,#8]\n mov w9,#0x03c0\n movk w9,#0xd65f,lsl #16\n str w9,[sp]\n mov x9,sp\n blr x9\n ldr x30,[sp,#8]\n add sp,sp,#16\n mov x0,#0\n ret\n')
        delta = data_va-(probe_va+4)
        assert -(1 << 20) <= delta < (1 << 20)
        adr = 0x10000009 | ((delta & 3) << 29) | (((delta >> 2) & 0x7ffff) << 5)
        execute_rw = struct.pack('<3I', 0xd503245f, adr, 0xd61f0120)
        landing = struct.pack('<2I', 0xd503245f, 0xd65f03c0)
    rows = []
    for name, patch, kind, target in (
            ('write-rx', write, 1, probe_va), ('exec-stack', stack, 0x6474e551, None),
            ('exec-rw', execute_rw, 1, data_va)):
        assert at+len(patch) <= file_at(info, info['entry'])+symbols['main'], (name, 'helper overflow')
        denied = bytearray(data)
        denied[at:at+len(patch)] = patch
        if name == 'exec-rw': denied[data_at:data_at+len(landing)] = landing
        control = bytearray(denied)
        changed = permission(control, kind, target, 7)
        assert sum(a != b for a, b in zip(denied, control)) == 1
        for suffix, content in (('denied', denied), ('control', control)):
            path = d/(name+'-'+suffix); path.write_bytes(content); path.chmod(0o700)
        rows.append(dict(case=name, production_image_sha256=sha(image), helper_offset=at,
                         helper_va=probe_va, injected_hex=patch.hex(), permission_control_offset=changed,
                         denied_sha256=sha(d/(name+'-denied')), control_sha256=sha(d/(name+'-control'))))
    src = d/'aslr.sov'; src.write_text(ASLR)
    run([*prefix, cc, src, '-o', d/'aslr'])
    secret_source = ROOT/'tests/gates/fixtures/security/kernel_privacy.sov'
    secret_copy = d/'secret-runtime.sov'; secret_copy.write_bytes(secret_source.read_bytes())
    for name in SECRET_NAMES:
        run([*prefix, cc, secret_copy, '-o', d/name])
    return dict(architecture=arch, compiler_sha256=sha(cc), core_sha256=sha(ROOT/core_path),
                source_sha256=sha(source), aslr_source_sha256=sha(src),
                secret_source_sha256=sha(secret_source), secret_images={n:sha(d/n) for n in SECRET_NAMES},
                observer_matches_production=True, images={n:sha(d/n) for n in (*NAMES,*SECRET_NAMES)}, mutations=rows)


def execute_native(d):
    results = []
    for name in (*NAMES, *SECRET_NAMES):
        for sample in range(8 if name == 'aslr' else 1):
            command = [d/name]
            if name in SECRET_CAPABILITIES:
                allow_net, allow_fs = SECRET_CAPABILITIES[name]
                if allow_net: command.append('--allow-net')
                if allow_fs: command.append('--allow-fs')
            result = subprocess.run(command, capture_output=True, timeout=10)
            code = result.returncode if result.returncode >= 0 else 128-result.returncode
            results.append(dict(case=name, sample=sample, status=code,
                                command=list(map(str,command)),
                                stdout=result.stdout.decode(errors='replace'), stderr=result.stderr.decode(errors='replace')))
    return results, dict(kernel=platform.release(), machine=platform.machine(), mode='native-target-kernel')


def execute_vm(d, kernel, expected_hash, qemu):
    assert sha(kernel) == expected_hash, 'ARM64 kernel fixture hash mismatch'
    init = d/'init'
    run(['aarch64-linux-gnu-gcc', '-Os', '-static', '-s', ROOT/'tools/verification/security_kernel_guest.c', '-o', init])
    entries = [('dev', stat.S_IFDIR|0o755, b'', 0, 0), ('dev/console', stat.S_IFCHR|0o600, b'', 5, 1),
               ('dev/null', stat.S_IFCHR|0o666, b'', 1, 3)]
    for name in ('init', *NAMES, *SECRET_NAMES): entries.append((name, stat.S_IFREG|0o755, (d/name).read_bytes(), 0, 0))
    rd = d/'initrd'; rd.write_bytes(newc(entries))
    boot = kernel
    if kernel.read_bytes()[:2] == b'\x1f\x8b':
        boot = d/'Image'; boot.write_bytes(gzip.decompress(kernel.read_bytes()))
    boot_command = [qemu, '-machine', 'virt', '-cpu', 'cortex-a57', '-accel', 'tcg', '-m', '512', '-smp', '1',
               '-nographic', '-no-reboot', '-nic', 'none', '-kernel', boot, '-initrd', rd, '-append',
               'console=ttyAMA0 rdinit=/init panic=-1 quiet']
    result = subprocess.run(boot_command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    serial = result.stdout.decode(errors='replace').replace('\r', '')
    assert result.returncode == 0 and serial.count('SOVREN-GUEST-DONE') == 1, serial[-3000:]
    lines = serial.splitlines(); rows = []
    for i, line in enumerate(lines):
        if not line.startswith('SOVREN-CASE '): continue
        _, name, sample = line.split()
        command = [f'/{name}']
        if name in SECRET_CAPABILITIES:
            allow_net, allow_fs = SECRET_CAPABILITIES[name]
            if allow_net: command.append('--allow-net')
            if allow_fs: command.append('--allow-fs')
        end = next(j for j in range(i+1, len(lines)) if lines[j].startswith('SOVREN-STATUS '))
        rows.append(dict(case=name, sample=int(sample), status=int(lines[end].split()[-1]),
                         command=command,
                         stdout='\n'.join(lines[i+1:end]) + ('\n' if end > i+1 else ''), stderr=''))
    details = dict(mode='full-system-ARM64-target-kernel', kernel_sha256=sha(kernel), boot_kernel_sha256=sha(boot),
                   init_source_sha256=sha(ROOT/'tools/verification/security_kernel_guest.c'), init_sha256=sha(init),
                   initrd_sha256=sha(rd), serial=serial, command=list(map(str,boot_command)),
                   qemu_sha256=sha(Path(shutil.which(qemu))),
                   qemu_version=run([qemu,'--version']).stdout.decode().splitlines()[0])
    return rows, details


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--mode', choices=['native','vm'], required=True)
    ap.add_argument('--kernel', type=Path)
    ap.add_argument('--kernel-sha256')
    ap.add_argument('--qemu', default='qemu-system-aarch64')
    ap.add_argument('--output', type=Path, required=True)
    a = ap.parse_args(); resource.setrlimit(resource.RLIMIT_CORE, (0,0))
    arch = 'arm64' if a.mode == 'vm' or platform.machine() in ('aarch64','arm64') else 'x64'
    if a.mode == 'vm' and (not a.kernel or not a.kernel_sha256): ap.error('VM mode requires a hash-pinned ARM64 kernel')
    with tempfile.TemporaryDirectory(prefix='security-kernel-') as td:
        d = Path(td); inputs = build(d, arch)
        rows, execution = execute_native(d) if a.mode == 'native' else execute_vm(d,a.kernel,a.kernel_sha256,a.qemu)
        assert len(rows) == 19, rows
        addresses = []
        for row in rows:
            name = row['case']
            if name == 'aslr':
                assert row['status'] == 0 and not row['stderr'], row
                addresses.append(int(row['stdout']))
            elif name.endswith('-denied'):
                assert row['status'] == 139 and row['stdout'] == '', row
            elif name in SECRET_NAMES:
                assert row['status'] == 0 and not row['stderr'], row
                values = list(map(int, row['stdout'].split()))
                assert len(values) == 11, (name, values)
                sock, fd, locked, unlocked, dump, nnp, sec, address, wiped, net, fs = values
                allow_net, allow_fs = SECRET_CAPABILITIES[name]
                assert net == int(allow_net) and fs == int(allow_fs), (name, values)
                assert (sock >= 0) == allow_net and (fd >= 0) == allow_fs, (name, values)
                assert locked == unlocked == dump == wiped == 0, (name, values)
                assert nnp == 1 and sec == 2 and address > 0, (name, values)
            else:
                assert row['status'] == 0 and row['stdout'] == '42\n' and not row['stderr'], row
        assert len(set(addresses)) >= 3, ('ASLR addresses did not vary', addresses)
        receipt('S01-target-kernel-permissions', rows, a.output, inputs_extra=inputs, execution=execution,
                aslr=dict(addresses=addresses,distinct=len(set(addresses)),samples=len(addresses)),
                limits=['Permission-relaxed mutants are independent positive controls and are never release artifacts.',
                        'x64 native and ARM full-system target kernels verify seccomp, secret locking, dumpability, no_new_privs and the four explicit capability states.',
                        'Foreign loader/RELRO and physical CET/BTI claims are separate.',
                        'ARM full-system QEMU establishes target-kernel behavior, not native physical hardware qualification.'])


if __name__ == '__main__': main()
