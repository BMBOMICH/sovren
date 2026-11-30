#!/usr/bin/env python3
"""Hardware atomics on both ISAs (cluster A: N07, N15).

Two things are checked, because either one alone is not evidence:

1. Semantics - add/swap/cas/load on a cell, compared between x86-64 and ARM64
   under qemu-aarch64, including a compare-and-swap that must *fail* and leave
   the cell unchanged.
2. Instruction selection - the emitted code segment is disassembled as raw
   bytes (the images carry program headers only, so a normal disassembly finds
   no sections) and must contain `lock xadd`, `xchg` and `lock cmpxchg` on
   x86-64, and `ldaxr` + `stlxr` on AArch64.  A plain load/add/store pair
   passes test 1 and fails test 2, which is exactly the defect N15 names.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / 'compilers' / 'linux' / 'compiler'
CC64 = ROOT / 'compilers' / 'linux' / 'arm64' / 'compiler.arm64'
QEMU = 'qemu-aarch64'

PROG = """use mem
main:
    p: mem_new(64)
    atomic_store(p, 5)
    atomic_fence()
    print atomic_add(p, 7)
    print peek_i64(p, 0)
    print atomic_swap(p, 11)
    print peek_i64(p, 0)
    print atomic_cas(p, 11, 42)
    print peek_i64(p, 0)
    print atomic_cas(p, 11, 99)
    print peek_i64(p, 0)
    print atomic_load(p)
"""
WANT = ['5', '12', '12', '11', '11', '42', '42', '42', '42']

X86_PATTERNS = [('lock xadd', 'atomic_add'), ('xchg', 'atomic_swap/store'),
                ('lock cmpxchg', 'atomic_cas'), ('mfence', 'atomic_fence')]
ARM_PATTERNS = [('ldaxr', 'exclusive load'), ('stlxr', 'exclusive store'),
                ('ldar', 'atomic_load acquire'), ('stlr', 'atomic_store release'),
                ('dmb', 'atomic_fence')]


def code_segment(path: Path) -> bytes:
    """The executable PT_LOAD payload, located from the program headers."""
    import struct
    b = path.read_bytes()
    phoff = struct.unpack_from('<Q', b, 32)[0]
    phentsize, phnum = struct.unpack_from('<HH', b, 54)
    best = b''
    for i in range(phnum):
        off = phoff + i * phentsize
        p_type, p_flags = struct.unpack_from('<II', b, off)
        p_off, _va, _pa, p_filesz = struct.unpack_from('<QQQQ', b, off + 8)
        if p_type == 1 and (p_flags & 1):
            chunk = b[p_off:p_off + p_filesz]
            if len(chunk) > len(best):
                best = chunk
    return best


def disasm(blob: bytes, machine: str) -> str:
    exe = {'x86': 'objdump', 'arm': 'aarch64-linux-gnu-objdump'}[machine]
    arch = {'x86': 'i386:x86-64', 'arm': 'aarch64'}[machine]
    tmp = Path(tempfile.mkdtemp(prefix='sov-atom-')) / 'code.bin'
    tmp.write_bytes(blob)
    try:
        r = subprocess.run([exe, '-D', '-b', 'binary', '-m', arch, str(tmp)],
                           capture_output=True)
        return r.stdout.decode(errors='replace')
    finally:
        shutil.rmtree(tmp.parent, ignore_errors=True)


def main() -> int:
    for p in (CC, CC64):
        if not p.is_file():
            print(f'missing compiler {p}', file=sys.stderr)
            return 2
    tmp = Path(tempfile.mkdtemp(prefix='sov-atomics-'))
    bad = 0
    try:
        src = tmp / 'atom.sov'
        src.write_text(PROG)
        out = {}
        for tag, cmd, run in (
            ('x86-64', [str(CC), str(src), '-o', str(tmp / 'a86'), '--unsafe'], []),
            ('arm64', [QEMU, str(CC64), str(src), '-o', str(tmp / 'a64'), '--unsafe'],
             [QEMU]),
        ):
            r = subprocess.run(cmd, capture_output=True)
            if r.returncode != 0:
                print(f'FAIL {tag}: compile {(r.stderr or r.stdout).decode()[:100]}')
                return 1
            exe = tmp / ('a86' if tag == 'x86-64' else 'a64')
            rr = subprocess.run(run + [str(exe)], capture_output=True, timeout=120)
            got = rr.stdout.decode().split()
            out[tag] = (got, exe)
            ok = got == WANT
            print(f'{"ok  " if ok else "FAIL"} {tag:<7} semantics {got}')
            bad += 0 if ok else 1

        for tag, machine, patterns in (('x86-64', 'x86', X86_PATTERNS),
                                       ('arm64', 'arm', ARM_PATTERNS)):
            text = disasm(code_segment(out[tag][1]), machine)
            missing = [why for pat, why in patterns if pat not in text]
            if not text.strip():
                missing = ['disassembly produced no output']
            ok = not missing
            print(f'{"ok  " if ok else "FAIL"} {tag:<7} instruction selection'
                  f' {"" if ok else "missing: " + ", ".join(missing)}')
            bad += 0 if ok else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f'\n{4 - bad}/4 atomic cases passed')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
