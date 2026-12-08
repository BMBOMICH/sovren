#!/usr/bin/env python3
"""Compare source and actual redirected compiler scanners with byte oracles.

The last input byte is immediately before PROT_NONE. Test both AVX2 selection
values when supported; every child has its own 15-second watchdog.
"""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import subprocess
import tempfile

from keyword_ids import function

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / "compilers/linux/compiler"
CORE = ROOT / "tools/fast/native_core.sov"

def run(command):
    result = subprocess.run(["timeout", "-k", "2s", "15s", *map(str, command)],
                            cwd=ROOT, capture_output=True, timeout=18)
    assert result.returncode == 0, (command, result.returncode, result.stderr[-1000:])
    return result

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path)
    ap.add_argument("--compiler", type=Path, default=CC)
    a = ap.parse_args()
    cc = a.compiler.resolve()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    core = CORE.read_text()
    expected = []
    source = "src: 0\nslen: 4096\ncls: 0\nsource_avx: 0\nlmsk: 63\np3_localops: 0\np3_initial need:\n  return _sov_alloc(need)\nTAB_MASK: 16383\nprobe_local: 0 - 1\nprobe_alias: 0 - 1\np3_loc_find p n:\n  return probe_local\np3_alias_find p n:\n  return probe_alias\n"
    source += "core_init:\n  return 0\ncompile_src n:\n  return n\n"
    names = ("build_classes", "is_wordc", "skip_space", "word_len", "kw_is", "source_lf", "p3_id_hash", "loc_hash", "p3_name_len", "p3_value_len")
    source += "".join(function(core, name) for name in names)
    source += """main:
  slen: 4096
  dummy: core_init()
  dummy: compile_src(0)
  src: syscall(9,0,8192,3,34,0 - 1,0)
  if src < 0
    return 2
  if syscall(10,src + 4096,4096,0,0,0,0) is not 0
    return 3
  cls: _sov_alloc(256)
  dummy: build_classes()
  mode: 0
  as long as mode < 2
    source_avx: 0
    if mode is 1
      source_avx: hw_avx2_have()
    value: 0
    as long as value < 256
      print is_wordc(value)
      pos: 0
      as long as pos < 160
        poke_byte(src,3936 + pos,65)
        pos: pos + 1
      pos: 0
      as long as pos < 160
        poke_byte(src,3936 + pos,value)
        print word_len(3936,4096)
        print p3_name_len(3936,4096)
        print p3_value_len(3936,4096)
        poke_byte(src,3936 + pos,65)
        pos: pos + 1
      value: value + 1
    length: 0
    as long as length <= 192
      q: 4096 - length
      pos: q
      as long as pos < 4096
        poke_byte(src,pos,32)
        pos: pos + 1
      print skip_space(q,4096)
      print source_lf(src,q,4096)
      pos: q
      as long as pos < 4096
        poke_byte(src,pos,10)
        print source_lf(src,q,4096)
        poke_byte(src,pos,32)
        pos: pos + 1
      length: length + 1
    mode: mode + 1
"""
    wordbytes = set(b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_0123456789.")
    for mode in range(2):
        for value in range(256):
            expected.append(int(value in wordbytes))
            for pos in range(160):
                word = 160 if value in wordbytes else pos
                prefix = pos if value == 46 else word
                expected += [word, prefix, prefix]
        for length in range(193):
            expected += [4096, 4096]
            expected += list(range(4096 - length, 4096))
    # A local shadows an alias; a successful alias consumes the complete
    # dotted word. Exercise both callback results at every bounded dot offset.
    for state in range(4):
        local, alias = state % 2 - 1, state // 2 - 1
        source += f"  probe_local: {local}\n  probe_alias: {alias}\n"
        for length in range(65):
            q = 4096 - length
            source += f"  pos: {q}\n  as long as pos < 4096\n    poke_byte(src,pos,65)\n    pos: pos + 1\n"
            source += f"  print p3_name_len({q},4096)\n  print p3_value_len({q},4096)\n"
            expected += [length, length]
            source += f"  pos: {q}\n  as long as pos < 4096\n    poke_byte(src,pos,46)\n    print p3_name_len({q},4096)\n    print p3_value_len({q},4096)\n    poke_byte(src,pos,65)\n    pos: pos + 1\n"
            for pos in range(length):
                expected += [pos, length if local < 0 and alias >= 0 else pos]
    # Exercise short-prefix exits at every bounded length, with the last
    # readable byte immediately before the protected page. These cases also
    # distinguish every ASCII class from all high-byte values.
    source += "  length: 0\n  as long as length <= 32\n    q: 4096 - length\n    value: 0\n    as long as value < 256\n      pos: q\n      as long as pos < 4096\n        poke_byte(src,pos,65)\n        pos: pos + 1\n      print word_len(q,4096)\n      pos: q\n      as long as pos < 4096\n        poke_byte(src,pos,value)\n        print word_len(q,4096)\n        poke_byte(src,pos,65)\n        pos: pos + 1\n      value: value + 1\n    length: length + 1\n"
    for length in range(33):
        for value in range(256):
            expected.append(length)
            expected += [length if value in wordbytes else pos for pos in range(length)]
    source += "  probe_local: 0 - 1\n  probe_alias: 0 - 1\n"
    # Hash input ends at the guard, including empty and high-byte strings.
    for data in [bytes(range(n)) for n in range(128)] + [b"abcdefgh" * 16, bytes([255]) * 127]:
        q = 4096 - len(data)
        value = "pos"
        if data == b"abcdefgh" * 16:
            source += '  pattern: "abcdefgh"\n'
            value = "peek_byte(pattern,band(pos,7))"
        elif data == bytes([255]) * 127:
            value = "255"
        source += f"  pos: 0\n  as long as pos < {len(data)}\n    poke_byte(src,{q} + pos,{value})\n    pos: pos + 1\n"
        source += f"  print p3_id_hash(src + {q},{len(data)})\n"
        # Independent unsigned-word oracle for the production hash. Short
        # names use two overlapping in-bounds u32 reads; long names keep the
        # full wrapping state until the final u32 avalanche.
        mask = (1 << 64) - 1
        h, i = 5381, 0
        if 4 <= len(data) < 8:
            tail = int.from_bytes(data[-4:], "little")
            rotated = ((tail << 13) & 0xffffffff) | (tail >> 19)
            h = int.from_bytes(data[:4], "little") ^ rotated ^ h
            h = ((h * 11400714819323198485) & mask) >> 32
        else:
            while i + 8 <= len(data):
                h = ((h ^ int.from_bytes(data[i:i + 8], "little")) * 11400714819323198485) & mask
                i += 8
            for value in data[i:]:
                h = (h * 33 + value) & mask
            h ^= h >> 33
            h = (h * 14029467366897019727) & mask
            h = (h ^ (h >> 29)) & 0xffffffff
        expected.append(h)
        for mask in (63, 127, 65535):
            source += f"  lmsk: {mask}\n  print loc_hash(src + {q},{len(data)})\n"
            h = 0
            for value in data:
                h = (h * 131 + value) & mask
            expected.append(h)
    for text in ("", "if", "if0", "if!", "return", "return_", "not_a_keyword", "a" * 95):
        q = 4095 - len(text)
        source += f'  value: "{text}"\n'
        source += f"  pos: 0\n  as long as pos < {len(text)}\n    poke_byte(src,{q} + pos,peek_byte(value,pos))\n    pos: pos + 1\n  poke_byte(src,4095,0)\n"
        for candidate in ("if", "return", "not_a_keyword", "a" * 95):
            source += f'  print kw_is({q},"{candidate}",{len(candidate)})\n'
            expected.append(int(text.startswith(candidate) and (len(text) == len(candidate) or ord(text[len(candidate)]) not in wordbytes)))
    source += "  return 0\n"
    from gen_compiler_native import compile_kernels
    from compiler_native import longest_signature
    kernels = compile_kernels()
    signatures = {name: longest_signature(*kernels["auto_" + name])
                  for name in ("p3_name_len", "p3_value_len")}
    with tempfile.TemporaryDirectory(prefix="sov-compiler-scanners-") as td:
        tmp = Path(td)
        src, out = tmp / "probe.sov", tmp / "probe"
        src.write_text(source)
        # Removing only this synthetic marker leaves the source scanners in
        # place. The second lane satisfies every production redirection guard.
        lanes = {}
        for lane in ("source", "redirected"):
            src.write_text(source.replace("compile_src", "probe_compile") if lane == "source" else source)
            run([cc, src, "-o", out, "--unsafe", "--allow-fs"])
            image = out.read_bytes()
            for name, signature in signatures.items():
                assert (signature in image) == (lane == "redirected"), (lane, name, "native selection")
            result = run([out])
            actual = list(map(int, result.stdout.split()))
            assert actual == expected, (lane, next(((i, x, y) for i, (x, y) in enumerate(zip(actual, expected)) if x != y), ("length", len(actual), len(expected))))
            lanes[lane] = dict(answers=len(actual), stdout_sha256=hashlib.sha256(result.stdout).hexdigest(), image_bytes=out.stat().st_size)
    report = dict(passed=True, lanes=lanes, source_sha256=hashlib.sha256(core.encode()).hexdigest(),
                  compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),
                  guard="source ends exactly at PROT_NONE, including empty spans", avx="feature off and host-supported feature on")
    if a.output:
        a.output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"{len(expected)} exact answers in both source and redirected scanner lanes")

if __name__ == "__main__":
    main()
