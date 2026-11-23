#!/usr/bin/env python3
"""Derive the Windows x86-64 PE32+ facade from the promoted single-pass core.

The facade is a Linux-hosted cross compiler: its own I/O is the Linux syscall
seam, while everything it *emits* is a PE32+ image.  Only the container seam is
target-specific, so it lives here as four task bodies carried over from the last
verified Windows core, plus the entry stub, the data-address formula and the
alignment padding in main:

  pe_header        IMAGE_FILE_HEADER + IMAGE_OPTIONAL_HEADER64 + 2 sections
  emit_prelude     program entry/print seam (WriteFile/ExitProcess via IAT)
  emit_print_str   string print           (Windows WriteFile)
  emit_print_text  text/list print        (Windows WriteFile)

Section layout (was: everything packed at file offset 640, SectionAlignment 16):

    headers   0x000..0x400   SizeOfHeaders
    .data     RVA 0x1000     raw 0x400            (VirtualSize = SizeOfRawData = dsz)
    .text     RVA 0x2000     raw 0x400 + dsz      (VirtualSize = SizeOfRawData = csz)
    SizeOfImage = align(0x2000 + csz, 0x1000)

dsz/csz are padded to FileAlignment (0x200) before the header is written, so the
declared raw sizes match the bytes actually written.  Data VAs move from
BASE+640+off to BASE+0x1000+off through the single `data_addr` choke point; the
import table stays in the header (ILT 0x1AC, IAT 0x1E8), so its absolute RVAs do
not move.

usage: python3 tools/fast/port_windows_pe.py [--no-build]
"""
from __future__ import annotations
import argparse, hashlib, json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / "tools/fast/native_core.sov"
SEAM = ROOT / "tools/fast/targets/tasks_windows.json"   # frozen verified Windows seam
RT = ROOT / "tools/fast/rt.sov"
OUTDIR = ROOT / "compilers/windows"
BUILDER = ROOT / "compilers/linux/compiler"

FILE_ALIGN = 0x200
SECT_ALIGN = 0x1000
HDR_LEN = 0x400
DATA_VA = 0x1000
TEXT_VA = 0x2000
IMAGE_BASE = 0x400000
EXIT_IAT_ABS = IMAGE_BASE + 0x1E8   # IAT slot 0 = ExitProcess, inside the header
VALLOC_IAT_ABS = IMAGE_BASE + 0x1F8  # IAT slot 2 = VirtualAlloc

# _sov_va(size) as it is emitted at each call site, Windows x64 ABI:
#   sub rsp,0x28        ; 32-byte shadow space + 8, so rsp is 16-aligned at the call
#   xor rcx,rcx         ; lpAddress = NULL
#   mov rdx,rax         ; dwSize     = size
#   mov r8d,0x3000      ; MEM_COMMIT | MEM_RESERVE
#   mov r9d,4           ; PAGE_READWRITE
#   call qword [0x4001f8]
#   add rsp,0x28
#   test rax,rax
#   jz +12              ; fail closed
#   mov ecx,1 ; call qword [0x4001e8]   ; ExitProcess(1) -- never returns
INTR_VALLOC = """# _sov_va(size): VirtualAlloc through the image's own import table.  The
# Windows runtime has no mmap, so the arena base, the scratch block and the
# mark block all come from here.  Fail-closed: a NULL result exits the process
# with status 1 rather than returning 0 into an allocator.
intr_valloc:
  ep: ep + 1
  eskip()
  expr_lvl(1)
  eskip()
  if peek_byte(src,ep) is 41
    ep: ep + 1
  poke_i64(code,clen,5244777427043648328)
  clen: clen+8
  poke_i64(code,clen,52779649450633)
  clen: clen+8
  poke_i64(code,clen,1512927999820085569)
  clen: clen+8
  poke_i64(code,clen,14160240819294042149)
  clen: clen+8
  poke_i64(code,clen,124144160315099176)
  clen: clen+8
  poke_i64(code,clen,137400560742563840)
  clen: clen+8
  poke_byte(code,clen,64)
  clen: clen + 1
  poke_byte(code,clen,0)
  clen: clen + 1
  return 0
"""

WINDOWS_LEA_DATA = f"""# PE images use fixed absolute data addresses: rax = &data[off].
lea_data off:
  mov_imm(data_addr(off))
  return 0
"""

WINDOWS_LEA_DATA_SI = """# PE images use fixed absolute data addresses: rsi = &data[off].
lea_data_si off:
  poke_byte(code,clen,190)
  poke_i32(code,clen + 1,data_addr(off))
  clen: clen + 5
  return 0
"""

WINDOWS_ST_ABS = """# mov [absolute disp32],rax
st_abs off:
  # A heap pointer stored into the data section escapes the task: raise the
  # owning arena mark before the store (no static analysis needed).
  if task_id > 0
    if band(peek_byte(id_t,task_id),2) is 2
      poke_i32(code,clen,80)
      clen: clen+1
      keep_if_heap_code()
      poke_i32(code,clen,88)
      clen: clen+1
  poke_i64(code,clen,bor(621054280,bshl(data_addr(off),32)))
  clen: clen+8
  return 0
"""

WINDOWS_LD_ABS = """# mov rax,[absolute disp32]
ld_abs off:
  poke_i64(code,clen,bor(621054792,bshl(data_addr(off),32)))
  clen: clen+8
  return 0
"""

WINDOWS_FLUSH_IMAGE = """flush_image out csz dsz:
  # N27: write a fresh temp file and atomically rename it into place.
  tp: arena + TEMPBUF
  ot: copy_str(out, path_len(out), tp)
  dummy: cat_lit(".sovtmp", 7, tp, ot)
  fd: syscall(2, tp, 131265, 493, 0, 0, 0)
  if fd < 0
    return 1
  hdr: arena + 12582912
  pe_header(hdr, csz, dsz)
  iov: arena + SCRATCH_AT + 2048
  poke_i64(iov,0,hdr)
  poke_i64(iov,8,HDR_LEN)
  poke_i64(iov,16,dbuf)
  poke_i64(iov,24,dsz)
  poke_i64(iov,32,code)
  poke_i64(iov,40,csz)
  w: syscall(20, fd, iov, 3, 0, 0, 0)
  syscall(91, fd, 493, 0, 0, 0, 0)
  syscall(3, fd, 0, 0, 0, 0, 0)
  if w < 0
    syscall(87, tp, 0, 0, 0, 0, 0)
    return 1
  if w != HDR_LEN + dsz + csz
    syscall(87, tp, 0, 0, 0, 0, 0)
    return 1
  if syscall(82, tp, out, 0, 0, 0, 0) < 0
    syscall(87, tp, 0, 0, 0, 0, 0)
    return 1
  return 0
"""


def task_span(text: str, name: str) -> tuple[int, int]:
    m = re.search(r"(?m)^" + re.escape(name) + r"(?:[ \t]+[^\n]*)?:[ \t]*\n", text)
    assert m, f"missing task {name}"
    end = m.end()
    for line in text[end:].splitlines(True):
        if line.strip() and not line.startswith((" ", "\t", "#")):
            break
        end += len(line)
    return m.start(), end


def body(text: str, name: str) -> str:
    lo, hi = task_span(text, name)
    return text[lo:hi]


def replace_task(text: str, name: str, new: str) -> str:
    lo, hi = task_span(text, name)
    return text[:lo] + new.rstrip("\n") + "\n" + text[hi:]


def one(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, (text.count(old), old[:70])
    return text.replace(old, new)


def pe_header_task(seam: str) -> str:
    """Take the verified PE header and move only the layout-dependent fields."""
    t = seam["pe_header"]
    subs = [
        # AddressOfEntryPoint / BaseOfCode: start of .text
        (f"  poke_i32(img,104,HDR_LEN + dsz)\n", f"  poke_i32(img,104,{TEXT_VA})\n"),
        (f"  poke_i32(img,108,HDR_LEN + dsz)\n", f"  poke_i32(img,108,{TEXT_VA})\n"),
        # SectionAlignment / FileAlignment
        ("  poke_i32(img,120,16)\n", f"  poke_i32(img,120,{SECT_ALIGN})\n"),
        ("  poke_i32(img,124,16)\n", f"  poke_i32(img,124,{FILE_ALIGN})\n"),
        # SizeOfImage = align(.text VA + csz, SectionAlignment)
        ("  poke_i32(img,144,band(bor(HDR_LEN + csz + dsz,15),4294967280))\n",
         f"  poke_i32(img,144,band({TEXT_VA} + csz + {SECT_ALIGN - 1},4294963200))\n"),
        # SizeOfHeaders = 0x400
        ("  poke_i32(img,148,640)\n", f"  poke_i32(img,148,{HDR_LEN})\n"),
        # .data section: VA 0x1000, raw 0x400
        ("  poke_i32(img,340,640)\n", f"  poke_i32(img,340,{DATA_VA})\n"),
        ("  poke_i32(img,348,640)\n", f"  poke_i32(img,348,{HDR_LEN})\n"),
        # .text section: VA 0x2000, raw 0x400 + dsz (dsz is 0x200-aligned)
        ("  poke_i32(img,380,HDR_LEN + dsz)\n", f"  poke_i32(img,380,{TEXT_VA})\n"),
        ("  poke_i32(img,388,HDR_LEN + dsz)\n", f"  poke_i32(img,388,{HDR_LEN} + dsz)\n"),
    ]
    for old, new in subs:
        assert t.count(old) == 1, (t.count(old), old)
        t = t.replace(old, new)
    # P4.2: three sections and the full KERNEL32 import set.  The header
    # carries .rdata (the data page), .text, and an .idata marker; the import
    # descriptor/ILT move above the section table so the third entry fits, and
    # VirtualFree is appended to the five-thunk IAT at RVA 0x1e8.
    t = t.replace("  poke_i32(img,68,165476)\n", "  poke_i32(img,68,296548)\n", 1)
    t = t.replace("  poke_i32(img,208,408)\n  poke_i32(img,212,28)\n",
                  "  poke_i32(img,208,768)\n  poke_i32(img,212,20)\n", 1)
    t = t.replace("  poke_i32(img,296,440)\n  poke_i32(img,300,40)\n",
                  "  poke_i32(img,296,488)\n  poke_i32(img,300,48)\n", 1)
    t = t.replace("  poke_i64(img,328,418564367406)\n",
                  "  poke_i64(img,328,107152478073390)\n", 1)
    old_imports = '''  poke_i32(img,408,440)
  poke_i32(img,412,0)
  poke_i32(img,416,0)
  poke_i32(img,420,560)
  poke_i32(img,424,488)
  poke_i64(img,428,0)
  poke_i64(img,440,573)
  poke_i64(img,448,587)
  poke_i64(img,456,599)
  poke_i64(img,464,614)
  poke_i64(img,472,0)
  poke_i64(img,488,573)
  poke_i64(img,496,587)
  poke_i64(img,504,599)
  poke_i64(img,512,614)
  poke_i64(img,520,0)
'''
    new_imports = '''  # Third section: .idata marker above the import tables.
  poke_i64(img,408,107152478071086)
  poke_i32(img,416,256)
  poke_i32(img,420,768)
  poke_i32(img,424,256)
  poke_i32(img,428,768)
  poke_i32(img,432,0)
  poke_i32(img,436,0)
  poke_i32(img,440,0)
  poke_i32(img,444,3221225536)
  # Descriptor at RVA 0x300; ILT at 0x320 (five thunks + terminator).
  poke_i32(img,768,800)
  poke_i32(img,772,0)
  poke_i32(img,776,0)
  poke_i32(img,780,848)
  poke_i32(img,784,488)
  poke_i64(img,788,0)
  poke_i64(img,800,861)
  poke_i64(img,808,875)
  poke_i64(img,816,887)
  poke_i64(img,824,902)
  poke_i64(img,832,916)
  poke_i64(img,840,0)
  # IAT at RVA 0x1e8: ExitProcess, WriteFile, VirtualAlloc, VirtualFree,
  # GetStdHandle, then a zero terminator.
  poke_i64(img,488,861)
  poke_i64(img,496,875)
  poke_i64(img,504,887)
  poke_i64(img,512,902)
  poke_i64(img,520,916)
  poke_i64(img,528,0)
  # Fourth section: .iat covers the IAT at RVA 0x1e8 (0x1e8..0x220).
  poke_i64(img,448,1952540974)
  poke_i32(img,456,56)
  poke_i32(img,460,488)
  poke_i32(img,464,56)
  poke_i32(img,468,488)
  poke_i32(img,472,0)
  poke_i32(img,476,0)
  poke_i32(img,480,0)
  poke_i32(img,484,3221225536)
'''
    assert t.count(old_imports) == 1, t.count(old_imports)
    t = t.replace(old_imports, new_imports, 1)
    old_end = "  poke_byte(img,628,0)\n  return 0"
    assert t.count(old_end) == 1
    t = t.replace(old_end, "  poke_byte(img,628,0)\n"
        "  poke_byte(img,846,0)\n"
        "  poke_byte(img,847,0)\n"
        "  poke_byte(img,848,107)\n"
        "  poke_byte(img,849,101)\n"
        "  poke_byte(img,850,114)\n"
        "  poke_byte(img,851,110)\n"
        "  poke_byte(img,852,101)\n"
        "  poke_byte(img,853,108)\n"
        "  poke_byte(img,854,51)\n"
        "  poke_byte(img,855,50)\n"
        "  poke_byte(img,856,46)\n"
        "  poke_byte(img,857,100)\n"
        "  poke_byte(img,858,108)\n"
        "  poke_byte(img,859,108)\n"
        "  poke_byte(img,860,0)\n"
        "  poke_byte(img,861,0)\n"
        "  poke_byte(img,862,0)\n"
        "  poke_byte(img,863,69)\n"
        "  poke_byte(img,864,120)\n"
        "  poke_byte(img,865,105)\n"
        "  poke_byte(img,866,116)\n"
        "  poke_byte(img,867,80)\n"
        "  poke_byte(img,868,114)\n"
        "  poke_byte(img,869,111)\n"
        "  poke_byte(img,870,99)\n"
        "  poke_byte(img,871,101)\n"
        "  poke_byte(img,872,115)\n"
        "  poke_byte(img,873,115)\n"
        "  poke_byte(img,874,0)\n"
        "  poke_byte(img,875,0)\n"
        "  poke_byte(img,876,0)\n"
        "  poke_byte(img,877,87)\n"
        "  poke_byte(img,878,114)\n"
        "  poke_byte(img,879,105)\n"
        "  poke_byte(img,880,116)\n"
        "  poke_byte(img,881,101)\n"
        "  poke_byte(img,882,70)\n"
        "  poke_byte(img,883,105)\n"
        "  poke_byte(img,884,108)\n"
        "  poke_byte(img,885,101)\n"
        "  poke_byte(img,886,0)\n"
        "  poke_byte(img,887,0)\n"
        "  poke_byte(img,888,0)\n"
        "  poke_byte(img,889,86)\n"
        "  poke_byte(img,890,105)\n"
        "  poke_byte(img,891,114)\n"
        "  poke_byte(img,892,116)\n"
        "  poke_byte(img,893,117)\n"
        "  poke_byte(img,894,97)\n"
        "  poke_byte(img,895,108)\n"
        "  poke_byte(img,896,65)\n"
        "  poke_byte(img,897,108)\n"
        "  poke_byte(img,898,108)\n"
        "  poke_byte(img,899,111)\n"
        "  poke_byte(img,900,99)\n"
        "  poke_byte(img,901,0)\n"
        "  poke_byte(img,902,0)\n"
        "  poke_byte(img,903,0)\n"
        "  poke_byte(img,904,86)\n"
        "  poke_byte(img,905,105)\n"
        "  poke_byte(img,906,114)\n"
        "  poke_byte(img,907,116)\n"
        "  poke_byte(img,908,117)\n"
        "  poke_byte(img,909,97)\n"
        "  poke_byte(img,910,108)\n"
        "  poke_byte(img,911,70)\n"
        "  poke_byte(img,912,114)\n"
        "  poke_byte(img,913,101)\n"
        "  poke_byte(img,914,101)\n"
        "  poke_byte(img,915,0)\n"
        "  poke_byte(img,916,0)\n"
        "  poke_byte(img,917,0)\n"
        "  poke_byte(img,918,71)\n"
        "  poke_byte(img,919,101)\n"
        "  poke_byte(img,920,116)\n"
        "  poke_byte(img,921,83)\n"
        "  poke_byte(img,922,116)\n"
        "  poke_byte(img,923,100)\n"
        "  poke_byte(img,924,72)\n"
        "  poke_byte(img,925,97)\n"
        "  poke_byte(img,926,110)\n"
        "  poke_byte(img,927,100)\n"
        "  poke_byte(img,928,108)\n"
        "  poke_byte(img,929,101)\n"
        "  poke_byte(img,930,0)\n"
        "  return 0", 1)
    note = ("# --- PE32+ (Windows x86-64), 0x1000/0x200 aligned ---\n"
            "# The import descriptor/ILT/IAT and the DLL/name strings stay inside the\n"
            "# 0x400 header (RVA 408..628), so their absolute addresses survive the\n"
            "# section move; .data and .text become ordinary 0x1000-aligned sections.\n")
    return note + t


def print_text_task(seam: str) -> str:
    """Keep the verified WriteFile seam but use the core's escaped literal rules."""
    old = ("  q: a + 1\n"
           "  e: q\n"
           "  as long as e < lim\n"
           "    if peek_byte(src,e) is 39 -> leave\n"
           "    if peek_byte(src,e) is 34 -> leave\n"
           "    e: e + 1\n"
           "  ln: e - q\n"
           "  if ln < 0 -> ln: 0\n"
           "  off: dbytes(q, ln)\n")
    new = ("  q: a + 1\n"
           "  e: quote_end(a,lim)\n"
           "  raw_n: e - q\n"
           "  if raw_n < 0\n"
           "    raw_n: 0\n"
           "  off: dbytes(q, raw_n)\n"
           "  ln: dlen - off\n")
    assert seam.count(old) == 1, seam[:240]
    return seam.replace(old, new)


def build_source() -> str:
    core = CORE.read_text()
    seam = json.loads(SEAM.read_text())
    # The core emits a 3-segment ELF now, so HDR_LEN is not a fixed number;
    # the PE facade carries its own header length (0x400) regardless.
    core = re.sub(r"(?m)^HDR_LEN: \d+$", f"HDR_LEN: {HDR_LEN}", core, count=1)
    # rtpath/libprefix are runtime pointer cells now.  Seed the Windows runtime
    # inside resolve_paths; replacing a global initializer would turn the cell
    # back into an immutable text symbol.
    core = one(core, '  rtpath: "tools/fast/rt.sov"',
               '  rtpath: "compilers/windows/rt.sov"')
    core = one(
        core,
        "data_addr off:\n  return DAT_AT + off\n",
        "# PE sections: .data lives at RVA 0x1000, not at the header length.\n"
        f"data_addr off:\n  return BASE + {DATA_VA} + off\n",
    )
    # Linux uses RIP-relative references so it can be PIE.  PE currently has a
    # fixed image base and therefore needs its historical absolute encodings.
    core = replace_task(core, "lea_data", WINDOWS_LEA_DATA)
    core = replace_task(core, "lea_data_si", WINDOWS_LEA_DATA_SI)
    core = replace_task(core, "st_abs", WINDOWS_ST_ABS)
    core = replace_task(core, "ld_abs", WINDOWS_LD_ABS)
    # program I/O seam, verbatim from the last verified Windows core
    for name in ("emit_prelude", "emit_print_str"):
        core = replace_task(core, name, seam[name])
    core = replace_task(core, "emit_print_text", print_text_task(seam["emit_print_text"]))
    # container header: PE replaces ELF
    lo, hi = task_span(core, "elf_header")
    core = core[:lo] + pe_header_task(seam).rstrip("\n") + "\n" + core[hi:]
    core = one(core, "elf_header(hdr, csz, dsz)", "pe_header(hdr, csz, dsz)")
    core = replace_task(core, "flush_image", WINDOWS_FLUSH_IMAGE)
    # entry stub: a PE entry has no argc/argv; the return value goes to ExitProcess
    startup = """  poke_i64(code,clen,2626879823648951112)
  clen: clen+8
  poke_byte(code,clen,8)
  clen: clen+1
  id0: sym_intern(arena + NAME_AT + 256, 12)
  call_task(id0, 2)
  poke_i64(code,clen,2626879823648951112)
  clen: clen+8
  poke_byte(code,clen,8)
  clen: clen+1
  poke_byte(code,clen,232)
  clen: clen+1
  main_fix: hole()
  entry_fix: main_fix
  poke_i64(code,clen,1080863911587661705)
  clen: clen+8
  poke_i32(code,clen,5)
  clen: clen+1
"""
    win_startup = """  # Windows entry seam: a PE entry has no argc/argv stack frame, so both
  # are zeroed; main is called, then ExitProcess(status) through IAT slot 0.
  poke_i32(code,clen,4130471729)
  clen: clen+4
  poke_i32(code,clen,232)
  clen: clen+1
  main_fix: hole()
  entry_fix: main_fix
  poke_i64(code,clen,2372415453019865928)
  clen: clen+8
  # mov ecx,eax ; call qword [ExitProcess IAT] -- absolute operand.
  poke_i32(code,clen,352305545)
  clen: clen+4
  poke_byte(code,clen,37)
  clen: clen+1
  poke_i32(code,clen,4194792)
  clen: clen+4
"""
    core = one(core, startup, win_startup)
    # _sov_va(size): the Win32 memory seam the runtime's arena base needs.
    # VirtualAlloc(NULL, size, MEM_COMMIT|MEM_RESERVE, PAGE_READWRITE) through
    # IAT slot 2 (0x4001f8), fail-closed to ExitProcess(1).
    core = one(core, "intr_syscall:\n", INTR_VALLOC + "intr_syscall:\n")
    core = one(
        core,
        "    if kw_is(wp, \"syscall\", 7) is 1 \n         return intr_syscall()\n",
        "    if kw_is(wp, \"_sov_va\", 7) is 1\n"
        "      return intr_valloc()\n"
        "    if kw_is(wp, \"syscall\", 7) is 1 \n         return intr_syscall()\n",
    )
    # FileAlignment: declared raw sizes must equal what is written
    core = one(
        core,
        "  as long as band(dlen, 7) != 0\n    poke_byte(dbuf,dlen,0)\n    dlen: dlen + 1\n"
        "  csz: clen\n  dsz: dlen\n",
        f"  as long as band(dlen, {FILE_ALIGN - 1}) != 0\n"
        "    poke_byte(dbuf,dlen,0)\n    dlen: dlen + 1\n"
        f"  as long as band(clen, {FILE_ALIGN - 1}) != 0\n"
        "    poke_byte(code,clen,0)\n    clen: clen + 1\n"
        "  csz: clen\n  dsz: dlen\n",
    )
    core = re.sub(r"(?m)^([ \t]*)if (.*?) -> (.*)$", r"\1if \2\n\1    \3", core)
    core = core.replace("  clen: clen+4  if e < lim -> return e + 1\n", "  clen: clen+4\n  if e < lim\n    return e + 1\n")
    return core.rstrip("\n") + "\n"


def rt_source() -> str:
    # Windows has no mmap: the runtime allocates through the emitted image's
    # VirtualAlloc seam.  Same transformation the shipped rt.sov carries.
    rt = RT.read_text()
    for size in ("268435456", "32768"):
        rt = rt.replace(f"syscall(9, 0, {size}, 3, 16418, 0 - 1, 0)", f"_sov_va({size})")
    return rt


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-build", action="store_true")
    args = ap.parse_args()
    src = build_source()
    OUTDIR.mkdir(parents=True, exist_ok=True)
    for name in ("compiler.sov", "native_core.sov"):
        (OUTDIR / name).write_text(src)
    (OUTDIR / "rt.sov").write_text(rt_source())
    print(json.dumps({"source": "compilers/windows/compiler.sov",
                      "bytes": len(src), "sha256": sha(OUTDIR / "compiler.sov"),
                      "runtime_bytes": (OUTDIR / "rt.sov").stat().st_size,
                      "runtime_sha256": sha(OUTDIR / "rt.sov")}), flush=True)
    if args.no_build:
        return 0
    exe = OUTDIR / "compiler"
    p = subprocess.run([str(BUILDER), str(OUTDIR / "compiler.sov"), "-o", str(exe), "--unsafe"],
                       cwd=ROOT, capture_output=True, text=True, timeout=180)
    if p.returncode != 0:
        print(f"build failed rc={p.returncode}\n{p.stdout}\n{p.stderr}", file=sys.stderr)
        return 1
    print(json.dumps({"binary": "compilers/windows/compiler",
                      "bytes": exe.stat().st_size, "sha256": sha(exe)}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
