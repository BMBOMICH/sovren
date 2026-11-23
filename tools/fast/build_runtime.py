"""Rebuild the embedded, relocation-free Linux runtime deterministically."""
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parent
scratch = Path('/tmp/m7')
scratch.mkdir(exist_ok=True)
obj, binary = scratch/'runtime.o', scratch/'runtime.bin'
subprocess.run(['as', '--64', '-o', str(obj), str(root/'runtime.s')], check=True)
relocs = subprocess.check_output(['readelf', '-r', str(obj)], text=True)
assert 'There are no relocations' in relocs, relocs
subprocess.run(['objcopy', '-O', 'binary', '--only-section=.text', str(obj), str(binary)], check=True)
blob = binary.read_bytes()
lines = ['/* generated from tools/fast/runtime.s -- build-time only, no runtime deps */',
         f'#define FRT_BLOB_SIZE {len(blob)}',
         f'static const unsigned char FRT_BLOB[{len(blob)}] = {{']
for i in range(0, len(blob), 16):
    lines.append('    ' + ','.join(map(str, blob[i:i+16])) + ',')
lines.append('};')
for line in subprocess.check_output(['nm', '-n', str(obj)], text=True).splitlines():
    addr, kind, name = line.split()
    if name.startswith('frt_'):
        lines.append(f'#define FRT_{name.upper()} {int(addr,16)}')
(root/'fast_runtime.h').write_text('\n'.join(lines)+'\n')
print('RUNTIME', len(blob), 'bytes; no relocations')
