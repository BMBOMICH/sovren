#!/usr/bin/env python3
"""Explicit FMA differential: hardware and forced portable fallback vs libm.

Finite reference values are independently checked with exact Python Fractions.
Every child is serial, has a four-second timeout and inherits a 1 GiB cap.
"""
import argparse
from fractions import Fraction
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import random
import resource
import struct
import subprocess
import tempfile
from fixture_source import unsafe_tasks

ROOT=Path(__file__).resolve().parents[2] if Path(__file__).resolve().parent.name=='fast' else Path('/root/sovren_fast')
MASK=(1<<64)-1
def bits(x):return struct.unpack('<Q',struct.pack('<d',x))[0]
def number(x):return struct.unpack('<d',struct.pack('<Q',x))[0]
def signed(x):return x if x<1<<63 else x-(1<<64)
def nan(x):return x&0x7fffffffffffffff>0x7ff0000000000000

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    cc=ROOT/a.compiler
    fixed=[0,1<<63,1,(1<<63)|1,0x000fffffffffffff,0x0010000000000000,0x3fe0000000000000,0x3ff0000000000000,0xbff0000000000000,0x3ff0000000000001,0x7fefffffffffffff,0xffefffffffffffff]
    triples=list(itertools.product(fixed,repeat=3))
    specials=[0x7ff0000000000000,0xfff0000000000000,0x7ff0000000000001,0x7ff8000000001234]
    for x in specials:
        for y in fixed[::2]+specials:
            triples.extend([(x,y,0),(x,0,y),(0,x,y),(y,x,0xbff0000000000000)])
    rng=random.Random(0xf6a2601)
    triples.extend(tuple(rng.getrandbits(64) for _ in range(3)) for _ in range(384))
    for _ in range(128):
        x=number((rng.getrandbits(52))|0x3ff0000000000000)
        y=number((rng.getrandbits(52))|0x3ff0000000000000)
        triples.append((bits(x),bits(y),bits(-(x*y))))
    triples.extend([(bits(1+2**-27),bits(1-2**-27),bits(-1.0)),(0x7fefffffffffffff,0x3ff0000000000001,0xffefffffffffffff)])
    def run(cmd):
        p=subprocess.run(list(map(str,cmd)),cwd=ROOT,capture_output=True,timeout=4)
        assert p.returncode==0,(cmd,p.returncode,p.stdout[:200],p.stderr[:300])
        return p.stdout
    with tempfile.TemporaryDirectory(prefix='sov-fma-',dir=os.environ.get('TMPDIR')) as td:
        tmp=Path(td)
        run(['python3',ROOT/'tools/fast/gen_fma.py','--check'])
        core=(ROOT/'tools/fast/native_core.sov').read_text()
        assert core.count('FMA_FORCE_SOFT: 0')==1
        src=tmp/'forced.sov';src.write_text(core.replace('FMA_FORCE_SOFT: 0','FMA_FORCE_SOFT: 1',1))
        forced=tmp/'forced';run([cc,src,'-o',forced,'--unsafe','--allow-fs'])
        csrc=tmp/'ref.c';cbin=tmp/'ref'
        csrc.write_text('''#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <math.h>
static const uint64_t cases[][3]={
'''+''.join('{'+','.join(f'UINT64_C(0x{x:016x})' for x in t)+'},\n' for t in triples)+'''};
int main(void){for(unsigned i=0;i<sizeof(cases)/sizeof(cases[0]);i++){
 double a,b,c,r;uint64_t out;memcpy(&a,&cases[i][0],8);memcpy(&b,&cases[i][1],8);memcpy(&c,&cases[i][2],8);
 r=fma(a,b,c);memcpy(&out,&r,8);if(fwrite(&out,8,1,stdout)!=1)return 2;
}return 0;}
''')
        run(['gcc','-O2','-fno-builtin-fma',csrc,'-o',cbin,'-lm'])
        reference=run([cbin]);assert len(reference)==len(triples)*8
        expected=list(struct.unpack('<'+'Q'*len(triples),reference))
        exact_checked=0
        for t,got in zip(triples,expected):
            fs=list(map(number,t))
            if not all(map(math.isfinite,fs)):continue
            exact=Fraction.from_float(fs[0])*Fraction.from_float(fs[1])+Fraction.from_float(fs[2])
            if exact==0:
                sign=((t[0]^t[1])&t[2])>>63 if fs[0]*fs[1]==0 and fs[2]==0 else 0
                want=sign<<63
            else:
                try:want=bits(float(exact))
                except OverflowError:want=bits(math.copysign(math.inf,1 if exact>0 else -1))
            assert want==got,('libm vs exact rational',t,hex(got),hex(want))
            exact_checked+=1
        results={}
        for lane,compiler in [('native',cc),('forced-soft',forced)]:
            capsrc=tmp/'cap.sov';capout=tmp/'cap'
            capsrc.write_text(unsafe_tasks('main:\n    print hw_fma_have()\n'))
            run([compiler,capsrc,'-o',capout]);cap=run([capout]).strip()
            assert cap in (b'0',b'1'),cap
            if lane=='forced-soft':assert cap==b'0'
            count=0
            for offset in range(0,len(triples),96):
                chunk=triples[offset:offset+96]
                source='use f64\nmain:\n'+''.join('    print f64_fma('+', '.join(str(signed(x)) for x in t)+')\n' for t in chunk)
                src=tmp/'case.sov';out=tmp/'case';src.write_text(unsafe_tasks(source))
                run([compiler,src,'-o',out])
                data=run([out]).splitlines();assert len(data)==len(chunk),(lane,offset,len(data))
                for j,line in enumerate(data):
                    got=int(line)&MASK;want=expected[offset+j]
                    assert (nan(got) and nan(want)) or got==want,(lane,offset+j,tuple(hex(x) for x in chunk[j]),hex(got),hex(want))
                count+=len(chunk)
            # An explicit FMA may fuse; ordinary operations still round twice.
            src=tmp/'separate.sov';out=tmp/'separate'
            t=triples[-2]
            src.write_text(unsafe_tasks('use f64\nmain:\n    print f64_fma('+', '.join(str(signed(x)) for x in t)+')\n    print f64_add(f64_mul('+str(signed(t[0]))+', '+str(signed(t[1]))+'), '+str(signed(t[2]))+')\n'))
            run([compiler,src,'-o',out]);values=run([out]).splitlines()
            assert int(values[0])&MASK==expected[-2] and int(values[1])==0,(lane,values)
            # Calls retain left-to-right effects and free their own scratch,
            # including repeated calls made below another task's arena scope.
            src=tmp/'calls.sov';out=tmp/'calls'
            source='use f64\nmark tag value:\n    print tag\n    return value\n'
            source+='nested x:\n    return f64_fma(x, 4613937818241073152, 4616189618054758400)\n'
            source+='main:\n    print f64_fma(mark(1, 4611686018427387904), mark(2, 4613937818241073152), mark(3, 4616189618054758400))\n'
            source+='    i: 0\n    value: 0\n    as long as i < 4096\n        value: nested(4611686018427387904)\n        i: i + 1\n    print i\n    print value\n'
            src.write_text(unsafe_tasks(source));run([compiler,src,'-o',out])
            assert run([out])==b'1\n2\n3\n4621819117588971520\n4096\n4621819117588971520\n',lane
            results[lane]={'cases':count,'capability':int(cap),'no_implicit_contraction':True,'argument_order_and_nested_repeated_calls':4096}
            print(lane,count,'exact FMA cases, capability',cap.decode(),flush=True)
        result={'compiler_sha256':hashlib.sha256(cc.read_bytes()).hexdigest(),'triples_sha256':hashlib.sha256(json.dumps(triples).encode()).hexdigest(),'cases_per_lane':len(triples),'finite_libm_results_checked_against_exact_rationals':exact_checked,'reference_flags':['-O2','-fno-builtin-fma','-lm'],'results':results}
        result['source_sha256']={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ['tools/fast/native_core.sov','library/core/fma.sov','tools/fast/kernels_fma.S']}
        print(json.dumps(result,indent=2))
        if a.output:Path(a.output).write_text(json.dumps(result,indent=2)+'\n')

if __name__=='__main__':main()
