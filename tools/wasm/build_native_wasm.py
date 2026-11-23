"""Build the maintained first-party backend as a position-independent twin.

This maintenance tool is never invoked by a shipping compiler. Driver builds
use the checked emitter source, as the existing native frontend helpers do.
"""
from pathlib import Path
import os
import hashlib
import struct
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=Path(__file__).resolve().parents[2]
flags='-O2 -fno-tree-vectorize -fno-jump-tables -fno-tree-switch-conversion -fno-stack-protector -fno-asynchronous-unwind-tables -fno-unwind-tables -fcf-protection=none -fno-builtin -ffreestanding -fPIC -mno-sse -mno-sse2'.split()
with tempfile.TemporaryDirectory() as td:
    d=Path(td);obj=d/'wasm.o';elf=d/'wasm.elf';blob=d/'wasm.bin';script=d/'wasm.ld'
    subprocess.run(['gcc','-c',HERE/'wasm_backend.c','-o',obj,*flags],check=True)
    assert not subprocess.check_output(['nm','-u',obj]).strip(),'external dependencies forbidden'
    relocations=subprocess.check_output(['readelf','-r',obj],text=True)
    import re
    assert not re.search(r'R_X86_64_(?:64|32S|32)\s',relocations),'absolute relocations are not position independent'
    script.write_text('SECTIONS { . = 0; .text : { *(.text*) *(.rodata*) } /DISCARD/ : { *(.eh_frame*) *(.comment*) *(.note*) } }\n')
    subprocess.run(['ld','-T',script,'-o',elf,obj],check=True)
    assert 'There are no relocations' in subprocess.check_output(['readelf','-r',elf],text=True)
    subprocess.run(['objcopy','-O','binary','-j','.text',elf,blob],check=True)
    code=blob.read_bytes()
    syms=subprocess.check_output(['nm','-n',elf],text=True).splitlines()
    offset=int(next(s.split()[0] for s in syms if s.split()[-1]=='sov_wasm_backend'),16)
    code=b'\xe9'+struct.pack('<i',offset)+code
out=ROOT/'compilers/webassembly/shared/wasm_native.sov'
out.parent.mkdir(exist_ok=True)
text='# unsafe-module\n# Generated from tools/wasm/wasm_backend.c by tools/wasm/build_native_wasm.py.\n# No external references or executable allocation.\nemit_nt_wasm_backend:\n'
text+=''.join('    emit_hex_tail("'+code[i:i+256].hex()+'")\n' for i in range(0,len(code),256))
text+='    return 1\n'
out.write_text(text)
(HERE/'wasm_backend.bin').write_bytes(code)
print('Backend twin',len(code),'bytes, entry',offset,'sha256',hashlib.sha256(code).hexdigest())
