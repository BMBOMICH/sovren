#!/usr/bin/env python3
"""Port the single-pass native_core engine to the x86-64 OS containers.

The promoted core is target-neutral above the syscall seam.  A target is
described by (a) the handful of backend tasks that carry OS immediates or a
foreign container header, (b) the target runtime's mmap ABI, and (c) the
rt.sov path baked into the compiler.  The task bodies live in
tools/fast/targets/tasks_<target>.json so this tool stays small and the
target code remains reviewable as source.

Bridged ELF/SXE targets use build_foreign. The Darwin task snapshots remain
a development recipe.

usage: python3 tools/fast/port_target.py --out-root DIR [target ...]
       python3 tools/fast/port_target.py --out-root DIR --no-build all
"""
from __future__ import annotations
import argparse, hashlib, json, os, re, subprocess, sys
from pathlib import Path
import tempfile

import build_foreign

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / "tools/fast/native_core.sov"
RT = ROOT / "tools/fast/rt.sov"
TASKS = ROOT / "tools/fast/targets"
BOOTSTRAP = Path(os.environ.get("SOV_BOOTSTRAP", ROOT / "compilers/linux/compiler"))

# mmap: (syscall_number, flags) or ("params", syscall_number)
# write/exit: the numbers baked into emitted programs.  Targets in CORE_EMIT
# share the core's PC-relative print/exit tasks (only these two numbers change);
# haiku keeps its own register-shuffling seam, macos its Mach-O class numbers.
TARGETS = {
    "freebsd":   dict(dir="compilers/operating-systems/freebsd",   osabi=9,  mmap=(477, 5122), write=4, exit=1, main_entry=1080863910597805961),
    "openbsd":   dict(dir="compilers/operating-systems/openbsd",   osabi=12, mmap=(49, 5122), write=4, exit=1, main_entry=1080863910597805961),
    "netbsd":    dict(dir="compilers/operating-systems/netbsd",    osabi=2,  mmap=(197, 4098), write=4, exit=1, main_entry=1080863910597805961),
    "dragonfly": dict(dir="compilers/operating-systems/dragonfly", osabi=0,  mmap=(197, 5122), write=4, exit=1, main_entry=1080863910597805961),
    "illumos":   dict(dir="compilers/operating-systems/illumos",   osabi=6,  mmap=(115, 258), write=4, exit=1, main_entry=1080863910597805961),
    "sovrenos":  dict(dir="compilers/operating-systems/sovrenos",  osabi=0,  mmap=(18, 16418), write=12, exit=60),
    "redox":     dict(dir="compilers/operating-systems/redox",     osabi=0,  mmap=(536870912, 34), write=553648132, exit=1, main_entry=1080863910597805961),
    "haiku":     dict(dir="compilers/operating-systems/haiku",     osabi=0,  mmap=(5, 34), write=151, exit=41, main_entry=1080863911268894601),
    "serenityos":dict(dir="compilers/operating-systems/serenityos",osabi=0,  mmap=("params", 80), write=155, exit=26, main_entry=1080863911017238665),
    "macos":     dict(dir="compilers/apple/macos",                 osabi=None, mmap=(33554565, 4098), write=33554436, exit=33554433, hdr_len=360, main_entry=1081426860551227273),
}

# ELF facades whose emitted programs use the Linux `mov eax,N; syscall` seam.
# They reuse the promoted core's PC-relative print/exit tasks verbatim and only
# substitute SYS_WRITE/SYS_EXIT, so their images stay byte-for-byte the Linux
# size with the syscall immediate as the only delta.
CORE_EMIT = {"freebsd", "openbsd", "netbsd", "dragonfly", "illumos",
             "sovrenos", "redox", "serenityos"}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_task_map(target: str) -> dict[str, str]:
    return json.loads((TASKS / f"tasks_{target}.json").read_text())


def task_pattern(name: str) -> re.Pattern[str]:
    return re.compile(
        r"(?m)^" + re.escape(name) + r"(?:[ \t]+[^\n]*)?:[ \t]*\n"
        r"(?:[ \t][^\n]*\n|[ \t]*\n)*"
    )


def graft_task(text: str, name: str, body: str) -> str:
    pat = task_pattern(name)
    ms = list(pat.finditer(text))
    if not ms:
        anchor = "#-- main --"
        assert anchor in text, f"no anchor for new task {name}"
        return text.replace(anchor, body.rstrip("\n") + "\n" + anchor, 1)
    assert len(ms) == 1, f"{name}: {len(ms)} definitions"
    return text[:ms[0].start()] + body.rstrip("\n") + "\n" + text[ms[0].end():]


def fix_hdr_len(text: str, value: int) -> str:
    return re.sub(r"(?m)^HDR_LEN: \d+$", f"HDR_LEN: {value}", text, count=1)


def runtime_for(spec: dict) -> str:
    rt = RT.read_text()
    mmap = spec["mmap"]
    if mmap[0] == "params":
        nr = mmap[1]
        pat = re.compile(
            r"(?m)^([ \t]*)([A-Za-z_0-9]+): syscall\(9, 0, (\d+), 3, 16418, 0 - 1, 0\)$"
        )

        def params(m: re.Match[str]) -> str:
            ind, dst, size = m.group(1), m.group(2), m.group(3)
            return (
                f"{ind}_sm0: 0\n"
                f"{ind}_sm1: {size}\n"
                f"{ind}_sm2: 3\n"
                f"{ind}_sm3: 0\n"
                f"{ind}_sm4: 0 - 1\n"
                f"{ind}_sm5: 0\n"
                f"{ind}{dst}: syscall({nr}, addr_of _sm0, 0, 0, 0, 0, 0)"
            )
        rt, n = pat.subn(params, rt)
        assert n >= 2, f"serenity params: {n} mmap sites"
    else:
        nr, flags = mmap
        rt, n = re.subn(
            r"syscall\(9, 0, (.+?), 3, 16418, 0 - 1, 0\)",
            lambda m: f"syscall({nr}, 0, {m.group(1)}, 3, {flags}, 0 - 1, 0)",
            rt,
        )
        assert n >= 2, f"{nr}: {n} mmap sites"
    return rt


def build_source(target: str) -> str:
    spec = TARGETS[target]
    core = CORE.read_text()
    # Retained foreign entry and writer tasks do not own Linux's startup
    # data seal. Keep any maintained memory dispatch on the call boundary.
    cache = "\nSIMD_AVX_CACHE: 1\n"
    if core.count(cache) != 1:
        raise ValueError("SIMD dispatch cache seam changed")
    core = core.replace(cache, "\nSIMD_AVX_CACHE: 0\n", 1)
    tasks = read_task_map(target)
    # N33: `main`, `flush_image` and `elf_header` are *hosted* by the core, not
    # by the target.  A facade is a Linux-hosted cross compiler: its own file
    # I/O runs on this host, and its container header must stay in step with the
    # layout the core emits (segments, W^X, atomic rename).  The per-target task
    # snapshots predate all of that, so grafting them in rebuilt an image whose
    # header disagreed with its own data addresses.  Only the code-emission and
    # runtime-seam tasks are target specific.
    # Mach-O is a different container with its own segment table; it is built
    # from a paired header/flush snapshot and is verified structurally only.
    skip = {"main", "rtpath"} if target == "macos" else {"main", "flush_image", "elf_header", "rtpath"}
    if target in CORE_EMIT:
        # The per-target snapshots predate the PC-relative print/exit layout.
        # Reuse the promoted core tasks and parameterise only the two numbers.
        skip |= {"emit_print_text", "emit_print_str", "emit_prelude", "st_stop"}
    for name, body in tasks.items():
        if name in skip:
            continue
        core = graft_task(core, name, body)
    # N33: the container header now comes from the core, so the one field a
    # target still owns is the ELF OSABI byte (freebsd 9, openbsd 12, netbsd 2,
    # illumos 6, ...).  Everything else about the layout is shared.
    osabi = spec.get("osabi", 0)
    if osabi:
        needle = "  poke_byte(img,6,1)\n"
        assert core.count(needle) >= 1, "elf_header ident seam missing"
        core = core.replace(needle, needle + f"  poke_byte(img,7,{osabi})\n", 1)
    if "hdr_len" in spec:
        core = fix_hdr_len(core, spec["hdr_len"])
    if "main_entry" in spec:
        old = "poke_i64(code,clen,1080863911587661705)"
        assert core.count(old) == 1, "main entry immediate"
        core = core.replace(old, f"poke_i64(code,clen,{spec['main_entry']})")
    if target in CORE_EMIT:
        assert "\nSYS_WRITE: 1\n" in core and "\nSYS_EXIT: 60\n" in core, "syscall constants"
        core = core.replace("\nSYS_WRITE: 1\n", f"\nSYS_WRITE: {spec['write']}\n", 1)
        core = core.replace("\nSYS_EXIT: 60\n", f"\nSYS_EXIT: {spec['exit']}\n", 1)
    # The runtime stays in <target>/rt.sov and is appended by the compiler at
    # user-program compile time.  Keeping it out of compiler.sov means a
    # self-compile does not append a second copy and the fleet closes at gen1.
    return core.rstrip("\n") + "\n"


def container_info(path: Path) -> dict:
    b = path.read_bytes()
    out = {"bytes": len(b), "sha256": sha(b)}
    if b[:4] == b"\x7fELF":
        out.update(format="ELF64", osabi=b[7], machine=int.from_bytes(b[18:20], "little"))
    elif b[:4] == b"\xcf\xfa\xed\xfe":
        out.update(format="Mach-O64",
                   cputype=int.from_bytes(b[4:8], "little"),
                   filetype=int.from_bytes(b[12:16], "little"),
                   ncmds=int.from_bytes(b[16:20], "little"))
    elif b[:2] == b"MZ":
        out.update(format="PE", pe_offset=int.from_bytes(b[0x3c:0x40], "little"))
    else:
        out.update(format="unknown")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("targets", nargs="*", default=[])
    ap.add_argument("--out-root", required=True, type=Path,
                    help="write candidates to new target directories under this scratch root")
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--self", action="store_true",
                    help="also produce a target-native self-build and check gen1==gen2")
    ap.add_argument("--runner", action="append", default=[], help="explicit target runner argv token; repeat as needed")
    args = ap.parse_args()
    names = args.targets or list(TARGETS)
    if names == ["all"]:
        names = list(TARGETS)
    if len(names) != len(set(names)) or any(name not in TARGETS for name in names):
        ap.error("expected distinct known targets: " + ", ".join(TARGETS))
    if args.self and (not args.runner or args.no_build or len(names) != 1 or names[0] == "macos"):
        ap.error("--self requires one bridged target, an explicit target runner and a build")
    destination = args.out_root.resolve()
    if destination.is_relative_to(ROOT / "compilers"):
        ap.error("out-root must be outside installed compiler paths")
    report = {}
    for name in names:
        outdir = destination / name
        outdir.mkdir(parents=True)
        src, exe, rt_file = (outdir / file for file in ("compiler.sov", "compiler", "rt.sov"))
        bridged = name in build_foreign.OSABI
        if bridged:
            if args.no_build:
                with tempfile.TemporaryDirectory(prefix="sov-port-") as tmp:
                    source, runtime, _ = build_foreign.derive(name, Path(tmp), canonical_runtime=True)
                    src.write_bytes(source.encode())
                    rt_file.write_bytes(runtime.encode())
            else:
                build_foreign.build(name, exe, src)
        else:
            rt_file.write_text(runtime_for(TARGETS[name]))
            src.write_text(build_source(name))
        row = {"target": name, "source": str(src), "source_bytes": src.stat().st_size,
               "source_sha256": sha(src.read_bytes()), "runtime": str(rt_file),
               "runtime_sha256": sha(rt_file.read_bytes()),
               "recipe": "canonical-build_foreign" if bridged else "historical-Darwin-development"}
        if not args.no_build:
            if not bridged:
                subprocess.run([str(BOOTSTRAP), str(src), "-o", str(exe), "--unsafe"],
                               cwd=ROOT, check=True, timeout=15)
            build_foreign.completed_output(exe)
            row["binary"] = str(exe)
            row.update(container_info(exe))
            if args.self:
                native, g2 = outdir / "compiler.native", outdir / "compiler.native.repeat"
                subprocess.run([str(exe), str(src), "-o", str(native), "--unsafe"],
                               cwd=ROOT, check=True, timeout=15)
                build_foreign.completed_output(native)
                subprocess.run([*args.runner, str(native), str(src), "-o", str(g2), "--unsafe"],
                               cwd=ROOT, check=True, timeout=15)
                build_foreign.completed_output(g2)
                first, second = native.read_bytes(), g2.read_bytes()
                if first != second:
                    raise ValueError(f"{name}: target-native compiler generations differ")
                row.update(native=str(native), runner=args.runner, native_sha256=sha(first),
                           native_gen2_sha256=sha(second), native_closure=True)
        report[name] = row
        print(json.dumps(row), flush=True)
    (destination / "last-port.json").write_text(json.dumps(report, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
