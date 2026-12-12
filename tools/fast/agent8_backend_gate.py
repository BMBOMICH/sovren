#!/usr/bin/env python3
"""Fresh, bounded emitter checks with explicit execution boundaries."""
from pathlib import Path
import argparse
import ctypes
import hashlib
import json
import os
import resource
import shutil
import struct
import subprocess
import sys
import tempfile
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/fast"))
import build_foreign
import build_shared
import build_windows_direct
import driver_reproduction as reproduction
import rehost_arm64

def check_installed(source, destination):
    from driver_packs import verify_index
    relative = destination.relative_to(ROOT).as_posix()
    rows = [row for row in verify_index()['images']
            if row['host'] == 'linux-x64' and row['executable'] == relative]
    if len(rows) > 1:
        raise ValueError(("ambiguous standalone compiler", relative))
    expected = ROOT / rows[0]['executable'] if rows else destination
    if not expected.is_file() or source.read_bytes() != expected.read_bytes():
        raise ValueError(("stale shipped compiler", str(expected)))


def reproducible_driver(d, target):
    tmp = d / "tool-scratch"
    tmp.mkdir(mode=0o700)
    env = reproduction.tool_env(tmp)
    tools = reproduction.verify_toolchain(env)
    row = reproduction.build_pair(target, *reproduction.selected_packs([target])[target], d, env)
    for field in ("repeated_raw_identical", "source_matches_retained", "matches_installed_raw"):
        if not row[field]:
            raise ValueError(f"{target}: {field} failed; use driver_reproduction.py to retain both raw builds")
    row["toolchain"] = tools
    return d / target / "1" / "compiler", row

def sha(data): return hashlib.sha256(data).hexdigest()
def run(args, **kwargs):
    p = subprocess.run(["timeout", "-k", "2s", "15s", *map(str, args)], cwd=ROOT,
                       capture_output=True, timeout=18,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), **kwargs)
    if p.returncode:
        raise AssertionError((list(map(str, args)), p.returncode, p.stdout[-800:], p.stderr[-800:]))
    return p

def elf(path, machine, etype=3):
    b = path.read_bytes()
    assert b[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<HH", b, 16) == (etype, machine)
    phoff = struct.unpack_from("<Q", b, 32)[0]
    phsize, count = struct.unpack_from("<HH", b, 54)
    headers = [struct.unpack_from("<IIQQQQQQ", b, phoff + i * phsize) for i in range(count)]
    assert any(p[0] == 0x6474e551 and p[1] == 6 for p in headers), "missing NX stack"
    page_flags = {}
    for p in headers:
        if p[0] != 1: continue
        assert p[2] + p[5] <= len(b)
        assert p[2] % 4096 == p[3] % 4096
        assert p[1] & 3 != 3, "RWX segment"
        for page in range(p[3] // 4096, (p[3] + p[6] + 4095) // 4096):
            page_flags[page] = page_flags.get(page, 0) | p[1]
    assert all(flags & 3 != 3 for flags in page_flags.values()), "W/X alias page"
    return {"bytes": len(b), "sha256": sha(b), "machine": machine, "osabi": b[7],
            "pie": etype == 3, "wx": True, "nx_stack": True}

def core(d):
    compiler = ROOT / "compilers/linux/compiler"
    generations = []
    previous = compiler
    for i in range(2):
        out = d / ("compiler-" + str(i))
        run([previous, ROOT / "tools/fast/native_core.sov", "-o", out, "--unsafe", "--allow-fs"])
        generations.append(out.read_bytes())
        previous = out
    import pack_compiler
    # Keep exact raw self-hosting and require the complete post-link build to
    # reproduce the shipped compiler as well. Neither comparison is skipped.
    assert generations[0] == generations[1] == pack_compiler.unpack(compiler)
    packed = d / "repacked"
    pack_compiler.pack(generations[0], packed)
    assert packed.read_bytes() == compiler.read_bytes()
    # The complete executable is the sole compiler fixed point.
    sizes = {}
    for name, source, expected in (("empty", "main:\n    return 0\n", b""),
                                   ("hello", "main:\n    print 42\n    return 0\n", b"42\n"),
                                   ("mutable", "g: 0\nmain:\n    g: 42\n    print g\n    return 0\n", b"42\n")):
        src, out = d / (name + ".sov"), d / name
        src.write_text(source)
        run([compiler, src, "-o", out])
        assert run([out]).stdout == expected
        sizes[name] = elf(out, 62)
    return {"fixed_point": True, "compiler_bytes": compiler.stat().st_size,
            "raw_compiler_bytes": len(generations[0]), "raw_compiler_sha256": sha(generations[0]),
            "compiler_sha256": sha(compiler.read_bytes()), "sizes": sizes,
            "compiler_size_cap": False, "compiler_100kb_goal_met": None,
            "scope": "Complete standalone compiler fixed point and identity Flat-ELF layout inspection"}

def arm(d):
    driver = d / "compiler"
    rehost_arm64.build(driver)
    repeat = d / "compiler-repeat"
    rehost_arm64.build(repeat)
    if not repeat.is_file() or driver.read_bytes() != repeat.read_bytes():
        raise ValueError("ARM hosted compiler builds differ")
    out = d / "hello"
    run([driver, ROOT / "tools/fast/fixtures/rollout_hello.sov", "-o", out])
    assert run(["qemu-aarch64", out]).stdout == b"42\n"
    proof = elf(out, 183)
    destinations = ("compilers/linux/arm64/compiler.hosted", "compilers/android/compiler")
    for name in destinations:
        check_installed(driver, ROOT / name)
    return {"driver_sha256": sha(driver.read_bytes()), "image": proof,
            "compared_with": list(destinations), "execution": "QEMU Linux user mode",
            "android_native_verified": False}

def shared(d):
    harness = d / "load.c"
    harness.write_text('#include <dlfcn.h>\n#include <stdint.h>\n#include <stdio.h>\n'
                       'int main(int c,char **v){ if(c!=3)return 7; void*h=dlopen(v[1],RTLD_NOW);'
                       'if(!h){puts(dlerror());return 8;} int64_t(*f)(void)=dlsym(h,"sovren_main");'
                       'if(!f)return 9; int64_t r=f();dlclose(h);printf("%lld\\n",(long long)r);return r!=(v[2][0]==52?42:0);}\n')
    rows = []
    for arch, machine, cc, runner in (("x64", 62, "gcc", []),
                                     ("arm64", 183, "aarch64-linux-gnu-gcc", ["qemu-aarch64", "-L", "/usr/aarch64-linux-gnu"])):
        driver, image, loader = d / ("compiler-" + arch), d / (arch + ".so"), d / ("load-" + arch)
        build_shared.build(arch, driver)
        repeat = d / ("compiler-repeat-" + arch)
        build_shared.build(arch, repeat)
        if not repeat.is_file() or driver.read_bytes() != repeat.read_bytes():
            raise ValueError(f"{arch} shared compiler builds differ")
        run([driver, ROOT / "tools/fast/fixtures/shared_answer.sov", "-o", image])
        info = elf(image, machine)
        assert struct.unpack_from("<Q", image.read_bytes(), 24)[0] == 0
        dynamic = run(["readelf", "-d", image]).stdout
        assert b"(HASH)" in dynamic and b"(SYMTAB)" in dynamic and b"(STRTAB)" in dynamic
        run([cc, "-O2", "-o", loader, harness, "-ldl"])
        assert run([*runner, loader, image, "42"]).stdout == b"42\n"
        hello = d / (arch + "-fleet.so")
        run([driver, ROOT / "tools/fast/fixtures/rollout_hello.sov", "-o", hello])
        assert run([*runner, loader, hello, "0"]).stdout == b"42\n0\n"
        hello_info = elf(hello, machine)
        if arch == "arm64":
            for rel in ("compilers/linux/arm64-shared-object/compiler", "compilers/android/shared-object/compiler"):
                dest = ROOT / rel
                check_installed(driver, dest)
        rows.append({"arch": arch, "image": info, "fleet_hello": hello_info, "driver_sha256": sha(driver.read_bytes()),
                     "can_load": "glibc dlopen" + (" under QEMU" if runner else ""),
                     "can_execute": "sovren_main returned 42",
                     "native_verified": not runner, "android_bionic_verified": False})
    return {"rows": rows}

def foreign(d, target):
    out = d / "hello"
    driver, row = reproducible_driver(d, target)
    run([driver, ROOT / "tools/fast/fixtures/rollout_hello.sov", "-o", out])
    if target == "sovrenos":
        b = out.read_bytes()
        magic, version, entry, count = struct.unpack_from("<4Q", b)
        assert (magic, version, entry) == (4544595, 1, 4096)
        assert count in (1, 2)
        segments = [struct.unpack_from("<3Q", b, 32 + 24 * i) for i in range(count)]
        assert segments[0][0] == 1 and segments[0][1] == entry
        for kind, offset, length in segments:
            assert kind in (1, 3) and offset % 4096 == 0
            assert length > 0 and offset + length <= len(b)
        image = dict(format="SXE", version=version, entry=entry,
                     segments=segments, bytes=len(b), sha256=sha(b))
    else:
        # The pinned Redox exec loader accepts static ET_EXEC, not ET_DYN.
        image = elf(out, 62, 2 if target == "redox" else 3)
        assert image["osabi"] == build_foreign.OSABI[target]
    destination = ROOT / "compilers/operating-systems" / target / "compiler"
    row.update(image=image, can_emit=True, can_load="unverified on target OS",
               can_execute="unverified on target OS", native_verified=False,
               driver=str(destination.relative_to(ROOT)))
    return row

def pe(d, export_dir):
    driver, row = reproducible_driver(d, "windows")
    outputs = {}
    for name, source in (("hello", "tools/fast/fixtures/rollout_hello.sov"),
                         ("entropy", "tools/fast/fixtures/windows_entropy.sov")):
        image = d / (name + ".exe")
        run([driver, ROOT / source, "-o", image])
        b = image.read_bytes()
        pe = struct.unpack_from("<I", b, 60)[0]
        opt = pe + 24
        assert b[:2] == b"MZ" and b[pe:pe + 4] == b"PE\0\0"
        assert struct.unpack_from("<H", b, opt + 70)[0] & 0x4160 == 0x4160
        load_rva, load_bytes = struct.unpack_from("<II", b, opt + 112 + 10 * 8)
        reloc_rva, reloc_bytes = struct.unpack_from("<II", b, opt + 112 + 5 * 8)
        assert load_rva and load_bytes, "CFG requires a load-config directory"
        assert reloc_rva and reloc_bytes, "ASLR requires base relocations"
        n = struct.unpack_from("<H", b, pe + 6)[0]
        for i in range(n):
            chars = struct.unpack_from("<I", b, opt + 240 + i * 40 + 36)[0]
            assert chars & 0xa0000000 != 0xa0000000
        assert b"SystemFunction036\0" in b
        assert struct.unpack_from("<II", b, opt + 152)[1] >= 12
        if name == "hello":
            assert len(b) <= 4096
        outputs[name] = {"bytes": len(b), "sha256": sha(b), "dll_characteristics": "0x160"}
        if export_dir:
            export_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(image, export_dir / ("sov8-" + name + ".exe"))
    row["images"] = outputs
    row["native_verified"] = False
    row["native_evidence"] = "requires the separate Windows execution evidence with matching image hashes"
    return row

def bridge_abi(d):
    # A real SysV call verifies the shared entry adapter's seven argument
    # positions and preservation of the six kernel-ABI input registers.
    (d / "mock.c").write_text("long bp_dispatch(unsigned long n,unsigned long a,unsigned long b,unsigned long c,unsigned long d,unsigned long e,unsigned long f){"
                           "return n==7&&a==11&&b==13&&c==17&&d==19&&e==23&&f==29?42:-1;}\n")
    (d / "call.S").write_text(""".text
.global probe
probe:
 sub $8,%rsp
 mov $7,%eax
 mov $11,%edi
 mov $13,%esi
 mov $17,%edx
 mov $19,%r10d
 mov $23,%r8d
 mov $29,%r9d
 call bp_syscall_entry
 cmp $11,%edi
 jne bad
 cmp $13,%esi
 jne bad
 cmp $17,%edx
 jne bad
 cmp $19,%r10d
 jne bad
 cmp $23,%r8d
 jne bad
 cmp $29,%r9d
 jne bad
 add $8,%rsp
 ret
bad: mov $-2,%rax
 add $8,%rsp
 ret
.section .note.GNU-stack,"",@progbits
""")
    lib = d / "probe.so"
    run(["gcc", "-shared", "-fPIC", "-o", lib, ROOT / "tools/native_bsd_entry.S", d / "mock.c", d / "call.S"])
    loaded = ctypes.CDLL(str(lib))
    loaded.probe.restype = ctypes.c_long
    assert loaded.probe() == 42
    return {"seven_arguments": True, "kernel_argument_registers_preserved": True,
            "native_verified": "Linux x64 adapter harness only; no foreign kernel claims"}

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--section", choices=("core", "arm", "shared", "foreign", "pe", "bridge-abi"), required=True)
    ap.add_argument("--target", choices=build_foreign.OSABI)
    ap.add_argument("--export-dir", type=Path)
    ap.add_argument("--output", required=True, type=Path)
    ap.add_argument("--verify-only", action="store_true", help="compatibility flag; the gate always compares without installing")
    a = ap.parse_args()
    if not __debug__:
        ap.error("assertion checks require Python without optimization")
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with tempfile.TemporaryDirectory(prefix="sov8-backends-") as td:
        d = Path(td)
        if a.section == "foreign":
            if not a.target: ap.error("--target required for foreign")
            result = foreign(d, a.target)
        elif a.section == "pe":
            result = pe(d, a.export_dir)
        else:
            result = globals()[a.section.replace("-", "_")](d)
    result.update(schema=1, date="2026-11-27", section=a.section)
    a.output.write_text(json.dumps(result, indent=2) + "\n")
    print(a.section + ("/" + a.target if a.target else "") + ": passed")
if __name__ == "__main__":
    main()
