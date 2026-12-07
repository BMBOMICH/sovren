#!/usr/bin/env python3
"""Measure the exact shipped core executable; never substitute an extracted payload.

The core budget is distinct from complete backend and installed-profile sizes,
which tools/verification/size_inventory.py reports without excluding any packs.

Exit nonzero when the footprint or current hardening floor fails. The JSON is
written even on failure so a failed target cannot disappear behind a stale
receipt. This gate does not modify or repack the shipping artifact.
"""
from __future__ import annotations
import argparse, hashlib, json, os, platform, statistics, struct, subprocess, sys, tempfile, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
LIMIT = 100_000

def sha(data):
    return hashlib.sha256(data).hexdigest()

def elf(data):
    from pack_compiler import flat_receipt
    return flat_receipt(data)

def pe(data):
    if data[:2] != b"MZ" or len(data) < 64:
        raise ValueError("expected a native PE compiler, not the ELF cross driver")
    off = struct.unpack_from("<I", data, 60)[0]
    if off + 264 > len(data) or data[off:off+4] != b"PE\0\0":
        raise ValueError("invalid PE header")
    machine, count = struct.unpack_from("<HH", data, off+4)
    optional = off+24
    if machine != 0x8664 or struct.unpack_from("<H", data, optional)[0] != 0x20b:
        raise ValueError("expected x86-64 PE32+")
    characteristics = struct.unpack_from("<H", data, optional+70)[0]
    # P6 added CFG to the requested DEP/ASLR/high-entropy baseline. Removing
    # 0x4000 just to reproduce the historical 0x160 would weaken security.
    if characteristics & 0x4160 != 0x4160:
        raise ValueError("DEP, ASLR, high entropy and existing CFG are required")
    headers = optional + struct.unpack_from("<H", data, off+20)[0]
    sections = []
    for index in range(count):
        at = headers + 40*index
        if at+40 > len(data):
            raise ValueError("truncated PE sections")
        name = data[at:at+8].rstrip(b"\0").decode("ascii", "replace")
        size, va, raw_size, raw_at = struct.unpack_from("<IIII", data, at+8)
        flags = struct.unpack_from("<I", data, at+36)[0]
        if flags & 0xa0000000 == 0xa0000000:
            raise ValueError("writable executable PE section")
        if raw_at > len(data) or raw_size > len(data)-raw_at:
            raise ValueError("invalid PE section file range")
        sections.append(dict(name=name, virtual_bytes=size, file_bytes=raw_size, flags=hex(flags)))
    reloc_rva, reloc_bytes = struct.unpack_from("<II", data, optional+112+5*8)
    if not reloc_rva or not reloc_bytes:
        raise ValueError("ASLR requires actual base relocations")
    from pathlib import Path as _Path
    sys.path.insert(0, str(ROOT/"tools/verification"))
    from security_desktop import pe as inspect_pe
    # Production inspector also checks real CFG metadata and call sites.
    with tempfile.TemporaryDirectory(prefix="sov-size-pe-") as td:
        image = _Path(td)/"compiler.exe"
        image.write_bytes(data)
        production = inspect_pe(image)
    return dict(format="PE32+", dll_characteristics=hex(characteristics),
                baseline_0x160_preserved=True, cfg_preserved=True,
                wx=True, relocations=True, sections=sections, production_inspector=production)

def run(command, cwd=ROOT, timeout=15):
    started = time.perf_counter_ns()
    p = subprocess.run(list(map(str, command)), cwd=cwd, capture_output=True, timeout=timeout)
    return dict(command=list(map(str, command)), returncode=p.returncode,
                stdout=p.stdout.decode("utf-8", "replace")[-4000:],
                stderr=p.stderr.decode("utf-8", "replace")[-4000:],
                milliseconds=(time.perf_counter_ns()-started)/1e6)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--target", required=True, choices=["linux", "windows"])
    ap.add_argument("--output", required=True, type=Path)
    ap.add_argument("--samples", type=int, default=11)
    a = ap.parse_args()
    if not 3 <= a.samples <= 101: ap.error("samples must be 3..101")
    path = ROOT/("compilers/linux/compiler" if a.target=="linux" else "compilers/windows/compiler.exe")
    data = path.read_bytes()
    source = ROOT/"tools/fast/native_core.sov"
    inputs = {str(source.relative_to(ROOT)):sha(source.read_bytes())}
    # Every directly included file participates in the pinned source identity.
    import re
    for inc in re.findall(r"(?m)^include ([^\n]+)$", source.read_text()):
        p = source.parent/inc
        inputs[str(p.relative_to(ROOT))] = sha(p.read_bytes())
    cpu = None
    if hasattr(os, "sched_getaffinity"):
        cpu = min(os.sched_getaffinity(0))
        os.sched_setaffinity(0, {cpu})
    result = dict(schema=1, item="Z2" if a.target=="linux" else "Z3", date="2026-11-28",
                  target=a.target, host=platform.platform(), cpu_pin=cpu,
                  git_head=run(["git", "rev-parse", "HEAD"])["stdout"].strip(),
                  artifact=str(path.relative_to(ROOT)), bytes=len(data), sha256=sha(data),
                  limit_bytes=LIMIT, budget_scope="packaged core executable",
                  size_target_met=len(data)<=LIMIT,
                  sources=inputs, samples=a.samples, checks=[], errors=[])
    try:
        result["hardening"] = elf(data) if a.target=="linux" else pe(data)
        result["hardening_passed"] = True
    except (ValueError, AssertionError, struct.error) as error:
        result["hardening_passed"] = False
        result["errors"].append(str(error))
    if a.target=="linux" or os.name=="nt":
        with tempfile.TemporaryDirectory(prefix="sov-size-run-") as td:
            src = Path(td)/"hello.sov"; out=Path(td)/("hello.exe" if os.name=="nt" else "hello")
            src.write_text("main:\n    print 42\n    return 0\n")
            times=[]
            for sample in range(a.samples):
                row=run([path, src, "-o", out])
                if row["returncode"]!=0:
                    result["errors"].append(row);break
                times.append(row["milliseconds"])
            if len(times)==a.samples:
                executed=run([out])
                result["checks"].append(dict(name="fresh-compile-and-execute", result=executed,
                                               compile_samples_ms=times, compile_median_ms=statistics.median(times)))
                if executed["returncode"] or executed["stdout"].replace("\r\n","\n")!="42\n":
                    result["errors"].append("hello execution mismatch")
    else:
        result["checks"].append(dict(name="native execution", status="NATIVE_WINDOWS_REQUIRED"))
    result["passed"] = result["size_target_met"] and result["hardening_passed"] and not result["errors"]
    result["status"]="VERIFIED" if result["passed"] else "FAILED"
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(result, indent=2)+"\n")
    print(json.dumps(dict(status=result["status"], bytes=len(data), limit_bytes=LIMIT,
                         hardening_passed=result["hardening_passed"], evidence=str(a.output))))
    return 0 if result["passed"] else 1

if __name__=="__main__":
    raise SystemExit(main())
