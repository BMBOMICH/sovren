#!/usr/bin/env python3
"""IR round trip, SSA verifier and verifier liveness (C1: P2.1, P2.3).

Two halves, and the second is what makes the first meaningful.

1. **Equivalence.** IR-1 made the row stream part of every build, so every
   16-byte IR row is validated as the task closes: the operation is one the
   compiler can emit, the CFG block exists, a frame-slot operand is inside the
   task's own frame, a branch names a label of one of this task's blocks, a
   side-table operand was really recorded, and a task that emitted bytes
   produced rows.  `tools/fast/build_check.py` additionally flips SSA_CHECK on,
   so single definition and strict dominance are proved over the same rows.  The
   checked compiler must accept the whole corpus *and* produce byte-identical
   images to the shipped compiler, which proves the substrate is inert:
   recording changes nothing about what is emitted.

2. **Liveness.** A verifier that never runs would also produce identical
   images.  So three mutants are built and each must be *rejected*: one that
   breaks the dominator assertion, one that breaks the IR round-trip check and
   one that breaks the SSA dominance check.  If a mutant still compiles, the
   check it perturbs is dead code and this tool fails.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHIPPED = ROOT / 'compilers' / 'linux' / 'compiler'

PROGRAMS = [
    'tests/hello.sov',
    'tests/exec/lcg.sov',
    'tests/exec/loopsum.sov',
    'tests/exec/fnv.sov',
    'tests/goose/tree.sov',
    'tests/goose/blur.sov',
    'tests/goose/interp.sov',
    'tests/goose/lru.sov',
    'tests/goose/words.sov',
]

# Programs the liveness mutants are compiled against.  A runtime-free image
# (Option B) no longer carries the runtime's own straight-line tasks, so a
# probe whose every task has more than two CFG blocks never reaches ssa_linear;
# lcg.sov is a straight-line loop task that does.
MUTANT_PROBES = ['tests/goose/tree.sov', 'tests/exec/lcg.sov']

# A mutation is (description, old text, new text).  The old text must appear
# exactly once in the core, and the mutant must still *build* - it is the
# verifier that has to fail, not the compiler build.
MUTANTS = [
    ('dominator assertion inverted',
     '        if cfg_dom_walk(p,b) is 0\n          cfg_fail: cfg_fail + 1',
     '        if cfg_dom_walk(p,b) is 1\n          cfg_fail: cfg_fail + 1'),
    ('IR row check forced to fail',
     '    if irr_op < 1\n         ir_fail: ir_fail + 1',
     '    if irr_op < 1\n         ir_fail: ir_fail + 1\n    ir_fail: ir_fail + 1'),
    ('IR label operand check forced to fail',
     '    if irr_op is IROP_BR\n      if irr_u0 <= ir_lab_base',
     '    if irr_op is IROP_BR\n      ir_fail: ir_fail + 1\n      if irr_u0 <= ir_lab_base'),
    ('SSA dominance check forced to fail',
     '        ssa_checks_total: ssa_checks_total + 1\n        if v != 0\n          dv: peek_i32(ssa_base + 4456448 + v * 4,0)\n          if cfg_dom(dv,band(bshr(w0,24),16777215)) is 0',
     '        ssa_checks_total: ssa_checks_total + 1\n        if v != 0\n          ssa_fail: ssa_fail + 1\n          dv: peek_i32(ssa_base + 4456448 + v * 4,0)\n          if cfg_dom(dv,band(bshr(w0,24),16777215)) is 0'),
]


def load_builder():
    import importlib.util
    spec = importlib.util.spec_from_file_location('bc', ROOT / 'tools' / 'fast' / 'build_check.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def build_mutant(bc, tmp, tag, old, new):
    core = bc.CORE
    src = core.read_text()
    src = src.replace('SSA_CHECK: 0', 'SSA_CHECK: 1', 1)
    if src.count(old) != 1:
        return None, f'mutation site not found ({src.count(old)} matches)'
    src = src.replace(old, new, 1)
    p = tmp / f'mut_{tag}.sov'
    p.write_text(src)
    out = tmp / f'mut_{tag}'
    r = subprocess.run([str(bc.SEED), str(p), '-o', str(out), '--unsafe', '--allow-fs'],
                       cwd=ROOT, capture_output=True)
    if r.returncode != 0 or not out.is_file():
        return None, (r.stderr or r.stdout).decode(errors='replace')[:120]
    return out, ''


def main() -> int:
    bc = load_builder()
    tmp = Path(tempfile.mkdtemp(prefix='sov-ir-'))
    bad = 0
    try:
        checked = tmp / 'compiler.check'
        ok, msg = bc.build(checked, False)
        if not ok:
            print(f'FAIL checked compiler did not build: {msg[:160]}')
            return 1

        progs = [p for p in PROGRAMS if (ROOT / p).is_file()] + ['tools/fast/native_core.sov']
        same = 0
        for prog in progs:
            a, b = tmp / 'a.bin', tmp / 'b.bin'
            r1 = subprocess.run([str(checked), prog, '-o', str(a), '--unsafe'],
                                cwd=ROOT, capture_output=True)
            r2 = subprocess.run([str(SHIPPED), prog, '-o', str(b), '--unsafe'],
                                cwd=ROOT, capture_output=True)
            if r1.returncode != 0:
                print(f'FAIL {prog}: checked compile {(r1.stderr or r1.stdout).decode()[:100]}')
                bad += 1
                continue
            if r2.returncode != 0:
                print(f'FAIL {prog}: shipped compile failed')
                bad += 1
                continue
            if a.read_bytes() != b.read_bytes():
                print(f'FAIL {prog}: checked and shipped images differ')
                bad += 1
                continue
            same += 1
        print(f'{"ok  " if bad == 0 else "FAIL"} equivalence  {same}/{len(progs)} programs '
              f'byte-identical with IR + SSA verification on '
              f'(including the self-compile)')

        # A guaranteed straight-line frame alias keeps a real LD_LOC after
        # forwarding, independently of which runtime helpers happen to be live.
        linear_probe = tmp / 'linear-alias.sov'
        linear_probe.write_text('main argc argv:\n    x: argc\n    p: addr_of x\n    poke_i64(p,0,7)\n    print x\n')
        live_probes = [*MUTANT_PROBES, linear_probe]
        live = 0
        for i, (desc, old, new) in enumerate(MUTANTS):
            exe, err = build_mutant(bc, tmp, str(i), old, new)
            if exe is None:
                print(f'FAIL liveness   mutant "{desc}": {err}')
                bad += 1
                continue
            caught, wrong = 0, ''
            for probe in live_probes:
                if not (ROOT / probe).is_file():
                    continue
                r = subprocess.run([str(exe), probe, '-o', str(tmp / 'm.bin'), '--unsafe'],
                                   cwd=ROOT, capture_output=True)
                msg = (r.stderr or r.stdout).decode(errors='replace')
                if r.returncode != 0:
                    if 'verification failed' in msg:
                        caught = 1
                    else:
                        wrong = f'{probe}: {msg.strip()[:80]}'
                    break
            if caught == 1:
                live += 1
            elif wrong != '':
                print(f'FAIL liveness   mutant "{desc}" rejected for the wrong reason: {wrong}')
                bad += 1
            else:
                print(f'FAIL liveness   mutant "{desc}" compiled every probe cleanly - that check is dead code')
                bad += 1
        print(f'{"ok  " if bad == 0 else "FAIL"} liveness    {live}/{len(MUTANTS)} perturbed '
              f'verifiers rejected the program (dominators, IR round trip, SSA dominance)')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f'\n{"pass" if bad == 0 else f"{bad} IR/SSA failures"}')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
