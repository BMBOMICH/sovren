#!/usr/bin/env python3
"""Compare bounded DFA, scalar filter and Thompson matching on both ISAs.

All inputs end at an inaccessible page, including empty inputs. Python checks
short cases with absolute end anchors; retained NFA checks cover longer inputs
without Python backtracking. No throughput fixture or threshold is changed.
"""
from pathlib import Path
import sys,struct,subprocess,random,re,json,hashlib,os,tempfile
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/fast'))
os.chdir(ROOT)
from agent2_lz4 import IO
from rehost_arm64 import rehost
root=ROOT
area=tempfile.TemporaryDirectory(prefix='sov-regex-differential-')
tmp=Path(area.name)
compiler=Path(os.environ.get('SOVREN_TEST_COMPILER',str(ROOT/'compilers/linux/compiler'))).resolve()
arm_src=tmp/'arm-compiler.sov';arm_src.write_text(rehost((root/'tools/fast/native_core_arm64.sov').read_text()))
arm_cc=tmp/'arm-compiler'
subprocess.run([compiler,arm_src,'-o',arm_cc,'--unsafe','--allow-fs'],check=True,capture_output=True)
source='use regex\nuse chacha20\n'+IO+'''main:
    unsafe:
        h: _sov_alloc(32)
        as long as readn(h,16) is 1
            pn: peek_i64(h,0)
            count: peek_i64(h,8)
            pattern: _sov_alloc(pn + 1)
            readn(pattern,pn)
            poke_byte(pattern,pn,0)
            ctx: rx_compile(pattern)
            if ctx is 0
                return 3
            poke_i64(h,0,peek_i64(ctx,8))
            poke_i64(h,8,peek_i64(ctx,120))
            poke_i64(h,16,peek_i64(ctx,96))
            poke_i64(h,24,peek_i64(ctx,136))
            send(h,32)
            repeat count:
                readn(h,8)
                n: peek_i64(h,0)
                base: syscall(9,0,8192,3,34,0 - 1,0)
                if base < 0
                    return 4
                if syscall(10,base + 4096,4096,0,0,0,0) is not 0
                    return 5
                text: base + 4096 - n
                readn(text,n)
                poke_i64(h,0,rx_contains(ctx,text,n))
                skip: peek_i64(ctx,136)
                if skip is not 0
                    have: peek_i64(skip,56)
                    poke_i64(skip,56,0)
                    poke_i64(h,16,rx_contains(ctx,text,n))
                    poke_i64(skip,56,have)
                if not
                    poke_i64(h,16,rx_contains(ctx,text,n))
                poke_i64(h,8,rx_contains_nfa(ctx,text,n))
                send(h,24)
                syscall(11,base,8192,0,0,0,0)
        return 0
'''
rng=random.Random(20261207)
atoms=[b'a',b'b',b'.',b'[a-c]',b'[^a-z]',b'[A-Z]',b'\x80',b'[\x80-\xff]',b'\\n',b'\\t',b'\\.']
patterns=[b'',b'^',b'$',b'^$',b'(^a|b$)',b'(^|a)b',b'a($|b)',b'^^a$$',b'()?',b'(a?)*',b'(|a)*$',b'a'*31,b'a'*30+b'b+',b'a'*32,b'(a|b)*a'+b'(a|b)'*8]
for _ in range(100):
    p=b''
    for _ in range(rng.randint(1,5)):
        a=rng.choice(atoms)
        if rng.randrange(3)==0:a=b'('+a+b'|'+rng.choice(atoms)+b')'
        p+=a+rng.choice([b'',b'',b'?',b'*',b'+'])
    patterns.append(rng.choice([b'',b'^'])+p+rng.choice([b'',b'$']))
texts=[b'',b'a',b'ab',b'\n',b'\x00',b'\xff',b'x'*7+b'A',b'x'*8+b'A',b'x'*31+b'A',b'x'*32+b'A',b'x'*127+b'needle',b'a'*64+b'b',b'ab'*32,b'\x80'*31+b'\xff']
texts += [bytes(rng.choice(b'abxyzAZ09\n\t\x00\x80\xff') for _ in range(rng.randrange(0,130))) for _ in range(25)]
payload=b''
expected=[]
def absolute_pattern(p):
    out=bytearray();escaped=False;in_class=False
    for c in p:
        if escaped:
            out.append(c);escaped=False
        elif c==92:
            out.append(c);escaped=True
        elif c==91:
            out.append(c);in_class=True
        elif c==93:
            out.append(c);in_class=False
        elif c==36 and not in_class:
            out.extend(b'\\Z')
        else:out.append(c)
    return bytes(out)
for p in patterns:
    payload+=struct.pack('<qq',len(p),len(texts))+p
    for t in texts:payload+=struct.pack('<q',len(t))+t
    expected.append([int(re.search(absolute_pattern(p),t) is not None) if len(t)<=8 else None for t in texts])
rows=[]
for lane,cc,runner in [('x86',compiler,[]),('arm64',arm_cc,['qemu-aarch64'])]:
    s=source if lane=='x86' else source.replace('syscall(0,0,','syscall(63,0,').replace('syscall(1,1,','syscall(64,1,').replace('syscall(9,','syscall(222,').replace('syscall(10,','syscall(226,').replace('syscall(11,','syscall(215,')
    src=tmp/(lane+'.sov');src.write_text(s);out=tmp/lane
    build=subprocess.run([cc,src,'-o',out],capture_output=True)
    assert build.returncode==0,(lane,build.returncode,build.stderr,build.stdout)
    proc=subprocess.run([*runner,out],input=payload,capture_output=True,timeout=60)
    assert proc.returncode==0,(lane,proc.returncode,proc.stderr,proc.stdout[:32])
    at=0;counts=[]
    for i,p in enumerate(patterns):
        nodes,states,table,skip=struct.unpack_from('<4q',proc.stdout,at);at+=32
        counts.append(dict(pattern_hex=p.hex(),nodes=nodes,dfa_states=states,dfa=bool(table),skip=bool(skip)))
        for j,t in enumerate(texts):
            dfa,nfa,scalar=struct.unpack_from('<3q',proc.stdout,at);at+=24
            assert dfa==nfa==scalar and (expected[i][j] is None or dfa==expected[i][j]),(lane,p,t,dfa,nfa,expected[i][j])
    assert at==len(proc.stdout)
    assert counts[11]['nodes']==63 and counts[11]['dfa']
    assert counts[12]['nodes']==64 and counts[12]['dfa']
    assert counts[13]['nodes']==65 and not counts[13]['dfa']
    assert counts[14]['nodes']<=64 and not counts[14]['dfa'],counts[14]
    rows.append(dict(lane=lane,compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),image_sha256=hashlib.sha256(out.read_bytes()).hexdigest(),checks=len(patterns)*len(texts),patterns=counts,passed=True))
    print(lane,len(patterns)*len(texts),'DFA/NFA comparisons with bounded Python controls',flush=True)
print(json.dumps(dict(schema=1,rows=rows,guard_pages=True,forced_scalar_filter=True,passed=True)))
area.cleanup()
