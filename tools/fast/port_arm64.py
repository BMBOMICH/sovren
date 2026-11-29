#!/usr/bin/env python3
"""Graft the AArch64 task layer onto the Part 1 native_core frontend.

The frontend (expand/normalise/lint/parse/blocks/defers/arenas) is copied
verbatim.  Only the machine-output tasks, the I/O seam, the ELF header and
the print/start prelude are replaced.  The legacy ARM64 compiler is used
only as the bootstrap for this new single-pass compiler.
"""
from __future__ import annotations
import argparse, hashlib, json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / "tools/fast/native_core.sov"
TASKS = ROOT / "tools/fast/arm64_tasks.sov"
RT = ROOT / "tools/fast/rt.sov"
OUT = ROOT / "tools/fast/native_core_arm64.sov"
RT_OUT = ROOT / "tools/fast/rt_arm64.sov"
PRELUDE = ROOT / "tools/fast/arm64_prelude.bin"
BOOT = ROOT / "compilers/linux/arm64/compiler.arm64"
# The promoted arm64 image is the only correct bootstrap: it is the same core
# built for AArch64, so it lowers the arm64 source exactly like the shipped
# artifact.  The x86-64 ELF that used to sit at compilers/linux/arm64/compiler
# is a stale multipass artifact and emits a ~260 KB image from any input, so it
# is no longer used here.
BOOT_RUNNER = ["qemu-aarch64"]


def parse_tasks(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    cur = None
    buf: list[str] = []
    for ln in text.split("\n"):
        m = re.match(r"^([a-z_0-9]+)(\s+[^\n]*)?:[ \t]*$", ln)
        if m:
            if cur is not None:
                out[cur] = "\n".join(buf).rstrip() + "\n"
            cur = m.group(1)
            buf = [ln]
        elif cur is not None:
            buf.append(ln)
    if cur is not None:
        out[cur] = "\n".join(buf).rstrip() + "\n"
    return out


def task_pattern(name: str) -> re.Pattern[str]:
    return re.compile(
        r"(?m)^" + re.escape(name) + r"(?:[ \t]+[^\n]*)?:[ \t]*\n"
        r"(?:[ \t][^\n]*\n|[ \t]*\n)*"
    )


def graft(core: str, name: str, body: str) -> str:
    ms = list(task_pattern(name).finditer(core))
    if not ms:
        return core
    if len(ms) != 1:
        raise SystemExit(f"task {name}: {len(ms)} matches")
    return core[: ms[0].start()] + body.rstrip("\n") + "\n" + core[ms[0].end():]


def words(blob: bytes, start: int, end: int) -> str:
    out = []
    i = start
    while i + 4 <= end:
        v = int.from_bytes(blob[i:i + 4], "little")
        out.append(f"  emit4({v})")
        i += 4
    while i < end:
        out.append(f"  poke_byte(code,clen,{blob[i]})")
        out.append("  clen: clen + 1")
        i += 1
    return "\n".join(out)


def build_source() -> str:
    core = CORE.read_text().replace("CORE_FCNTL: 72", "CORE_FCNTL: 25")
    tasks = parse_tasks(TASKS.read_text())
    blob = PRELUDE.read_bytes()
    # 0x00..0x23 is _start, 0x24..0x73 print_str, 0x74..0xf3 print_int.
    tasks["emit_start"] = tasks["emit_start"].replace(
        "  #__START_WORDS__", words(blob, 0, 0x24))
    tasks["emit_prelude"] = tasks["emit_prelude"].replace(
        "  #__PRELUDE_WORDS__", words(blob, 0x24, 0xF4))
    extra = []
    for name, body in tasks.items():
        if task_pattern(name).search(core) is None:
            extra.append(body)
        else:
            core = graft(core, name, body)
    if extra:
        anchor = task_pattern("main").search(core)
        if anchor is None:
            raise SystemExit("main anchor missing for extra tasks")
        core = core[:anchor.start()] + "\n".join(extra) + "\n" + core[anchor.start():]
    core = core.replace("bnot(w)", "bxor(w,0 - 1)")
    core = core.replace("bnot(wt)", "bxor(wt,0 - 1)")
    # The AArch64 layer has no bnot intrinsic; rewrite any remaining call form
    # (prescan and the SWAR helpers introduce new word locals).
    core = re.sub(r"bnot\(([^()]+)\)", r"bxor(\1,0 - 1)", core)
    # N26: rtpath/libprefix are numeric pointer cells in the shared core; the
    # AArch64 default literal lives in the grafted resolve_paths task.
    assert "\nrtpath: 0\n" in core and "\nlibprefix: 0\n" in core, "N26 pointer cells"
    old = """  # _start: argv on the initial stack
  poke_i64(code,clen,2626879823648951112)
  clen: clen+8
  poke_i32(code,clen,59400)
  clen: clen+2
  main_fix: hole()
  entry_fix: main_fix
  poke_i64(code,clen,1080863911587661705)
  clen: clen+8
  poke_i32(code,clen,5)
  clen: clen+1
"""
    new = """  # AArch64 _start: argc/argv are passed on the caller stack.
  st0: clen
  emit_start()
  main_fix: st0 + 20
  entry_fix: main_fix
"""
    if old not in core:
        raise SystemExit("main entry block not found")
    core = core.replace(old, new, 1)
    core = core.replace(
        "if main_addr > 0\n    poke_i32(code,entry_fix,main_addr - entry_fix - 4)",
        "if main_addr > 0\n    a64_patch26(entry_fix,main_addr)", 1)
    return core.rstrip("\n") + "\n"


def fix_unaligned_names(text: str) -> str:
    """AArch64 bootstrap traps on unaligned peek_i64; make name paths byte-wise."""
    old_id = """id_hash p n:
  h: 5381
  i: 0
  as long as i + 8 <= n
    q: peek_i64(p,i)
    h: band(bxor(h, q) * 33, 262143)
    i: i + 8
  as long as i < n
    h: band(h * 33 + peek_byte(p,i),262143)
    i: i + 1
  return band(h, TAB_MASK)"""
    new_id = """id_hash p n:
  h: 5381
  i: 0
  as long as i < n
    h: band(h * 33 + peek_byte(p,i),262143)
    i: i + 1
  return band(h, TAB_MASK)"""
    text = text.replace(old_id, new_id, 1)
    old_eq = """str_eq a b n:
  i: 0
  as long as i + 8 <= n
    if peek_i64(a,i) != peek_i64(b,i) -> return 0
    i: i + 8
  as long as i < n
    if peek_byte(a,i) != peek_byte(b,i) -> return 0
    i: i + 1
  return 1"""
    new_eq = """str_eq a b n:
  i: 0
  as long as i < n
    if peek_byte(a,i) != peek_byte(b,i) -> return 0
    i: i + 1
  return 1"""
    text = text.replace(old_eq, new_eq, 1)
    fast = """      if n < 9
        mk: bshr(18446744073709551615,64 - n * 8)
        if band(peek_i64(peek_i64(syms,base + 8),0),mk) is band(peek_i64(p,0),mk) -> return peek_i64(syms,base + 24)
"""
    text = text.replace(fast, "", 2)
    fast_loc = """      if n < 9
        mk: bshr(18446744073709551615,64 - n * 8)
        if band(peek_i64(peek_i64(e,8),0),mk) is band(peek_i64(p,0),mk) -> return peek_i64(e,24)
"""
    text = text.replace(fast_loc, "", 1)
    text = text.replace("9259542123273814144", "bor(bshl(36170086419038336,8),128)")
    text = re.sub(r"0x([0-9A-Fa-f]+)", lambda m: str(int(m.group(1), 16)), text)
    old_loc = """loc_find p n:
  if loc_n is 0 -> return 0 - 1
  h: loc_hash(p, n)
  k: 0
  as long as k < 256
    e: lhash + h * 32
    if peek_i64(e,0) != loc_gen -> return 0 - 1
    if peek_i64(e,16) is n
      if str_eq(peek_i64(e,8),p,n) is 1 -> return peek_i64(e,24)
    h: (h + 1) & lmsk
    k: k + 1
  return 0 - 1"""
    new_loc = """loc_find p n:
  if loc_n is 0 -> return 0 - 1
  h: loc_hash(p, n)
  k: 0
  as long as k < 256
    e: lhash + h * 32
    if peek_i64(e,0) is loc_gen
      if peek_i64(e,16) is n
        if str_eq(peek_i64(e,8),p,n) is 1 -> return peek_i64(e,24)
    h: (h + 1) & lmsk
    k: k + 1
  return 0 - 1"""
    text = text.replace(old_loc, new_loc, 1)
    text = text.replace("""  pos: clen + 1
  poke_i64(code,clen,233)
  clen: clen+5""", """  pos: clen
  emit4(0x14000000)""", 1)
    text = text.replace('st_leave q lim:\n  li: cur_loop()\n  if li < 0\n    bad: 1\n    return lim\n  defer_emit(peek_i64(arena + B_DFR,li * 8))\n  ab: peek_i64(arena + B_AR,li * 8)\n  as long as exp_sp > ab\n    arena_restore_code()\n  pos: clen + 1\n  poke_i64(code,clen,233)\n  clen: clen+5\n  if lv_n < 4000\n    poke_i64(lv_list,lv_n * 8,pos)\n    lv_n: lv_n + 1\n  if not -> bad: 33\n  return lim', 'st_leave q lim:\n  li: cur_loop()\n  if li < 0\n    bad: 1\n    return lim\n  defer_emit(peek_i64(arena + B_DFR,li * 8))\n  ab: peek_i64(arena + B_AR,li * 8)\n  as long as exp_sp > ab\n    arena_restore_code()\n  pos: clen\n  emit4(0x14000000)\n  if lv_n < 4000\n    poke_i64(lv_list,lv_n * 8,pos)\n    lv_n: lv_n + 1\n  if not -> bad: 33\n  return lim', 1)
    text = re.sub(r"0x([0-9A-Fa-f]+)", lambda m: str(int(m.group(1), 16)), text)
    return text


def strip_comments(text: str) -> str:
    out = []
    for ln in text.split("\n"):
        i = ln.find("#")
        if i >= 0:
            ln = ln[:i].rstrip()
        if ln.strip():
            out.append(ln)
    return "\n".join(out) + "\n"


def build_runtime() -> str:
    rt = RT.read_text()
    # AArch64 syscall numbers for the same Linux seam: write 64, exit 93,
    # mmap 222, munmap 215, mlock 228, prctl 167.  The allocator/wipe/secret
    # logic is byte-identical; only the numbers differ.  write/exit carry the
    # P0.2/P0.3 abort path, so they must be remapped too or the arm64 runtime
    # would issue x86-64 write(1) / exit(60) numbers.
    rt = rt.replace("syscall(1, ", "syscall(64, ")
    rt = rt.replace("syscall(60, ", "syscall(93, ")
    rt = rt.replace("syscall(9, ", "syscall(222, ")
    rt = rt.replace("syscall(11, ", "syscall(215, ")
    rt = rt.replace("syscall(149, ", "syscall(228, ")
    rt = rt.replace("syscall(157, ", "syscall(167, ")
    return rt


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--out-dir", default=None)
    # P0.18: tools/fast/native_core_arm64.sov is the canonical ARM64 source.  It
    # is hand-synchronised with native_core.sov and its fixed point is verified
    # by bootstrap.sov on every build, while this graft still produces `udf`
    # traps on some task shapes.  So it writes beside the canonical files by
    # default and only replaces them with --in-place, after an operator has
    # re-verified the chain.
    ap.add_argument("--in-place", action="store_true",
                    help="overwrite the canonical ARM64 sources (re-verify the fixed point after)")
    args = ap.parse_args()
    src = fix_unaligned_names(build_source())
    if args.in_place:
        OUT.write_text(src)
        RT_OUT.write_text(build_runtime())
        print("port_arm64: canonical sources REPLACED; re-run bootstrap.sov", file=sys.stderr)
    else:
        gen = OUT.with_suffix(".generated.sov")
        gen.write_text(src)
        RT_OUT.with_suffix(".generated.sov").write_text(build_runtime())
        print(json.dumps({"generated": str(gen),
                          "canonical": str(OUT),
                          "same_as_canonical": sha(gen) == sha(OUT)}), flush=True)
    outdir = Path(args.out_dir).resolve() if args.out_dir else ROOT / "compilers/linux/arm64"
    outdir.mkdir(parents=True, exist_ok=True)
    target_src = outdir / "compiler.sov"
    boot_src = strip_comments(src)
    target_src.write_text(boot_src)
    print(json.dumps({"source": str(target_src),
                      "bytes": len(src), "sha256": sha(target_src)}), flush=True)
    if args.no_build:
        return 0
    exe = outdir / "compiler"
    p = subprocess.run([*BOOT_RUNNER, str(BOOT), str(target_src), "-o", str(exe), "--unsafe"],
                       cwd=ROOT, capture_output=True, text=True, timeout=180)
    if p.returncode != 0:
        print(f"bootstrap failed rc={p.returncode}\n{p.stdout}\n{p.stderr}",
              file=sys.stderr)
        return 1
    print(json.dumps({"binary": str(exe),
                      "bytes": exe.stat().st_size, "sha256": sha(exe)}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
