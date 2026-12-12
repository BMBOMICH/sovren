#!/usr/bin/env python3
'''Force every physical home, ABI call bank, scratch constraint and spill choice.'''
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from keyword_ids import function

ROOT = Path(__file__).resolve().parents[2]


_GUEST_RUNS = 0


def run(command, timeout=30):
    global _GUEST_RUNS
    command = list(map(str, command))
    if command and Path(command[0]).name == 'qemu-aarch64':
        import sys
        sys.path.insert(0, str(ROOT/'tools/verification'))
        from arm64_guest import run_guest
        args = command[1:]
        compiler_or_image = Path(args[0])
        inputs = {}
        if compiler_or_image.is_file():
            try:
                rel = compiler_or_image.resolve().relative_to(ROOT).as_posix()
            except ValueError:
                rel = 'scratch/'+compiler_or_image.name
            inputs[rel] = compiler_or_image
            exe = '/job/'+rel
        else:
            raise RuntimeError('ARM64 guest executable missing: '+str(compiler_or_image))
        translated = [exe]
        exports = []
        if len(args) > 1 and args[1] == str(ROOT):
            pass
        for token in args[1:]:
            path = Path(token)
            if path.is_file():
                try:
                    name = path.resolve().relative_to(ROOT).as_posix()
                except ValueError:
                    name = 'scratch/'+path.name
                inputs[name] = path
                translated.append('/job/'+name)
            elif token == '-o' and args:
                translated.append(token)
            else:
                translated.append(token)
        if '-o' in translated:
            at=translated.index('-o')
            translated[at+1]='/job/result'
            exports=['result']
        for folder in (ROOT/'library', ROOT/'tools/fast'):
            for path in folder.rglob('*.sov'):
                inputs[path.relative_to(ROOT).as_posix()] = path
        drivers=ROOT/'compilers/drivers'
        for path in [drivers/'index.json', *drivers.glob('*.pack')]:
            if path.is_file():
                inputs[path.relative_to(ROOT).as_posix()] = path
        _GUEST_RUNS += 1
        evidence=Path(tempfile.gettempdir())/f'sov-register-banks-{os.getpid()}-{_GUEST_RUNS}'
        rows, artifacts=run_guest(kernel=Path('/root/sovren-arm64-test-kernel'),
            inputs=inputs,commands=[translated],exports=exports,evidence=evidence,
            command_timeout=min(120,timeout))
        row=rows[0]
        if exports and artifacts[0] is not None:
            Path(args[args.index('-o')+1]).write_bytes(artifacts[0])
            Path(args[args.index('-o')+1]).chmod(0o700)
        result=type('GuestResult',(),{'returncode':row['rc'],'stdout':row['stdout'],'stderr':row['stderr']})()
    else:
        result = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=timeout)
    assert result.returncode == 0, (command, result.returncode,
                                    result.stderr.decode(errors='replace')[-2000:])
    return result.stdout


def lane(architecture, folder):
    arm = architecture == 'arm64'
    count = 27 if arm else 14
    compiler = ROOT/('compilers/linux/arm64/compiler.arm64' if arm else 'compilers/linux/compiler')
    runner = [shutil.which('qemu-aarch64')] if arm else []
    assert not arm or runner[0], 'qemu-aarch64 is required'
    core = (ROOT/('tools/fast/native_core_arm64.sov' if arm else 'tools/fast/native_core.sov')).read_text()
    prefix = 'lir_a_' if arm else 'lir_x_'
    constants = '\n'.join(re.findall(r'^IROP_[A-Za-z_0-9]+: [^\n]+$', core, re.M))
    globals = '''arena: 0
ir_base: 0
IR_VMAX: 64
IR_VLU_AT: 0
IR_VLOC_AT: 1024
IR_ROCC_AT: 2048
IR_VUSE_AT: 3072
'''
    if arm:
        globals += '''LAR_REGN: 27
lar_cost_ready: 1
lar_cost_first: 0
lar_cost_limit: 8
lco_used: 0
lat_mask: 0
lir_p_ucnt f n:
  return 0
'''
        names = ['regsafe', 'reuse', 'victim', 'take', 'vreg']
    else:
        globals += '''LIR_REGN: 14
lir_cost_ready: 1
lir_cost_first: 0
lir_cost_limit: 8
lcr_mask: 0
lir_x_ucnt f n:
  return 0
'''
        globals += 'lir_task_atomic: 0\nn_kinds: 0\np3_symnames: 0\np3_argcounts: 0\n'
        names = ['lreg', 'vreg', 'clobbers', 'regsafe', 'reuse', 'victim', 'take',
                 'iscall', 'atomic_callrow', 'atomic_name']
    source = constants+'\n'+globals+'\n'.join(function(core, prefix+name) for name in names)
    if not arm:
        # Extract the allocator dependency closure from the maintained compiler.
        source += '\n'.join(function(core, name) for name in ('kind_of', 'p3_argc', 'str_eq'))
    source += '''main:
  unsafe:
    arena: _sov_alloc(16384)
    ir_base: arena + 4096
    poke_i64(ir_base,0,IROP_CONST_I)
    poke_i64(ir_base,16,IROP_LABEL)
    poke_i64(ir_base,32,IROP_RET)
    h: 0
'''
    take = 'lir_a_take(0,1,2,8)' if arm else 'lir_x_take(0,1,2,8,8)'
    physical = 'lir_a_vreg(1)' if arm else 'lir_x_vreg(1)'
    source += f'''    as long as h < {count}
      r: 0
      as long as r < {count}
        poke_i64(arena + IR_ROCC_AT,r * 8,0 - 1)
        r: r + 1
      poke_i64(arena + IR_ROCC_AT,h * 8,0)
      poke_i32(arena + IR_VLOC_AT,4,0)
      dummy: {take}
      print peek_i32(arena + IR_VLOC_AT,4)
      print {physical}
      h: h + 1
'''
    source += '''    poke_i64(ir_base,16,IROP_CALL)
    h: 0
'''
    call_take = 'lir_a_take(0,1,2,8)' if arm else 'lir_x_take(0,1,2,8,1)'
    source += f'''    as long as h < {count}
      r: 0
      as long as r < {count}
        poke_i64(arena + IR_ROCC_AT,r * 8,0 - 1)
        r: r + 1
      poke_i64(arena + IR_ROCC_AT,h * 8,0)
      poke_i32(arena + IR_VLOC_AT,4,0)
      dummy: {call_take}
      print peek_i32(arena + IR_VLOC_AT,4)
      h: h + 1
'''
    # Cost minimization must evict a low-use long interval, but preserve the
    # same interval when its read density is greater than the incoming value.
    lu = 'poke_i64(arena + IR_VLU_AT,16,40)' if arm else 'poke_i32(arena + IR_VLU_AT,8,41)'
    source += f'''    poke_i64(ir_base,16,IROP_LABEL)
    r: 0
    as long as r < {count}
      poke_i64(arena + IR_ROCC_AT,r * 8,0 - 1)
      r: r + 1
    poke_i64(arena + IR_ROCC_AT,0,2)
    {lu}
    poke_i32(arena + IR_VLOC_AT,8,1)
    poke_i32(arena + IR_VUSE_AT,8,1)
    poke_i32(arena + IR_VUSE_AT,4,9)
    poke_i32(arena + IR_VLOC_AT,4,0)
    dummy: {take}
    print peek_i32(arena + IR_VLOC_AT,4)
    print peek_i32(arena + IR_VLOC_AT,8)
    poke_i64(arena + IR_ROCC_AT,0,2)
    poke_i32(arena + IR_VLOC_AT,8,1)
    poke_i32(arena + IR_VUSE_AT,8,1000)
    poke_i32(arena + IR_VUSE_AT,4,1)
    poke_i32(arena + IR_VLOC_AT,4,0)
    dummy: {take}
    print peek_i32(arena + IR_VLOC_AT,4)
    print peek_i32(arena + IR_VLOC_AT,8)
    print {prefix}vreg(0)
    return 0
'''
    if not arm:
        source = source.removesuffix("    return 0\n") + """    n_kinds: arena + 8192
    p3_symnames: arena + 9000
    poke_i64(p3_symnames,16,"atomic_add")
    poke_i32(p3_symnames,24,10)
    poke_i64(ir_base,16,IROP_CALL)
    poke_i64(ir_base,24,12884902400)
    print lir_x_atomic_callrow(1)
    lir_task_atomic: 1
    print lir_x_atomic_callrow(1)
    poke_byte(n_kinds,1,1)
    print lir_x_atomic_callrow(1)
    poke_byte(n_kinds,1,0)
    poke_i64(ir_base,24,17179869696)
    print lir_x_atomic_callrow(1)
    poke_i64(ir_base,24,12884902400)
    poke_i32(p3_symnames,24,9)
    print lir_x_atomic_callrow(1)
    poke_i64(ir_base,16,IROP_ST_GLOB)
    print lir_x_atomic_callrow(1)
    return 0
"""
    src = folder/(architecture+'.sov')
    image = folder/architecture
    src.write_text(source)
    run([*runner, compiler, src, '-o', image, '--unsafe'])
    values = list(map(int, run([*runner, image]).split()))
    physicals = [*range(3,9), *range(11,29),0,1,2] if arm else [6,7,8,9,3,12,13,14,15,10,11,2,1,0]
    expected = [value for h, register in enumerate(physicals) for value in (h+1,register)]
    expected += [h+1 if (14 <= h < 24 if arm else 4 <= h < 9) else 0 for h in range(count)]
    expected += [1,0,0,1,-1]
    if not arm:
        expected += [1,0,1,1,1,1]
    assert values == expected, (architecture, values, expected)
    return dict(architecture=architecture, compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(),
                forced_homes=count, physical_registers=physicals, call_bank_cases=count,
                spill_cost_cases=2, invalid_home_checked=True, atomic_call_cases=0 if arm else 6, passed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='sov-register-banks-') as directory:
        rows = [lane(architecture, Path(directory)) for architecture in ('x86-64','arm64')]
    result = dict(schema=1, rows=rows, passed=all(row['passed'] for row in rows))
    args.output.write_text(json.dumps(result, indent=2)+'\n')
    print('14 x86-64 and 27 ARM64 homes, ABI call banks and spill costs passed')


if __name__ == '__main__':
    main()
