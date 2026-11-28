#!/usr/bin/env python3
"""Compare process canary keys to AT_RANDOM and fault both seed/check paths."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import signal
import struct
import subprocess
import tempfile
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tests/gates'))
from fixture_source import unsafe_tasks
from source_dependencies import stage_relative_includes


sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'verification'))
from security_sources import compiler_source
ROOT = Path(__file__).resolve().parents[2]
OBSERVE = """  probe_id: sym_find("canary_probe",12)
  if probe_id > 0
    probe_off: val_of(probe_id)
    probe_n: 0
    probe_i: 0
    as long as probe_i < rf_n
      if peek_i64(arena + RF_OFF,probe_i * 8) is probe_off
        poke_i64(arena + RF_OFF,probe_i * 8,canary_off)
        probe_n: probe_n + 1
      probe_i: probe_i + 1
    print probe_n
    print canary_off
"""
FIXTURE = """canary_probe: 0
main argc argv:
    a: argc + 1
    b: argc + 2
    c: argc + 3
    d: argc + 4
    e: argc + 5
    f: argc + 6
    g: argc + 7
    h: argc + 8
    if a + b + c + d + e + f + g + h < 0
        return 80
    p: argv + (argc + 1) * 8
    as long as peek_i64(p, 0) is not 0
        p: p + 8
    p: p + 8
    as long as peek_i64(p, 0) is not 25
        if peek_i64(p, 0) is 0
            return 81
        p: p + 16
    sn: 1
    if arch_arm64() is 1
        sn: 64
    syscall(sn, 1, peek_i64(p, 8), 8, 0, 0, 0)
    syscall(sn, 1, addr_of canary_probe, 8, 0, 0, 0)
    return 0
"""


def run(command):
    return subprocess.run(["timeout", "-k", "2s", "15s", *map(str, command)],
                          cwd=ROOT, capture_output=True, timeout=18)


def loads(data):
    phoff = struct.unpack_from("<Q", data, 32)[0]
    phsize, phnum = struct.unpack_from("<HH", data, 54)
    result = []
    for i in range(phnum):
        at = phoff + i * phsize
        typ, flags, off, addr, _, size, mem = struct.unpack_from("<IIQQQQQ", data, at)
        if typ == 1:
            result.append(dict(header=at, flags=flags, off=off, addr=addr, size=size, mem=mem))
    return result


def file_at(data, addr):
    for seg in loads(data):
        if seg["addr"] <= addr < seg["addr"] + seg["size"]:
            return seg["off"] + addr - seg["addr"]
    raise AssertionError(("unmapped address", addr))


def entry(data):
    va = struct.unpack_from("<Q", data, 24)[0]
    return va, file_at(data, va)


def signed(x, bits):
    return x - (1 << bits) if x & (1 << (bits - 1)) else x


def seed_at(data, arm):
    va, at = entry(data)
    if arm:
        word = struct.unpack_from("<I", data, at + 8)[0]
        assert word >> 26 == 0b100101, hex(word)
        return file_at(data, va + 8 + signed(word & 0x3ffffff, 26) * 4)
    assert data[at + 4] == 0xe8
    return at + 9 + struct.unpack_from("<i", data, at + 5)[0]


def arm_faults(data, check_offset, tmp, flips):
    """Execute the actual emitted ARM checker against each corrupted bit."""
    start_va, start_file = entry(data)
    checker = start_file + check_offset
    adrp, add = struct.unpack_from("<II", data, checker)
    delta = signed(((adrp >> 29) & 3) | (((adrp >> 5) & 0x7ffff) << 2), 21) * 4096
    key_va = ((start_va + check_offset) & ~4095) + delta + ((add >> 10) & 4095)
    key_file = file_at(data, key_va)
    cookie, frame = 0xfedcba9876543210, 0x123456789abc
    rx = next(seg for seg in loads(data) if seg["flags"] & 1)
    assert rx["off"] + rx["size"] == len(data)
    def mov(reg, value):
        return [0xd2800000 | ((value & 65535) << 5) | reg] + [
            0xf2800000 | (i << 21) | (((value >> (i * 16)) & 65535) << 5) | reg
            for i in range(1, 4)]
    count = 0
    for flip in flips:
        clone = bytearray(data)
        struct.pack_into("<Q", clone, key_file, cookie)
        wrapper = [0xd503245f, *mov(0, cookie ^ frame ^ flip), *mov(1, frame)]
        call_va = rx["addr"] + len(clone) - rx["off"] + len(wrapper) * 4
        target_va = start_va + check_offset
        wrapper += [0x94000000 | (((target_va - call_va) // 4) & 0x3ffffff),
                    0xd2800000, 0xd2800ba8, 0xd4000001]
        wrapper_at = rx["addr"] + len(clone) - rx["off"]
        clone += struct.pack("<" + "I" * len(wrapper), *wrapper)
        struct.pack_into("<Q", clone, 24, wrapper_at)
        size = len(clone) - rx["off"]
        struct.pack_into("<QQ", clone, rx["header"] + 32, size, size)
        out = tmp / "arm-cookie-probe"
        out.write_bytes(clone)
        out.chmod(0o700)
        p = run(["qemu-aarch64", out])
        if flip:
            assert p.returncode in (-signal.SIGILL, -signal.SIGTRAP, 132, 133), (flip, p)
        else:
            assert (p.returncode, p.stdout, p.stderr) == (0, b"", b""), p
        count += 1
    return count


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path)
    ap.add_argument("--fault-shard", choices=["1/4", "2/4", "3/4", "4/4"])
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    rows = []
    with tempfile.TemporaryDirectory(prefix="sov-canary-entropy-") as td:
        tmp = Path(td)
        source = tmp / "observe.sov"
        source.write_text(unsafe_tasks(FIXTURE))
        for lane, prefix, binary, core_path in [
            ("x86-64", [], "compilers/linux/compiler", "tools/fast/native_core.sov"),
            ("arm64-qemu", ["qemu-aarch64"], "compilers/linux/arm64/compiler.arm64", "tools/fast/native_core_arm64.sov")
        ]:
            arm = bool(prefix)
            if a.fault_shard and not arm:
                continue
            cc, core = ROOT / binary, compiler_source(ROOT / core_path)
            # Only this temporary inspection compiler redirects the named
            # fixture's address to the existing cookie. No public API is added.
            probe = OBSERVE + ("    print canary_addr\n" if arm else "")
            needle = "  compile_src(nlen)\n"
            assert core.count(needle) == 1
            src, spy = tmp / f"{lane}-cc.sov", tmp / f"{lane}-cc"
            src.write_text(core.replace(needle, needle + probe))
            stage_relative_includes(ROOT / core_path, tmp, core)
            p = run([*prefix, cc, src, "-o", spy, "--unsafe", "--allow-fs"])
            assert p.returncode == 0, (lane, p.stderr)
            out = tmp / f"{lane}-entropy"
            p = run([*prefix, spy, source, "-o", out])
            assert p.returncode == 0, (lane, p.stderr)
            meta = list(map(int, p.stdout.split()))
            assert meta[0] > 0 and meta[1] >= 0, (lane, meta)
            data = out.read_bytes()
            p = run([*prefix, spy, source, "-o", out])
            assert p.returncode == 0 and out.read_bytes() == data, "nondeterministic image"
            keys = []
            for _ in range(0 if a.fault_shard else 16):
                p = run([*prefix, out, "extra-argv"])
                assert p.returncode == 0 and not p.stderr and len(p.stdout) == 16, (lane, p)
                seed, key = p.stdout[:8], p.stdout[8:]
                assert key == seed, (lane, seed.hex(), key.hex())
                keys.append(key)
            assert len(set(keys)) == len(keys) and bytes(8) not in keys, lane
            pos = seed_at(data, arm)
            if arm:
                compare, missing = struct.pack("<I", 0xf100645f), struct.pack("<I", 0xf100005f)
                load, null = struct.pack("<I", 0xf9400422), struct.pack("<I", 0xd2800002)
            else:
                compare, missing = bytes.fromhex("4883f819"), bytes.fromhex("4883f800")
                load, null = bytes.fromhex("488b4108"), bytes.fromhex("4831c090")
            seed_cases = [] if a.fault_shard else [("missing-AT_RANDOM", compare, missing),
                                                       ("null-AT_RANDOM", load, null)]
            for label, before, after in seed_cases:
                region = data[pos:pos+100]
                assert region.count(before) == 1, (lane, label, region.hex())
                clone = bytearray(data)
                at = pos + region.index(before)
                clone[at:at+len(after)] = after
                bad = tmp / f"{lane}-{label}"
                bad.write_bytes(clone)
                bad.chmod(0o700)
                p = run([*prefix, bad])
                assert p.returncode in (-signal.SIGILL, -signal.SIGTRAP, 132, 133) and not p.stdout, (lane, label, p)
            flips = []
            if a.fault_shard:
                part = int(a.fault_shard[0]) - 1
                flips = [1 << bit for bit in range(part * 16, (part + 1) * 16)]
                if part == 0:
                    flips.insert(0, 0)
                if part == 3:
                    flips.append((1 << 64) - 1)
            faults = arm_faults(data, meta[2], tmp, flips) if arm else 0
            rows.append(dict(lane=lane, passed=True, fault_shard=a.fault_shard,
                             distinct_auxv_matches=len(keys),
                             missing_seed_traps=bool(seed_cases), null_seed_traps=bool(seed_cases),
                             actual_checker_fault_probes=faults,
                             compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest()))
            print("ok", lane, len(keys), "exact AT_RANDOM matches,", len(seed_cases),
                  "seed traps,", faults, "actual checker fault probes", a.fault_shard or "", flush=True)
    if a.output:
        a.output.write_text(json.dumps(dict(passed=True, lanes=rows), indent=2) + "\n")


if __name__ == "__main__":
    main()
