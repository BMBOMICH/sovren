"""Locate named emitted tasks without changing their generated image bytes.

The temporary compiler only prints existing symbol metadata after compile_src.
Every caller must compare its output to the unchanged distributed compiler.
"""
from pathlib import Path
import os
import platform
import re
import struct
from security_common import ROOT, run
from security_sources import compiler_source

LANES = {
    'x64': ('compilers/linux/compiler', 'tools/fast/native_core.sov', []),
    'arm64': ('compilers/linux/arm64/compiler.arm64', 'tools/fast/native_core_arm64.sov',
              [] if platform.system() == 'Linux' and platform.machine().lower() in ('aarch64', 'arm64')
              else ['qemu-aarch64']),
}

def x64_cookie_checks(body):
    """Return cookie displacements only after proving the failure edge is UD2."""
    checks = []
    pattern = (bytes.fromhex('4c8b1d') + b'.{4}(?:' + bytes.fromhex('4931eb4c399d') +
               b'(.{4})|' + bytes.fromhex('4c339d') + b'(.{4})' + bytes.fromhex('4939eb') + b')')
    for match in re.finditer(pattern, body, re.S):
        at = match.end()
        if body[at:at+4] == bytes.fromhex('74020f0b'):
            pass
        elif body[at:at+2] == bytes.fromhex('0f85'):
            assert at + 6 <= len(body), 'truncated cookie failure branch'
            target = at + 6 + struct.unpack_from('<i', body, at+2)[0]
            assert 0 <= target <= len(body)-2 and body[target:target+2] == bytes.fromhex('0f0b'), 'cookie failure does not land on UD2'
        else:
            raise AssertionError('missing cookie failure branch')
        checks.append(match[1] if match[1] is not None else match[2])
    return checks
for _arch, _env in (('x64', 'SOVREN_SECURITY_X64_COMPILER'),
                    ('arm64', 'SOVREN_SECURITY_ARM64_COMPILER')):
    if os.environ.get(_env):
        _binary, _core, _prefix = LANES[_arch]
        LANES[_arch] = (os.environ[_env], _core, _prefix)

def observer(directory, arch, names):
    binary, core, prefix = LANES[arch]
    source = compiler_source(ROOT / core)
    needle = '  compile_src(nlen)\n'
    assert source.count(needle) == 1
    probe = ''
    for name in names:
        assert name.isidentifier()
        probe += f'  print val_of(sym_find("{name}",{len(name)}))\n'
    probe += '  print clen\n'
    if arch == 'arm64':
        probe += '  print canary_addr\n'
    src, image = Path(directory)/'observer.sov', Path(directory)/'observer'
    src.write_text(source.replace(needle, needle+probe))
    run([*prefix, ROOT/binary, src, '-o', image, '--unsafe', '--allow-fs'], timeout=180)

    def compile(src, output, flags=()):
        ordinary = Path(directory)/'ordinary-image'
        command = [src, '-o', ordinary, *flags]
        run([*prefix, ROOT/binary, *command], timeout=90)
        built = run([*prefix, image, src, '-o', output, *flags], timeout=90)
        assert output.read_bytes() == ordinary.read_bytes(), 'observer changed emitted image'
        values = list(map(int, built.stdout.split()))
        assert len(values) == len(names)+1+(arch == 'arm64'), values
        return dict(zip([*names, '@end', *(['@checker'] if arch == 'arm64' else [])], values))
    return compile
