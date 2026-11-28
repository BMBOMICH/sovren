#!/usr/bin/env python3
"""Rebuild the Linux native licm twin emitter (compilers/linux/licm_native.sov).

Compiles tools/native_licm.c with the integer-only freestanding flags (the
blob embeds at arbitrary byte offsets inside kit-emitted code and must stay
executable under the in-tree x86 interpreter), asserts no external symbols
and no relocations, extracts .text with the _sov_licm_scan entry, and writes
the emit8-packed group. Not a runtime tool; not a translation cache."""
import argparse, hashlib, subprocess, tempfile, struct
from pathlib import Path
R = Path(__file__).resolve().parents[1]
FLAGS = '-O3 -fno-tree-vectorize -fno-jump-tables -fno-tree-switch-conversion -fno-stack-protector -fno-asynchronous-unwind-tables -fno-unwind-tables -fcf-protection=none -fno-builtin -ffreestanding -fPIC -mno-sse -mno-sse2 -mno-sse3 -mno-ssse3 -mno-sse4.1 -mno-sse4.2'.split()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as td:
        obj = Path(td) / 'licm.o'
        binary = Path(td) / 'licm.bin'
        subprocess.run(['gcc', '-c', str(R / 'tools' / 'native_licm.c'), '-o', str(obj), *FLAGS], check=True)
        assert not subprocess.check_output(['nm', '-u', str(obj)], text=True).strip(), 'external references are forbidden'
        rel = subprocess.check_output(['readelf', '-r', str(obj)], text=True)
        assert 'There are no relocations' in rel, 'unresolved code/data relocation'
        subprocess.run(['objcopy', '-O', 'binary', '-j', '.text', str(obj), str(binary)], check=True)
        b = binary.read_bytes()
        symbols = subprocess.check_output(['nm', '-n', str(obj)], text=True).splitlines()
        offset = int(next(line.split()[0] for line in symbols if line.split()[-1] == '_sov_licm_scan'), 16)
        assert 0 <= offset < len(b), 'entry point outside code section'
        if offset:
            b = b'\xe9' + struct.pack('<i', offset) + b
    words = [struct.unpack('<Q', b[i:i + 8])[0] for i in range(0, len(b) - 7, 8)]
    rem = b[len(b) & ~7:]
    s = '# unsafe-module\n# Generated from tools/native_licm.c; allocation-free frontend.\nemit_nt_licm_scan:\n    emit8:\n'
    s += ''.join('        ' + ' '.join(str(w) for w in words[i:i + 2]) + '\n' for i in range(0, len(words), 2))
    if len(rem) >= 4:
        s += '    emit4:\n        ' + str(struct.unpack('<I', rem[:4])[0]) + '\n'
        rem = rem[4:]
    if rem:
        s += '    emit:\n        ' + ' '.join(str(x) for x in rem) + '\n'
    s += '    return 1\n'
    from native.pack_emitter_source import pack_emitter_source
    s = pack_emitter_source(s)
    out = R / 'compilers/linux/licm_native.sov'
    if a.check:
        assert out.read_text() == s, 'licm twin is stale'
    else:
        out.write_text(s)
    print('PASS licm twin emitter', len(b), 'bytes, no relocations/external symbols; SHA256',
          hashlib.sha256(b).hexdigest())


if __name__ == '__main__':
    main()
