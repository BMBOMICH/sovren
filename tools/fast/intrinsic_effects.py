#!/usr/bin/env python3
"""x86 intrinsic effects, arena entry ABI, and balanced tail-call scopes.

Each child runs serially with an external 15-second deadline, inherited 1-GiB
address-space limit, and disabled core dumps. Temporary compilers, sources and
private instrumented runtimes are removed; JSON output is evidence only.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
OPAQUE = '        # The inline instruction has no semantic IR row yet.\n        hi: 1\n'
ARCH = '        dummy: ir_const_i(0)\n'
SKIP = '''    if lxe_i is lxo_mark
      lxe_op: IROP_ENTER
'''

ATOMICS = '''use mem
main:
    p: mem_new(64)
    poke_i64(p,0,5)
    print atomic_add(p,7)
    print peek_i64(p,0)
    print atomic_swap(p,11)
    print peek_i64(p,0)
    print atomic_cas(p,11,42)
    print peek_i64(p,0)
    print atomic_cas(p,11,99)
    print peek_i64(p,0)
    print atomic_load(p)
    atomic_store(p,123)
    atomic_fence()
    print atomic_load(p)
'''
ARENA = '''use mem
args a b c d e f g:
    p: _sov_alloc(16)
    return a + b * 10 + c * 100 + d * 1000 + e * 10000 + f * 100000 + g * 1000000
tail n a b c d e:
    p: _sov_alloc(16)
    if n <= 0
        return a + b + c + d + e
    return tail(n - 1,b,c,d,e,a)
main:
    print args(1,2,3,4,5,6,7)
    print tail(10000,1,2,3,4,5)
'''
PLATFORM = '''flag v:
    return v + arch_arm64()
main:
    print flag(42)
    print arch_arm64()
'''
SLICE = '''use string
main:
    buf: _sov_alloc(32)
    mem_copy(buf,"platform ok",12)
    print str_cut(buf,0,11)
'''
CASES = {
    'atomics': (ATOMICS, b'5\n12\n12\n11\n11\n42\n42\n42\n42\n123\n'),
    'arena': (ARENA, b'7654321\n15\n'),
    'platform': (PLATFORM, b'42\n0\n'),
    'slice': (SLICE, b'platform ok\n'),
}

def run(command,cwd=None):
    return subprocess.run(['timeout','-k','2s','15s',*map(str,command)],
                          cwd=cwd or ROOT, capture_output=True, timeout=20)

def compile_source(cc, source, out, cwd=None):
    p = out.with_suffix('.sov')
    p.write_text(source)
    r = run([cc,p,'-o',out,'--unsafe','--allow-fs'],cwd=cwd)
    assert r.returncode == 0 and out.is_file(), (p.name,r.returncode,r.stdout[-400:],r.stderr[-400:])
    return r.stdout

def private_runtime(t, cc):
    root = t / 'runtime'
    (root / 'compilers/linux').mkdir(parents=True)
    (root / 'tools/fast').mkdir(parents=True)
    target = root / 'compilers/linux/compiler'
    shutil.copy2(cc,target)
    (root / 'library').symlink_to(ROOT / 'library',target_is_directory=True)
    (root / 'compilers/drivers').symlink_to(ROOT / 'compilers/drivers',target_is_directory=True)
    rt = (ROOT / 'tools/fast/rt.sov').read_text()
    for a,b in [('_sov_arena_task_begin:\n','_sov_arena_task_begin:\n    print 981\n'),
                ('_sov_arena_task_end rv:\n','_sov_arena_task_end rv:\n    print 982\n')]:
        assert rt.count(a) == 1
        rt = rt.replace(a,b,1)
    (root / 'tools/fast/rt.sov').write_text(rt)
    return target

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--compiler',default='compilers/linux/compiler')
    ap.add_argument('--output')
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc = (ROOT / a.compiler).resolve()
    core = (ROOT / 'tools/fast/native_core.sov').read_text()
    # Check the exact emitted preservation bytes, independent of their decimal spelling.
    begin = int.from_bytes(bytes.fromhex('57 56 52 51 41 50 41 51'),'little')
    end = int.from_bytes(bytes.fromhex('41 59 41 58 59 5a 5e 5f'),'little')
    preserve = f'    poke_i64(code,clen,{begin})\n    clen: clen + 8\n    dummy: lir_x_call(lxo_begid,0)\n    poke_i64(code,clen,{end})\n    clen: clen + 8\n'
    assert core.count(preserve) == 1
    assert core.count(OPAQUE) == 6
    assert core.count(SKIP) == 1
    arch_start = core.index('      if kid is 29\n')
    arch_end = core.index('      #-- hardware atomics:',arch_start)
    arch = core[arch_start:arch_end]
    assert arch.count(ARCH) == 1
    records = []
    with tempfile.TemporaryDirectory(prefix='sov-intrinsic-',dir=os.environ.get('TMPDIR')) as td:
        t = Path(td)
        variants = {'normal': cc}
        for tag,source in [
            ('checked',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1).replace('LOWER_DUMP: 0','LOWER_DUMP: 1',1)),
            ('parser',core.replace('lower_ir_x64:\n','lower_ir_x64:\n  return 0\n',1)),
        ]:
            variants[tag] = t / tag
            compile_source(cc,source,variants[tag])
        for tag,compiler in variants.items():
            for name,(source,want) in CASES.items():
                out = t / f'{tag}-{name}'
                trace = compile_source(compiler,source,out)
                r = run([out])
                assert (r.returncode,r.stdout) == (0,want),(tag,name,r.returncode,r.stdout[:400],r.stderr[:400])
                if tag == 'checked' and name in ('arena','platform','slice'):
                    assert b'907\n' in trace,(name,'no authoritative lower marker')
                records.append({'lane':tag,'case':name,'stdout_sha256':hashlib.sha256(r.stdout).hexdigest()})
        instrumented = private_runtime(t,cc)
        traced = t / 'traced'
        compile_source(instrumented,ARENA,traced,cwd=t/'runtime')
        r = run([traced])
        want_trace = b'981\n981\n982\n7654321\n981\n982\n15\n982\n'
        assert (r.returncode,r.stdout) == (0,want_trace),(r.returncode,r.stdout[:500])
        mutants = [
            ('lost-atomic-effects',core.replace(OPAQUE,'',6),'atomics',False),
            ('missing-platform-value',core[:arch_start]+arch.replace(ARCH,'',1)+core[arch_end:],'platform',False),
            ('clobbered-entry-arguments',core.replace(preserve,'    dummy: lir_x_call(lxo_begid,0)\n',1),'arena',False),
            ('duplicate-arena-begin',core.replace(SKIP,'',1),'arena',True),
        ]
        rejected = []
        for tag,source,name,trace_runtime in mutants:
            mutant = t / tag
            compile_source(cc,source,mutant)
            if trace_runtime:
                shutil.copy2(mutant,instrumented)
                mutant = instrumented
            out = t / f'{tag}-fixture'
            compile_source(mutant,CASES[name][0],out,cwd=t/'runtime' if trace_runtime else None)
            r = run([out])
            want = want_trace if trace_runtime else CASES[name][1]
            assert (r.returncode,r.stdout) != (0,want),f'{tag} escaped its regression'
            rejected.append(tag)
    report = {'status':'PASS','compiler_sha256':hashlib.sha256(cc.read_bytes()).hexdigest(),
              'source_sha256':hashlib.sha256(core.encode()).hexdigest(),
              'cases':records,'tail_iterations':10000,'arena_begins':3,'arena_ends':3,
              'mutants_rejected':rejected,'resource_limit_bytes':1024**3,'timeout_seconds':15}
    if a.output:
        (ROOT / a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(f'{len(records)}/12 intrinsic/ABI cases; balanced scopes; {len(rejected)}/4 mutants rejected')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
