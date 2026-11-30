#!/usr/bin/env python3
"""Fresh-process slice lifetime, secret-fault, rollover and IEEE-width checks.

All compiler/executable children have timeout -k 2s 15s; caller owns the WSL
flock and AS cap. No persistent caches or alternate compiler modes are used.
"""
import argparse, hashlib, json, math, os, random, resource, struct, subprocess, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def run(cmd,**kw):
    return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],capture_output=True,timeout=18,**kw)
def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--lane',choices=['x86','arm'],required=True)
    a.add_argument('--compiler',required=True)
    a.add_argument('--section',choices=['rollover','faults','widths'],required=True)
    a.add_argument('--output',type=Path)
    args=a.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=(ROOT/args.compiler).resolve();prefix=[] if args.lane=='x86' else ['qemu-aarch64'];checks=[]
    with tempfile.TemporaryDirectory(prefix='sov-agent4-deep-',dir=os.environ.get('TMPDIR')) as td:
        td=Path(td)
        def case(name,src,want=b'',code=0):
            source,out=td/(name+'.sov'),td/name;source.write_text(src)
            p=run([*prefix,cc,source,'-o',out],cwd=ROOT)
            assert p.returncode==0,(name,p.returncode,p.stderr)
            p=run([*prefix,out],cwd=ROOT)
            if (p.returncode,p.stdout)!=(code,want):
                got,expected=p.stdout.splitlines(),want.splitlines()
                mismatch=next((i for i,(x,y) in enumerate(zip(got,expected)) if x!=y),min(len(got),len(expected)))
                raise AssertionError(name,p.returncode,dict(index=mismatch,
                    got=got[mismatch:mismatch+1],want=expected[mismatch:mismatch+1],
                    source=src.splitlines()[mismatch+2:mismatch+3]),p.stderr[-500:])
            checks.append(dict(id=name,exit=code,output_sha256=hashlib.sha256(p.stdout).hexdigest()))
        if args.section=='rollover':
            case('segmented-nested-keep', '''main:
    unsafe:
        filler: _sov_bump_alloc(268435000)
        _sov_arena_save()
        _sov_arena_save()
        p: _sov_bump_alloc(8192)
        poke_i64(p,0,77)
        keep(p)
        _sov_arena_restore()
        _sov_arena_restore()
        print peek_i64(p,0)
        print _sov_arena_overflow_count()
        _sov_arena_save()
        q: _sov_bump_alloc(8192)
        poke_i64(q,0,99)
        _sov_arena_restore()
        print _sov_arena_overflow_count()
        print peek_i64(p,0)
        return 0
''',b'77\n1\n1\n77\n')
            case('segmented-explicit-release', '''main:
    unsafe:
        filler: _sov_bump_alloc(14680064)
        _sov_arena_save()
        p: _sov_bump_alloc(4194304)
        _sov_free(p)
        _sov_arena_restore()
        print _sov_arena_overflow_count()
        print _sov_arena_scopes()
        return 0
''',b'0\n0\n')
            case('checked-slices-cross-scope-and-table-growth', '''use core/slice
main:
    root: slice_new(8)
    bounds_poke(root,0,1,123)
    alias: root
    i: 0
    as long as i < 1100
        alias: slice_sub(root,0,8)
        print_check: bounds_i64(alias,0,1)
        if print_check is not 123
            return 90
        i: i + 1
    print bounds_i64(alias,0,1)
    print slice_free(root)
    return 0
''',b'123\n1\n')
        elif args.section=='faults':
            nr=9 if args.lane=='x86' else 222
            for tag,ending in [('trap','    trap()\n'),('overflow','    value: x + 1\n'),
                               ('segv','    unsafe:\n        print peek_i64(0,0)\n'),
                               ('integer-divide','    value: x / z\n')]:
                case('wipe-on-'+tag,f'''use sys
child p x z:
    unsafe:
        _sov_secret_lockdown(p,8)
{ending}    return 90
main:
    unsafe:
        p: syscall({nr},0,4096,3,33,0 - 1,0)
        if p < 0
            return 91
        poke_i64(p,0,165)
        pid: sys_fork()
        if pid is 0
            child(p,9223372036854775807,0)
            sys_exit(92)
        print sys_wait(pid)
        print peek_i64(p,0)
        return 0
''',b'19968\n0\n')
            case('wipe-on-stack-exhaustion',f'''use sys
recurse n:
    return recurse(n + 1) + 1
child p:
    unsafe:
        _sov_secret_lockdown(p,8)
    return recurse(0)
main:
    unsafe:
        p: syscall({nr},0,4096,3,33,0 - 1,0)
        if p < 0
            return 91
        poke_i64(p,0,165)
        pid: sys_fork()
        if pid is 0
            child(p)
            sys_exit(92)
        print sys_wait(pid)
        print peek_i64(p,0)
        return 0
''',b'19968\n0\n')
        elif args.section=='widths':
            case('all-binary16-roundtrips','''use f16
main:
    i: 0
    errors: 0
    as long as i < 65536
        expected: i
        if f16_is_nan(i)
            expected: bor(i,512)
        if f16_from_f64(f16_to_f64(i)) is not expected
            errors: errors + 1
        i: i + 1
    print errors
    return 0
''',b'0\n')
            case('binary32-roundtrips','''use f32
main:
    x: 0
    errors: 0
    i: 0
    as long as i < 65536
        expected: x
        if f32_is_nan(x)
            expected: bor(x,4194304)
        if f32_from_f64(f32_to_f64(x)) is not expected
            errors: errors + 1
        x: band(wrap_add(wrap_mul(x,1664525),1013904223),4294967295)
        i: i + 1
    print errors
    return 0
''',b'0\n')
            rng=random.Random(404)
            for width,fmt,eb,mb in [(16,'e',5,10),(32,'f',8,23)]:
                mask=(1<<width)-1;inf=((1<<eb)-1)<<mb
                def unpack(v):return struct.unpack('<'+fmt,v.to_bytes(width//8,'little'))[0]
                def pack(v):
                    try:return int.from_bytes(struct.pack('<'+fmt,v),'little')
                    except OverflowError:return inf | ((1<<(width-1)) if v<0 else 0)
                vals=[0,1,2,(1<<mb)-1,1<<mb,inf-1,inf,inf+1,inf+(1<<(mb-1)),1<<(width-1),(1<<(width-1))+1,mask]
                pairs=[(x,y) for x in vals for y in vals]+[(rng.getrandbits(width),rng.getrandbits(width)) for _ in range(240)]
                src=f'use f{width}\nmain:\n';want=[]
                for av,bv in pairs:
                    x,y=unpack(av),unpack(bv)
                    for op in ['add','sub','mul','div']:
                        try:z={'add':lambda:x+y,'sub':lambda:x-y,'mul':lambda:x*y,'div':lambda:x/y}[op]()
                        except ZeroDivisionError:
                            z=float('nan') if x==0 or x!=x or y!=y else (-float('inf') if (av ^ bv)>>(width-1) else float('inf'))
                        expected=pack(z)
                        # IEEE leaves NaN payload selection unspecified. Check
                        # the class; require every non-NaN result bit exactly.
                        if expected & ((1<<mb)-1)>0 and expected & inf==inf:
                            src+=f'    print f{width}_is_nan(f{width}_{op}({av},{bv}))\n';want.append(1)
                        else:
                            src+=f'    print f{width}_{op}({av},{bv})\n';want.append(expected)
                case(f'binary{width}-arithmetic-{len(want)}',src,b''.join(f'{v}\n'.encode() for v in want))
                # Narrow binary64 around exact halfway points, overflow and
                # the normal/subnormal boundary; compare every non-NaN bit.
                floats=[0.0,-0.0,float('inf'),-float('inf')]
                for exponent in (-(14 if width==16 else 126)-mb-1,
                                 -(14 if width==16 else 126),
                                 15 if width==16 else 127):
                    midpoint=math.ldexp(1.0,exponent)
                    floats.extend([midpoint, math.nextafter(midpoint,0.0),
                                   math.nextafter(midpoint,float('inf'))])
                floats.extend(struct.unpack('<d',rng.getrandbits(64).to_bytes(8,'little'))[0] for _ in range(256))
                src=f'use f{width}\nmain:\n';want=[]
                for value in floats:
                    raw=struct.unpack('<q',struct.pack('<d',value))[0]
                    if math.isnan(value):
                        src+=f'    print f{width}_is_nan(f{width}_from_f64({raw}))\n';want.append(1)
                    else:
                        src+=f'    print f{width}_from_f64({raw})\n';want.append(pack(value))
                for av,bv in pairs:
                    x,y=unpack(av),unpack(bv)
                    cmp=2 if math.isnan(x) or math.isnan(y) else (-1 if x<y else (1 if x>y else 0))
                    src+=f'    print f{width}_cmp({av},{bv})\n';want.append(cmp)
                for av in vals+[rng.getrandbits(width) for _ in range(256)]:
                    x=unpack(av)
                    root=math.sqrt(x) if x>=0 else float('nan')
                    if math.isnan(x) or math.isnan(root):
                        src+=f'    print f{width}_is_nan(f{width}_sqrt({av}))\n';want.append(1)
                    else:
                        src+=f'    print f{width}_sqrt({av})\n';want.append(pack(root))
                    src+=f'    print f{width}_neg({av})\n';want.append(av^(1<<(width-1)))
                    src+=f'    print f{width}_abs({av})\n';want.append(av&((1<<(width-1))-1))
                case(f'binary{width}-convert-compare-sqrt-sign-{len(want)}',src,b''.join(f'{v}\n'.encode() for v in want))

    result=dict(lane=args.lane,section=args.section,passed=True,checks=checks,compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),
                inputs={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [ROOT/'tools/fast/rt.sov',ROOT/'tools/fast/rt_arm64.sov',ROOT/'library/core/fnarrow.sov']},
                scope='ARM execution is QEMU, not native kernel/hardware qualification.')
    if args.output:args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))
if __name__=='__main__':main()
