#!/usr/bin/env python3
"""Decode interned implementation metadata independently and inspect actual initialization."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import resource
import struct
import tempfile

from compiler_pack import reference
from compiler_rows import support, run
from compact_emitters import instruction_bytes
from gen_compiler_native import compile_kernels, NAMES, fingerprint, all_body_bytes
from gen_compiler_algorithms import generate_with_dependencies
from gen_compiler_scanners import PASS_NAMES, PASS_FIELDS, PASS_HELPER_GUARDS
from keyword_ids import function

ROOT = Path(__file__).resolve().parents[2]
MASK = (1 << 64) - 1

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    core = (ROOT / "tools/fast/native_core.sov").read_text()
    init = function(core, "native_init")
    encoded, count = re.search(r'ni_bytes: native_unpack\("([^"]+)",(\d+),', init).groups()
    assert len(encoded) == int(count)
    size = int(re.search(r"if ni_bytes is not (\d+)", init)[1])
    nsyms = int(re.findall(r"as long as ni_i < (\d+)", init)[-1])
    assert 880640 + nsyms * 64 <= 1048576
    n, raw = reference(encoded.encode(), 1048576)
    assert n == size
    raw = bytes(raw[:n])
    bodies = all_body_bytes(core)
    _, dependencies = generate_with_dependencies()
    guards = set().union(*dependencies.values())
    guards.update(set().union(*PASS_HELPER_GUARDS.values()))
    guards.update(set(NAMES.values()) - {"native_init"})
    guards.update(("native_installed", "native_init_installed"))
    assembly_dependencies = {PASS_NAMES[k]: set(v) for k, v in PASS_HELPER_GUARDS.items()}
    at, symbols, pool = 0, [], []
    expected_pool = bytearray()
    for _ in range(nsyms):
        nn = raw[at]
        name = raw[at+1:at+1+nn]
        at += nn + 1
        length, digest = struct.unpack_from("<IQ", raw, at)
        at += 12
        spelling = name.decode()
        assert length == (len(bodies[spelling]) if spelling in guards else 0), spelling
        assert digest == (fingerprint(bodies[spelling]) if spelling in guards else 0), spelling
        assert spelling not in symbols, spelling
        symbols.append(spelling)
        pool.append((name, length, digest))
        expected_pool += struct.pack("<Q", nn) + name + struct.pack("<6Q", length, digest, 0, MASK-1, MASK, MASK)
    entries = []
    while at < n:
        index, size, mn = struct.unpack_from("<HII", raw, at)
        at += 10
        assert index < nsyms and at + size + mn <= n
        entries.append((symbols[index], raw[at:at+size], raw[at+size:at+size+mn]))
        at += size + mn
    assert at == n
    kernels = compile_kernels()
    specifications = []
    for key, (data, relocs) in kernels.items():
        specifications.append((NAMES[key], data, relocs, key))
    for key, name in PASS_NAMES.items():
        data = instruction_bytes(function(core, "emit_compiler_" + key))
        fields = [field for i, field in enumerate(PASS_FIELDS, 1)
                  if (0x7f060000+i).to_bytes(4, "little") in data]
        specifications.append((name, b"", fields, None))
    assert len(entries) == len(specifications)
    reference_sites = 0
    for (name, code, meta), (wanted_name, wanted_code, relocations, key) in zip(entries, specifications):
        assert (name, code) == (wanted_name, wanted_code), name
        pos, groups, own, deps = 0, {}, [], set()
        while pos < len(meta):
            tag = chr(meta[pos])
            pos += 1
            symbol, argc = None, 0
            if tag == "G":
                length, digest = struct.unpack_from("<IQ", meta, pos)
                pos += 12
                own.append((length, digest))
            elif tag in ("B", "D", "C"):
                symbol = symbols[struct.unpack_from("<H", meta, pos)[0]]
                pos += 2
                if tag == "B": deps.add(symbol)
                if tag == "C":
                    argc = meta[pos]
                    pos += 1
            else:
                assert tag in ("K", "T"), (name, tag)
            sites = struct.unpack_from("<H", meta, pos)[0]
            pos += 2
            assert sites == 0 or tag not in ("G", "B")
            row = groups.setdefault((tag, symbol, argc), [])
            for _ in range(sites):
                off = struct.unpack_from("<H", meta, pos)[0]
                pos += 2
                delta = 0
                if tag in ("D", "K"):
                    encoded = meta[pos]
                    delta = -(encoded if encoded < 128 else encoded - 256)
                    pos += 1
                assert off + 4 <= len(code), (name, off)
                row.append((off, delta))
                reference_sites += 1
        assert pos == len(meta)
        expected_own = [] if key == "bodyok" else [(len(bodies[name]), fingerprint(bodies[name]))]
        assert own == expected_own, (name, own, expected_own)
        expected_deps = dependencies.get(name, set()) if key and key.startswith("auto_") else assembly_dependencies.get(name, set())
        assert deps == expected_deps, name
        actual = {k: sorted(v) for k, v in groups.items() if k[0] not in ("G", "B")}
        wanted = {}
        if key is None:
            wanted = {("D", field, 0): [] for field in relocations}
        else:
            for off, kind, value in relocations:
                tag = dict(data="D", call="C", cookie="K", trap="T")[kind]
                symbol, argc, delta = None, 0, 0
                if kind == "data": symbol, delta = value
                if kind == "call": symbol, argc = value
                if kind == "cookie": delta = value
                wanted.setdefault((tag, symbol, argc), []).append((off, delta))
            wanted = {k: sorted(v) for k, v in wanted.items()}
        assert actual == wanted, (name, actual, wanted)
    text = support(core) + "arena: 0\nnative_ready: 0\nnative_count: 0\nnative_rows: 0\nnative_hash: 0\nTAB_MASK: 16383\n"
    text += "".join(function(core, name) for name in
                    ("native_print", "native_b64val", "native_b64", "native_unpack",
                     "native_span_reset", "p3_id_hash", "native_add", "native_init"))
    text += f"""main:
  dummy: oracle_init()
  arena: syscall(9,0,4194304,3,34,0 - 1,0)
  if arena < 0
    return 3
  dummy: syscall(28,arena,4194304,15,0,0,0)
  dummy: native_init()
  out: _sov_alloc(48)
  poke_i64(out,0,native_count)
  poke_i64(out,8,native_ready)
  dummy: syscall(1,1,out,16,0,0,0)
  i: 0
  as long as i < {nsyms}
    row: arena + 880640 + i * 64
    poke_i64(out,0,peek_i64(row,8))
    dummy: syscall(1,1,out,8,0,0,0)
    dummy: syscall(1,1,peek_i64(row,0),peek_i64(row,8),0,0,0)
    dummy: syscall(1,1,row + 16,48,0,0,0)
    i: i + 1
  i: 0
  as long as i < native_count
    row: native_rows + i * 48
    poke_i64(out,0,peek_i64(row,8))
    poke_i64(out,8,peek_i64(row,24))
    poke_i64(out,16,peek_i64(row,40))
    dummy: syscall(1,1,out,24,0,0,0)
    dummy: syscall(1,1,peek_i64(row,0),peek_i64(row,8),0,0,0)
    dummy: syscall(1,1,peek_i64(row,16),peek_i64(row,24),0,0,0)
    dummy: syscall(1,1,peek_i64(row,32),peek_i64(row,40),0,0,0)
    i: i + 1
  return 0
"""
    expected = bytearray(struct.pack("<2Q", len(entries), 1)) + expected_pool
    for name, code, meta in entries:
        expected += struct.pack("<3Q", len(name), len(code), len(meta)) + name.encode() + code + meta
    lanes = {}
    with tempfile.TemporaryDirectory(prefix="sov-compiler-metadata-") as td:
        t = Path(td)
        for lane in ("source", "native"):
            src, out = t / "probe.sov", t / "probe"
            src.write_text(text if lane == "native" else text.replace("compile_src", "probe_compile"))
            run([ROOT / "compilers/linux/compiler", src, "-o", out, "--unsafe", "--allow-fs"])
            got = run([out]).stdout
            assert got == expected, (lane, len(got), len(expected),
                next((i for i, (x,y) in enumerate(zip(got, expected)) if x != y), None))
            lanes[lane] = dict(bytes=len(got), sha256=hashlib.sha256(got).hexdigest())
    report = dict(passed=True, symbols=nsyms, entries=len(entries), reference_sites=reference_sites,
                  pool_end=880640+nsyms*64, scratch_start=1048576,
                  source_and_native_initialization=lanes,
                  compiler_sha256=hashlib.sha256((ROOT / "compilers/linux/compiler").read_bytes()).hexdigest())
    if a.output:
        a.output.write_text(json.dumps(report, indent=2) + "\n")
    print(nsyms, "interned symbols;", len(entries), "exact heap-backed descriptors;", reference_sites, "audited relocation sites")

if __name__ == "__main__":
    main()
