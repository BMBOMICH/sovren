#!/usr/bin/env python3
# C3b-2b-1 counted loops: tails, alias guards, CPU fallback and exact FP.
# Sequential, bounded children, ephemeral generated inputs/outputs.
# CPU fallback is forced by patching a private test image's AVX2 test mask;
# the compiler has one public mode and gains no testing switch.
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import resource
import struct
import subprocess
import tempfile
from fixture_source import unsafe_tasks, relocated_core

ROOT=Path(__file__).resolve().parents[2]
CAP=bytes.fromhex('f7c320000000')
# hw_have has the same TEST EBX mask as the loop dispatch, followed by
# SETNE/MOVZX/RET. Exclude only that complete feature-probe instruction span
# when asserting whether a fixture's loops received a vector dispatch.
FEATURE_PROBE=bytes.fromhex('b80700000031c90fa2f7c3200000000f95c00fb6c05bc3')

def run(cmd):
    return subprocess.run([str(x) for x in cmd],cwd=ROOT,capture_output=True,timeout=4)

def i64(n):
    return (n+(1<<63))%(1<<64)-(1<<63)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--compiler',default=str(ROOT/'compilers/linux/compiler'))
    ap.add_argument('--output')
    a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-loop-') as td:
        tmp=Path(td)
        core=(ROOT/'tools/fast/native_core.sov').read_text()
        assert core.count('SSA_CHECK: 0')==1
        checked_src=tmp/'checked.sov'
        checked_src.write_text(relocated_core(core.replace('SSA_CHECK: 0','SSA_CHECK: 1')))
        checked=tmp/'checked'
        built=run([a.compiler,checked_src,'-o',checked,'--unsafe','--allow-fs'])
        assert built.returncode==0,('checked compiler',built.returncode,built.stderr)
        def case(name,body,expected,*,unsafe=False,vector=True,trap=False):
            src=tmp/(name+'.sov'); out=tmp/name
            # The explicit unchecked reference keeps the raw ABI; checked
            # fixtures use opaque owners with the same sizes and indices.
            lane_body = body.replace('_sov_slice_new(', '_sov_alloc(') if unsafe else body
            src.write_text(unsafe_tasks(lane_body))
            cmd=[a.compiler,src,'-o',out]+(['--unsafe'] if unsafe else [])
            built=run(cmd)
            assert built.returncode==0,(name,built.stderr.decode())
            data=out.read_bytes()
            checked_out=tmp/(name+'.checked')
            checked_build=run([checked,src,'-o',checked_out]+(['--unsafe'] if unsafe else []))
            assert checked_build.returncode==0,(name,'SSA build',checked_build.returncode,checked_build.stderr)
            assert checked_out.read_bytes()==data,(name,'SSA changed image')
            feature_probes=data.count(FEATURE_PROBE)
            count=data.count(CAP)-feature_probes
            if vector:
                assert count>0,(name,'no vector prefix')
            else:
                assert count==0,(name,'unexpected vector prefix')
            got=run([out])
            if trap:
                assert got.returncode<0,(name,got.returncode,got.stdout)
            else:
                assert got.returncode==0,(name,got.returncode,got.stderr)
                assert got.stdout==expected,(name,got.stdout[:200],expected[:200])
            if count:
                scalar=tmp/(name+'.scalar')
                scalar.write_bytes(data.replace(CAP,bytes.fromhex('f7c300000000')))
                scalar.chmod(0o755)
                fallback=run([scalar])
                if trap:
                    assert fallback.returncode<0,(name,'fallback did not trap')
                else:
                    assert fallback.returncode==0 and fallback.stdout==got.stdout,(name,'CPU fallback')
            rows.append({'name':name,'vector_prefixes':count,'runtime_feature_probes':feature_probes,'pass':True})
            print('ok  ',name,'prefixes',count)

        fill='''main:
    p: _sov_slice_new(2056)
    i: 0
    as long as i < 257
        bounds_poke(p, i, 257, i - 128)
        i: i + 1
    n: 0
    as long as n <= 257
        print reduce(p, n)
        n: n + 1
'''
        reduce='''reduce a n:
    s: 0
    i: 0
    as long as i < n
        s: s + bounds_i64(a, i, n)
        i: i + 1
    return s
'''
        expected=''.join(str(n*(n-1)//2-128*n)+'\n' for n in range(258)).encode()
        case('checked-reduction-all-tails',reduce+fill,expected)
        case('wrapping-reduction-all-tails',reduce+fill,expected,unsafe=True)
        positive=fill.replace('i - 128','i + 1')
        positive_want=''.join(str(n*(n+1)//2)+'\n' for n in range(258)).encode()
        case('checked-small-nonnegative-all-tails',reduce+positive,positive_want)
        limit_fill=fill.replace('i - 128','2147483647')
        limit_want=''.join(str(n*2147483647)+'\n' for n in range(258)).encode()
        case('checked-small-upper-bound-all-tails',reduce+limit_fill,limit_want)
        for value in (2147483648,-1,9223372036854775000):
            special='''main:
    p: _sov_slice_new(512)
    i: 0
    as long as i < 64
        bounds_poke(p,i,64,1)
        i: i + 1
    bounds_poke(p,16,64,VALUE)
    print reduce(p,64)
'''.replace('VALUE',str(value) if value>=0 else '0 - 1')
            case('checked-wide-block-rollback-'+str(value),reduce+special,(str(value+63)+'\n').encode())
        # The middle prefix overflows even though the final sum is representable.
        overflow='''reduce a n:
    s: 0
    i: 0
    as long as i < n
        s: s + bounds_i64(a, i, n)
        i: i + 1
    return s
main:
    p: _sov_slice_new(256)
    i: 0
    as long as i < 32
        bounds_poke(p, i, 32, 0)
        i: i + 1
    bounds_poke(p, 0, 32, 9223372036854775807)
    bounds_poke(p, 1, 32, 1)
    bounds_poke(p, 2, 32, 0 - 1)
    print reduce(p, 32)
'''
        case('checked-prefix-overflow',overflow,b'',trap=True)
        case('wrapping-overflow',overflow,b'9223372036854775807\n',unsafe=True)
        # Byte BCE has unit byte stride and does not receive an i64 SIB scale.
        # Explicit stores keep setup scalar so the image-wide CAP check still
        # detects accidental vectorization of the byte reduction itself.
        byte_init='\n'.join(f'    bounds_poke_byte(p, {i}, 2056, {i%256})' for i in range(257))
        byte=reduce.replace('bounds_i64','bounds_byte')+'''main:
    p: _sov_slice_new(2056)
'''+byte_init+'''
    n: 0
    as long as n <= 257
        print reduce(p, n)
        n: n + 1
'''
        want=''.join(str(sum(x%256 for x in range(n)))+'\n' for n in range(258)).encode()
        case('byte-bounds',byte,want,vector=False)

        for op in ('+', '*'):
            task=f'''map a b d n:
    i: 0
    as long as i < n
        poke_i32(d, i * 4, peek_i32(a, i * 4) {op} peek_i32(b, i * 4))
        i: i + 1
    return 0
'''
            body='''main:
    a: _sov_alloc(2048)
    b: _sov_alloc(2048)
    d: _sov_alloc(2048)
    i: 0
    as long as i < 257
        poke_i32(a, i * 4, i + 3)
        poke_i32(b, i * 4, i + 7)
        i: i + 1
    map(a, b, d, 257)
    i: 0
    as long as i < 257
        print peek_i32(d, i * 4)
        i: i + 1
'''
            vals=[((i+3)+(i+7) if op=='+' else (i+3)*(i+7))%(1<<32) for i in range(257)]
            case('u32-map-'+('add' if op=='+' else 'mul'),task+body,''.join(str(v)+'\n' for v in vals).encode(),unsafe=True)
        # Copy with exact aliases and both directions of partial overlap.
        task='''copy a d n:
    i: 0
    as long as i < n
        poke_i64(d, i * 8, peek_i64(a, i * 8))
        i: i + 1
    return 0
'''
        for offset in (0,1,-1,40):
            dest=8+offset*8 if offset>=0 else 0
            body=f'''main:
    p: _sov_alloc(1024)
    i: 0
    as long as i < 128
        poke_i64(p, i * 8, i)
        i: i + 1
    copy(p + 8, p + {dest}, 33)
    i: 0
    as long as i < 128
        print peek_i64(p, i * 8)
        i: i + 1
'''
            vals=list(range(128))
            for i in range(33): vals[dest//8+i]=vals[1+i]
            case('copy-alias-'+str(offset),task+body,''.join(str(v)+'\n' for v in vals).encode(),unsafe=True)

        # Same-task allocations and pointer expressions are forwarded SSA
        # snapshots. Their canonical definitions must be available before the
        # prefix, including inside another loop and at every vector tail.
        for count in (1,3,4,7,8,9,31,33,63):
            body=f"""main:
    a: _sov_alloc(512)
    d: _sov_alloc(512)
    i: 0
    as long as i < 64
        poke_i64(a, i * 8, i * 11)
        poke_i64(d, i * 8, 0 - 1)
        i: i + 1
    pass: 0
    as long as pass < 3
        i: 0
        as long as i < {count}
            poke_i64(d, i * 8, peek_i64(a, i * 8))
            i: i + 1
        pass: pass + 1
    i: 0
    as long as i < 64
        print peek_i64(d, i * 8)
        i: i + 1
"""
            want=[i*11 if i<count else -1 for i in range(64)]
            case('forwarded-copy-tail-'+str(count),body,''.join(str(v)+'\n' for v in want).encode())
        for offset in (0,1,-1,40):
            dest=8+offset*8 if offset>=0 else 0
            body=f"""main:
    p: _sov_alloc(1024)
    i: 0
    as long as i < 128
        poke_i64(p, i * 8, i)
        i: i + 1
    a: p + 8
    d: p + {dest}
    i: 0
    as long as i < 33
        poke_i64(d, i * 8, peek_i64(a, i * 8))
        i: i + 1
    i: 0
    as long as i < 128
        print peek_i64(p, i * 8)
        i: i + 1
"""
            want=list(range(128))
            for i in range(33): want[dest//8+i]=want[1+i]
            case('forwarded-copy-alias-'+str(offset),body,''.join(str(v)+'\n' for v in want).encode())
        moving="""main:
    p: _sov_alloc(1024)
    d: _sov_alloc(512)
    i: 0
    as long as i < 128
        poke_i64(p, i * 8, i)
        i: i + 1
    i: 0
    as long as i < 32
        poke_i64(d, i * 8, peek_i64(p, i * 8))
        p: p + 8
        i: i + 1
    i: 0
    as long as i < 32
        print peek_i64(d, i * 8)
        i: i + 1
"""
        case('mutating-pointer-no-vector',moving,''.join(str(i*2)+'\n' for i in range(32)).encode(),vector=False)

        # Compare all output bits, including subnormals, signed zero, infinity,
        # cancellation and NaN payloads, against the forced scalar image.
        rng=random.Random(0xC3B)
        values=[0,1,1<<63,0x7ff0000000000000,0xfff0000000000000,0x7ff8123456789abc,0x3ff0000000000000,0xbff0000000000000]
        values += [rng.getrandbits(64) for _ in range(56)]
        init='\n'.join(f'    poke_i64(a, {i*8}, {i64(v)})\n    poke_i64(b, {i*8}, {i64(values[(i+3)%64])})' for i,v in enumerate(values))
        for operation in ('f64_add','f64_sub','f64_mul','f64_div'):
            task=f'''use f64
map a b d n:
    i: 0
    as long as i < n
        poke_i64(d, i * 8, {operation}(peek_i64(a, i * 8), peek_i64(b, i * 8)))
        i: i + 1
    return 0
main:
    a: _sov_alloc(512)
    b: _sov_alloc(512)
    d: _sov_alloc(512)
'''+init+'''
    map(a, b, d, 63)
    i: 0
    as long as i < 63
        print peek_i64(d, i * 8)
        i: i + 1
'''
            src=tmp/'fp-ref.sov'; out=tmp/'fp-ref'
            src.write_text(unsafe_tasks(task))
            assert run([a.compiler,src,'-o',out,'--unsafe']).returncode==0
            data=out.read_bytes(); out.write_bytes(data.replace(CAP,bytes.fromhex('f7c300000000')))
            reference=run([out]); assert reference.returncode==0
            case(operation+'-bit-exact',task,reference.stdout,unsafe=True)
        for width,op in ((4,'*'),(8,'f64_add')):
            lanes=32//width
            lines=['use f64','pack a b d:']
            for i in range(lanes):
                e=f'peek_i32(a, {i*width}) * peek_i32(b, {i*width})' if width==4 else f'f64_add(peek_i64(a, {i*width}), peek_i64(b, {i*width}))'
                lines.append(f'    poke_i{width*8}(d, {i*width}, {e})')
            lines += ['    return 0','main:','    a: _sov_alloc(256)','    b: _sov_alloc(256)','    d: _sov_alloc(256)']
            for i in range(16):
                lines.append(f'    poke_i{width*8}(a, {i*width}, {3 if width==4 else 4607182418800017408})')
                lines.append(f'    poke_i{width*8}(b, {i*width}, {7 if width==4 else 4611686018427387904})')
            lines += ['    pack(a, b, d)']
            for i in range(lanes): lines.append(f'    print peek_i{width*8}(d, {i*width})')
            want=21 if width==4 else 4613937818241073152
            case('slp-'+str(width*8),'\n'.join(lines)+'\n',(str(want)+'\n').encode()*lanes,unsafe=True)
        sums='''use f64
reduce a b n:
    s: 0
    i: 0
    as long as i < n
        s: f64_add(s, f64_mul(peek_i64(a, i * 8), peek_i64(b, i * 8)))
        i: i + 1
    return s
main:
    a: _sov_alloc(512)
    b: _sov_alloc(512)
'''+init+'''
    n: 0
    as long as n <= 64
        print reduce(a, b, n)
        n: n + 1
'''
        src=tmp/'sum-ref.sov'; out=tmp/'sum-ref'
        src.write_text(unsafe_tasks(sums))
        assert run([a.compiler,src,'-o',out,'--unsafe']).returncode==0
        data=out.read_bytes(); out.write_bytes(data.replace(CAP,bytes.fromhex('f7c300000000')))
        reference=run([out]); assert reference.returncode==0
        case('ordered-fp-reduction-all-tails',sums,reference.stdout,unsafe=True)
        # A negative initial IV and a changed length must retain their traps.
        for name,task in (
            ('negative-iv',reduce.replace('i: 0','i: 0 - 1')),
            ('mutated-bound',reduce.replace('        i: i + 1','        n: n - 1\n        i: i + 1')),
        ):
            if name=='mutated-bound':
                task=task.replace('bounds_i64(a, i, n)','bounds_i64(a, i, 1)')
            body=task+'''main:
    p: _sov_slice_new(256)
    print reduce(p, 32)
'''
            case(name,body,b'',vector=False,trap=True)
    if a.output:
        Path(a.output).write_text(json.dumps({'compiler_sha256':hashlib.sha256(Path(a.compiler).read_bytes()).hexdigest(),'rows':rows,'passed':len(rows)},indent=2)+'\n')
    print(f'{len(rows)}/{len(rows)} loop-vector cases passed')

if __name__=='__main__': main()
