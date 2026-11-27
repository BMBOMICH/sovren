#!/usr/bin/env python3
"""Compare every occupied graph record and the entire edge slab with the retained walk."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import re
import resource
import struct
import tempfile

from compiler_rows import support, run
from compiler_native import longest_signature
from gen_compiler_native import compile_kernels
from keyword_ids import function

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / "tools/fast/native_core.sov"

def cases():
    rows = [
        b"main:\n  return 0\n",
        b"G: 2\nH: G + 1\nf x:\n  return x + H\nmain:\n  return f(G)\n",
        b"#~\nprivate exported x:\n  return x\nmain:\n  return 0\n",
        b"f:\n\treturn g()\ng:\n  return 1\nmain:\n  return f()\n",
        b"f:\r\n  return g()\r\ng:\r\n  return 1\r\n",
        b"main:\n  print 'f() _sov_missing() # : '\n  return 0\n",
        b'main:\n  print "escaped \\" _sov_missing() f()"\n  return 0\n',
        b"main:\n  return _sov_missing()\n",
        b"main:\n  return addr_of(later)\nlater:\n  return 2\n",
        b"main:\n  p: fn(later)\n  return 0\nlater:\n  return 2\n",
        b"main:\n  return 0\nasync worker:\n  return 1\n",
        b"struct Sample:\n  value: i64\nmain:\n  return 0\n",
        b"impl Trait Type:\n  method target\ntarget:\n  return 42\nmain:\n  return 0\n",
        b"dead:\n  return absent()\nmain:\n  return 0\n",
        b"#~\none:\n  addr_of two\ntwo:\n  return one()\n",
        b"main:\n  syscall(1,2,0,0,0,0,0)\n  syscall(1,1,0,0,0,0,0)\n",
        b"main:\n  as long as 1\n    leave\n  wipe 0\n",
        b"main:\n  return 0 #~\n#~\nnext:\n  return 2\n",
        b"\n#~\n\n# comment\nmain:\n  return 0\n\n",
    ]
    # Length bits are only a rejection filter; equal modulo-64 lengths and
    # changes between task/global definitions must retain exact graph state.
    for lengths in ((1,63,64,65), (127,128,129), (2,66,130)):
        names = [chr(65+i) * n for i,n in enumerate(lengths)]
        row = "".join(name + ": 1\n" for name in names)
        row += "1234: 7\nmain:\n  return " + " + ".join(names + ["1234"]) + "\n"
        rows.append(row.encode())
    rows.append(b"A: 1\nA:\n  return 2\nmain:\n  return A()\n")
    rng = random.Random(0xDCEC0DE)
    words = ["print", "secret", "scoped", "match", "wipe", "syscall", "wrap_add",
             "atomic_add", "simd_memmem", "str_eq", "hw_sha256", "hw_sin_fma",
             "hw_exp_fma", "array_sum", "write_out", "keep"]
    for case in range(40):
        lines = ["A: 1", "B: A + 2"]
        count = rng.randrange(1, 18)
        for i in range(count):
            lines += ["#~"] if rng.randrange(13) == 0 else []
            lines.append(("private " if i % 5 == 0 else "") + f"node_{i} x:")
            for _ in range(rng.randrange(1, 7)):
                target = rng.randrange(count)
                choice = rng.randrange(7)
                lines.append((" " if choice == 6 else "  ") + (
                    f"return node_{target}(x)" if choice < 2 else
                    f"v: node_{target}(B)" if choice == 2 else
                    f'print "node_{target}() # _sov_absent()"' if choice == 3 else
                    f"# node_{target}() \\" if choice == 4 else
                    f"v: {rng.choice(words)}(x)" if choice == 5 else
                    "return B"))
        lines += ["main:", f"  return node_{rng.randrange(count)}(A)"]
        rows.append(("\n".join(lines) + "\n").encode())
    return rows

def fixture(core, payload):
    # Keep production constants and globals, including the line/edge capacities.
    globals_text = "\n".join(re.findall(r"^[A-Za-z_]\w*: [^\n]*$", core, re.M)) + "\n"
    text = re.sub(r"^[A-Za-z_]\w*: [^\n]*\n", "", support(core), flags=re.M)
    text = globals_text + text
    names = ("is_sp", "str_eq", "kw_at", "source_lf", "line_end", "quote_span",
             "source_maybe_sugar", "source_sugar", "source_parens", "line_hdr", "source_lines",
             "sov_hit", "sov_scan", "has_sov", "has_rt_word", "tx_has_struct", "num_at", "intrinsic_id",
             "dce_mix", "dce_word", "dce_slot", "dce_spaces", "dce_putat", "dce_findat",
             "dce_seed", "dce_fact", "dce_live_scan", "dce_flood", "dce_add", "gp_dce", "dce_runtime_roots", "dce_scan",
             "cpyn", "init_names", "bid_k", "bid_kinit", "bid_bytes")
    for name in names:
        text += re.sub(r"^[A-Za-z_]\w*: [^\n]*\n", "", function(core, name), flags=re.M)
    text += f"""main:
  dummy: oracle_init()
  arena: syscall(9,0,ARENA_LEN,3,34,0 - 1,0)
  if arena < 0
    return 3
  dummy: syscall(28,arena,ARENA_LEN,15,0,0,0)
  dummy: init_names()
  gt_input: _sov_alloc({len(payload)})
  gt_got: 0
  as long as gt_got < {len(payload)}
    gt_part: syscall(0,0,gt_input + gt_got,{len(payload)} - gt_got,0,0,0)
    if gt_part <= 0
      return 4
    gt_got: gt_got + gt_part
  gt_out: _sov_alloc(128)
  gt_at: 0
  as long as gt_at < {len(payload)}
    gt_n: peek_i32(gt_input,gt_at)
    src: gt_input + gt_at + 8
    slen: gt_n
    dummy: build_classes()
    gt_flags: peek_i32(gt_input,gt_at + 4)
    if band(gt_flags,8) is not 0
      gt_shape: bshr(gt_flags,4)
      if gt_shape is 0
        poke_byte(cls,95,0)
      if gt_shape is 1
        poke_byte(cls,33,1)
      if gt_shape is 2
        poke_byte(cls,255,1)
    gt_mode: 0
    as long as gt_mode < 4
      LINE_MAX: 131072
      if gt_mode is 3
        LINE_MAX: 3
      dummy: source_lines(src,gt_n,0,0)
      if gt_mode is 0
        lno: 0
      if gt_mode is 1
        lno: lno / 2
      psc: 0
      need_rt: band(peek_i32(gt_input,gt_at + 4),1)
      saw_use: band(peek_i32(gt_input,gt_at + 4),2)
      NOOPT: band(bshr(peek_i32(gt_input,gt_at + 4),2),1)
      gt_i: 0
      as long as gt_i < 131072
        poke_i64(arena + DCE_EDGE,gt_i,0)
        gt_i: gt_i + 8
      gt_rc: dce_scan(gt_n)
      poke_i64(gt_out,0,gt_rc)
      poke_i64(gt_out,8,psc)
      poke_i64(gt_out,16,need_rt)
      poke_i64(gt_out,24,pre_p)
      poke_i64(gt_out,32,pre_v)
      poke_i64(gt_out,40,pre_h)
      poke_i64(gt_out,48,pre_r)
      poke_i64(gt_out,56,pre_f)
      poke_i64(gt_out,64,pre_w)
      poke_i64(gt_out,72,buf_on)
      poke_i64(gt_out,80,p)
      gt_count: peek_i32(arena + DCE_IDS,0)
      poke_i64(gt_out,88,gt_count)
      dummy: syscall(1,1,gt_out,96,0,0,0)
      gt_i: 0
      as long as gt_i < gt_count
        gt_slot: peek_i32(arena + DCE_IDS,4 + gt_i * 4)
        gt_row: arena + DCE_HASH + gt_slot * 32
        poke_i64(gt_out,0,gt_slot)
        poke_i64(gt_out,8,peek_i64(gt_row,0) - src)
        poke_i64(gt_out,16,peek_i64(gt_row,8))
        poke_i64(gt_out,24,peek_i64(gt_row,16))
        poke_i64(gt_out,32,peek_i64(gt_row,24))
        dummy: syscall(1,1,gt_out,40,0,0,0)
        gt_i: gt_i + 1
      dummy: bid_bytes(arena + DCE_EDGE,131072,gt_out)
      dummy: syscall(1,1,gt_out,32,0,0,0)
      gt_mode: gt_mode + 1
    gt_at: gt_at + 8 + gt_n + 16
  return 0
"""
    return text

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    core = CORE.read_text()
    rows = cases()
    payload = b"".join(struct.pack("<II", len(row), i % 8) + row + bytes(16)
                       for i, row in enumerate(rows))
    # Verify the ASCII rejection path against actual nonstandard class tables.
    class_rows = [b"A_B: 1\nnode_one:\n  return A_B + node_two()\nnode_two:\n  return 2\nmain:\n  return node_one()\n",
                  b"A!B: 1\nnode!one:\n  return A!B\nmain:\n  return node!one()\n",
                  b"A\xffB: 1\nmain:\n  return A\xffB\n"]
    payload += b"".join(struct.pack("<II", len(row), 8 | (i << 4)) + row + bytes(16)
                        for i, row in enumerate(class_rows))
    count = len(rows) + len(class_rows)
    source = fixture(core, payload)
    data, relocs = compile_kernels()["auto_dce_scan"]
    signature = longest_signature(data, relocs)
    lanes = {}
    with tempfile.TemporaryDirectory(prefix="sov-compiler-graph-") as td:
        t = Path(td)
        reference = None
        for lane in ("source", "native", "line-mutant", "quote-mutant"):
            src, out = t / "probe.sov", t / "probe"
            probe = source
            if lane == "source":
                probe = source.replace("compile_src", "probe_compile")
            elif lane.endswith("-mutant"):
                name = "source_lines" if lane == "line-mutant" else "quote_span"
                body = function(probe, name)
                changed = body.replace("\n", "\n  # exact-source dependency mutation\n", 1)
                probe = probe.replace(body, changed, 1)
            src.write_text(probe)
            run([ROOT / "compilers/linux/compiler", src, "-o", out, "--unsafe", "--allow-fs"])
            assert (signature in out.read_bytes()) == (lane == "native"), (lane, "graph kernel selection")
            result = run([out], payload)
            if reference is None:
                reference = result.stdout
            assert result.stdout == reference, (lane, len(result.stdout), len(reference),
                next((i for i, (x, y) in enumerate(zip(result.stdout, reference)) if x != y), None))
            lanes[lane] = dict(graphs=count * 4, state_bytes=len(result.stdout),
                sha256=hashlib.sha256(result.stdout).hexdigest())
    report = dict(passed=True, cases=count, index_modes=["absent", "partial", "complete", "overflow"],
                  state="all verdicts, occupied IDs, exact normalized 32-byte buckets, entire initial edge slab",
                  lanes=lanes, compiler_sha256=hashlib.sha256((ROOT / "compilers/linux/compiler").read_bytes()).hexdigest(),
                  source_sha256=hashlib.sha256(core.encode()).hexdigest())
    if a.output:
        a.output.write_text(json.dumps(report, indent=2) + "\n")
    print(count * 4, "complete source/native graph states agree; missing/partial/full/overflowed line index")

if __name__ == "__main__":
    main()
