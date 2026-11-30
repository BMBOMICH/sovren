#!/usr/bin/env python3
"""Check typed-width overflow, division traps and positive controls per ISA."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
LANES = {
    'x64': ([], ROOT/'compilers/linux/compiler'),
    'arm64-user-qemu': (['qemu-aarch64'], ROOT/'compilers/linux/arm64/compiler.arm64'),
}
for _lane, _env in (('x64', 'SOVREN_SECURITY_X64_COMPILER'),
                    ('arm64-user-qemu', 'SOVREN_SECURITY_ARM64_COMPILER')):
    if os.environ.get(_env):
        _runner, _ = LANES[_lane]
        LANES[_lane] = (_runner, Path(os.environ[_env]))
OPS = {
    'add-overflow': ('+', 'max', '1'),
    'sub-overflow': ('-', 'min', '1'),
    'mul-overflow': ('*', 'max', '2'),
    'div-zero': ('/', '1', '0'),
}
TRAP_EXIT = {
    # Native x86-64 uses UD2 (SIGILL); AArch64 uses BRK (SIGTRAP).
    'x64': (-4, 132),
    'arm64-user-qemu': (-5, 133),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def execute(command, *, cwd=ROOT):
    try:
        p = subprocess.run(list(map(str,command)),cwd=cwd,capture_output=True,timeout=30)
        return dict(command=list(map(str,command)),exit=p.returncode,
                    stdout=p.stdout.decode(errors='replace'),stderr=p.stderr.decode(errors='replace'),
                    stdout_sha256=sha(p.stdout),stderr_sha256=sha(p.stderr))
    except subprocess.TimeoutExpired as e:
        out=e.stdout or b'';err=e.stderr or b''
        return dict(command=list(map(str,command)),exit=124,timed_out=True,
                    stdout=out.decode(errors='replace'),stderr=err.decode(errors='replace'),
                    stdout_sha256=sha(out),stderr_sha256=sha(err))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    rows=[]
    types=[(signed,bits,('i' if signed else 'u')+str(bits),-(1 << (bits-1)) if signed else 0,
                 (1 << (bits-1))-1 if signed else (1 << bits)-1)
           for signed in (True,False) for bits in (8,16,32,64)]
    with tempfile.TemporaryDirectory(prefix='agent05-narrow-arithmetic-',dir='/tmp') as td:
        d=Path(td)
        for lane,(runner,cc) in LANES.items():
            for signed,bits,ty,minimum,maximum in types:
                for name,(op,left,right) in OPS.items():
                    if name=='div-zero' and op=='/' and right=='0':
                        x,y=1,0
                    else:
                        x=maximum if left=='max' else minimum if left=='min' else int(left)
                        y=minimum if right=='min' else int(right)
                    source=(f'calc a {ty} b {ty}:\n    return a {op} b\n'
                            f'main:\n    print calc({ty}({x}), {ty}({y}))\n    return 0\n')
                    src,out=d/(lane+'-'+ty+'-'+name+'.sov'),d/(lane+'-'+ty+'-'+name)
                    src.write_text(source)
                    build=execute([*runner,cc,src,'-o',out])
                    if build['exit']==0 and out.is_file():
                        run=execute([*runner,out])
                        valid=run['exit'] in TRAP_EXIT[lane] and not run['stdout']
                        expected=f'checked trap (SIGILL/SIGTRAP; exit in {TRAP_EXIT[lane]})'
                    else:
                        run=None;valid=False
                        expected=f'checked trap (SIGILL/SIGTRAP; exit in {TRAP_EXIT[lane]})'
                    rows.append(dict(lane=lane,type=ty,width=bits,operation=name,
                                     source_sha256=sha(source.encode()),expected=expected,
                                     build=build,execution=run,passed=valid))
                if signed:
                    for name,op in [('div-overflow','/')]:
                        source=(f'calc a {ty} b {ty}:\n    return a {op} b\n'
                                f'main:\n    print calc({ty}({minimum}), {ty}(-1))\n    return 0\n')
                        src,out=d/(lane+'-'+ty+'-'+name+'.sov'),d/(lane+'-'+ty+'-'+name)
                        src.write_text(source);build=execute([*runner,cc,src,'-o',out])
                        run=execute([*runner,out]) if build['exit']==0 and out.is_file() else None
                        rows.append(dict(lane=lane,type=ty,width=bits,operation=name,
                            source_sha256=sha(source.encode()),
                            expected=f'checked trap (SIGILL/SIGTRAP; exit in {TRAP_EXIT[lane]})',
                            build=build,execution=run,
                            passed=bool(run and run['exit'] in TRAP_EXIT[lane] and not run['stdout'])))
            controls=[
                ('typed-minimums','''main:
    print i8(-128)
    print i16(-32768)
    print i32(-2147483648)
    print i64(-9223372036854775808)
    print u8(255)
    print u16(65535)
    print u32(4294967295)
    print u64(18446744073709551615)
    return 0
''','-128\n-32768\n-2147483648\n-9223372036854775808\n255\n65535\n4294967295\n18446744073709551615\n'),
                ('wrapping-positive','''main:
    print wrap_add(9223372036854775807,1)
    print wrap_sub(-9223372036854775808,1)
    print wrap_mul(9223372036854775807,2)
    return 0
''','-9223372036854775808\n9223372036854775807\n-2\n'),
                ('short-circuit-positive','''main:
    print 0 and (1 / 0)
    print 1 or (1 / 0)
    return 0
''','0\n1\n'),
            ]
            for signed,bits,ty,minimum,maximum in types:
                for operation,op,left,right,want in [
                    ('add','+',maximum,1,minimum),
                    ('sub','-',minimum,1,maximum),
                    ('mul','*',maximum,2,-2 if signed else maximum - 1),
                ]:
                    source=(f'calc a {ty} b {ty}:\n    unsafe:\n        return a {op} b\n'
                            f'main:\n    unsafe:\n        print calc({ty}({left}), {ty}({right}))\n    return 0\n')
                    controls.append((f'{ty}-unsafe-{operation}-wrapping-positive',source,str(want)+'\n'))
            for name,source,want in controls:
                src,out=d/(lane+'-'+name+'.sov'),d/(lane+'-'+name)
                src.write_text(source);build=execute([*runner,cc,src,'-o',out])
                run=execute([*runner,out]) if build['exit']==0 and out.is_file() else None
                rows.append(dict(lane=lane,type=None,width=None,operation=name,
                    source_sha256=sha(source.encode()),expected_stdout=want,build=build,execution=run,
                    passed=bool(run and (run['exit'],run['stdout'],run['stderr'])==(0,want,''))))
    failed=[row for row in rows if not row['passed']]
    result=dict(schema=1,item='S05-narrow-checked-arithmetic',passed=not failed,
        host=dict(system=platform.platform(),kernel=platform.release(),machine=platform.machine()),
        compilers={name:dict(path=os.path.relpath(cc,ROOT),sha256=sha(cc.read_bytes()),runner=runner)
                   for name,(runner,cc) in LANES.items()},cases=len(rows),failed_cases=len(failed),checks=rows,
        limitations=['ARM64 lane uses qemu-aarch64 user emulation; no native ARM hardware claim.',
                     'Compiler widths are tested only where that target frontend accepts them; refusals remain failures.',
                     'SIGILL and divide-by-zero results are runtime machine-code traps, not compile-time refusals.'])
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps(dict(item=result['item'],passed=result['passed'],cases=len(rows),failed=failed[:4],output=str(a.output))))
    return 0 if result['passed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
