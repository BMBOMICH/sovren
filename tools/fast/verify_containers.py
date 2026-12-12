#!/usr/bin/env python3
"""Structural verifier for the images every port emits.

Each facade is a Linux-hosted compiler that emits a foreign container.  This
tool compiles one program with every facade, then parses the *emitted* image so
the claim "target X is ported" is backed by bytes: ELF64 program headers,
Mach-O load commands, or PE32+ optional-header/section alignment and the
hardening flags.  Exit status is non-zero if any target fails.

usage: python3 tools/fast/verify_containers.py [--keep DIR] [prog.sov]
"""
from __future__ import annotations
import argparse, struct, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FACADES = {
    "linux":      "compilers/linux/compiler",
    "linux-arm64": "compilers/linux/arm64/compiler.arm64",
    "freebsd":    "compilers/operating-systems/freebsd/compiler",
    "openbsd":    "compilers/operating-systems/openbsd/compiler",
    "netbsd":     "compilers/operating-systems/netbsd/compiler",
    "dragonfly":  "compilers/operating-systems/dragonfly/compiler",
    "illumos":    "compilers/operating-systems/illumos/compiler",
    "sovrenos":   "compilers/operating-systems/sovrenos/compiler",
    "redox":      "compilers/operating-systems/redox/compiler",
    "haiku":      "compilers/operating-systems/haiku/compiler",
    "serenityos": "compilers/operating-systems/serenityos/compiler",
    "macos":      "compilers/apple/macos/compiler",
    "windows":    "compilers/windows/compiler",
    "wasm32":     "compilers/webassembly/wasm32-part1/compiler",
}

ET_EXEC, ET_DYN = 2, 3
EM_X86_64, EM_AARCH64 = 62, 183
PT_LOAD, PT_GNU_STACK = 1, 0x6474E551
PT_NOTE, PT_GNU_PROPERTY = 4, 0x6474E553
PF_X, PF_W = 1, 2
MH_MAGIC_64, MH_EXECUTE = 0xFEEDFACF, 2
CPU_X86_64, CPU_ARM64 = 0x01000007, 0x0100000C
LC_SEGMENT_64, LC_MAIN, LC_UNIXTHREAD = 0x19, 0x80000028, 0x5
PE32P_MAGIC = 0x20B
PE_X64, PE_ARM64 = 0x8664, 0xAA64
HARDENED = 0x160  # DYNAMIC_BASE | HIGH_ENTROPY_VA | NX_COMPAT


def v_elf(b: bytes) -> tuple[bool, list[str], dict]:
    """Validate ELF64 structure independently of the stronger hardening policy."""
    notes = ['ELF']
    info = {'format': 'ELF64', 'hardened': False}
    def reject(message):
        return False, notes + [message], info
    if len(b) < 64 or b[:7] != b'\x7fELF\x02\x01\x01':
        return reject('truncated or unsupported ELF header')
    (kind, machine, version, entry, phoff, shoff, flags, ehsize,
     phentsize, phnum, shentsize, shnum, shstrndx) = struct.unpack_from('<HHIQQQIHHHHHH', b, 16)
    info.update(machine=machine, type=kind)
    if kind not in (ET_EXEC, ET_DYN) or machine not in (EM_X86_64, EM_AARCH64) or version != 1 or ehsize != 64:
        return reject('invalid ELF header fields')
    if not phnum or phentsize != 56 or phoff < 64 or phoff > len(b) or phnum > (len(b) - phoff) // phentsize:
        return reject('invalid program header table extent')
    if shnum:
        if shentsize != 64 or shoff < 64 or shoff > len(b) or shnum > (len(b)-shoff)//shentsize or shstrndx >= shnum:
            return reject('invalid section header table extent')
    elif shstrndx:
        return reject('section string table without sections')
    limit = (1 << 64) - 1
    headers = []
    for i in range(phnum):
        typ, perm, off, va, pa, filesz, memsz, align = struct.unpack_from('<IIQQQQQQ', b, phoff+i*56)
        if off > len(b) or filesz > len(b)-off or va > limit-memsz:
            return reject(f'program header {i}: file or virtual extent overflow')
        if typ == PT_LOAD:
            if filesz > memsz:
                return reject(f'load {i}: filesz exceeds memsz')
            if align > 1 and (align & (align-1) or off % align != va % align):
                return reject(f'load {i}: invalid alignment or congruence')
        headers.append((typ, perm, off, va, filesz, memsz))
    loads = [h for h in headers if h[0] == PT_LOAD]
    if not loads or not any(h[1] & PF_X and h[3] <= entry < h[3]+h[4] for h in loads):
        return reject('entry is outside file-backed executable loads')
    bid = b''
    for typ, perm, off, va, filesz, memsz in headers:
        if typ not in (PT_NOTE, PT_GNU_PROPERTY):
            continue
        blob = b[off:off+filesz]
        j = 0
        while j < len(blob):
            if len(blob)-j < 12:
                if any(blob[j:]):
                    return reject('truncated ELF note header')
                break
            namesz, descsz, ntype = struct.unpack_from('<III', blob, j)
            name_at = j+12
            desc_at = name_at+((namesz+3)&~3)
            end = desc_at+((descsz+3)&~3)
            if name_at+namesz > len(blob) or end > len(blob):
                return reject('ELF note extent exceeds segment')
            if blob[name_at:name_at+namesz] == b'GNU\0' and ntype == 3:
                bid = blob[desc_at:desc_at+descsz]
            j = end
    stacks = [h[1] for h in headers if h[0] == PT_GNU_STACK]
    hard = (kind == ET_DYN and len(loads) >= 2 and
            not any(h[1]&PF_W and h[1]&PF_X for h in loads) and
            any(not h[1]&PF_X for h in loads) and bool(stacks) and
            all(f&PF_W and not f&PF_X for f in stacks) and
            any(h[0] == PT_GNU_PROPERTY for h in headers) and len(bid) == 32)
    info['hardened'] = bool(hard)
    notes += [f'type={kind} machine={machine} loads={len(loads)}', f'build_id={bid.hex()}']
    return True, notes, info


def v_macho(b: bytes) -> tuple[bool, list[str], dict]:
    n = ["Mach-O"]
    magic = int.from_bytes(b[:4], "little")
    ok = magic == MH_MAGIC_64
    cputype, _sub, filetype, ncmds = struct.unpack_from("<iiII", b, 4)
    ok &= cputype in (CPU_X86_64, CPU_ARM64) and filetype == MH_EXECUTE and ncmds > 0
    n.append(f"cputype={cputype:#x} filetype={filetype} ncmds={ncmds}")
    off, cmds, entry = 32, [], False
    for _ in range(ncmds):
        if off + 8 > len(b):
            ok = False
            break
        cmd, size = struct.unpack_from("<II", b, off)
        cmds.append(cmd)
        if cmd in (LC_MAIN, LC_UNIXTHREAD):
            entry = True
        if size < 8:
            ok = False
            break
        off += size
    segs = sum(1 for c in cmds if c == LC_SEGMENT_64)
    n.append(f"segments={segs} entry_cmd={entry}")
    ok &= segs > 0 and entry and off <= len(b)
    return ok, n, {"format": "Mach-O64", "cputype": cputype, "ncmds": ncmds}


def v_pe(b: bytes) -> tuple[bool, list[str], dict]:
    """PE32+ structure: header fields *and* the section table.

    A loader maps each section by VirtualAddress (a multiple of
    SectionAlignment) and copies SizeOfRawData bytes from PointerToRawData (a
    multiple of FileAlignment).  When those three numbers disagree with each
    other or with the file, the image is structurally wrong even though every
    scalar header field looks right, so they are checked per section here.
    """
    n = ["PE"]
    ok = b[:2] == b"MZ"
    pe = int.from_bytes(b[0x3C:0x40], "little")
    ok &= 0 < pe < len(b) and b[pe:pe + 4] == b"PE\0\0"
    machine, nsect = struct.unpack_from("<HH", b, pe + 4)
    optsz = struct.unpack_from("<H", b, pe + 20)[0]
    chars = struct.unpack_from("<H", b, pe + 22)[0]
    opt = pe + 24
    magic = struct.unpack_from("<H", b, opt)[0]
    ok &= magic == PE32P_MAGIC and machine in (PE_X64, PE_ARM64) and nsect > 0
    ok &= optsz == 240 and bool(chars & 0x2)      # EXECUTABLE_IMAGE
    entry = struct.unpack_from("<I", b, opt + 16)[0]
    salign, falign = struct.unpack_from("<II", b, opt + 32)
    sizeimg, sizehdr = struct.unpack_from("<II", b, opt + 56)
    dllchar = struct.unpack_from("<H", b, opt + 70)[0]
    n.append(f"machine={machine:#x} magicsz={magic:#x} sections={nsect}"
             f" entry={entry:#x}")
    n.append(f"section_align={salign:#x} file_align={falign:#x}"
             f" size_headers={sizehdr:#x} size_image={sizeimg:#x}"
             f" dllchar={dllchar:#x}")
    ok &= salign >= 0x1000 and falign == 0x200
    ok &= sizehdr % falign == 0 and sizeimg % salign == 0
    base = None
    secs = []
    for i in range(nsect):
        off = opt + optsz + i * 40
        if off + 40 > len(b):
            ok = False
            break
        name = b[off:off + 8].rstrip(b"\0").decode("ascii", "replace")
        vsize, va, rawsize, rawptr = struct.unpack_from("<IIII", b, off + 8)
        schar = struct.unpack_from("<I", b, off + 36)[0]
        secs.append(dict(name=name, va=va, vsize=vsize, rawsize=rawsize,
                         rawptr=rawptr, chars=schar))
        in_header = rawptr < sizehdr and va < sizehdr
        if (va % salign and not in_header) or (rawsize and rawptr % falign and not in_header) or (rawsize % falign and not in_header):
            ok = False
        if rawsize and rawptr + rawsize > len(b):
            ok = False
        if base is None or va < base:
            base = va
    good = [s for s in secs if s["rawsize"]]
    names = ",".join(s["name"] for s in secs)
    n.append(f"secs=[{names}] first_va={base:#x}" if base is not None else "secs=none")
    # the entry point must land inside an executable section
    ent_sec = None
    for s in secs:
        if s["va"] <= entry < s["va"] + max(s["vsize"], s["rawsize"]):
            ent_sec = s
    ok &= ent_sec is not None and bool(ent_sec["chars"] & 0x20000000)
    # the sections must be mapped below SizeOfImage
    ok &= all(s["va"] + max(s["vsize"], s["rawsize"]) <= sizeimg for s in secs)
    ok &= len(good) >= 2
    hard = salign == 0x1000 and falign == 0x200 and (dllchar & HARDENED) == HARDENED
    return ok, n, {"format": "PE32+", "machine": machine,
                   "dll_characteristics": dllchar, "hardened": hard,
                   "sections": secs, "section_align": salign,
                   "file_align": falign, "entry": entry}


def _v_wasm(b: bytes) -> tuple[bool, list[str], dict]:
    """Wasm32 module structure.

    A module is a magic word plus an ordered, deduplicated sequence of sections,
    each introduced by an id byte and a canonical LEB128 u32 payload size.  Every
    cross-reference is checked here (type indices, function/code counts, export
    indices), because a module with the right magic and the wrong tables is still
    rejected by the engine at instantiation time.
    """
    n = ["Wasm"]
    ok = b[:4] == b"\0asm"
    ver = int.from_bytes(b[4:8], "little")
    ok &= ver == 1
    n.append(f"version={ver}")

    def leb(i):
        r = 0
        s = 0
        while True:
            if i >= len(b):
                raise ValueError("leb eof")
            x = b[i]
            i += 1
            r |= (x & 0x7F) << s
            s += 7
            if not x & 0x80:
                return r, i
            if s > 35:
                raise ValueError("leb too long")

    sections = []
    i = 8
    try:
        while i < len(b):
            sid = b[i]
            i += 1
            size, i = leb(i)
            if i + size > len(b):
                ok = False
            sections.append((sid, b[i:i + size]))
            i += size
    except ValueError:
        ok = False
    ids = [s for s, _ in sections]
    known = set(range(13))
    ok &= all(s in known for s in ids)
    body_ids = [s for s in ids if s != 0]
    ok &= len(body_ids) == len(set(body_ids)) and body_ids == sorted(body_ids)
    n.append("sections=" + ",".join(str(s) for s in ids))

    def sec(sid):
        for s, body in sections:
            if s == sid:
                return body
        return None

    ntypes = 0
    tb = sec(1)
    if tb is not None:
        ntypes, j = leb_in(tb, 0)
        for _ in range(ntypes):
            if j >= len(tb) or tb[j] != 0x60:
                ok = False
                break
            j += 1
            np_, j = leb_in(tb, j)
            ok &= all(x in (0x7F, 0x7E, 0x7D, 0x7C, 0x7B) for x in tb[j:j + np_])
            j += np_
            nr, j = leb_in(tb, j)
            ok &= all(x in (0x7F, 0x7E, 0x7D, 0x7C, 0x7B) for x in tb[j:j + nr])
            j += nr
        n.append(f"types={ntypes}")

    imports = 0
    ib = sec(2)
    if ib is not None:
        j = 0
        cnt, j = leb_in(ib, j)
        for _ in range(cnt):
            for _ in range(2):
                ln, j = leb_in(ib, j)
                j += ln
            kind = ib[j]
            j += 1
            ok &= kind in (0, 1, 2, 3)
            if kind == 0:
                ti, j = leb_in(ib, j)
                ok &= ti < ntypes
                imports += 1
            elif kind == 1:
                j += 1
                fl = ib[j]
                j += 1
                mn, j = leb_in(ib, j)
                if fl & 1:
                    _mx, j = leb_in(ib, j)
            elif kind == 2:
                fl = ib[j]
                j += 1
                _mn, j = leb_in(ib, j)
                if fl & 1:
                    _mx, j = leb_in(ib, j)
            else:
                j += 2
        n.append(f"imports={cnt}")

    ftypes = []
    fb = sec(3)
    if fb is not None:
        j = 0
        cnt, j = leb_in(fb, j)
        for _ in range(cnt):
            ti, j = leb_in(fb, j)
            ok &= ti < ntypes
            ftypes.append(ti)
        n.append(f"functions={cnt}")

    mems = 0
    mb = sec(5)
    if mb is not None:
        j = 0
        mems, j = leb_in(mb, j)
        for _ in range(mems):
            fl = mb[j]
            j += 1
            mn, j = leb_in(mb, j)
            mx = None
            if fl & 1:
                mx, j = leb_in(mb, j)
            ok &= fl in (0, 1, 3) and mn <= 65536 and (mx is None or mn <= mx <= 65536)
        n.append(f"memories={mems}")
    ok &= mems >= 1

    nfuncs = imports + len(ftypes)
    exports = []
    eb = sec(7)
    if eb is not None:
        j = 0
        cnt, j = leb_in(eb, j)
        for _ in range(cnt):
            ln, j = leb_in(eb, j)
            nm = eb[j:j + ln].decode("utf-8", "replace")
            j += ln
            kind = eb[j]
            j += 1
            idx, j = leb_in(eb, j)
            exports.append((nm, kind, idx))
            if kind == 0:
                ok &= idx < nfuncs
            if kind == 2:
                ok &= idx < mems
        names = [e[0] for e in exports]
        ok &= len(names) == len(set(names))
        n.append(f"exports={cnt}")
    ok &= any(e[0] == "_start" and e[1] == 0 for e in exports)
    ok &= any(e[0] == "memory" and e[1] == 2 for e in exports)

    cb = sec(10)
    if cb is not None:
        j = 0
        cnt, j = leb_in(cb, j)
        ok &= cnt == len(ftypes)
        for _ in range(cnt):
            size, j = leb_in(cb, j)
            body = cb[j:j + size]
            ok &= size > 0 and body[-1] == 0x0B
            nl, k = leb_in(body, 0)
            for _ in range(nl):
                _c, k = leb_in(body, k)
                k += 1
            ok &= k < len(body)
            j += size
        n.append(f"code_bodies={cnt}")
    else:
        ok &= len(ftypes) == 0

    return ok, n, {"format": "Wasm32", "section_ids": ids, "functions": nfuncs,
                   "memories": mems, "exports": [e[0] for e in exports]}


def v_wasm(b: bytes) -> tuple[bool, list[str], dict]:
    # A short or lying module must report a failure, not raise out of the
    # section walk, so the whole structural parse is guarded.
    try:
        return _v_wasm(b)
    except (IndexError, ValueError) as e:
        return False, ["Wasm parse error: " + repr(e)], {"format": "Wasm32"}


def leb_in(buf: bytes, i: int):
    r = 0
    s = 0
    while True:
        x = buf[i]
        i += 1
        r |= (x & 0x7F) << s
        s += 7
        if not x & 0x80:
            return r, i


def v_sxe(b: bytes) -> tuple[bool, list[str], dict]:
    """SXE v1: bounded page-aligned executable/data spans and executable entry."""
    if len(b) < 32:
        return False, ["truncated SXE header"], {"format": "SXE"}
    magic, version, entry, count = struct.unpack_from("<4Q", b)
    ok = magic == 4544595 and version == 1 and 1 <= count <= (4096 - 32) // 24
    spans = []
    if ok and len(b) >= 32 + count * 24:
        for i in range(count):
            flags, offset, size = struct.unpack_from("<3Q", b, 32 + i * 24)
            ok &= flags in (1, 3) and offset >= 4096 and offset % 4096 == 0
            ok &= size > 0 and offset <= len(b) and size <= len(b) - offset
            spans.append((flags, offset, size))
        ok &= any(flags == 1 and off <= entry < off + size for flags, off, size in spans)
        for i, (_, off, size) in enumerate(spans):
            ok &= all(off + size <= other or other + n <= off
                      for _, other, n in spans[i + 1:])
    else:
        ok = False
    return bool(ok), [f"SXE version={version} segments={count} entry={entry:#x}"], {
        "format": "SXE", "version": version, "segments": count}


def verify(path: Path) -> tuple[bool, list[str], dict]:
    b = path.read_bytes()
    if b[:8] == struct.pack("<Q", 4544595):
        return v_sxe(b)
    if b[:4] == b"\x7fELF":
        return v_elf(b)
    if b[:4] == b"\0asm":
        return v_wasm(b)
    if int.from_bytes(b[:4], "little") == MH_MAGIC_64:
        return v_macho(b)
    if b[:2] == b"MZ":
        return v_pe(b)
    return False, ["unknown container"], {"format": "unknown"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("prog", nargs="?", default="tests/hello.sov")
    ap.add_argument("--keep", default="")
    a = ap.parse_args()
    tmp = Path(a.keep) if a.keep else Path(tempfile.mkdtemp(prefix="vc-", dir="/dev/shm"))
    tmp.mkdir(parents=True, exist_ok=True)
    failures = 0
    for name, rel in FACADES.items():
        exe = ROOT / rel
        if not exe.is_file():
            print(f"{name:11s} MISSING {rel}")
            failures += 1
            continue
        exe.chmod(0o755)
        out = tmp / f"{name}.bin"
        out.unlink(missing_ok=True)
        command = [str(exe), a.prog, "-o", str(out)]
        header = exe.read_bytes()[:20]
        if len(header) >= 20 and int.from_bytes(header[18:20], "little") == 183:
            command.insert(0, "qemu-aarch64")
        p = subprocess.run(command,
                           capture_output=True, cwd=ROOT, timeout=120)
        if not out.is_file():
            print(f"{name:11s} FAIL rc={p.returncode} {p.stderr[:80]!r}")
            failures += 1
            continue
        ok, notes, meta = verify(out)
        hard = meta.get("hardened")
        tag = "STRUCT-OK" if ok else "STRUCT-FAIL"
        htag = "" if hard is None else (" hardened" if hard else " unhardened")
        detail = ""
        if meta.get("sections"):
            detail = "  " + " ".join(
                f"{s['name']}@{s['va']:#x}+{s['rawptr']:#x}/{s['rawsize']}"
                for s in meta["sections"])
        print(f"{name:11s} {tag}{htag}  {'  '.join(notes)}{detail}")
        if not ok:
            failures += 1
        out.unlink(missing_ok=True)
    if not a.keep:
        tmp.rmdir()
    print(f"\n{len(FACADES) - failures}/{len(FACADES)} containers verified")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
