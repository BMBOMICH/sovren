#!/usr/bin/env python3
"""Inspect exact fleet images with independent external format tools.

A format pass documents one emitted image and the checked predicates. It is
not native execution, ABI qualification, or an overall release verdict.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[2]
APPLE = {
    "macos": (0x1000007, 3, 1), "macos-arm64": (0x100000c, 0, 1),
    "ios": (0x100000c, 0, 2), "ios-simulator": (0x100000c, 0, 7),
    "tvos": (0x100000c, 0, 3), "tvos-simulator": (0x100000c, 0, 8),
    "watchos": (0x100000c, 0, 4), "watchos-simulator": (0x100000c, 0, 9),
    "visionos": (0x100000c, 0, 11), "visionos-simulator": (0x100000c, 0, 12),
    "arm64_32": (0x200000c, 1, 4), "arm64e": (0x100000c, 2, 2),
}
UNIX_ABI = {"freebsd": 9, "openbsd": 12, "netbsd": 2, "illumos": 6}
FIXTURE = b"adjust value:\n    return value * 3 - 1\n\nmain:\n    print adjust(29)\n    return 0\n"
ORACLE = b"86\n"


def need(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def identity(path):
    raw = Path(path).read_bytes()
    return {"path": str(Path(path).resolve()), "bytes": len(raw), "sha256": sha(raw)}


def proc(folder, name, argv, cwd=ROOT):
    argv = [shutil.which("timeout") or "timeout", "-k", "2s", "15s", *map(str, argv)]
    try:
        p = subprocess.run(argv, cwd=cwd, capture_output=True, timeout=18,
                           env=dict(os.environ, LC_ALL="C", PYTHONDONTWRITEBYTECODE="1"))
        code, out, err = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired as exc:
        code, out, err = 124, exc.stdout or b"", exc.stderr or b""
    except OSError as exc:
        code, out, err = 125, b"", str(exc).encode()
    (folder / (name + ".stdout")).write_bytes(out)
    (folder / (name + ".stderr")).write_bytes(err)
    return dict(argv=argv, cwd=str(cwd), rc=code,
                stdout=identity(folder / (name + ".stdout")),
                stderr=identity(folder / (name + ".stderr")))


def elf(data, target):
    need(len(data) >= 64 and data[:7] == b"\x7fELF\x02\x01\x01", "expected current little-endian ELF64")
    _, machine = struct.unpack_from("<HH", data, 16)
    typ = struct.unpack_from("<H", data, 16)[0]
    e_entry, phoff = struct.unpack_from("<QQ", data, 24)
    hz, entsz, count = struct.unpack_from("<HHH", data, 52)
    shared = target.endswith("shared-object")
    expected_machine = 183 if target.startswith("android") or "/arm64" in target else 62
    expected_osabi = UNIX_ABI.get(target.rsplit("/", 1)[-1], 0)
    need((machine, data[7]) == (expected_machine, expected_osabi),
         f"unexpected ELF machine/OS ABI {machine}/{data[7]} (expected {expected_machine}/{expected_osabi})")
    need(hz == 64 and entsz == 56 and 0 < count <= 1024 and
         64 <= phoff and phoff + count * entsz <= len(data), "bad program header extent")
    ph = [struct.unpack_from("<II6Q", data, phoff + i * entsz) for i in range(count)]
    loads = [p for p in ph if p[0] == 1]
    need(bool(loads), "no loadable segments")
    for _, flags, offset, address, _p, filesize, memsize, align in loads:
        need(offset + filesize <= len(data) and filesize <= memsize, "invalid PT_LOAD extent")
        need(align in (0, 1) or (align & (align - 1) == 0 and (address-offset) % align == 0),
             "invalid PT_LOAD alignment")
        need(flags & 3 != 3, "writable-executable PT_LOAD")
    stacks = [p for p in ph if p[0] == 0x6474e551]
    need(all(p[1] & 1 == 0 for p in stacks), "executable GNU_STACK")
    if shared:
        need(typ == 3 and e_entry == 0 and any(p[0] == 2 for p in ph)
             and not any(p[0] == 3 for p in ph), "not an interpreter-free dynamically loadable shared object")
    else:
        need(typ in (2, 3) and e_entry and
             any(p[3] <= e_entry < p[3] + p[5] and p[1] & 1 for p in loads),
             "entry is not in file-backed executable load")
    return dict(machine=machine, osabi=data[7], elf_type=typ, entry=e_entry,
                load_count=len(loads), gnu_stack=bool(stacks),
                executable_gnu_stack=any(p[1] & 1 for p in stacks),
                gnu_relro=any(p[0] == 0x6474e552 for p in ph),
                has_interpreter=any(p[0] == 3 for p in ph), shared=shared)


def pe(data, _target):
    need(len(data) >= 128 and data[:2] == b"MZ", "bad DOS/PE envelope")
    offset, = struct.unpack_from("<I", data, 0x3c)
    need(offset >= 64 and offset + 24 <= len(data) and
         data[offset:offset + 4] == b"PE\0\0", "invalid PE header location")
    machine, sections = struct.unpack_from("<HH", data, offset + 4)
    size, = struct.unpack_from("<H", data, offset + 20)
    opt = offset + 24
    need(machine == 0x8664 and size >= 0x70 and 0 < sections <= 96 and
         opt + size + sections * 40 <= len(data), "not bounded PE32+ AMD64")
    need(struct.unpack_from("<H", data, opt)[0] == 0x20b, "not PE32+")
    entry, = struct.unpack_from("<I", data, opt + 16)
    subsystem, hardening = struct.unpack_from("<HH", data, opt + 68)
    in_exec = False
    for i in range(sections):
        at = opt + size + i * 40
        vsize, vaddr, rawsize, rawoff = struct.unpack_from("<4I", data, at + 8)
        flags, = struct.unpack_from("<I", data, at + 36)
        need(not rawsize or rawoff + rawsize <= len(data), "PE section past EOF")
        need(flags & 0xa0000000 != 0xa0000000, "PE writable-executable section")
        if vaddr <= entry < vaddr + min(vsize, rawsize) and flags & 0x20000000:
            in_exec = True
    need(in_exec and entry > 0, "PE entry lacks executable file-backed section")
    return dict(machine=machine, section_count=sections, entry_rva=entry,
                subsystem=subsystem, nx_compat=bool(hardening & 256),
                dynamic_base=bool(hardening & 64), high_entropy_va=bool(hardening & 32),
                cfg_flag=bool(hardening & 0x4000))


def signatures(data, where, length):
    end = where + length
    need(end <= len(data) and length >= 20, "invalid signature extent")
    magic, total, items = struct.unpack_from(">3I", data, where)
    need(magic == 0xfade0cc0 and total == length and 0 < items <= 128 and 12 + items*8 <= length,
         "invalid signature superblob")
    directories = []
    for i in range(items):
        kind, rel = struct.unpack_from(">II", data, where + 12 + 8*i)
        if kind != 0:
            continue
        cd = where + rel
        need(rel >= 12 + 8*items and cd + 44 <= end, "code directory header past signature")
        tag, nbytes, version, bits, off, ident, special, slots, limit = struct.unpack_from(">9I", data, cd)
        size, algorithm, _platform, log2_page = struct.unpack_from("4B", data, cd + 36)
        need(tag == 0xfade0c02 and 44 <= nbytes <= end - cd and size == 32 and
             algorithm == 2 and 0 < log2_page <= 16 and 0 < limit == where,
             "unexpected SHA-256 CodeDirectory fields")
        need(44 <= ident < off <= nbytes and off - special * size >= 44
             and off + slots * size <= nbytes, "invalid CodeDirectory hash bounds")
        step = 1 << log2_page
        need(slots == (limit + step - 1) // step, "incorrect signed-page count")
        for idx in range(slots):
            actual = hashlib.sha256(data[idx*step:min((idx+1)*step, limit)]).digest()
            observed = data[cd + off + idx*size:cd + off + (idx+1)*size]
            need(actual == observed, f"Mach-O signed page {idx} hash mismatch")
        directories.append(dict(sha256_slots=slots, page_bytes=step, flags=bits, version=version))
    need(len(directories) == 1, "no unique primary SHA-256 CodeDirectory")
    return directories[0]


def macho(data, target):
    name = target.split("/", 1)[-1]
    short = name == "arm64_32"
    header = 28 if short else 32
    need(len(data) >= header, "short Mach-O header")
    magic, cpu, subtype, filetype, count, size, flags = struct.unpack_from("<7I", data)
    expected = APPLE[name]
    need((magic, cpu, subtype & 0xffffff, filetype) ==
         (0xfeedface if short else 0xfeedfacf, expected[0], expected[1], 2), "unexpected Mach-O type/CPU")
    need(0 < count <= 1024 and header + size <= len(data), "invalid load command bounds")
    need(flags & 0x200000 and not flags & 0x20000, "missing MH_PIE or executable stack allowed")
    pos = header
    cmds = []
    segments = []
    for _ in range(count):
        need(pos + 8 <= header + size, "truncated load command")
        tag, length = struct.unpack_from("<II", data, pos)
        need(length >= 8 and length % 4 == 0 and pos + length <= header + size, "invalid load command size")
        cmds.append((tag, pos, length))
        if tag in (1, 0x19):
            need(length >= (56 if short else 72), "short segment command")
            vm, nvm, off, nfile, mx, initial = struct.unpack_from("<6I" if short else "<4Q2I", data, pos + 24)
            need(nfile <= nvm and off + nfile <= len(data) and initial & ~mx == 0
                 and initial & 6 != 6 and mx & 6 != 6, "invalid/Mach writable-executable segment")
            segments.append((data[pos+8:pos+24].rstrip(b"\0"), off, nfile, initial))
        pos += length
    need(pos == header + size, "load command count and size disagree")
    def one(tag, minimum):
        matches = [p for k, p, n in cmds if k == tag and n >= minimum]
        need(len(matches) == 1, f"no unique Mach-O load command {tag:#x}")
        return matches[0]
    platform, minimum, sdk = struct.unpack_from("<III", data, one(0x32, 24) + 8)
    need(platform == expected[2] and sdk >= minimum, "unexpected Mach-O platform/version")
    entry, = struct.unpack_from("<Q", data, one(0x80000028, 24) + 8)
    need(any(initial & 4 and off <= entry < off+nfile
             for _, off, nfile, initial in segments), "Mach-O entry not executable file offset")
    need(any(n == b"__PAGEZERO" and not perms and not size for n, _, size, perms in segments),
         "missing inaccessible PAGEZERO")
    sig, size = struct.unpack_from("<II", data, one(0x1d, 16) + 8)
    return dict(cpu=cpu, cpu_subtype=subtype, platform=platform, minimum=minimum,
                sdk=sdk, entry=entry, segment_count=len(segments), code_directory=signatures(data, sig, size))


def classify(target):
    if target.startswith("apple/"):
        return "macho", macho, ".macho"
    if target.startswith("windows"):
        return "pe", pe, ".exe"
    if target == "operating-systems/menuetos":
        return "menuetos", None, ".bin"
    if target == "operating-systems/sovrenos":
        return "sxe", None, ".sxe"
    if target.startswith("webassembly/"):
        return "wasm", None, ".wat" if target.endswith("-text") else ".wasm"
    return "elf", elf, ".so" if target.endswith("shared-object") else ".elf"


def run_shape(folder, image, target, executables):
    kind, parse, _suffix = classify(target)
    raw = image.read_bytes()
    result = {"kind": kind, "artifact": identity(image), "predicates": None, "passes_format_subset": False}
    try:
        if parse is not None:
            result["predicates"] = parse(raw, target)
        if kind == "elf":
            argv = [executables["readelf"], "-W", "-h", "-l", "-d", "-n", image]
        elif kind == "macho":
            argv = [executables["llvm-objdump"], "--macho", "--private-headers", image]
        elif kind == "pe":
            argv = [executables["llvm-readobj"], "--file-headers", "--sections", "--coff-load-config", "--coff-imports", image]
        elif kind == "wasm":
            if target.endswith("-text"):
                parsed = folder / "external-wat-assembly.wasm"
                run = proc(folder, "external-wat-parse", [executables["wasm-tools"], "parse", image, "-o", parsed])
                result["wat_parse"] = run
                need(run["rc"] == 0 and parsed.is_file(), "independent WAT assembly failed")
                result["wat_derived_artifact"] = identity(parsed)
                image, raw = parsed, parsed.read_bytes()
            expected = b"\0asm\x0d\0\x01\0" if target.endswith("component-model") else b"\0asm\x01\0\0\0"
            need(raw[:8] == expected, "unexpected Wasm core module or component encoding")
            argv = [executables["wasm-tools"], "validate", image]
            result["predicates"] = {"version_word": raw[4:8].hex()}
        else:
            need(raw.startswith(b"MENUET64" if kind == "menuetos" else b"SXE\0")
                 and len(raw) >= (64 if kind == "menuetos" else 32), "wrong flat image header")
            result["predicates"] = {"scope": "header envelope only; no independent complete structure parser"}
            result["observation_only"] = True
            return result
        record = proc(folder, "external-inspection", argv)
        result["external_inspection"] = record
        need(record["rc"] == 0, "external format tool rejected the image")
        result["passes_format_subset"] = True
    except (OSError, ValueError, struct.error) as exc:
        result["failure"] = str(exc)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--target-plan", type=Path, required=True)
    p.add_argument("--pack-preview", type=Path, required=True)
    p.add_argument("--linux-backend", type=Path)
    p.add_argument("--evidence", type=Path, required=True)
    a = p.parse_args()
    plan = json.loads(a.target_plan.read_bytes())
    index = a.pack_preview.resolve() / "compilers/drivers/index.json"
    entries = json.loads(index.read_bytes())["images"]
    registry = ROOT / "compilers/registry.json"
    ids = [r["id"] for r in plan["registered_targets"]]
    need(len(ids) == 39 and len(set(ids)) == 39 and
         set(ids) == {r["id"] for r in json.loads(registry.read_bytes())["entries"]},
         "target discovery denominator differs from original plan")
    _, hard = resource.getrlimit(resource.RLIMIT_AS)
    cap = 1 << 30 if hard == resource.RLIM_INFINITY else min(hard, 1 << 30)
    resource.setrlimit(resource.RLIMIT_AS, (cap, cap))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    out = a.evidence.resolve()
    out.mkdir(mode=0o700, exist_ok=False)
    choices = {"readelf": ("readelf",), "llvm-objdump": ("llvm-objdump", "llvm-objdump-18"),
               "llvm-readobj": ("llvm-readobj", "llvm-readobj-18"), "wasm-tools": ("wasm-tools",)}
    exes = {}
    stamps = {}
    for name, paths in choices.items():
        path = next((shutil.which(t) for t in paths if shutil.which(t)), None)
        need(path, f"unavailable independent format oracle: {name}")
        exes[name] = path
        stamps[name] = dict(identity(path), version=proc(out, name + "-version", [path, "--version"]))
    fixture = out / "format-fixture.sov"
    fixture.write_bytes(FIXTURE)
    receipt = {"kind": "independent portable structure checks", "toolchain": stamps,
               "source_revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
               "working_diff_sha256": sha(subprocess.check_output(["git", "diff", "--binary", "HEAD"], cwd=ROOT)),
               "registry": identity(registry), "compiler_image_index": identity(index), "target_plan": identity(a.target_plan),
               "fixture": identity(fixture), "host": list(os.uname()), "rows": []}
    def save():
        temp = out / "receipt.tmp"
        temp.write_text(json.dumps(receipt, indent=2) + "\n")
        temp.replace(out / "receipt.json")
    for target in ids:
        folder = out / target.replace("/", "--")
        folder.mkdir()
        row = {"target": target, "status": "OPEN"}
        receipt["rows"].append(row)
        try:
            found = [r for r in entries if r["target"] == target and r["host"] == "linux-x64"]
            need(len(found) == 1, "absent or nonunique host compiler")
            pin = found[0]
            path = a.pack_preview.resolve() / pin["executable"]
            baseline = ROOT / pin["executable"]
            # The private preview stores replacements only. The complete
            # index still pins every unchanged fallback byte by byte.
            if not path.is_file():
                path = baseline
            preview = identity(path)
            need(preview["sha256"] == pin["sha256"] and preview["bytes"] == pin["bytes"], "compiler identity drift")
            row["selected_index_compiler"] = preview
            if target == "linux" and a.linux_backend:
                path = a.linux_backend.resolve()
                selection = "explicit maintained candidate, outside shipped compiler index"
            else:
                selection = "preview compiler differs from checked-in artifact" if not baseline.is_file() or identity(baseline)["sha256"] != preview["sha256"] else "retained checked-in artifact"
            row["compiler"] = dict(identity(path), selection=selection)
            if isinstance(pin.get("source"), str):
                source = a.pack_preview / pin["source"]
                if not source.is_file():
                    source = ROOT / pin["source"]
                row["advertised_compiler_source"] = identity(source) if source.is_file() else None
            image = folder / ("program" + classify(target)[2])
            row["build"] = proc(folder, "build", [path, fixture, "-o", image])
            need(row["build"]["rc"] == 0 and image.is_file() and image.stat().st_size > 0, "compiler failed or missing image")
            row["format"] = run_shape(folder, image, target, exes)
            row["status"] = ("PASS_FORMAT_SUBSET" if row["format"]["passes_format_subset"] else
                             "ENVELOPE_ONLY" if row["format"].get("observation_only") else "FAIL_FORMAT")
            if target == "linux" and row["status"] == "PASS_FORMAT_SUBSET":
                run = proc(folder, "linux-process", [image])
                stdout, stderr = (folder / "linux-process.stdout"), (folder / "linux-process.stderr")
                row["execution"] = dict(run, passes=run["rc"] == 0 and stdout.read_bytes() == ORACLE
                                        and stderr.read_bytes() == b"", scope="x86-64 hardware and WSL2 Linux kernel")
        except (ValueError, OSError) as exc:
            row.update(status="FAIL_BUILD", failure=str(exc))
        save()
    receipt["counts"] = {status: sum(r["status"] == status for r in receipt["rows"])
                         for status in sorted({r["status"] for r in receipt["rows"]})}
    receipt["registered_targets"] = len(ids)
    receipt["overall_m09_acceptance"] = False
    save()
    print(json.dumps(receipt["counts"], sort_keys=True))
    return 0 if all(row["status"] == "PASS_FORMAT_SUBSET" for row in receipt["rows"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
