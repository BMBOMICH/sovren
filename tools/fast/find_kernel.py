#!/usr/bin/env python3
"""Verify bounded native and scalar find against bytes.find at guard pages."""
import ctypes as ct
import mmap
from pathlib import Path
import subprocess
import tempfile
from fixture_source import unsafe_tasks

ROOT = Path(__file__).resolve().parents[2]
P = mmap.PAGESIZE


def run(*cmd):
    return subprocess.check_output(["timeout", "-k", "2s", "15s", *map(str, cmd)], cwd=ROOT)


def cases():
    yield b"", b""
    yield b"", b"x"
    yield b"abc", b""
    yield b"abc", b"abcd"
    yield b"abbbaabbcab", b"abcab"
    yield b"abcxefg!abcdefg!abcdefg", b"abcdefg"
    yield b"a\x00b\xffa\x00b\xff", b"\x00b\xff"
    for n in (15, 16, 31, 32, 33, 63, 64, 65, 257):
        for needle in (b"z", b"az", b"abz", b"abcd" * 9 + b"z"):
            yield b"a" * n + needle[:-1], needle
            yield b"a" * n + needle, needle


def load_page(data, mm, start):
    base = ct.addressof(ct.c_char.from_buffer(mm))
    off = P if start else 2 * P - len(data)
    if data:
        ct.memmove(base + off, data, len(data))
    return base + off


def main():
    with tempfile.TemporaryDirectory(prefix="sov-find-check-") as td:
        lib = Path(td) / "find.so"
        run("gcc", "-shared", "-fPIC", "-o", lib, "tools/fast/kernels_find.S")
        so = ct.CDLL(str(lib))
        protect = ct.CDLL(None).mprotect
        protect.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_int]
        mappings = [mmap.mmap(-1, 3 * P) for _ in range(2)]
        try:
            for mm in mappings:
                addr = ct.addressof(ct.c_char.from_buffer(mm))
                assert protect(addr, P, 0) == protect(addr + 2 * P, P, 0) == 0
            checked = 0
            for name in ("k_text_find", "k_text_find_scalar"):
                search = getattr(so, name)
                search.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_size_t]
                search.restype = ct.c_int64
                for h, n in cases():
                    for start in (True, False):
                        hp, np = (load_page(data, mm, start) for data, mm in zip((h, n), mappings))
                        assert search(hp, len(h), np, len(n)) == h.find(n), (name, h, n, start)
                        checked += 1
        finally:
            for mm in mappings:
                mm.close()
        src = Path(td) / "probe.sov"
        exe = src.with_suffix("")
        src.write_text(unsafe_tasks("""use string
main:
    print str_find("abcxefg!abcdefg", "abcdefg")
    print str_find("ababababababababababababababababababa", "abz")
    print str_find("xy", "")
    print str_find("x", "xy")
"""))
        run(ROOT / "compilers/linux/compiler", src, "-o", exe)
        assert run(exe) == b"8\n-1\n0\n-1\n"
    print(f"{checked} guarded native/scalar checks and compiled str_find integration passed")


if __name__ == "__main__":
    main()
