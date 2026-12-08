#!/usr/bin/env python3
"""Independent row/state byte oracles for dense source/native optimizer passes."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import resource
import struct
import tempfile
from compiler_rows import run, support
from compact_emitters import instruction_bytes
from keyword_ids import function

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / "tools/fast/native_core.sov"
CC = ROOT / "compilers/linux/compiler"
MASK = (1 << 64) - 1
SIZE = 131072
ROW = 4096
TMP = 8192
ARG = 14000
PREV = 14512
USED = 15360
COUNTS = 15872
HOT = 7200
TYPES = 7000
READ0 = 215022840053766
READ1 = 1729597211399946246
PURE = 283744917021327352
KNOWN = 16384
FACT = 32768
CSE = 65536
DEFS = 288057151161630712
NAMES = ("features", "deadstores", "copies", "dce", "cnst", "cse", "rng_fold")


def qget(b, at):
    return struct.unpack_from("<Q", b, at)[0]


def qput(b, at, value):
    struct.pack_into("<Q", b, at, value & MASK)


def iget(b, at):
    return struct.unpack_from("<I", b, at)[0]


def iput(b, at, value):
    struct.pack_into("<I", b, at, value & 0xffffffff)


def reads(op):
    return 3 if op > 63 else 3 - ((READ0 >> op) & 1) - (((READ1 >> op) & 1) * 2)


def fields(a, row):
    w0, w1 = struct.unpack_from("<QQ", a, ROW + row * 16)
    return w0, w1, w0 & 255, (w0 >> 48) | ((w1 & 255) << 16), (w1 >> 8) & 0xffffff, (w1 >> 32) & 0xffffff


def args(a, desc):
    p, count = (desc - 1) >> 4, (desc - 1) & 15
    if count == 15:
        count = iget(a, COUNTS + p * 4)
    for _ in range(count):
        yield p, iget(a, ARG + p * 4) + 1
        p = iget(a, PREV + p * 4) - 1


def fold(op, x, y):
    if op in (3, 5): return int(x != y)
    if op in (4, 6): return int(x == y)
    if op == 7: return int(x <= y)
    if op == 8: return int(x >= y)
    if op == 9: return int(x < y)
    if op == 10: return int(x > y)
    if op == 11: return x | y
    if op == 12: return x ^ y
    if op == 13: return x & y
    if op == 14: return ((x << y) & MASK) if y <= 63 else -1
    if op in (15, 21): return (x >> y) if y <= 63 else -1
    if op in (16, 22): return (x + y) & MASK
    if op in (17, 23): return (x - y) & MASK
    if op in (18, 24): return (x * y) & MASK
    if op == 19: return x // y if y else -1
    if op == 20: return x % y if y else -1
    return -1


def reference(kind, a, f, n, top, locals, iv, state):
    if kind == "rng_fold":
        maximum = (1 << 60) - 1
        changed = 0
        def signed(value):
            return value - (1 << 64) if value >> 63 else value
        def bound(value):
            return signed(qget(a, TMP + value * 8)) - 1 if 0 < value <= top else -1
        def immediate(value):
            return signed(qget(a, KNOWN + value * 8)) if 0 < value <= top else -1
        for row in range(f, n):
            w0, w1, op, d, u0, u1 = fields(a, row)
            upper = immediate(d) if op == 31 else bound(u0) if op == 36 else 1 if 3 <= op <= 10 else -1
            # Read both bounds unconditionally in this independent model.
            # The optimized pass must retain these complete state semantics.
            left, right = bound(u0), bound(u1)
            if op == 13 and immediate(u1) >= 0:
                upper = immediate(u1)
            if left >= 0 and right >= 0:
                if op in (16, 22) and left <= maximum - right:
                    upper = left + right
                if op in (18, 24):
                    if right == 0:
                        upper = 0
                    elif left <= maximum // right:
                        upper = left * right
                if op in (19, 20) and immediate(u1) > 0:
                    upper = left // immediate(u1) if op == 19 else min(left, immediate(u1) - 1)
            if op in (19, 20) and 0 <= left <= 2147483647 and immediate(u1) > 0:
                qput(a, ROW + row * 16, w0 | (128 << 16))
            if upper >= 0:
                if 0 < d <= top and upper <= maximum:
                    qput(a, TMP + d * 8, upper + 1)
                if op in (16, 18):
                    flags = (w0 >> 16) & 255
                    qput(a, ROW + row * 16, w0 - op - ((flags & 64) << 16) +
                         (0 if flags & 8 else 8 << 16) + (22 if op == 16 else 24))
                    changed += 1
        return changed, 0 if changed else iv
    if kind == "cnst":
        gen = state[0] + 1
        slots = not any(fields(a, row)[2] == 34 for row in range(f, n))
        for row in range(f, n):
            w0, w1, op, d, u0, u1 = fields(a, row)
            fl = (w0 >> 16) & 255
            kn = MASK
            if op in (1, 39, 40, 41, 42, 43): gen += 1
            if op == 36 and 0 < u0 <= top:
                kn = qget(a, KNOWN + u0 * 8)
            if slots:
                if op == 26 and 0 < d <= 4096:
                    qput(a, FACT + d * 16, gen)
                    qput(a, FACT + d * 16 + 8, qget(a, KNOWN + u0 * 8) if 0 < u0 <= top else MASK)
                if op == 27 and 0 < u0 <= 4096 and qget(a, FACT + u0 * 16) == gen:
                    kn = qget(a, FACT + u0 * 16 + 8)
            if kn < 1 << 63 and op in (36, 27):
                iv = 0
                qput(a, ROW + row * 16, w0 - op + 31)
                qput(a, ROW + row * 16 + 8, ((kn + 1) * 256) + (w1 & 255))
            if op == 31 and fl == 0:
                kn = u0 - 1
            if 3 <= op <= 24 and 0 < u0 <= top and 0 < u1 <= top:
                x, y = qget(a, KNOWN + u0 * 8), qget(a, KNOWN + u1 * 8)
                if x < 1 << 63 and y < 1 << 63:
                    result = fold(op, x, y)
                    if 0 <= result < 16777214:
                        iv = 0
                        qput(a, ROW + row * 16, w0 - op - fl * 65536 + 31)
                        qput(a, ROW + row * 16 + 8, ((result + 1) * 256) + (w1 & 255))
                        kn = result
            if 0 < d <= top and op < 64 and (DEFS >> op) & 1:
                qput(a, KNOWN + d * 8, kn)
        state[0] = gen
        return 0, iv
    if kind == "cse":
        if n <= f: return 0, iv
        # A new invocation invalidates the previous task's numbering table.
        # Local stores advance local generations while an immutable global
        # load retains its own generation until a global-effect barrier.
        gen = state[1] + 1
        global_gen = gen
        for row in range(f, n):
            w0, w1, op, d, u0, u1 = fields(a, row)
            tw, fl = (w0 >> 8) & 255, (w0 >> 16) & 255
            if op < 64 and (1729540055451566086 >> op) & 1:
                gen += 1
                if op not in (26, 30):
                    global_gen = gen
            elif op < 64 and (166199288 >> op) & 1 and 0 < d <= top and u0 > 0:
                value_gen = global_gen if op == 29 else gen
                h = (op + tw * 7 + fl * 13 + u0 * 3 + u1 * 5) & 4095
                hit, vacant = -1, -1
                for offset in range(4):
                    at = (h + offset) & 4095
                    entry = qget(a, CSE + at * 8)
                    if entry >> 32 == value_gen:
                        other = entry & 0xffffffff
                        if other < n:
                            ow0, ow1, oo, od, oa, ob = fields(a, other)
                            if (oo, (ow0 >> 8) & 255, (ow0 >> 16) & 255, oa, ob) == (op, tw, fl, u0, u1):
                                hit = other
                                break
                    elif vacant < 0:
                        vacant = at
                if hit >= 0:
                    iv = 0
                    hd = fields(a, hit)[3]
                    qput(a, ROW + row * 16, (w0 & ~0xff00ff) | 36)
                    qput(a, ROW + row * 16 + 8, (d >> 16) | (hd << 8))
                elif vacant >= 0:
                    qput(a, CSE + vacant * 8, (value_gen << 32) | (row & 0xffffffff))
        state[1] = gen
        return 0, iv
    if kind == "features":
        bits, label = 0, -1
        for row in range(f, n):
            w0, w1, op, d, u0, u1 = fields(a, row)
            bits |= 1 << (op & 63)
            if ((w0 >> 8) & 255) == 83 or 48 <= op <= 57:
                bits |= 1
            if op in (46, 47) and ((w0 >> 16) & 64):
                bits |= 1 << 62
            if op == 1:
                label = max(label, u0)
            if op in (39, 40) and u0 <= label:
                bits |= 1 << 61
        return bits, iv
    if kind == "deadstores":
        a[HOT:HOT + locals] = bytes(locals)
        for row in range(f, n):
            w0, w1, op, d, u0, u1 = fields(a, row)
            if op == 34:
                return n, iv
            if op == 27 and 0 <= u0 - 1 < locals:
                a[HOT + u0 - 1] = 1
        out = f
        for row in range(f, n):
            w0, w1, op, d, u0, u1 = fields(a, row)
            if op == 26 and 0 <= d - 1 < locals and not (a[TYPES + d - 1] & 8) and not a[HOT + d - 1]:
                continue
            if row != out:
                a[ROW + out * 16:ROW + (out + 1) * 16] = a[ROW + row * 16:ROW + (row + 1) * 16]
            out += 1
        return out, 0 if out != n else iv
    if kind == "copies":
        a[TMP:TMP + (top + 1) * 4] = bytes((top + 1) * 4)
        changed = 0
        def canonical(v):
            return (iget(a, TMP + v * 4) or v) if 0 < v <= top else v
        for row in range(f, n):
            w0, w1, op, d, u0, u1 = fields(a, row)
            rm = reads(op) if 3 <= op <= 40 or 48 <= op <= 57 else 1 if op in (59, 60) else 0
            if rm & 1:
                v = canonical(u0)
                if v != u0:
                    w1 = (w1 - (u0 << 8) + (v << 8)) & MASK
                    u0 = v
                    changed += 1
            if rm & 2:
                v = canonical(u1)
                if v != u1:
                    w1 = (w1 - (u1 << 32) + (v << 32)) & MASK
                    changed += 1
            qput(a, ROW + row * 16 + 8, w1)
            if op == 36 and 0 < d <= top:
                iput(a, TMP + d * 4, u0)
            if op in (41, 46, 47):
                for p, v in args(a, u1):
                    rep = canonical(v)
                    if rep != v:
                        iput(a, ARG + p * 4, rep - 1)
                        changed += 1
        return changed, 0 if changed else iv
    assert kind == "dce"
    if n <= f:
        return n, iv
    a[USED:USED + (top // 8 + 1) * 8] = bytes((top // 8 + 1) * 8)
    first = n
    for row in range(n - 1, f - 1, -1):
        w0, w1, op, d, u0, u1 = fields(a, row)
        if 0 < d <= top and not a[USED + d] and op < 64 and ((PURE >> op) & 1):
            a[ROW + row * 16] = 0
            first = row
            continue
        rm = reads(op)
        for v, enabled in ((u0, rm & 1), (u1, rm & 2)):
            if enabled and 0 < v <= top:
                a[USED + v] = 1
        if op in (41, 46, 47):
            for _, v in args(a, u1):
                if 0 < v <= top:
                    a[USED + v] = 1
    if first == n:
        return n, iv
    out = first
    for row in range(first + 1, n):
        if a[ROW + row * 16]:
            a[ROW + out * 16:ROW + (out + 1) * 16] = a[ROW + row * 16:ROW + (row + 1) * 16]
            out += 1
    return out, 0


def fixture(core):
    rng = random.Random(0x505A55)
    records, expected = bytearray(), bytearray()
    counts = {}
    for k, kind in enumerate(NAMES):
        case_count = 256 if kind == "rng_fold" else 80
        for case in range(case_count):
            a = bytearray([0xA5]) * SIZE
            f = rng.randrange(1, 7)
            count = rng.choice((0, 1, 2, 15, 31, 64, 96))
            n = f + count
            top = rng.choice((0, 1, 7, 31, 63, 127, 256))
            locals = rng.choice((0, 1, 4, 15, 63, 128))
            iv = rng.randrange(1, 9)
            state = [case, (1 << 32) + case - 40]
            for value in range(320):
                qput(a, KNOWN + value * 8, rng.choice((MASK, 0, 1, 2, 3, 31, 63, 64, 127, 16777213)))
            if kind == "rng_fold":
                bounds = (-2, -1, 0, 1, 2, 3, 2147483647, 2147483648,
                          (1 << 59) - 1, (1 << 60) - 2, (1 << 60) - 1, 1 << 60)
                for value in range(320):
                    qput(a, TMP + value * 8, rng.choice(bounds) + 1)
                    qput(a, KNOWN + value * 8, rng.choice(bounds))
                # Preserve facts that a loop proof can seed before this pass.
                for value, upper in enumerate(bounds, 1):
                    qput(a, TMP + value * 8, upper + 1)
                    qput(a, KNOWN + value * 8, upper)
            for i in range(128):
                a[TYPES + i] = rng.randrange(16)
                iput(a, ARG + i * 4, rng.randrange(top + 32))
                iput(a, PREV + i * 4, max(i, 1))
            for row in range(f, n):
                op = rng.choice((rng.randrange(256), 1, 26, 27, 36, 36, 41, 46, 47, 59, 31))
                if kind == "deadstores" and case % 4:
                    op = rng.choice((26, 26, 27, rng.randrange(32)))
                d = rng.randrange(top + 32)
                if op in (26, 30):
                    d = rng.randrange(locals + 8)
                u0 = rng.randrange(top + 32)
                u1 = rng.randrange(top + 32)
                if op in (41, 46, 47):
                    head, c = rng.randrange(32, 100), rng.randrange(33)
                    iput(a, COUNTS + head * 4, c)
                    u1 = (head * 16 + min(c, 15)) + 1
                if op == 27:
                    u0 = rng.randrange(locals + 8)
                tw, fl, block = rng.randrange(256), rng.randrange(256), rng.randrange(1, 100)
                if kind in ("cnst", "cse"):
                    op = rng.randrange(3, 25) if row % 3 else rng.choice((1, 26, 27, 31, 34, 36, 39, 40, 42, 43, 48, 60))
                    if op in (26, 27):
                        d, u0 = rng.randrange(locals + 8), rng.randrange(locals + 8)
                    if op == 31: fl = 0
                if kind == "rng_fold":
                    op = case if row == f else rng.choice((rng.randrange(256), 3, 10, 13, 16, 18, 19, 20, 22, 24, 31, 36))
                    if top >= 31 and row < f + 12:
                        u0, u1 = (row - f) % 12 + 1, (row - f + case) % 12 + 1
                w0 = op | (tw << 8) | (fl << 16) | (block << 24) | ((d & 65535) << 48)
                w1 = (d >> 16) | (u0 << 8) | (u1 << 32) | (rng.randrange(256) << 56)
                qput(a, ROW + row * 16, w0)
                qput(a, ROW + row * 16 + 8, w1)
            if count >= 4 and top >= 7:
                # A guaranteed flattened chain and consumers, independent of RNG.
                for offset, op, d, u0, u1 in ((0, 36, 2, 1, 0), (1, 36, 3, 2, 0), (2, 22, 4, 3, 2), (3, 59, 0, 4, 0)):
                    qput(a, ROW + (f + offset) * 16, op | 65 << 8 | d << 48)
                    qput(a, ROW + (f + offset) * 16 + 8, u0 << 8 | u1 << 32)
            header = struct.pack("<8Q", k, iv, f, n, top, locals, *state)
            records += header + a
            result, final_iv = reference(kind, a, f, n, top, locals, iv, state)
            expected += struct.pack("<8Q", result & MASK, final_iv, f, n, top, locals, *state) + a
        counts[kind] = case_count
    globals = """arena: 0
ir_base: 0
ir_vn: 0
IR_VMAX: 256
lir_iv_ok: 0
IPS_TMP: 8192
IR_ARG_AT: 14000
IR_ARG_PV: 14512
p3_argcounts: 0
loc_n: 0
loc_t: 0
IR_LHOT_AT: 7200
IR_VUSE_AT: 15360
TW_F64: 83
F_CHK: 64
F_WRAP: 8
F_U31: 128
IR_KNOWN_AT: 16384
IPS_FACT: 32768
lir_cnst_gen: 0
IR_CSE_AT: 65536
lir_cse_gen: 0
ir_n: 0
"""
    deps = ("p3_argc", "lir_x_defs", "lir_x_pure", "lir_x_reads", "lir_x_copyval", "lcn_known", "lir_x_cnst2", "lir_x_cse_bar", "lir_x_cse_pure", "lir_x_cse_h", "lir_x_cse_same", "lir_x_rng_get", "lir_x_rng_put", "lir_x_imv")
    import re
    globals += "".join(line + "\n" for line in re.findall(r"^IROP_[A-Z0-9_]+: [0-9]+$", core, re.M))
    src = support(core) + globals + "".join(function(core, n) for n in deps)
    src += "".join(function(core, "lir_x_" + n) for n in NAMES)
    src += f"""main:
  dummy: oracle_init()
  IROP_CONST_I: 31
  IROP_MOV: 36
  F_CHK: 64
  F_WRAP: 8
  F_U31: 128
  records: _sov_alloc({len(records)})
  got: 0
  as long as got < {len(records)}
    part: syscall(0,0,records + got,{len(records)} - got,0,0,0)
    if part <= 0
      return 4
    got: got + part
  at: 0
  as long as at < {len(records)}
    rec: records + at
    arena: rec + 64
    ir_base: arena + {ROW}
    p3_argcounts: arena + {COUNTS}
    loc_t: arena + {TYPES}
    ir_vn: peek_i64(rec,32) - 1
    IR_VMAX: peek_i64(rec,32)
    loc_n: peek_i64(rec,40)
    lir_iv_ok: peek_i64(rec,8)
    first: peek_i64(rec,16)
    end: peek_i64(rec,24)
    ir_n: end
    lir_cnst_gen: peek_i64(rec,48)
    lir_cse_gen: peek_i64(rec,56)
    kind: peek_i64(rec,0)
    result: 0
"""
    for i, name in enumerate(NAMES):
        src += f"    if kind is {i}\n      result: lir_x_{name}(first,end)\n"
    src += f"""    poke_i64(rec,0,result)
    poke_i64(rec,8,lir_iv_ok)
    poke_i64(rec,48,lir_cnst_gen)
    poke_i64(rec,56,lir_cse_gen)
    sent: 0
    as long as sent < {SIZE + 64}
      part: syscall(1,1,rec + sent,{SIZE + 64} - sent,0,0,0)
      if part <= 0
        return 5
      sent: sent + part
    at: at + {SIZE + 64}
  return 0
"""
    return src, records, expected, counts


def signature(core, name):
    if name == "rng_fold":
        from compiler_descriptor import signature as descriptor_signature
        return descriptor_signature(core, "lir_x_rng_fold")
    import re
    data = instruction_bytes(function(core, "emit_compiler_" + name))
    sites = [m.start() for m in re.finditer(b"[\x00-\xff]{3}\x7f", data)
             if 0x7f060000 <= int.from_bytes(m.group(), "little") <= 0x7f06ffff]
    return max((data[a:b] for a, b in zip([0] + [i + 4 for i in sites], sites + [len(data)])), key=len)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path)
    ap.add_argument("--compiler", type=Path, default=CC)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    core = CORE.read_text()
    source, records, expected, counts = fixture(core)
    lanes = {}
    with tempfile.TemporaryDirectory(prefix="sov-compiler-passes-") as td:
        t = Path(td)
        for lane in ("source", "native"):
            src, image = t / "probe.sov", t / "probe"
            src.write_text(source if lane == "native" else source.replace("compile_src", "probe_compile"))
            run([a.compiler, src, "-o", image, "--unsafe", "--allow-fs"])
            for name in NAMES:
                assert (signature(core, name) in image.read_bytes()) == (lane == "native"), (name, "replacement")
            actual = run([image], records).stdout
            assert actual == expected, (lane, "byte/state mismatch", next(((i, x, y) for i, (x, y) in enumerate(zip(actual, expected)) if x != y), ("length", len(actual), len(expected))))
            lanes[lane] = dict(bytes_checked=len(actual), output_sha256=hashlib.sha256(actual).hexdigest())
        # Changing an authored pass must retain the changed implementation,
        # even when marker names and every global redirection cell remain.
        original = function(source, "lir_x_features")
        changed = original.split("\n", 1)[0] + "\n  return 17\n"
        mutant = source.replace(original, changed, 1)
        src, image = t / "edited-pass.sov", t / "edited-pass"
        src.write_text(mutant)
        run([a.compiler, src, "-o", image, "--unsafe", "--allow-fs"])
        assert signature(core, "features") not in image.read_bytes(), "edited pass was replaced"
        changed_expected = bytearray(expected)
        for case in range(counts["features"]):
            qput(changed_expected, case * (SIZE + 64), 17)
        actual = run([image], records).stdout
        assert actual == changed_expected, "authored pass edit was ignored"
        lanes["edited-pass"] = dict(bytes_checked=len(actual),
            output_sha256=hashlib.sha256(actual).hexdigest(), fallback_preserves_return=17)
        original_helper = function(source, "p3_argc")
        changed_helper = original_helper.split("\n", 1)[0] + "\n  return 0\n"
        helper_probe = source.replace(original_helper, changed_helper, 1)
        helper_expected = None
        for helper_lane in ("source", "native"):
            src, image = t / "edited-helper.sov", t / "edited-helper"
            src.write_text(helper_probe if helper_lane == "native" else helper_probe.replace("compile_src", "probe_compile"))
            run([a.compiler, src, "-o", image, "--unsafe", "--allow-fs"])
            for name in ("copies", "dce"):
                assert signature(core, name) not in image.read_bytes(), (helper_lane, name, "edited helper was ignored")
            helper_actual = run([image], records).stdout
            if helper_lane == "source":
                helper_expected = helper_actual
            else:
                assert helper_actual == helper_expected, ("inlined helper edit did not deoptimize", next(((i, x, y) for i, (x, y) in enumerate(zip(helper_actual, helper_expected)) if x != y), ("length", len(helper_actual), len(helper_expected))))
        lanes["edited-helper"] = dict(bytes_checked=len(helper_actual),
            output_sha256=hashlib.sha256(helper_actual).hexdigest(),
            source_native_equal=True, replacements_declined=["copies", "dce"])
        from compiler_bce_state import verify as verify_bce
        bce = verify_bce(core, a.compiler, t)
        from compiler_branches_state import verify as verify_branches
        branches = verify_branches(core, a.compiler, t)
    result = dict(passed=True, cases=counts, lanes=lanes, bce_driver=bce,
                  branches=branches,
                  compiler_sha256=hashlib.sha256(a.compiler.read_bytes()).hexdigest(),
                  source_sha256=hashlib.sha256(core.encode()).hexdigest())
    if a.output:
        a.output.write_text(json.dumps(result, indent=2) + "\n")
    print(sum(counts.values()), "dense pass cases per source/native lane; exact rows, full scratch and sentinels")


if __name__ == "__main__":
    main()
