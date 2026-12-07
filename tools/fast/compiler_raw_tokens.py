#!/usr/bin/env python3
"""Raw-safety token boundaries, guarded EOF, direct effects and call closure."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import struct
import subprocess
import tempfile
from compiler_descriptor import main_variant, signature
from source_dependencies import stage_relative_includes

ROOT = Path(__file__).resolve().parents[2]


def cases():
    rows = []
    wordbytes = set(b'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.')
    for token in (b'unsafe', b'addr_of', b'wipe'):
        for byte in range(256):
            # A following identifier byte extends the token; every other byte
            # terminates it, including NUL and bytes outside ASCII.
            rows.append((b'probe:\n  ' + token + bytes([byte]), int(byte not in wordbytes)))
            if byte not in (10, 13, 34, 35, 39):
                rows.append((b'probe:\n  ' + bytes([byte]) + token,
                             int(byte not in wordbytes)))
        for length in range(len(token)):
            rows.append((b'probe:\n  ' + token[:length], 0))
        for width in range(33):
            rows.append((b'probe:\n  ' + b' ' * width + token, 1))
    for typ in (b'text', b'ptr'):
        rows += [(b'probe:\n  x as ' + typ, 1),
                 (b'probe:\n  x as ' + typ + b'_suffix', 0),
                 (b'probe:\n  x as.' + typ, 0)]
    rows += [
        (b'probe:\n  print "unsafe addr_of wipe as text syscall()"', 0),
        (b"probe:\n  print 'unsafe addr_of wipe as ptr syscall()'", 0),
        (b'probe:\n  # unsafe addr_of wipe as text syscall()', 0),
        (b'probe:\n  print "escaped \\" unsafe"', 0),
        (b'probe:\n  wrap_add(1,2)', 0),
        (b'probe:\n  syscall(1,2,3,4,5,6,7)', 1),
        (b'probe:\n  leaf()\nleaf:\n  wipe 0', 1),
        (b'probe:\n  middle()\nmiddle:\n  leaf()\nleaf:\n  unsafe', 1),
        (b'probe:\n  middle()\nmiddle:\n  probe()\n  leaf()\nleaf:\n  addr_of(x)', 1),
        (b'probe:\n  middle()\nmiddle:\n  probe()', 0),
        (b'probe:\n  return 1\nother:\n  unsafe', 0),
        (b'private probe:\n  wipe 0', 1),
        (b'pub probe:\n  unsafe:\n    return 42', 1),
        (b'async probe:\n  unsafe:\n    return 42', 1),
        (b'pub async probe:\n  unsafe:\n    return 42', 1),
        (b'private async probe:\n  wipe 0', 1),
        (b'pub probe:\n  return 42', 0),
    ]
    return rows


def fixture(core, data):
    return main_variant(core, f"""main argc argv:
  if core_init() is not 0
    return 3
  if argc < 0
    compile_src(0)
  build_classes()
  input: _sov_alloc({len(data)})
  got: 0
  as long as got < {len(data)}
    part: syscall(0,0,input + got,{len(data)} - got,0,0,0)
    if part <= 0
      return 4
    got: got + part
  guard: syscall(9,0,8192,3,34,0 - 1,0)
  if syscall(10,guard + 4096,4096,0,0,0,0) is not 0
    return 5
  at: 0
  out: _sov_alloc(16)
  as long as at < {len(data)}
    slen: peek_i32(input,at)
    src: guard + 4095 - slen
    i: 0
    as long as i < slen
      poke_byte(src,i,peek_byte(input,at + 4 + i))
      i: i + 1
    poke_byte(src,slen,0)
    bad: 0
    psc: 0
    cli_unsafe: 0
    cur_mod: 73
    p3_mod_root: 19
    raw_state: 0
    raw_analyze(slen)
    id: raw_node("probe",5)
    poke_i64(out,0,peek_i64(raw_state + id * 24,16))
    poke_i64(out,8,bad + (cur_mod - 73))
    syscall(1,1,out,16,0,0,0)
    syscall(11,raw_state,1835008,0,0,0,0)
    raw_state: 0
    at: at + slen + 4
  return 0
""")


RAW_SAFE = (b'wrap_add', b'wrap_sub', b'wrap_mul', b'_sov_slice_new', b'_sov_slice_len', b'_sov_slice_sub', b'_sov_slice_free', b'_sov_secret_active', b'_sov_secret_last_word', b'_sov_secret_last_byte', b'_sov_secret_wipe_failures')
RAW_BUILTIN = (b'rt_fault_exit', b'peek_byte', b'peek_i64', b'peek_i32', b'peek_ptr', b'poke_byte', b'poke_i64', b'poke_i32', b'cfunc', b'syscall', b'addr_of', b'arena_alloc', b'atomic_add', b'atomic_load', b'atomic_store', b'atomic_swap', b'atomic_cas', b'array_sum', b'array_sum_i64', b'array_sum_f64', b'dot_product', b'dot_product_i64', b'dot_product_f64', b'simd_strlen', b'simd_copy', b'simd_find', b'simd_memmem', b'simd_set', b'simd_eq', b'sw_sha256', b'hw_crc32', b'hw_sha256', b'hw_ecb_enc', b'hw_ecb_dec', b'hw_aesctr', b'hw_chacha20', b'hw_matmul_f64', b'hw_sin_fma')
PRELUDE = tuple(x.encode() for x in ('try','utf8','iter','chan','poll','array','slice','raise','spawn','async','await','struct','closure','print','as','keep','match','mem_set','mem_copy','scoped','secret','str_eq','syscall','str_find','sw_sha256','wipe','write_out'))
WORKER_KEYWORDS = tuple(x.encode() for x in ('if','as','is','or','not','and','long','leave','return'))
SCALAR_CALLS = tuple(x.encode() for x in ('bor','band','bxor','bnot','bshl','bshr','bsar','bswap64','clz','ctz','popcnt','popcount','iabs','wrap_add','wrap_sub','wrap_mul'))



def classifier_cases():
    names = set(RAW_SAFE + RAW_BUILTIN + PRELUDE + WORKER_KEYWORDS + SCALAR_CALLS + (b'_sov_', b'hw_', b'array_sum', b'dot_product', b'simd_', b'ordinary'))
    rows = {b''}
    for name in names:
        rows.update(name[:n] for n in range(len(name) + 1))
        for byte in range(256):
            rows.add(name + bytes([byte]))
            rows.add(bytes([byte]) + name)
        for i in range(len(name)):
            for bit in range(8):
                rows.add(name[:i] + bytes([name[i] ^ (1 << bit)]) + name[i + 1:])
    for prefix in (b'_sov_', b'hw_', b'array_sum', b'dot_product', b'simd_'):
        rows.update(prefix + b'x' * n for n in range(65))
    def answer(row):
        safe = row in RAW_SAFE
        raw = row not in RAW_SAFE and (row in RAW_BUILTIN or row.startswith(b'_sov_'))
        prelude = (row in PRELUDE or row.startswith(b'simd_')
                   or 9 <= len(row) <= 13 and row.startswith(b'array_sum')
                   or 11 <= len(row) <= 15 and row.startswith(b'dot_product')
                   or 6 <= len(row) <= 13 and row.startswith(b'hw_'))
        return safe, raw, prelude, 1 if row in WORKER_KEYWORDS else 2 if row in SCALAR_CALLS else 0
    return [(row, answer(row)) for row in sorted(rows)]


def classifier_fixture(core, data):
    return main_variant(core, f"""main argc argv:
  if core_init() is not 0
    return 3
  if argc < 0
    compile_src(0)
  input: _sov_alloc({len(data)})
  got: 0
  as long as got < {len(data)}
    part: syscall(0,0,input + got,{len(data)} - got,0,0,0)
    if part <= 0
      return 4
    got: got + part
  guard: syscall(9,0,8192,3,34,0 - 1,0)
  if syscall(10,guard + 4096,4096,0,0,0,0) is not 0
    return 5
  out: _sov_alloc(32)
  at: 0
  as long as at < {len(data)}
    size: peek_i32(input,at)
    key: guard + 4096 - size
    i: 0
    as long as i < size
      poke_byte(key,i,peek_byte(input,at + 4 + i))
      i: i + 1
    poke_i64(out,0,raw_safe(key,size))
    poke_i64(out,8,raw_builtin(key,size))
    poke_i64(out,16,p3_prelude_word(key,size))
    poke_i64(out,24,p3_worker_word(key,size))
    syscall(1,1,out,32,0,0,0)
    at: at + size + 4
  return 0
""")


def check_classifiers(core, compiler, directory):
    rows = classifier_cases()
    data = b''.join(struct.pack('<I', len(row)) + row for row, _ in rows)
    expected = b''.join(struct.pack('<4Q', *answer) for _, answer in rows)
    source = classifier_fixture(core, data)
    names = ('raw_safe', 'raw_builtin', 'p3_prelude_word', 'p3_worker_word')
    signatures = [signature(core, name) for name in names]
    lanes = {}
    for lane in ('source', 'native'):
        probe = source
        if lane == 'source':
            for name in names:
                probe = probe.replace(name, 'reference_' + name)
        path, image = directory / 'classifiers.sov', directory / 'classifiers'
        path.write_text(probe)
        stage_relative_includes(ROOT / 'tools/fast/native_core.sov', directory, probe)
        built = subprocess.run([str(compiler.resolve()), str(path), '-o', str(image),
                                '--unsafe', '--allow-fs'], cwd=ROOT, capture_output=True, timeout=30)
        assert built.returncode == 0, (lane, built.returncode, built.stderr[-2000:])
        selected = [sig in image.read_bytes() for sig in signatures]
        assert selected == [lane == 'native'] * 4, (lane, 'classifier selection', selected)
        result = subprocess.run([str(image)], input=data, capture_output=True, timeout=20)
        assert result.returncode == 0, (lane, result.returncode, result.stderr[-1000:])
        actual = result.stdout
        assert actual == expected, (lane, len(actual), len(expected),
            next(((i // 32, rows[i // 32], x, y)
                  for i, (x, y) in enumerate(zip(actual, expected)) if x != y), None))
        lanes[lane] = dict(cases=len(rows), answers_sha256=hashlib.sha256(actual).hexdigest())
    return dict(cases=len(rows), lanes=lanes, bounds='Every key, including empty keys, ends directly at PROT_NONE', mutation='All 256 leading/following bytes, every truncation, every one-bit spelling mutation, prefix-length boundaries')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--compiler', type=Path, default=ROOT / 'compilers/linux/compiler')
    ap.add_argument('--output', type=Path)
    args = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    rows = cases()
    data = b''.join(struct.pack('<I', len(row)) + row for row, _ in rows)
    expected = b''.join(struct.pack('<2Q', answer, 0) for _, answer in rows)
    core = (ROOT / 'tools/fast/native_core.sov').read_text()
    source = fixture(core, data)
    sig = signature(core, 'raw_analyze')
    lanes = {}
    with tempfile.TemporaryDirectory(prefix='sov-raw-tokens-') as td:
        directory = Path(td)
        for lane in ('source', 'native'):
            probe = source.replace('raw_analyze', 'raw_reference_analyze') if lane == 'source' else source
            path, image = directory / 'probe.sov', directory / 'probe'
            path.write_text(probe)
            stage_relative_includes(ROOT / 'tools/fast/native_core.sov', directory, probe)
            built = subprocess.run([str(args.compiler.resolve()), str(path), '-o', str(image),
                                    '--unsafe', '--allow-fs'], cwd=ROOT, capture_output=True, timeout=30)
            assert built.returncode == 0, (lane, built.returncode, built.stderr[-2000:])
            selected = sig in image.read_bytes()
            assert selected == (lane == 'native'), (lane, 'native selection', selected)
            result = subprocess.run([str(image)], input=data, capture_output=True, timeout=20)
            assert result.returncode == 0, (lane, result.returncode, result.stderr[-1000:])
            actual = result.stdout
            assert actual == expected, (lane, len(actual), len(expected),
                next(((i // 16, rows[i // 16], x, y)
                      for i, (x, y) in enumerate(zip(actual, expected)) if x != y), None))
            lanes[lane] = dict(cases=len(rows), native_selected=selected,
                               answers_sha256=hashlib.sha256(actual).hexdigest())
        classifiers = check_classifiers(core, args.compiler, directory)
    report = dict(passed=True, cases=len(rows), lanes=lanes, classifiers=classifiers, all_256_following_bytes=True,
                  direct_and_transitive_effects=True, guarded_eof=True,
                  module_context_restored=True,
                  compiler_sha256=hashlib.sha256(args.compiler.read_bytes()).hexdigest(),
                  source_sha256=hashlib.sha256(core.encode()).hexdigest())
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(len(rows), 'raw-safety cases and', classifiers['cases'], 'exact classifiers in each source/native lane')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
