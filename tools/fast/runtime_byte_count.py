#!/usr/bin/env python3
"""Qualify the exact-source byte-count runtime and its guarded SIMD fallback."""
import argparse
import ctypes
import hashlib
import json
import mmap
import os
from pathlib import Path
import random
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
ASM = ROOT / "tools/fast/kernels_small_runtime.S"


def run(command):
    result = subprocess.run(list(map(str, command)), cwd=ROOT,
                            capture_output=True, timeout=30)
    if result.returncode:
        raise RuntimeError((list(map(str, command)), result.returncode,
                            result.stdout[-2000:], result.stderr[-2000:]))
    return result


def kernel_source(text):
    return (".intel_syntax noprefix\n.section .text.countbytes"
            + text.split(".section .text.countbytes", 1)[1]
            + '\n.section .note.GNU-stack,"",@progbits\n')


def standalone(directory, text, label):
    source, image = directory / (label + ".S"), directory / (label + ".so")
    source.write_text(kernel_source(text))
    run(["gcc", "-shared", "-fPIC", "-nostdlib", source, "-o", image])
    library = ctypes.CDLL(str(image))
    function = library.countbytes
    function.argtypes = [ctypes.c_void_p, ctypes.c_int64, ctypes.c_int64]
    function.restype = ctypes.c_int64
    return library, function, source


def oracle_checks(function):
    data = random.Random(430).randbytes(65536)
    buffer = ctypes.create_string_buffer(data)
    checks = 0
    lengths = (0, 1, 7, 8, 15, 16, 31, 32, 63, 64, 127, 128, 191,
               255, 256, 257, 511, 512, 1023, 1024, 4095, 4096, 4097,
               16319, 16320, 16321, 32639, 32640, 32641, 32767, 65504)
    for offset in range(32):
        pointer = ctypes.addressof(buffer) + offset
        for length in lengths:
            for byte in range(256):
                expected = data[offset:offset + length].count(byte)
                assert function(pointer, length, byte) == expected, (offset, length, byte)
                checks += 1
    for byte in (-1, 256, 2**63 - 1, -2**63):
        assert function(None, 100, byte) == 0
        checks += 1
    for length in (-2**63, -1, 0):
        assert function(None, length, 10) == 0
        checks += 1
    # Both ends of the complete accessible span touch an inaccessible page.
    # Include AVX2's 255-iteration reduction boundary and the scalar fallback.
    size = 1048576
    pages = mmap.mmap(-1, size + 8192)
    address = ctypes.addressof(ctypes.c_char.from_buffer(pages))
    libc = ctypes.CDLL(None)
    libc.mprotect.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]
    assert libc.mprotect(address, 4096, 0) == 0
    assert libc.mprotect(address + size + 4096, 4096, 0) == 0
    ctypes.memset(address + 4096, 10, size)
    for length in (*range(4097), *lengths, 524287, 524288, 524289, size):
        assert function(address + size + 4096 - length, length, 10) == length, length
        assert function(address + 4096, length, 10) == length, length
        checks += 2
    assert libc.mprotect(address, 4096, 3) == 0
    assert libc.mprotect(address + size + 4096, 4096, 3) == 0
    pages.close()
    large_data = random.Random(431).randbytes(1048576)
    large = ctypes.create_string_buffer(large_data)
    for offset in range(32):
        for length in (524287, 524288, 524289, 1048544):
            for byte in (0, 1, 10, 127, 128, 255):
                assert function(ctypes.addressof(large) + offset, length, byte) == large_data[offset:offset + length].count(byte)
                checks += 1
    for byte in range(256):
        assert function(ctypes.addressof(large), 1048576, byte) == large_data.count(byte)
        checks += 1
    dense = ctypes.create_string_buffer(bytes([10]) * (2**24))
    assert function(ctypes.addressof(dense), 2**24, 10) == 2**24
    assert function(ctypes.addressof(dense), 2**24, 11) == 0
    return checks + 2


def public_checks(directory, compiler, blob):
    maintained = (ROOT / "library/collections/count.sov").read_text()
    main = """main argc argv:
    unsafe:
        p: syscall(9,0,1056768,3,34,0 - 1,0)
        unused: syscall(10,p,4096,0,0,0,0)
        unused: syscall(10,p + 1052672,4096,0,0,0,0)
        data: p + 4096
        k: 0
        as long as k < 1048576
            poke_byte(data,k,10)
            k: k + 1
        k: 0
        as long as k <= 4096
            print COUNT(data + 1048576 - k,k,10)
            k: k + 1
"""
    lengths = (16319, 16320, 16321, 32639, 32640, 32641, 65536, 524287, 524288, 524289, 1048576)
    main += "".join(f"        print COUNT(data,{length},10)\n" for length in lengths)
    main += """        print COUNT(data,1048576,argc + 8)
        print COUNT(0,100,256)
        unused: syscall(11,p,1056768,0,0,0,0)
        return 0
"""
    rows = []
    for label, source, name, delta, native in (
        ("imported", "use count\n", "count_bytes", 0, True),
        ("renamed", maintained.replace("count_bytes", "source_count"), "source_count", 0, False),
        ("edited", maintained.replace("        c: 0\n", "        c: 1\n", 1), "count_bytes", 1, False),
    ):
        source += main.replace("COUNT", name)
        path, image = directory / (label + ".sov"), directory / label
        path.write_text(source)
        run([compiler, path, "-o", image, "--unsafe"])
        assert (blob in image.read_bytes()) == native, (label, "native selection")
        actual = run([image]).stdout
        expected = "".join(f"{value + delta}\n" for value in (*range(4097), *lengths, 0))
        expected += "0\n"  # Invalid byte returns before the accumulator is initialized.
        assert actual == expected.encode(), (label, actual[-200:], expected[-200:])
        rows.append(dict(name=label, exact_native_body=native, answers=4110,
                         stdout_sha256=hashlib.sha256(actual).hexdigest(), passed=True))
    source = "i: 999\n" + maintained + """main:
    unsafe:
        print count_bytes("aaaaaaaa",8,97)
        print i
        return 0
"""
    path, image = directory / "global.sov", directory / "global"
    path.write_text(source)
    run([compiler, path, "-o", image, "--unsafe"])
    assert blob not in image.read_bytes(), "global shadow bypassed exact-source guard"
    actual = run([image]).stdout
    assert actual == b"8\n8\n", actual
    rows.append(dict(name="global-shadow", exact_native_body=False, answers=2,
                     stdout_sha256=hashlib.sha256(actual).hexdigest(), passed=True))
    return rows


def emulated_dispatch(directory, assembly):
    emulator = shutil.which("qemu-x86_64")
    if not emulator:
        return dict(run=False, reason="qemu-x86_64 unavailable")
    source = directory / "dispatch.c"
    source.write_text(r"""
#include <stdint.h>
#include <stdio.h>
#include <string.h>
extern int64_t countbytes(const void *, int64_t, int64_t);
static unsigned char data[1048608];
int main(void) {
    const int lengths[] = {0,1,15,16,63,64,255,256,4095,4096,4097,16319,
                            16320,16321,32639,32640,32641,65536,524287,524288,524289,1048576};
    memset(data,10,sizeof(data));
    for (unsigned i=0;i<sizeof(lengths)/sizeof(*lengths);++i)
        for (int offset=0;offset<32;++offset)
            if (countbytes(data+offset,lengths[i],10)!=lengths[i] ||
                countbytes(data+offset,lengths[i],11)!=0) return 2;
    if (countbytes(0,100,256)!=0 || countbytes(0,0,10)!=0 ||
        countbytes(0,-1,10)!=0) return 3;
    puts("no-AVX CPU dispatch verified");
    return 0;
}
""")
    image = directory / "dispatch"
    run(["gcc", "-O2", source, assembly, "-o", image])
    result = run([emulator, "-cpu", "Nehalem", image])
    assert result.stdout == b"no-AVX CPU dispatch verified\n", result.stdout
    return dict(run=True, mode="emulated", cpu="Nehalem", native_hardware=False,
                stdout=result.stdout.decode(), passed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, default=ROOT / "compilers/linux/compiler")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    compiler = args.compiler.resolve()
    text = ASM.read_text()
    fallback_guard = "    cmp rsi,524288\n    jb .Lcbsse_batch"
    assert text.count(fallback_guard) == 1
    rows = []
    with tempfile.TemporaryDirectory(prefix="sov-runtime-count-") as temporary:
        directory = Path(temporary)
        for label, assembly in (("dispatched", text),
                                ("forced-sse2", text.replace(fallback_guard, "    jmp .Lcbsse_batch", 1))):
            library, function, source = standalone(directory, assembly, label)
            checks = oracle_checks(function)
            rows.append(dict(name=label, independent_oracle_answers=checks, passed=True))
            print("ok runtime byte count", label, checks, flush=True)
            if label == "dispatched":
                obj, binary = directory / "count.o", directory / "count.bin"
                run(["gcc", "-c", source, "-o", obj])
                run(["objcopy", "-O", "binary", "-j", ".text.countbytes", obj, binary])
                blob = binary.read_bytes()
                emulated = emulated_dispatch(directory, source)
        public = public_checks(directory, compiler, blob)
    result = dict(compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(),
                  assembly_sha256=hashlib.sha256(text.encode()).hexdigest(),
                  standalone=rows, public_source=public, emulated_dispatch=emulated,
                  no_overread=True, maximum_byte_lane_increments=255, passed=True)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n")
    print("ok exact-source selection, body-edit decline and global effects", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
