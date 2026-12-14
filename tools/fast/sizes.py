#!/usr/bin/env python3
"""Binary size, image layout and front-end throughput (batch B: N36, P4.1, P4.2, §4A).

Every row is measured afresh. Size, layout and translation targets are hard
acceptance conditions: an unmet target returns nonzero, including on CI. There
is one production optimization mode; no noopt control is used for acceptance.

Targets from the master plan:
  hello               <= 4.3 KB        (W^X, PIE, NX preserved)
  hello layout         2 PT_LOADs     (RX + sealed data, RELRO)
  use string          <= 2 KB          (needs a runtime-free library)
  use f64            <= 1.5 KB         (needs a runtime-free library)
  self-compile time   observed for the complete source and throughput calculation
  hello compile       diagnostic timing; complete output required
  front end           >= 50 MB/s       (decimal source MB)

The normal hello retains exactly two PT_LOADs: immutable headers/code/literals
in RX and a separate canary page, seeded then sealed read-only. PT_GNU_RELRO
records that page. An attempted write must fault. Mutable runtime globals
retain a separate RW load; no page may have writable/executable aliases.

The module rows intentionally do not call anything from their imports.  They
pin true `use` DCE: dead module tasks and their runtime edges must disappear.
A separate live string program pins the two-load runtime layout below.
"""
import argparse
import hashlib
import json
import os
import resource
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / 'compilers' / 'linux' / 'compiler'
BACKEND = CC
CORE = ROOT / 'tools' / 'fast' / 'native_core.sov'

# tools/fast/native_core.sov: DAT_AT.  The bytes before it in the first load are
# the ELF header, the program headers and the two notes.
HDR = 640

STRING_PROG = """use string
main:
    return 0
"""
F64_PROG = """use f64
main:
    return 0
"""
RUNTIME_PROG = """use string
main:
    s: str_cut('hello world', 0, 5)
    print s
"""
FLOOR_PROG = """main:
    return 0
"""


def build(tmp, name, src):
    p = tmp / f'{name}.sov'
    p.write_text(src)
    out = tmp / name
    r = subprocess.run(['timeout', '-k', '2s', '15s', str(CC), str(p), '-o', str(out), '--unsafe'], capture_output=True, timeout=18)
    if r.returncode != 0:
        raise SystemExit(f'{name}: compile failed: {(r.stderr or r.stdout).decode()[:160]}')
    return out



def kb(n):
    return n / 1024.0


def elf_loads(b):
    """(offset, vaddr, filesz, flags) for every PT_LOAD, in header order."""
    phoff = struct.unpack_from('<Q', b, 32)[0]
    phentsize, phnum = struct.unpack_from('<HH', b, 54)
    loads = []
    for i in range(phnum):
        off = phoff + i * phentsize
        typ, flags = struct.unpack_from('<II', b, off)
        f_off, va, _pa, fsz = struct.unpack_from('<QQQQ', b, off + 8)
        if typ == 1:
            loads.append((f_off, va, fsz, flags))
    return loads


def case_sizes(tmp):
    """Binary sizes for the three reference programs plus the runtime floor."""
    hello = build(tmp, 'hello', (ROOT / 'tests' / 'hello.sov').read_text())
    string = build(tmp, 's_string', STRING_PROG)
    f64 = build(tmp, 's_f64', F64_PROG)
    floor = build(tmp, 's_floor', FLOOR_PROG)
    rows = [('hello', hello, 4.3, 4.3), ('unused use string', string, 2.0, 2.0),
            ('unused use f64', f64, 1.5, 1.5),
            ('floor (main: return 0)', floor, 4.0, 4.0)]
    bad = []
    parts = []
    met = 0
    for name, path, target, ceiling in rows:
        n = path.stat().st_size
        ok = n <= ceiling * 1024
        if n <= target * 1024:
            met += 1
            parts.append(f'{name} {kb(n):.1f} KB / {target} KB target met')
        else:
            parts.append(f'{name} {kb(n):.1f} KB / {target} KB')
        if not ok:
            bad.append(f'{name} {kb(n):.1f} KB past the {ceiling} KB ceiling')
    if bad:
        return '; '.join(bad)
    return 'pass (' + ', '.join(parts) + ')'


def case_layout(tmp):
    """Two-load hello with enforced sealing, plus working mutable runtime data."""
    hello = build(tmp, 'hello', (ROOT / 'tests/hello.sov').read_text())
    b = hello.read_bytes()
    loads = elf_loads(b)
    if struct.unpack_from('<H', b, 16)[0] != 3:
        return 'hello is not PIE (ET_DYN)'
    if len(loads) != 2:
        return f'{len(loads)} PT_LOADs in hello, want exactly 2'
    rx = [l for l in loads if l[3] == 5]
    rw = [l for l in loads if l[3] == 6]
    if len(rx) != 1 or len(rw) != 1 or rx[0][:2] != (0, 0):
        return 'hello must have an RX first load and a separate RW initialization load'
    if rw[0][0] % 4096 or rw[0][1] % 4096:
        return 'hello data load is not page aligned'
    if (rx[0][1] + rx[0][2] + 4095) // 4096 > rw[0][1] // 4096:
        return 'hello RX and RW pages alias'
    phoff = struct.unpack_from('<Q', b, 32)[0]
    ent, count = struct.unpack_from('<HH', b, 54)
    ph = [struct.unpack_from('<IIQQQQQQ', b, phoff+i*ent) for i in range(count)]
    if not any(p[0] == 0x6474e551 and p[1] == 6 for p in ph):
        return 'RW nonexecutable GNU_STACK missing'
    if not any(p[0] == 0x6474e552 and p[1] == 4 and p[3] == rw[0][1]
               and p[6] >= rw[0][2] for p in ph):
        return 'canary-page GNU_RELRO missing'
    # Change a normal canary load into a store to the same address. A sealed
    # page faults with SIGSEGV before the ordinary canary checker could trap.
    sites = []
    for pos in range(HDR, rx[0][2] - 7):
        if b[pos:pos+3] == bytes.fromhex('488b05'):
            target = pos + 7 + struct.unpack_from('<i', b, pos+3)[0]
            if rw[0][1] <= target < rw[0][1]+rw[0][2]:
                sites.append(pos)
    if len(sites) != 1:
        return f'expected one canary load for sealing probe, got {len(sites)}'
    bad = bytearray(b)
    bad[sites[0]+1] = 0x89
    probe = tmp / 'hello-sealed-store'
    probe.write_bytes(bad)
    probe.chmod(0o700)
    r = subprocess.run([probe], capture_output=True, timeout=5)
    if r.returncode != -11:
        return f'write to the sealed canary page did not SIGSEGV: {r.returncode}'
    r = subprocess.run([hello], capture_output=True, timeout=5)
    if (r.returncode,r.stdout,r.stderr) != (0,b'Hello from Sovren! Fully self-hosted!\n30\nz is big\nloop\nloop\nloop\n',b''):
        return f'normal hello failed: {r.returncode}'
    rt = build(tmp, 's_runtime', RUNTIME_PROG)
    rloads = elf_loads(rt.read_bytes())
    if len(rloads) != 2 or sorted(l[3] for l in rloads) != [5, 6]:
        return 'runtime image is not separate RX and RW loads'
    pages = {}
    for off, va, size, flags in rloads:
        if off % 4096 != va % 4096:
            return 'runtime segment file/virtual alignment mismatch'
        for page in range(va // 4096, (va+size+4095) // 4096):
            pages[page] = pages.get(page, 0) | flags
    if any(flags & 3 == 3 for flags in pages.values()):
        return 'runtime writable/executable page alias'
    r = subprocess.run([rt], capture_output=True, timeout=5)
    if r.returncode != 0 or r.stdout != b'hello\n':
        return f'runtime data/relocations failed: {r.returncode}, {r.stdout!r}'
    return (f'pass hello: exactly 2 PT_LOADs, {len(b)} B, PIE/W^X/NX; '
            'GNU_RELRO canary page sealed against writes; mutable runtime executes')


SPEED_REPORT = {}
THROUGHPUT_TARGET_MBPS = 50.0


def case_speed(tmp):
    """Hard production targets, measured without timing the watchdog wrapper."""
    rows = {}
    for name, source, flags in (
            ('hello', ROOT / 'tests/hello.sov', []),
            ('self', CORE, ['--unsafe', '--allow-fs'])):
        out = tmp / ('perf-' + name)
        command = [str(CC), str(source), '-o', str(out), *flags]
        probe = subprocess.run(
            ['timeout', '-k', '2s', '15s', sys.executable,
             str(ROOT / 'tools/fast/translation_measure.py'), '--', *command],
            cwd=ROOT, capture_output=True, timeout=18)
        if probe.returncode:
            return f'{name} probe failed ({probe.returncode}): {probe.stderr.decode(errors="replace")[-200:]}'
        rows[name] = json.loads(probe.stdout)
        if not out.is_file():
            return f'{name} probe produced no image'
        rows[name]['output_sha256'] = hashlib.sha256(out.read_bytes()).hexdigest()
        rows[name]['output_bytes'] = out.stat().st_size
        rows[name]['source_bytes'] = source.stat().st_size
        rows[name]['source_sha256'] = hashlib.sha256(source.read_bytes()).hexdigest()
        if name == 'hello':
            witness = subprocess.run([out], capture_output=True, timeout=5)
            if (witness.returncode, witness.stdout, witness.stderr) != (0, b'Hello from Sovren! Fully self-hosted!\n30\nz is big\nloop\nloop\nloop\n', b''):
                return 'wrong complete hello output'
        if name == 'self':
            # Verify all complete standalone compiler bytes. The identity
            # Flat-ELF transform also checks the immutable layout contract.
            from pack_compiler import unpack, pack
            if out.read_bytes() != unpack(BACKEND):
                return 'production self output differs from the shipped raw payload'
            packed = tmp / 'perf-self-packed'
            start = __import__('time').perf_counter_ns()
            receipt = pack(out.read_bytes(), packed)
            packaging_ms = (__import__('time').perf_counter_ns() - start) / 1e6
            if packed.read_bytes() != BACKEND.read_bytes():
                return 'production deterministic envelope differs from the shipped compiler'
            rows[name]['packaging_ms'] = packaging_ms
            rows[name]['packaged_bytes'] = receipt['bytes']
            rows[name]['packaged_sha256'] = receipt['sha256']
            rows[name]['complete_build_ms'] = rows[name]['median_ms'] + packaging_ms
    self_ms, hello_ms = rows['self']['median_ms'], rows['hello']['median_ms']
    mbps = CORE.stat().st_size / 1000000.0 / (self_ms / 1000.0)
    conditions = dict(source_MBps=mbps >= THROUGHPUT_TARGET_MBPS)
    SPEED_REPORT.update(rows=rows, targets=dict(source_MBps=THROUGHPUT_TARGET_MBPS),
                        source_MBps=mbps, conditions=conditions,
                        passed=all(conditions.values()))
    tag = 'pass' if SPEED_REPORT['passed'] else 'FAIL'
    failed = ', '.join(k for k, ok in conditions.items() if not ok)
    return (f'{tag} self {self_ms:.3f} ms (observed); '
            f'hello {hello_ms:.3f} ms (diagnostic); '
            f'{mbps:.2f} MB/s >= {THROUGHPUT_TARGET_MBPS:.0f} MB/s'
            + (f'; unmet: {failed}' if failed else ''))


CASES = [
    ('N36/P4.1 image sizes', case_sizes),
    ('P4.2 image layout', case_layout),
    ('P4.2/§4A front end', case_speed),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output', type=Path, help='optional fresh JSON evidence')
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    if not CC.is_file():
        print(f'no compiler at {CC}', file=sys.stderr)
        return 2
    tmp = Path(tempfile.mkdtemp(prefix='sov-sizes-'))
    bad = 0
    results = []
    try:
        for name, fn in CASES:
            try:
                res = fn(tmp)
            except (SystemExit, subprocess.TimeoutExpired, json.JSONDecodeError) as e:
                res = str(e)
            ok = res.startswith('pass')
            results.append(dict(name=name, passed=ok, result=res))
            print(f'{"ok  " if ok else "FAIL"} {name:<24} {res}')
            bad += 0 if ok else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if a.output:
        a.output.write_text(json.dumps(dict(compiler_sha256=hashlib.sha256(CC.read_bytes()).hexdigest(), cases=results, speed=SPEED_REPORT, passed=bad == 0), indent=2) + '\n')
    print(f'\n{len(CASES) - bad}/{len(CASES)} size/layout/speed cases passed')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
