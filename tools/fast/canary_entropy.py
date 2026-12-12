#!/usr/bin/env python3
"""Compare process canary keys to AT_RANDOM and fault both seed/check paths."""
import argparse
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
import resource
import re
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
GUEST_KERNEL = None
GUEST_EVIDENCE = None
GUEST_COUNT = 0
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
    global GUEST_COUNT
    if command[0] == "qemu-aarch64" and GUEST_KERNEL is not None:
        from arm64_guest import run_guest
        # Keep every foreign invocation on a real Linux kernel. Absolute
        # argument paths retain their topology under the guest's /job root.
        args = list(map(str, command[1:]))
        inputs = {str(p.relative_to(ROOT)): p for p in (ROOT / "library").rglob("*.sov")}
        inputs.update({str(p.relative_to(ROOT)): p for p in (ROOT / "tools/fast").rglob("*.sov")})
        drivers = ROOT / "compilers/drivers"
        for path in [drivers / "index.json", *drivers.glob("*.pack")]:
            if path.is_file():
                inputs[str(path.relative_to(ROOT))] = path
        directories = set()
        for arg in args:
            path = Path(arg)
            if path.is_absolute() and path.is_file():
                inputs[str(path).lstrip("/")] = path
                if path.parent == GUEST_EVIDENCE:
                    directories.add(path.parent)
        for directory in directories:
            for path in directory.rglob("*"):
                if path.is_file() and not path.is_symlink() and "guest-" not in str(path.relative_to(directory)):
                    inputs[str(path).lstrip("/")] = path
        translated = ["/job" + arg if arg.startswith("/") else arg for arg in args]
        target = Path(args[args.index("-o") + 1]) if "-o" in args else None
        exports = ["output-image"] if target else []
        if target:
            translated[args.index("-o") + 1] = "/job/output-image"
        directory = GUEST_EVIDENCE / ("guest-%04d" % GUEST_COUNT)
        GUEST_COUNT += 1
        rows, images = run_guest(kernel=GUEST_KERNEL, inputs=inputs,
                                 commands=[translated], exports=exports, evidence=directory)
        row = rows[0]
        if target:
            if images[0] is not None:
                target.write_bytes(images[0])
                target.chmod(0o700)
            elif target.exists():
                target.unlink()
        return subprocess.CompletedProcess(command, row["rc"], row["stdout"], row["stderr"])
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


def file_at(data, addr, size=1, flags=0):
    matches = []
    for seg in loads(data):
        if (seg["flags"] & flags == flags and seg["addr"] <= addr
                and addr + size <= seg["addr"] + seg["size"]):
            off = seg["off"] + addr - seg["addr"]
            if off + size <= len(data):
                matches.append(off)
    assert len(matches) == 1, ("unmapped or ambiguous range", addr, size, flags)
    return matches[0]


def entry(data):
    va = struct.unpack_from("<Q", data, 24)[0]
    return va, file_at(data, va)


def signed(x, bits):
    return x - (1 << bits) if x & (1 << (bits - 1)) else x


def seed_template(tmp, arm):
    """Assemble the independently maintained seed template and relocation labels."""
    arch = "arm64" if arm else "x86_64"
    prefix = "aarch64-linux-gnu-" if arm else ""
    source = ROOT / "tools/fast/kernels" / f"canary_{arch}.S"
    obj, raw = tmp / f"seed-{arch}.o", tmp / f"seed-{arch}.bin"
    for args in ([prefix + "as", "-o", obj, source],
                 [prefix + "objcopy", "-O", "binary", "--only-section=.text", obj, raw]):
        p = run(args)
        assert p.returncode == 0, (args[0], p.returncode, p.stderr)
    p = run([prefix + "nm", "-n", obj])
    assert p.returncode == 0, p.stderr
    labels = {}
    for name in ("seed", "slot", *(() if arm else ("seal",))):
        hits = re.findall(rb"^([0-9a-f]+) T sov_canary_" + name.encode() + rb"$", p.stdout, re.M)
        assert len(hits) == 1, (arch, name, p.stdout)
        labels[name] = int(hits[0], 16)
    expected = raw.read_bytes()
    assert labels["seed"] == 0
    # x64 can replace the final seal RET with its generated RELRO routine.
    end = len(expected) if arm else labels["seal"]
    assert (arm or expected[end:] == b"\xc3") and labels["slot"] < end
    return expected[:end], labels["slot"]


def arm_page_data(data, va, at):
    adrp, add = struct.unpack_from("<II", data, at)
    assert (adrp & 0x9f00001f, add & 0xffc003ff) == (0x90000009, 0x91000129), (hex(adrp), hex(add))
    delta = signed(((adrp >> 29) & 3) | (((adrp >> 5) & 0x7ffff) << 2), 21) * 4096
    return (va & ~4095) + delta + ((add >> 10) & 4095)


def seed_at(data, arm, call_offset, seed_offset, template):
    """Bind emitted relocation offsets to an actual branch and seed body."""
    assert data[:7] == b"\x7fELF\x02\x01\x01", "not a little-endian ELF64 executable"
    machine = struct.unpack_from("<H", data, 18)[0]
    assert machine == (183 if arm else 62), ("unexpected ELF machine", machine)
    va, at = entry(data)
    assert data[at:at + 4] == (bytes.fromhex("5f2403d5") if arm else bytes.fromhex("f30f1efa"))
    assert 4 <= call_offset < seed_offset, ("invalid seed offsets", call_offset, seed_offset)
    call = va + call_offset
    call_at = file_at(data, call, 4 if arm else 5, 1)
    if arm:
        assert call % 4 == 0
        word = struct.unpack_from("<I", data, call_at)[0]
        assert word >> 26 == 0b100101, ("not BL", hex(word))
        target = call + signed(word & 0x3ffffff, 26) * 4
    else:
        assert data[call_at] == 0xe8, ("not CALL rel32", call_at)
        target = call + 5 + struct.unpack_from("<i", data, call_at + 1)[0]
    assert target == va + seed_offset, ("seed branch target mismatch", target, va + seed_offset)
    expected, slot = template
    slot_size = 8 if arm else 4
    pos = file_at(data, target, len(expected), 1)
    body = data[pos:pos + len(expected)]
    assert (body[:slot] == expected[:slot]
            and body[slot + slot_size:] == expected[slot + slot_size:]), "seed body does not match assembled template"
    if arm:
        cookie = arm_page_data(data, target + slot, pos + slot)
    else:
        cookie = target + slot + 4 + struct.unpack_from("<i", body, slot)[0]
    assert cookie % 8 == 0
    key_at = file_at(data, cookie, 8, 2)
    assert data[key_at:key_at + 8] == bytes(8), "seed store does not target an initially zero key"
    return pos, dict(entry_va=va, call_offset=call_offset, call_file_offset=call_at,
                     seed_va=target, seed_file_offset=pos, key_va=cookie, key_file_offset=key_at,
                     seed_body_bytes=len(body), assembled_template_bytes=len(expected),
                     assembled_template_sha256=hashlib.sha256(expected).hexdigest())


def instrument(core, arm):
    # Record code offsets from the actual emitter, then verify them on disk.
    # The optional CPU capability call is allowed to precede the seed call.
    probe = OBSERVE + ("    print canary_addr\n" if arm else "")
    needle = "  compile_src(nlen)\n"
    assert core.count(needle) == 1
    core = core.replace(needle, needle + probe)
    indent = "  " if arm else "      "
    call = "can_seed_fix" if arm else "seed_call"
    seed = indent + "dummy: emit_canary_seed()\n"
    assert core.count(seed) == 1
    return core.replace(seed, indent + "if probe_id > 0\n" +
                        indent + "  print " + call + "\n" +
                        indent + "  print clen\n" + seed)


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
    probes = []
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
        out = tmp / ("arm-cookie-probe-%02d" % len(probes))
        out.write_bytes(clone)
        out.chmod(0o700)
        probes.append((flip, out))
    observed = []
    if GUEST_KERNEL is not None and probes:
        from arm64_guest import run_guest
        global GUEST_COUNT
        folder = GUEST_EVIDENCE / ("guest-%04d" % GUEST_COUNT)
        GUEST_COUNT += 1
        rows, _ = run_guest(kernel=GUEST_KERNEL,
            inputs={path.name: path for _, path in probes},
            commands=[["/job/" + path.name] for _, path in probes],
            exports=[], evidence=folder)
        for (flip, path), row in zip(probes, rows, strict=True):
            observed.append((flip, path, row["rc"], row["stdout"], row["stderr"]))
    else:
        for flip, path in probes:
            result = run(["qemu-aarch64", path])
            observed.append((flip, path, result.returncode, result.stdout, result.stderr))
    receipts = []
    for flip, path, rc, stdout, stderr in observed:
        if flip:
            assert rc in (-signal.SIGILL, -signal.SIGTRAP, 132, 133) and not stdout, (flip, rc, stdout, stderr)
        else:
            assert (rc, stdout, stderr) == (0, b"", b""), (rc, stdout, stderr)
        receipts.append(dict(flip=flip, rc=rc, image_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            stdout_sha256=hashlib.sha256(stdout).hexdigest(), stderr_sha256=hashlib.sha256(stderr).hexdigest()))
        count += 1
    assert count == len(flips), "missing checker probes"
    (tmp / "arm-checker-faults.json").write_text(json.dumps(receipts, indent=2) + "\n")
    return count


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path)
    ap.add_argument("--lane", choices=("all", "x64", "arm64"), default="all")
    ap.add_argument("--x64-compiler", type=Path, default=ROOT / "compilers/linux/compiler")
    ap.add_argument("--arm64-compiler", type=Path, default=ROOT / "compilers/linux/arm64/compiler.arm64")
    ap.add_argument("--arm64-kernel", type=Path, help="use a full-system Linux guest for ARM64 startup")
    ap.add_argument("--artifacts", type=Path, help="new directory to keep emitted images and seed templates")
    ap.add_argument("--fault-shard", choices=["all", "1/4", "2/4", "3/4", "4/4"])
    a = ap.parse_args()
    if not __debug__:
        ap.error("canary proof requires Python assertions enabled")
    if a.artifacts:
        a.artifacts.mkdir(mode=0o700)
    cap = (2 if a.arm64_kernel else 1) * 1024 ** 3
    resource.setrlimit(resource.RLIMIT_AS, (cap, cap))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    rows = []
    storage = (nullcontext(a.artifacts) if a.artifacts else
               tempfile.TemporaryDirectory(prefix="sov-canary-entropy-"))
    with storage as td:
        tmp = Path(td)
        global GUEST_KERNEL, GUEST_EVIDENCE
        GUEST_KERNEL, GUEST_EVIDENCE = a.arm64_kernel, tmp
        source = tmp / "observe.sov"
        source.write_text(unsafe_tasks(FIXTURE))
        for lane, prefix, binary, core_path in [
            ("x86-64", [], a.x64_compiler, "tools/fast/native_core.sov"),
            ("arm64-guest" if a.arm64_kernel else "arm64-qemu", ["qemu-aarch64"], a.arm64_compiler, "tools/fast/native_core_arm64.sov")
        ]:
            arm = bool(prefix)
            if (a.lane == "x64" and arm) or (a.lane == "arm64" and not arm):
                continue
            if a.fault_shard and not arm:
                continue
            cc, core = ROOT / binary, compiler_source(ROOT / core_path)
            # Only this temporary inspection compiler redirects the named
            # fixture's address to the existing cookie. No public API is added.
            src, spy = tmp / f"{lane}-cc.sov", tmp / f"{lane}-cc"
            src.write_text(instrument(core, arm))
            stage_relative_includes(ROOT / core_path, tmp, core)
            p = run([*prefix, cc, src, "-o", spy, "--unsafe", "--allow-fs"])
            assert p.returncode == 0, (lane, p.stderr)
            out = tmp / f"{lane}-entropy"
            p = run([*prefix, spy, source, "-o", out])
            assert p.returncode == 0, (lane, p.stderr)
            meta = list(map(int, p.stdout.split()))
            assert len(meta) == (5 if arm else 4) and meta[0] > 0 and meta[1] >= 0, (lane, meta)
            data = out.read_bytes()
            p = run([*prefix, spy, source, "-o", out])
            assert (p.returncode == 0 and out.read_bytes() == data
                    and list(map(int, p.stdout.split())) == meta), "nondeterministic image or emitter metadata"
            template = seed_template(tmp, arm)
            pos, seed = seed_at(data, arm, meta[-2], meta[-1], template)
            keys = []
            for _ in range(0 if a.fault_shard else 16):
                p = run([*prefix, out, "extra-argv"])
                assert p.returncode == 0 and not p.stderr and len(p.stdout) == 16, (lane, p)
                auxv_seed, key = p.stdout[:8], p.stdout[8:]
                assert key == auxv_seed, (lane, auxv_seed.hex(), key.hex())
                keys.append(key)
            assert len(set(keys)) == len(keys) and bytes(8) not in keys, lane
            if arm:
                compare, missing = struct.pack("<I", 0xf100645f), struct.pack("<I", 0xf100005f)
                load, null = struct.pack("<I", 0xf9400422), struct.pack("<I", 0xd2800002)
            else:
                compare, missing = bytes.fromhex("4883f819"), bytes.fromhex("4883f800")
                load, null = bytes.fromhex("488b4108"), bytes.fromhex("4831c090")
            seed_cases = [] if a.fault_shard else [("missing-AT_RANDOM", compare, missing),
                                                       ("null-AT_RANDOM", load, null)]
            receipts = []
            for label, before, after in seed_cases:
                region = data[pos:pos + len(template[0])]
                assert region.count(before) == 1, (lane, label, region.hex())
                clone = bytearray(data)
                at = pos + region.index(before)
                clone[at:at+len(after)] = after
                bad = tmp / f"{lane}-{label}"
                bad.write_bytes(clone)
                bad.chmod(0o700)
                p = run([*prefix, bad])
                assert p.returncode in (-signal.SIGILL, -signal.SIGTRAP, 132, 133) and not p.stdout, (lane, label, p)
                receipts.append(dict(control=label, rc=p.returncode, patch_file_offset=at,
                                     image_sha256=hashlib.sha256(clone).hexdigest(),
                                     stdout_sha256=hashlib.sha256(p.stdout).hexdigest(),
                                     stderr_sha256=hashlib.sha256(p.stderr).hexdigest()))
            flips = []
            if a.fault_shard == "all":
                flips = [0, *(1 << bit for bit in range(64)), (1 << 64) - 1]
            elif a.fault_shard:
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
                             actual_checker_fault_probes=faults, seed_binding=seed,
                             fault_results=receipts, fixture_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                             fixture_image_sha256=hashlib.sha256(data).hexdigest(),
                             inspection_compiler_sha256=hashlib.sha256(spy.read_bytes()).hexdigest(),
                             compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest()))
            print("ok", lane, len(keys), "exact AT_RANDOM matches,", len(seed_cases),
                  "seed traps,", faults, "actual checker fault probes", a.fault_shard or "", flush=True)
    assert rows, "empty canary lane selection"
    if a.output:
        a.output.write_text(json.dumps(dict(passed=True, requested_lane=a.lane,
            full_lane_population=a.lane == "all" and not a.fault_shard,
            execution_scope="ARM64 guest kernel" if a.arm64_kernel else "native x64 / ARM64 user-mode model",
            lanes=rows), indent=2) + "\n")


if __name__ == "__main__":
    main()
