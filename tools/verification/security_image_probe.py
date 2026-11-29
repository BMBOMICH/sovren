"""Locate named emitted tasks without changing their generated image bytes.

The temporary compiler only prints existing symbol metadata after compile_src.
Every caller must compare its output to the unchanged distributed compiler.
"""
from pathlib import Path
from security_common import ROOT, run
from security_sources import compiler_source

LANES = {
    'x64': ('compilers/linux/compiler', 'tools/fast/native_core.sov', []),
    'arm64': ('compilers/linux/arm64/compiler.arm64', 'tools/fast/native_core_arm64.sov', ['qemu-aarch64']),
}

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
