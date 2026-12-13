#!/usr/bin/env python3
"""Exact full line-index/diagnostic state with a reserved EOF byte at PROT_NONE."""
import argparse
import hashlib
import json
import random
import re
import resource
import struct
import tempfile
from pathlib import Path
from source_dependencies import stage_relative_includes
from compiler_rows import support, run
from compiler_native import longest_signature
from compiler_descriptor import body_pattern, entries, relocation_sites, main_variant
from keyword_ids import function
ROOT = Path(__file__).resolve().parents[2]
WORD = set(b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_0123456789")

def oracle(row, st, g, cap, initial):
    lno = 3 if st else 0
    psc, epos, raw, sn, sa, ss, sk = initial, 17, initial & 1, (initial >> 1) & 1, 19, 7, 23
    ends, indents = [0x55555555] * 64, [85] * 64
    candidates = []
    data = row + b"\0"
    lo = 0
    while lo <= len(row):
        le = row.find(b"\n", lo)
        if le < 0:
            le = len(row)
        f = lo
        while f < le and row[f] == 32:
            f += 1
        if f < le:
            c = row[f]
            if f == lo or c in (35, 9, 13):
                candidates.append(lno + 1)
            if g == 1:
                if c == 9 and f == lo:
                    psc |= 64
                    if raw == 0:
                        epos, raw = lo, 1
                for word in (b"include", b"use"):
                    q = f + len(word)
                    if row[f:q] == word and q <= le and data[q] not in WORD:
                        psc |= 1
                if f == lo:
                    k = lo
                    while k < le and row[k] not in (10, 32, 58):
                        k += 1
                    if k < le and row[k] == 58 and k > 0:
                        j = k + 1
                        while j < le and row[j] == 32:
                            j += 1
                        if data[j] == 35:
                            psc |= 128
                            if raw == 0:
                                epos, raw = j, 1
            if sn == 0 and c != 35:
                q, quote, esc = f, 0, 0
                while q < le:
                    ch = row[q]
                    if quote == 0:
                        if ch == 35:
                            break
                        if ch in (34, 39):
                            quote = ch
                        if row[q:q+2] in (b";;", b"->"):
                            sn, sa, ss = 1, st + q, -st
                            sk = 1 if ch == 59 else 2
                            break
                    elif esc == 1:
                        esc = 0
                    else:
                        if ch == 92:
                            esc = 1
                        if ch == quote:
                            quote = 0
                    q += 1
        if lno >= cap:
            # Real descriptors own anonymous pages. For these <=64 slots,
            # mremap preserves the full mapped page, including sentinel tail.
            cap *= 2
        ends[lno], indents[lno] = st + le, min(f - lo, 255)
        lno += 1
        lo = le + 1
    return struct.pack("<10q", st + len(row) + 1, lno, le, psc, epos, raw,
                       sn, sa, ss, sk) + struct.pack("<64I", *ends) + bytes(indents) + struct.pack("<q64I", len(candidates), *(candidates + [0] * (64 - len(candidates))))

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    core = (ROOT / "tools/fast/native_core.sov").read_text()
    rows = [b"", b"\n", b"\r\n", b"use", b"include", b"useful", b"x:#",
            b"\tmain:\n return 0", b"#;;\nmain: #->", b" print ';;' #->",
            b' print "escaped \\" ;; " ->', b" " * 300 + b"->\n;;"]
    for n in range(80):
        for tail in (b"\n;;", b";;\n", b"->\n", b">\n;", b"#;;\n",
                     b'";;"\n', b" \tuse x\n"):
            rows.append(b"a" * n + tail)
    for byte in range(256):
        rows.extend((bytes([byte]) + b"use\nx:#\n;;",
                     b" " + bytes([byte]) + b"-> #;;\n"))
    rng = random.Random(0x11AE)
    pieces = [b"use", b"include", b"useful", b"include_", b"\n", b"\r", b"\t",
              b" ", b"    ", b"#", b"x:", b";;", b"->", b'"', b"'", b"\\",
              b"\0", b"normal", b" " * 256]
    rows += [b"".join(rng.choice(pieces) for _ in range(rng.randrange(1, 30)))
             for _ in range(256)]
    records, expected = bytearray(), bytearray()
    for i, row in enumerate(rows):
        assert len(row) < 4096
        st, g, cap, initial = (0 if i % 2 == 0 else 127), (i >> 1) & 1, (3 if i % 3 == 0 else 16), i % 8
        records += struct.pack("<5I", len(row), st, g, cap, initial) + row
        expected += oracle(row, st, g, cap, initial)
    body = f"""main argc argv:
  dummy: core_init()
  if argc < 0
    compile_src(0)
  build_classes()
  sl_input: _sov_alloc({len(records)})
  sl_got: 0
  as long as sl_got < {len(records)}
    sl_part: syscall(0,0,sl_input + sl_got,{len(records)} - sl_got,0,0,0)
    if sl_part <= 0
      return 4
    sl_got: sl_got + sl_part
  sl_map: syscall(9,0,8192,3,34,0 - 1,0)
  if sl_map < 0
    return 5
  if syscall(10,sl_map + 4096,4096,0,0,0,0) is not 0
    return 6
  sl_out: _sov_alloc(664)
  # Give the artificial tiny capacities independent anonymous pages.
  # The production initial descriptors can be slices of a packed arena;
  # growing those only preserves their declared capacity, not sentinel tail.
  sl_page_at: syscall(9,0,4096,3,34,0 - 1,0)
  sl_page_id: syscall(9,0,4096,3,34,0 - 1,0)
  if sl_page_at < 0 or sl_page_id < 0
    return 7
  sl_original_at: sl_page_at - arena
  sl_original_id: sl_page_id - arena
  sl_at: 0
  as long as sl_at < {len(records)}
    sl_n: peek_i32(sl_input,sl_at)
    sl_st: peek_i32(sl_input,sl_at + 4)
    sl_g: peek_i32(sl_input,sl_at + 8)
    LINE_AT: sl_original_at
    LINE_ID: sl_original_id
    LINE_MAX: peek_i32(sl_input,sl_at + 12)
    sl_initial: peek_i32(sl_input,sl_at + 16)
    src: sl_map + 4095 - sl_n
    sl_i: 0
    as long as sl_i < sl_n
      poke_byte(src,sl_i,peek_byte(sl_input,sl_at + 20 + sl_i))
      sl_i: sl_i + 1
    poke_byte(src,sl_n,0)
    lno: 3
    p3_index_count: 0
    bad: 0
    psc: sl_initial
    epos: 17
    epos_raw: band(sl_initial,1)
    sug_n: band(bshr(sl_initial,1),1)
    sug_at: 19
    sug_src: src + 7
    sug_kind: 23
    sl_i: 0
    as long as sl_i < 64
      poke_i32(arena + LINE_AT,sl_i * 4,1431655765)
      poke_byte(arena + LINE_ID,sl_i,85)
      sl_i: sl_i + 1
    sl_result: source_lines(src,sl_n,sl_st,sl_g)
    poke_i64(sl_out,0,sl_result)
    poke_i64(sl_out,8,lno)
    poke_i64(sl_out,16,le)
    poke_i64(sl_out,24,psc)
    poke_i64(sl_out,32,epos)
    poke_i64(sl_out,40,epos_raw)
    poke_i64(sl_out,48,sug_n)
    poke_i64(sl_out,56,sug_at)
    poke_i64(sl_out,64,sug_src - src)
    poke_i64(sl_out,72,sug_kind)
    sl_i: 0
    as long as sl_i < 64
      poke_i32(sl_out,80 + sl_i * 4,peek_i32(arena + LINE_AT,sl_i * 4))
      poke_byte(sl_out,336 + sl_i,peek_byte(arena + LINE_ID,sl_i))
      sl_i: sl_i + 1
    poke_i64(sl_out,400,p3_index_count)
    sl_i: 0
    as long as sl_i < 64
      sl_candidate: 0
      if sl_i < p3_index_count
        sl_candidate: peek_i32(p3_index_lines,sl_i * 4)
      poke_i32(sl_out,408 + sl_i * 4,sl_candidate)
      sl_i: sl_i + 1
    dummy: syscall(1,1,sl_out,664,0,0,0)
    sl_at: sl_at + 20 + sl_n
  return 0
"""
    source = main_variant(core,body)
    code, metadata = entries(core)["source_lines"]
    sites = relocation_sites(code, metadata)
    selection = body_pattern(core, "source_lines")
    selection_controls = {}
    lanes = {}
    with tempfile.TemporaryDirectory(prefix="sov-source-lines-") as td:
        t = Path(td)
        for lane in ("source", "native", "lf-mutant", "sugar-mutant", "index-mutant"):
            probe = source
            if lane == "source":
                probe = probe.replace("compile_src", "probe_compile")
            elif lane.endswith("-mutant"):
                name = {"lf-mutant": "source_lf", "sugar-mutant": "source_maybe_sugar", "index-mutant": "p3_index_line"}[lane]
                old = function(probe, name)
                probe = probe.replace(old, old.replace("\n", "\n  # helper identity mutation\n", 1), 1)
            path, out = t / "probe.sov", t / "probe"
            path.write_text(probe)
            stage_relative_includes(ROOT/"tools/fast/native_core.sov",t,probe)
            run([ROOT / "compilers/linux/compiler", path, "-o", out, "--unsafe", "--allow-fs"])
            offsets = [m.start() for m in selection.finditer(out.read_bytes())]
            assert bool(offsets) == (lane == "native"), (lane, "selection", offsets)
            if lane == "native":
                assert len(offsets) == 1, offsets
                relocated = bytearray(code)
                for off in sites:
                    for index in range(off, off + 4):
                        relocated[index] ^= 0x5a
                assert [m.start() for m in selection.finditer(bytes(relocated))] == [0]
                protected = set(range(len(code))) - {i for off in sites for i in range(off, off + 4)}
                for index in sorted(protected):
                    changed = bytearray(relocated)
                    changed[index] ^= 1
                    assert selection.search(bytes(changed)) is None, index
                for malformed in (b"B\x00\x00\x01\x00\x00\x00", b"T\x01\x00\xff\xff", metadata[:-1]):
                    try:
                        relocation_sites(code, malformed)
                    except (AssertionError, struct.error):
                        pass
                    else:
                        raise AssertionError("malformed relocation metadata accepted")
                selection_controls = dict(full_body_bytes=len(code), relocated_fields=len(sites),
                    immutable_byte_negative_controls=len(protected), malformed_metadata_controls=3,
                    all_relocation_bytes_changed=True, unique_native_body_offset=offsets[0])
            result = run([out], bytes(records))
            assert result.stdout == expected, (lane, len(result.stdout), len(expected),
                next(((i // 664, i % 664, x, y) for i, (x, y)
                      in enumerate(zip(result.stdout, expected)) if x != y), None))
            lanes[lane] = dict(cases=len(rows), native_body_offsets=offsets, state_sha256=hashlib.sha256(result.stdout).hexdigest())
    report = dict(passed=True, lanes=lanes, selection_controls=selection_controls,
                  guard="source plus one reserved EOF byte ends exactly at PROT_NONE",
                  state="return, exact declaration candidate list, line count/end/indent arrays, psc, epos, raw diagnostic and positioned sugar",
                  compiler_sha256=hashlib.sha256((ROOT / "compilers/linux/compiler").read_bytes()).hexdigest(),
                  source_sha256=hashlib.sha256(core.encode()).hexdigest())
    if a.output:
        a.output.write_text(json.dumps(report, indent=2) + "\n")
    print(len(rows), "full line/diagnostic states agree in each source/native/mutant lane")

if __name__ == "__main__":
    main()
