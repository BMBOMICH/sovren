#!/usr/bin/env python3
"""Wrapping multiply strength forms, exact arithmetic, scratch homes and traps."""
import argparse
import ctypes
import mmap
import re
import signal
import hashlib
import json
import os
from pathlib import Path
import random
import resource
import subprocess
import tempfile
from fixture_source import unsafe_tasks

ROOT=Path(__file__).resolve().parents[2]

def run(cmd):
    return subprocess.run(list(map(str,cmd)),cwd=ROOT,capture_output=True,timeout=4)

def signed(x):
    return (x+(1<<63))%(1<<64)-(1<<63)

def literal(x):
    return 'bshl(1, 63)' if x==-(1<<63) else (str(x) if x>=0 else '(0 - '+str(-x)+')')

def encoder_probe(cc, tmp, core, values, constants):
    """Run the actual helper in isolation, independent of allocation choices."""
    homes = [0, 6, 7, 8, 9, 3, 12, 13, 14, 15]

    def task(name):
        match = re.search(r'^' + name + r' [^\n]*:\n', core, re.M)
        assert match, name
        end = re.search(r'^[A-Za-z_][^\n]*:\n', core[match.end():], re.M)
        assert end, name
        return core[match.start():match.end() + end.start()]

    regn = next(l for l in core.splitlines() if l.startswith('LIR_REGN:'))
    source = 'code: 0\nclen: 0\n' + regn + '\n' + ''.join(task(n) for n in ('pow2_k', 'lir_x_movrr', 'lir_x_muli'))
    body = ['main:', '  code: _sov_alloc(64)', '  hs: _sov_alloc(80)', f'  ks: _sov_alloc({8*len(constants)})']
    body += [f'  poke_i64(hs, {i*8}, {v})' for i, v in enumerate(homes)]
    body += [f'  poke_i64(ks, {i*8}, {v})' for i, v in enumerate(constants)]
    body += ['  di: 0', '  as long as di < 10', '    si: 0', '    as long as si < 10',
             '      ki: 0', f'      as long as ki < {len(constants)}',
             '        d: peek_i64(hs, di * 8)', '        s: peek_i64(hs, si * 8)',
             '        k: peek_i64(ks, ki * 8)', '        clen: 0',
             '        hit: lir_x_muli(d, s, k)', '        print hit', '        print clen',
             '        j: 0', '        as long as j < clen', '          print peek_byte(code, j)',
             '          j: j + 1', '        ki: ki + 1', '      si: si + 1', '    di: di + 1']
    src = tmp/'encoder.sov'; src.write_text(unsafe_tasks(source + '\n'.join(body) + '\n'))
    exe = tmp/'encoder'
    p = run([cc, src, '-o', exe, '--unsafe'])
    assert p.returncode == 0, ('encoder compile', p.returncode, p.stderr)
    p = run([exe])
    assert p.returncode == 0, ('encoder run', p.returncode, p.stderr)
    nums = iter(map(int, p.stdout.split()))

    def mov(d, s):
        return bytes([0x48 | ((s >> 3) << 2) | (d >> 3), 0x89, 0xc0 | ((s & 7) << 3) | (d & 7)])

    def expected(d, s, v):
        if v in (2, 3, 5, 9):
            scale = {2: 0, 3: 1, 5: 2, 9: 3}[v]
            disp = (s & 7) == 5
            return bytes([0x48 | ((d >> 3) << 2) | (3 if s >= 8 else 0), 0x8d,
                          (0x40 if disp else 0) | ((d & 7) << 3) | 4,
                          (scale << 6) | ((s & 7) << 3) | (s & 7)]) + (b'\x00' if disp else b'')
        if v > 1 and v & (v - 1) == 0:
            return (mov(d, s) if d != s else b'') + bytes([0x48 | (d >> 3), 0xc1, 0xe0 | (d & 7), v.bit_length()-1])
        return b''

    # Keep ABI-preserved homes intact around each generated one-argument function.
    push = bytes.fromhex('53 41 54 41 55 41 56 41 57')
    pop = bytes.fromhex('41 5f 41 5e 41 5d 41 5c 5b c3')
    forms = set(); products = 0
    with mmap.mmap(-1, 4096, prot=mmap.PROT_READ | mmap.PROT_WRITE | mmap.PROT_EXEC) as page:
        address = ctypes.addressof(ctypes.c_char.from_buffer(page))
        function = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_int64)(address)
        for d in homes:
            for s in homes:
                for v in constants:
                    hit, size = next(nums), next(nums)
                    assert 0 <= size <= 8, (d, s, v, size)
                    actual = bytes(next(nums) for _ in range(size))
                    want = expected(d, s, v)
                    assert actual == want and hit == bool(want), ('encoding', d, s, v, actual.hex(), want.hex(), hit)
                    if not hit:
                        continue
                    forms.add((d, s, v))
                    machine = push + mov(s, 7) + actual + mov(0, d) + pop
                    page.seek(0); page.write(machine)
                    for x in values:
                        got = function(x)
                        assert got == signed(x*v), ('execute', d, s, v, x, got, signed(x*v))
                        products += 1
    assert next(nums, None) is None, 'unexpected probe output'
    assert {s for d, s, v in forms} == set(homes)
    assert {d for d, s, v in forms} == set(homes)
    return dict(source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                image_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),
                register_pairs=len(homes)**2, encodings=len(forms), exact_products=products,
                source_homes=homes, destination_homes=homes, passed=True)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--compiler',default='compilers/linux/compiler')
    ap.add_argument('--output')
    args=ap.parse_args()
    cc=ROOT/args.compiler
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    rng=random.Random(0xC3B2B21)
    values=[-(1<<63),-(1<<63)+1,-9223372036854775807,-123456789,-1,0,1,123456789,(1<<63)-2,(1<<63)-1]
    values += [rng.randrange(-(1<<63),1<<63) for _ in range(90)]
    constants=[0,1,2,3,4,5,8,9,16,64,256,65536,8388608,6,7,10,12,15,33,16777213]
    rows=[]
    forms=set()
    with tempfile.TemporaryDirectory(prefix='sov-ir-strength-',dir=os.environ.get('TMPDIR')) as td:
        tmp=Path(td)
        core=(ROOT/'tools/fast/native_core.sov').read_text()
        anchor='lir_x_muli d s v:\n'
        assert core.count(anchor)==1
        diag_src=tmp/'diag.sov'
        diag_src.write_text(core.replace(anchor,anchor+'  print 922\n  print d\n  print s\n  print v\n'))
        diag=tmp/'diag'
        p=run([cc,diag_src,'-o',diag,'--unsafe','--allow-fs'])
        assert p.returncode==0,('diagnostic compiler',p.returncode,p.stderr)
        checked_src=tmp/'checked.sov'
        assert core.count('SSA_CHECK: 0')==1
        checked_src.write_text(core.replace('SSA_CHECK: 0','SSA_CHECK: 1'))
        checked=tmp/'checked'
        p=run([cc,checked_src,'-o',checked,'--unsafe','--allow-fs'])
        assert p.returncode==0,('SSA compiler',p.returncode,p.stderr)

        def case(name,source,want,flags=(),trap=False,markers=False):
            src=tmp/(name+'.sov');src.write_text(unsafe_tasks(source))
            out=tmp/name
            p=run([cc,src,'-o',out,*flags])
            assert p.returncode==0,(name,'compile',p.returncode,p.stderr)
            for label,compiler in [('SSA',checked),('diagnostic',diag)]:
                other=tmp/(name+'.'+label)
                p=run([compiler,src,'-o',other,*flags])
                assert p.returncode==0,(name,label,p.returncode,p.stderr)
                assert other.read_bytes()==out.read_bytes(),(name,label,'image mismatch')
                if label=='diagnostic' and markers:
                    nums=list(map(int,p.stdout.split()))
                    assert len(nums)%4==0,(name,nums[:20])
                    for i in range(0,len(nums),4):
                        assert nums[i]==922,(name,nums[i:i+4])
                        forms.add(tuple(nums[i+1:i+4]))
            p=run([out])
            if trap:
                assert p.returncode in (-signal.SIGILL,-signal.SIGFPE),(name,'missing overflow trap',p.returncode,p.stdout)
            else:
                assert p.returncode==0 and p.stdout==want,(name,p.returncode,p.stdout[:300],want[:300])
            rows.append(dict(name=name,source_sha256=hashlib.sha256(source.encode()).hexdigest(),image_sha256=hashlib.sha256(out.read_bytes()).hexdigest(),passed=True))
            print('ok',name,flush=True)

        defs=[]
        for i,c in enumerate(constants):
            defs += [f'mul{i} p:','    x: peek_i64(p, 0)',f'    return wrap_mul(x, {c})']
        init=['main:',f'    p: _sov_alloc({len(values)*8})']
        for i,v in enumerate(values):init.append(f'    poke_i64(p, {i*8}, {literal(v)})')
        body=defs+init
        expected=[]
        for i,c in enumerate(constants):
            body += ['    i: 0',f'    as long as i < {len(values)}',f'        print mul{i}(p + i * 8)','        i: i + 1']
            expected += [signed(v*c) for v in values]
        body += ['    _sov_free(p)']
        want=''.join(str(v)+'\n' for v in expected).encode()
        case('wrapping-products','\n'.join(body)+'\n',want,markers=True)
        case('wrapping-products-unsafe','\n'.join(body)+'\n',want,flags=('--unsafe',),markers=True)
        # Different live-range placements exercise low/high register and
        # spilled result homes, including r13's mandatory zero displacement.
        for live in (1,3,5,7,9,12):
            body=['pressure p:']
            body += [f'    v{i}: peek_i64(p, {i*8})' for i in range(live)]
            body += [f'    r{i}: wrap_mul(v{i}, {constants[2+i%11]})' for i in range(live)]
            body += [f'    print r{i}' for i in range(live)]
            body += [f'    print v{i}' for i in range(live)]
            body += ['    return 0','main:','    p: _sov_alloc(96)']
            body += [f'    poke_i64(p, {i*8}, {literal(values[i])})' for i in range(live)]
            body += ['    pressure(p)','    _sov_free(p)']
            result=[signed(values[i]*constants[2+i%11]) for i in range(live)]+values[:live]
            case('live-homes-'+str(live),'\n'.join(body)+'\n',''.join(str(v)+'\n' for v in result).encode(),markers=True)
        for c in (2,3,4,5,8,9,256):
            source=f'main argc argv:\n    x: argc * 9223372036854775807\n    print x * {c}\n'
            case('checked-overflow-'+str(c),source,b'',trap=True)
        case('dead-checked-overflow','main argc argv:\n    x: argc * 9223372036854775807\n    unused: x * 2\n    print 42\n',b'',trap=True)
        needed={2,3,4,5,8,9,16,64,256,65536,8388608}
        assert needed <= {v for d,s,v in forms},('unexercised strengths',needed-{v for d,s,v in forms})
        probe=encoder_probe(cc,tmp,core,values,constants)
        print('ok all-register encoder:',probe['encodings'],'encodings;',probe['exact_products'],'exact products',flush=True)
    result=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),dynamic_values=len(values),constants=constants,exact_products_per_lane=len(expected),emitted_forms=sorted(forms),encoder_probe=probe,cases=rows,passed=True)
    if args.output:(ROOT/args.output).write_text(json.dumps(result,indent=2)+'\n')
    print(f'{len(rows)}/{len(rows)} multiply-strength cases, {len(expected)} exact products per lane; all source/destination home pairs')
    return 0

if __name__=='__main__':raise SystemExit(main())
