#!/usr/bin/env python3
"""Check random bounds using actual emitted Linux ELF instructions and a Python oracle."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import platform
import random
import resource
import shlex
import struct
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
MAX = (1 << 63) - 1
MIN = -MAX - 1
WORD = (1 << 64) - 1
SEED = 621697
PAGE = 4096


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def word(value):
    return f"({value})" if value != MIN else "bshl(1, 63)"


def population():
    bounds = {0, 1, MAX, MIN, MIN + 1, -1}
    for k in range(1, 63):
        bounds.update((2**k - 1, 2**k, 2**k + 1))
    ranges = {(0, 0), (9, 1), (MAX, MIN), (-1, 0), (MIN, MIN),
              (MIN, MIN + 1), (MAX - 1, MAX), (0, MAX), (MIN, -1),
              (MIN, 0), (-1, MAX), (MIN, MAX - 1), (MIN, MAX), (-71, 8)}
    for k in range(1, 63):
        ranges.update(((-2**k, 2**k - 1), (-2**k, 2**k), (-2**k + 1, 2**k - 1)))
    return sorted(bounds), sorted(ranges)


def generate():
    source = ["use rand", "probe_below n:", "    unsafe:", "        print rand_below(n)",
              "probe_range lo hi:", "    unsafe:", "        print rand_range(lo, hi)", "main:", "    unsafe:"]
    bounds, ranges = population()
    inputs = []
    oracle = []
    entropy = []
    generator = random.Random(SEED)
    for op, arguments in ([("below", [n]) for n in bounds]
                          + [("range", [lo, hi]) for lo, hi in ranges]):
        if op == "below":
            lo, width = 0, max(1, arguments[0])
        else:
            lo, hi = arguments
            width = max(1, hi - lo + 1)
        mask = (1 << (width - 1).bit_length()) - 1
        for mode in ("min", "max", "retry", "interior"):
            source.append(f"        probe_{op}({', '.join(map(word, arguments))})")
            inputs.append([op, arguments, mode, lo, lo + width - 1])
            accepted = ({"min": 0, "max": width - 1, "retry": width - 1,
                         "interior": generator.randrange(width)})[mode]
            if width != 1:
                if mode == "retry" and mask >= width:
                    entropy.append(WORD)
                entropy.append((generator.getrandbits(64) & ~mask) | accepted)
            oracle.append(lo + accepted)
    return "\n".join([*source, "    return 0", ""]).encode(), inputs, oracle, entropy


def run(argv, dest, name, *, cwd=ROOT):
    cmd = ["timeout", "-k", "2s", "15s", *map(str, argv)]
    def constrain():
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=18, preexec_fn=constrain)
    outputs = {}
    for suffix, data in (("stdout", r.stdout), ("stderr", r.stderr)):
        path = dest / f"{name}.{suffix}"
        path.write_bytes(data)
        outputs[suffix] = {"path": path.name, "sha256": sha(data)}
    return {"argv": cmd, "cwd": str(cwd), "rc": r.returncode, **outputs}, r.stdout


def simulate(raw, lane, entropy, *, reads=None):
    """Small syscall model for the actual candidate image. All other syscalls fail the check."""
    import unicorn as u
    import unicorn.arm64_const as ar
    import unicorn.x86_const as xr
    machine = 62 if lane == "x64" else 183
    elf, = struct.unpack_from("<I", raw, 0)
    elf_type, elf_machine = struct.unpack_from("<HH", raw, 16)
    if (elf, raw[4:7], elf_type, elf_machine) != (0x464c457f, b"\2\1\1", 3, machine):
        raise ValueError("wrong target or malformed ELF")
    entry, phdr = struct.unpack_from("<QQ", raw, 24)
    size, count = struct.unpack_from("<HH", raw, 54)
    is_x86 = lane == "x64"
    m = u.Uc(u.UC_ARCH_X86, u.UC_MODE_64) if is_x86 else u.Uc(u.UC_ARCH_ARM64, u.UC_MODE_ARM)
    m.ctl_set_tcg_buffer_size(16 << 20)
    base = 0x400000
    for i in range(count):
        typ, flags, offset, addr, _, fs, ms, align = struct.unpack_from("<IIQQQQQQ", raw, phdr + i * size)
        if typ != 1:  # PT_LOAD
            continue
        if addr % PAGE or offset + fs > len(raw) or not 0 < fs <= ms or flags & 3 == 3:
            raise ValueError("unexpected loadable segment")
        perms = ((u.UC_PROT_READ if flags & 4 else 0) | (u.UC_PROT_WRITE if flags & 2 else 0)
                 | (u.UC_PROT_EXEC if flags & 1 else 0))
        m.mem_map(base + addr, (ms + PAGE - 1) & -PAGE, perms)
        m.mem_write(base + addr, raw[offset:offset + fs])
    stack = 0x40000000
    m.mem_map(stack, PAGE * 64, u.UC_PROT_READ | u.UC_PROT_WRITE)
    sp = stack + PAGE * 63
    m.mem_write(sp + 128, b"rand-bounds\0")
    m.mem_write(sp + 256, bytes.fromhex("5d77d5a68cf1c4414204e08d62ebac14"))
    m.mem_write(sp, struct.pack("<10Q", 1, sp + 128, 0, 0,
                               6, PAGE, 25, sp + 256, 0, 0))
    m.reg_write(xr.UC_X86_REG_RSP if is_x86 else ar.UC_ARM64_REG_SP, sp)
    machine_regs = (
        (xr.UC_X86_REG_RAX, (xr.UC_X86_REG_RDI, xr.UC_X86_REG_RSI, xr.UC_X86_REG_RDX,
                             xr.UC_X86_REG_R10, xr.UC_X86_REG_R8, xr.UC_X86_REG_R9), xr.UC_X86_REG_RAX)
        if is_x86 else
        (ar.UC_ARM64_REG_X8, (ar.UC_ARM64_REG_X0, ar.UC_ARM64_REG_X1, ar.UC_ARM64_REG_X2,
                             ar.UC_ARM64_REG_X3, ar.UC_ARM64_REG_X4, ar.UC_ARM64_REG_X5), ar.UC_ARM64_REG_X0)
    )
    syscalls = ({1: "write", 9: "mmap", 11: "munmap", 60: "exit", 158: "tls",
                 157: "prctl", 231: "exit", 318: "getrandom"}
                if is_x86 else
                {64: "write", 93: "exit", 94: "exit", 167: "prctl",
                 215: "munmap", 222: "mmap", 278: "getrandom"})
    write = bytearray()
    stderr = bytearray()
    trace = Counter()
    failures = []
    address = 0x10000000
    exit_status = None
    draws = 0
    read_addresses = []
    read_sizes = []
    pc_reg = xr.UC_X86_REG_RIP if is_x86 else ar.UC_ARM64_REG_PC

    def operate(mu, *args):
        nonlocal address, exit_status, draws
        try:
            nr_reg, arg_regs, result_reg = machine_regs
            nr = mu.reg_read(nr_reg)
            if nr not in syscalls:
                raise ValueError(f"unmodeled trap {args[0] if not is_x86 else 'syscall'} "
                                 f"nr={nr}, pc={mu.reg_read(pc_reg):#x}")
            op = syscalls[nr]
            a, b, c, d, e, f = (mu.reg_read(reg) for reg in arg_regs)
            trace[op] += 1
            if op == "mmap":
                if a != 0 or b <= 0 or b > (1 << 28) or c != 3 or (d & 0x22 != 0x22) or e != WORD or f:
                    raise ValueError(f"unsupported mmap args {a, b, c, d, e, f}")
                n = (b + PAGE - 1) & -PAGE
                result = address
                mu.mem_map(result, n, u.UC_PROT_READ | u.UC_PROT_WRITE)
                address += n + PAGE
            elif op == "munmap":
                mu.mem_unmap(a, (b + PAGE - 1) & -PAGE)
                result = 0
            elif op == "prctl":
                # Deliberately model successful sandbox startup. This is not M01 kernel evidence.
                if (a, b) not in {(4, 0), (38, 1), (22, 2)}:
                    raise ValueError(f"unexpected prctl arguments {a, b}")
                result = 0
            elif op == "tls":
                if a != 0x1001:
                    raise ValueError(f"unexpected arch_prctl operation {a}")
                mu.reg_write(xr.UC_X86_REG_GS_BASE, b)
                result = 0
            elif op == "getrandom":
                read_addresses.append(a)
                read_sizes.append(b)
                if c != 0:
                    raise ValueError(f"unexpected entropy request #{draws}, length={b}, flags={c}")
                if reads is None:
                    if b != 8:
                        raise ValueError(f"unexpected word request #{draws}, length={b}")
                    if draws >= len(entropy):
                        raise ValueError("oracle entropy underflow")
                    mu.mem_write(a, struct.pack("<Q", entropy[draws]))
                    result = 8
                else:
                    if draws >= len(reads):
                        raise ValueError("unexpected additional getrandom call")
                    requested, result, chunk = reads[draws]
                    if requested != b:
                        raise ValueError(f"wrong remaining length: {b}, expected {requested}")
                    if chunk:
                        mu.mem_write(a, chunk)
                    result &= WORD
                draws += 1
            elif op == "write":
                if a not in (1, 2) or c > 131072:
                    raise ValueError(f"unexpected write fd={a}, length={c}")
                (write if a == 1 else stderr).extend(mu.mem_read(b, c))
                result = c
            elif op == "exit":
                exit_status = a
                mu.emu_stop()
                return
            mu.reg_write(result_reg, result)
        except Exception as error:
            failures.append(repr(error))
            mu.emu_stop()

    if is_x86:
        hook = m.hook_add(u.UC_HOOK_INSN, operate, None, 1, 0, xr.UC_X86_INS_SYSCALL)
    else:
        hook = m.hook_add(u.UC_HOOK_INTR, operate)
    try:
        m.emu_start(base + entry, 0, timeout=4_000_000, count=3_000_000)
    except u.UcError as error:
        pc = m.reg_read(pc_reg)
        failures.append(f"{error} at pc={pc:#x}; next bytes {bytes(m.mem_read(pc, 8)).hex()}")
    m.hook_del(hook)
    for start, end, _ in list(m.mem_regions()):
        m.mem_unmap(start, end - start + 1)
    return bytes(write), {"exit_status": exit_status, "draws": draws, "calls": dict(trace),
                          "failures": failures, "unicorn": u.__version__,
                          "emulated_instruction_cap": 3_000_000,
                          "translation_buffer_bytes": m.ctl_get_tcg_buffer_size(),
                          **({"read_sizes": read_sizes, "stderr": stderr.decode(errors="replace"),
                              "relative_addresses": [a-read_addresses[0] for a in read_addresses]} if reads is not None else {})}


def numbers(raw):
    try:
        return [int(value) for value in raw.decode("ascii").splitlines()]
    except (UnicodeError, ValueError):
        return None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--lane", choices=("x64", "arm64"), required=True)
    p.add_argument("--compiler", required=True, help="shell words parsed to an argv; no shell is started")
    p.add_argument("--flags", default="")
    p.add_argument("--guest-compiler", action="store_true", help="run a native ARM64 compiler in the kernel guest")
    execution = p.add_mutually_exclusive_group()
    execution.add_argument("--runner", help="ordinary execution lane, e.g. empty for native")
    execution.add_argument("--guest-kernel", type=Path, help="real ARM64 Linux kernel for QEMU full-system execution")
    p.add_argument("--artifact-parent", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    out = args.artifact_parent.resolve()
    out.mkdir(parents=True, exist_ok=False)
    source, inputs, oracle, entropy = generate()
    fixture = out / "rand_bounds.sov"
    fixture.write_bytes(source)
    (out / "oracle.json").write_text(json.dumps({"seed": SEED, "inputs": inputs, "output": oracle,
                                                 "entropy_words": entropy}, indent=2) + "\n")
    image = out / "rand_bounds"
    compiler = shlex.split(args.compiler)
    flags = shlex.split(args.flags)
    if args.guest_compiler:
        if not args.guest_kernel or args.lane != "arm64" or len(compiler) != 1:
            p.error("--guest-compiler requires --guest-kernel, the ARM64 lane, and one native compiler path")
        sys.path.insert(0, str(ROOT / "tools/verification"))
        from arm64_guest import run_guest
        library = {n.relative_to(ROOT).as_posix(): n for n in sorted((ROOT / "library").rglob("*.sov"))}
        library.update({"compiler": Path(compiler[0]).resolve(), "rand_bounds.sov": fixture,
                        "tools/fast/rt_arm64.sov": ROOT / "tools/fast/rt_arm64.sov"})
        body = ["/job/compiler", "/job/rand_bounds.sov", "-o", "/job/rand_bounds", *flags]
        cases, exports = run_guest(kernel=args.guest_kernel, inputs=library, commands=[body],
                                   exports=["rand_bounds"], evidence=out / "arm64-compile", timeout=45)
        row = {"argv": body, "cwd": "/job", "rc": cases[0]["rc"],
               "runner_receipt": "arm64-compile/runner.json"}
        for suffix in ("stdout", "stderr"):
            data = cases[0][suffix]
            path = out / f"compile.{suffix}"
            path.write_bytes(data)
            row[suffix] = {"path": path.name, "sha256": sha(data)}
        if exports[0] is not None:
            image.write_bytes(exports[0])
            image.chmod(0o700)
    else:
        row, _ = run([*compiler, fixture, "-o", image, *flags], out, "compile")
    rows = [{"name": "compile", **row, "passed": row["rc"] == 0 and image.is_file() and image.stat().st_size > 0}]
    artifact = None
    if rows[0]["passed"]:
        raw = image.read_bytes()
        artifact = sha(raw)
        emitted, result = simulate(raw, args.lane, entropy)
        (out / "emulated.stdout").write_bytes(emitted)
        good = (result["exit_status"] == 0 and not result["failures"] and result["draws"] == len(entropy)
                and numbers(emitted) == oracle)
        rows.append({"name": "bounded-emitted-code", "passed": good, "stdout": "emulated.stdout",
                     "stdout_sha256": sha(emitted), **result})
        mut = simulate(raw, args.lane, entropy[:-1])[1]
        rows.append({"name": "oracle-rejects-entropy-underflow", "passed": good
                     and mut["failures"] == ["ValueError('oracle entropy underflow')"]
                     and mut["draws"] == len(entropy) - 1 and mut["exit_status"] is None, **mut})
        if args.runner is not None or args.guest_kernel:
            if args.guest_kernel:
                if args.lane != "arm64":
                    p.error("--guest-kernel requires --lane arm64")
                sys.path.insert(0, str(ROOT / "tools/verification"))
                from arm64_guest import run_guest
                captured, _ = run_guest(kernel=args.guest_kernel, inputs={"rand_bounds": image},
                                        commands=[["/job/rand_bounds"]], exports=[],
                                        evidence=out / "arm64-guest", timeout=45)
                observed = captured[0]
                output = observed["stdout"]
                (out / "os-run.stdout").write_bytes(output)
                (out / "os-run.stderr").write_bytes(observed["stderr"])
                native = {"rc": observed["rc"], "status": observed["status"],
                          "scope": "AArch64 Linux under full-system QEMU",
                          "runner_receipt": "arm64-guest/runner.json",
                          "stdout": {"path": "os-run.stdout", "sha256": sha(output)},
                          "stderr": {"path": "os-run.stderr", "sha256": sha(observed["stderr"])}}
            else:
                native, output = run([*shlex.split(args.runner), image], out, "os-run")
            values = numbers(output)
            valid = values is not None and len(values) == len(inputs) and all(
                row[-2] <= x <= row[-1] for row, x in zip(inputs, values))
            rows.append({"name": "operating-system-entropy", "passed": native["rc"] == 0 and valid, **native})
    paths = ["library/core/rand.sov", "library/rand.sov"]
    doc = {"lane": args.lane, "host": platform.platform(), "compiler_command": compiler,
           "compiler_inputs": {str(x): sha(Path(x).read_bytes()) for x in compiler if Path(x).is_file()},
           "source_inputs": {n: sha((ROOT / n).read_bytes()) for n in paths},
           "source_revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
           "compiler_options": flags, "elf_sha256": artifact, "fixture_sha256": sha(source),
           "oracle_sha256": sha((out / "oracle.json").read_bytes()), "population": len(inputs),
           "scope": "bounded exact emitted instructions; mocked syscalls; OS lane only if requested",
           "rows": rows, "total": len(rows), "pass_all": all(x["passed"] for x in rows)}
    args.output.write_text(json.dumps(doc, indent=2) + "\n")
    print(f"{args.lane}: {sum(x['passed'] for x in rows)}/{len(rows)} checks pass; {len(inputs)} cases")
    return 0 if doc["pass_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
