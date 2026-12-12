#!/usr/bin/env python3
"""Proved positive dividends: reciprocal bounds, native/source and signed fallbacks."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import subprocess
import tempfile
from fixture_source import relocated_core, unsafe_tasks

ROOT=Path(__file__).resolve().parents[2]
DIVISORS=(3,5,7,9,10,31,37,1000,65535,16777213)


def run(command,timeout=30):
    p=subprocess.run(list(map(str,command)),cwd=ROOT,capture_output=True,timeout=timeout)
    assert p.returncode==0,(command,p.returncode,p.stdout[-1000:],p.stderr[-1000:])
    return p


def signed_magic_oracle(compiler, directory, source):
    """Qualify retained and generated reciprocal words against unbounded integers."""
    import ctypes
    import re
    from gen_compiler_algorithms import Lower
    def task(name):
        match = re.search(r"^" + name + r"(?: [A-Za-z_0-9 ]+)?:\n", source, re.M)
        assert match, name
        end = re.search(r"^[A-Za-z_]", source[match.end():], re.M)
        return source[match.start():match.end() + end.start()] if end else source[match.start():]
    helpers = task('dmg_l') + task('dmg_m')
    lower = Lower(set(), {'dmg_l': 1, 'dmg_m': 1})
    lower.function_sources = {name: task(name) for name in ('dmg_l', 'dmg_m')}
    native = ('typedef long I; typedef unsigned long U;\n' +
              lower.task(helpers, 'dmg_l').replace('k_compiler_auto_dmg_l', 'sov_dmg_l') +
              lower.task(helpers, 'dmg_m'))
    cfile, library = directory / 'magic.c', directory / 'magic.so'
    cfile.write_text(native)
    run(['cc', '-O2', '-fwrapv', '-shared', '-fPIC', cfile, '-o', library])
    loaded = ctypes.CDLL(str(library))
    magic = loaded.k_compiler_auto_dmg_m
    magic.argtypes, magic.restype = [ctypes.c_long], ctypes.c_ulong
    cases = list(range(2, 65536))
    state = 884
    for _ in range(4096):
        state = (state * 1664525 + 1013904223) & 4294967295
        cases.append(2 + state % 4294967294)
    edges = sorted({n + delta for bit in range(1, 33) for n in (1 << bit,)
                    for delta in (-1, 0, 1) if 1 <= n + delta <= 4294967295})
    cases.extend(edges)
    expected = [(1 << (64 + value.bit_length() - 1)) // value & ((1 << 64) - 1)
                for value in cases]
    for value, want in zip(cases, expected):
        assert magic(value) == want, ('native reciprocal', value, magic(value), want)
    sov, image = directory / 'magic.sov', directory / 'magic'
    main = ("main:\n    d: 2\n    as long as d < 65536\n"
            "        print dmg_m(d)\n        d: d + 1\n"
            "    state: 884\n    i: 0\n    as long as i < 4096\n"
            "        state: band(wrap_add(wrap_mul(state,1664525),1013904223),4294967295)\n"
            "        print dmg_m(2 + state % 4294967294)\n        i: i + 1\n")
    main += ''.join('    print dmg_m(' + str(value) + ')\n' for value in edges)
    sov.write_text(helpers + main)
    run([compiler, sov, '-o', image])
    result = run([image])
    actual = [int(value) & ((1 << 64) - 1) for value in result.stdout.split()]
    assert actual == expected, 'retained reciprocal differs from integer oracle'
    return dict(cases=len(cases), retained_and_native_equal=True,
                oracle='floor(2 ** (64 + floor(log2(d))) / d) mod 2 ** 64',
                divisor_maximum=max(cases), output_sha256=hashlib.sha256(result.stdout).hexdigest())


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--compiler',type=Path,default=ROOT/'compilers/linux/compiler')
    ap.add_argument('--output',type=Path)
    args=ap.parse_args()
    rng=random.Random(884)
    inputs=[0,1,2,3,2147483646,2147483647,2147483648,9223372036854775807,-1,-9223372036854775808]
    inputs += [rng.randrange(-(1<<63),(1<<63)) for _ in range(96)]
    math_cases=0;bounds=[]
    for d in DIVISORS:
        power=1<<32;shift=32
        while shift<62:
            magic=(power+d-1)//d
            if magic>(1<<32)-1:break
            if ((1<<31)-1)*(magic*d-power)<power:break
            power*=2;shift+=1
        assert shift<62 and magic<(1<<32)
        assert 0<=magic*d-power<d
        assert ((1<<31)-1)*magic<(1<<63)
        assert ((1<<31)-1)*(magic*d-power)<power
        points=list(range(65536))+[x&2147483647 for x in inputs]
        points += [max(0,min(2147483647,k*d+delta)) for k in
                   (0,1,2,2147483647//d-1,2147483647//d) for delta in (-1,0,1)]
        for x in points:
            q=x*magic>>shift
            assert (q,x-q*d)==divmod(x,d),(x,d,magic,shift)
        math_cases+=len(points)
        bounds.append(dict(divisor=d,magic=magic,shift=shift))
    with tempfile.TemporaryDirectory(prefix='sov-unsigned-div-') as td:
        t=Path(td)
        core=(ROOT/'tools/fast/native_core.sov').read_text()
        signed_magic=signed_magic_oracle(args.compiler,t,core)
        old='''  dummy: lir_x_getr(0,u0)
  if op is 20
    dummy: lir_x_movrr(1,0)
  dummy: lir_x_immr(2,lud_m)'''
        assert core.count(old)==1
        trace='''  print 948
  print op
  print value
  print lud_m
  print lud_shift
'''
        assert core.count('SSA_CHECK: 0')==1
        checked=core.replace('SSA_CHECK: 0','SSA_CHECK: 1').replace(old,trace+old)
        (t/'compiler.sov').write_text(relocated_core(checked))
        run([args.compiler,t/'compiler.sov','-o',t/'compiler','--unsafe','--allow-fs'],timeout=60)
        lines=['marks: 0'];calls=[];expected=[]
        for d in DIVISORS:
            for op,tag in (('/','q'),('%','r')):
                for shape in ('raw','mapped','direct'):
                    mapped=shape!='raw'
                    name=tag+str(d)+shape
                    lines += [name+' x:','    marks: x']
                    # Retain the two-mask sum and independently exercise the
                    # direct mask fact. Both span [0,2^20-1], with the same
                    # signed raw fallback and integer quotient/remainder oracle.
                    if shape=='mapped':lines.append('    value: band(x,1048574) + band(x,1)')
                    if shape=='direct':lines.append('    value: band(x,1048575)')
                    lines.append(f'    return {"value" if mapped else "x"} {op} {d}')
                    for x in inputs:
                        v=x&1048575 if mapped else x
                        q=abs(v)//d*(-1 if v<0 else 1)
                        expected.append(q if tag=='q' else v-q*d)
                        calls.append(f'    print {name}({x})')
        (t/'cases.sov').write_text(unsafe_tasks('\n'.join(lines+['main:']+calls)+'\n'))
        run([args.compiler,t/'cases.sov','-o',t/'native','--unsafe'])
        trace_output=run([t/'compiler',t/'cases.sov','-o',t/'checked','--unsafe']).stdout
        assert (t/'native').read_bytes()==(t/'checked').read_bytes(),'retained/native lowering differs'
        records=list(map(int,trace_output.split()))
        assert len(records)%5==0 and records,'no reciprocal lowering was exercised'
        chosen=[]
        for i in range(0,len(records),5):
            tag,op,d,magic,shift=records[i:i+5]
            assert tag==948 and op in (19,20)
            assert dict(divisor=d,magic=magic,shift=shift) in bounds
            chosen.append((op,d))
        assert set(chosen)=={(op,d) for op in (19,20) for d in DIVISORS},chosen
        result=run([t/'native']).stdout
        assert list(map(int,result.split()))==expected,'signed or positive division result differs'
        report=dict(passed=True,compiler_sha256=hashlib.sha256(args.compiler.read_bytes()).hexdigest(),
                    mathematical_cases=math_cases,execution_cases=len(expected),
                    signed_magic=signed_magic,
                    reciprocals=bounds,retained_native_identical=True,checked_ssa=True,
                    observed_lowerings=len(chosen),output_sha256=hashlib.sha256(result).hexdigest())
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,sort_keys=True))


if __name__=='__main__':main()
