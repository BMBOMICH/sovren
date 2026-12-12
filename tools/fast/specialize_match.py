#!/usr/bin/env python3
"""C3b pure-call specialization and native match semantic/structural gate.

Builds a private diagnostic compiler, checks that inlining/specialization
actually fires, and verifies diagnostic and shipped output bytes are identical.
All children are serial, have four-second timeouts and inherit the 1 GiB cap.
Fixtures and images are removed on exit; no translation/result cache exists.
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import resource
import subprocess
import tempfile
from fixture_source import unsafe_tasks

ROOT=Path(__file__).resolve().parents[2]

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--compiler',default='compilers/linux/compiler')
    ap.add_argument('--output')
    a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    with tempfile.TemporaryDirectory(prefix='sov-specialize-',dir=os.environ.get('TMPDIR')) as td:
        tmp=Path(td)
        rows=[]
        core=(ROOT/'tools/fast/native_core.sov').read_text()
        dump_source=tmp/'compiler.dump.sov'
        dump_source.write_text(core.replace('IPS_DUMP: 0','IPS_DUMP: 1',1))
        dump=tmp/'compiler.dump'
        p=subprocess.run([str(ROOT/a.compiler),str(dump_source),'-o',str(dump),'--unsafe','--allow-fs'],cwd=ROOT,capture_output=True,timeout=4)
        assert p.returncode==0,('diagnostic compiler',p.returncode,p.stderr)
        def case(name,source,expected,*,reject=False,trap=False,args=(),structural=None):
            src=tmp/(name+'.sov'); out=tmp/name
            src.write_text(unsafe_tasks(source))
            p=subprocess.run([str(ROOT/a.compiler),str(src),'-o',str(out)],cwd=ROOT,capture_output=True,timeout=4)
            if reject:
                assert p.returncode==2,(name,p.returncode,p.stderr)
                rows.append({'name':name,'rejected':True,'pass':True})
                print('ok',name,'rejected')
                return
            assert p.returncode==0,(name,p.returncode,p.stdout,p.stderr)
            if structural:
                instrumented=tmp/(name+'.dump')
                p=subprocess.run([str(dump),str(src),'-o',str(instrumented)],cwd=ROOT,capture_output=True,timeout=4)
                assert p.returncode==0,(name,'diagnostic build',p.stderr)
                counts=[int(x) for x in p.stdout.split()]
                pairs=[counts[i+1:i+3] for i in range(0,len(counts)-2,3) if counts[i]==909]
                got=tuple(max((pair[j] for pair in pairs),default=0) for j in (0,1))
                assert all(x>=y for x,y in zip(got,structural)),(name,'optimizer did not fire',got,structural)
                assert instrumented.read_bytes()==out.read_bytes(),(name,'diagnostics changed image')
            p=subprocess.run([str(out),*args],cwd=ROOT,capture_output=True,timeout=4)
            if trap:
                assert p.returncode<0,(name,p.returncode,p.stdout,p.stderr)
            else:
                assert p.returncode==0 and p.stdout==expected.encode(),(name,p.returncode,p.stdout,p.stderr)
            rows.append({'name':name,'source_sha256':hashlib.sha256(source.encode()).hexdigest(),'pass':True})
            print('ok',name)
        pure='''choose x mode:
    if mode is 1
        return x + 7
    return x * 3
add a b:
    c: a + b
    return c * 2
main argc argv:
    a: 10
    print choose(a, 1)
    print choose(4, 0)
    print add(argc, 20)
'''
        case('pure-inline-and-branches',pure,'17\n12\n42\n',structural=(1,2))
        partial=pure.replace('print add(argc, 20)','print choose(argc, 1)\n    print choose(argc, 0)\n    print add(argc, 20)')
        case('partial-constant-branches',partial,'17\n12\n8\n3\n42\n',structural=(3,2))
        effects='''mark x:
    print x
    return x
add a b:
    return a + b
main:
    print add(mark(3), mark(4))
'''
        case('inline-argument-order',effects,'3\n4\n7\n',structural=(1,0))
        traps='''divide x d:
    return x / d
main:
    print divide(1, 0)
'''
        case('specialization-preserves-trap',traps,'',trap=True)
        overflow='''inc x:
    return x + 1
main:
    print inc(9223372036854775807)
'''
        case('inline-checked-overflow',overflow,'',trap=True,structural=(1,0))
        alias='''change p:
    poke_i64(p, 0, 9)
    return 0
identity x:
    return x
main:
    x: 3
    p: addr_of x
    change(p)
    print identity(x)
'''
        case('address-taken-local-facts',alias,'9\n')
        with tempfile.NamedTemporaryFile(mode='w',dir=ROOT/'library',prefix='ips_',suffix='.sov') as module:
            module.write('module_add a b:\n    return a + b\n')
            module.flush()
            imported=f'use {Path(module.name).stem}\nmain argc argv:\n    print module_add(argc, 41)\n'
            case('cross-module-body-inline',imported,'42\n',structural=(1,0))
        with tempfile.NamedTemporaryFile(mode='w',dir=ROOT/'library',prefix='ips_',suffix='.sov') as module:
            module.write('private module_secret x:\n    return x + 1\n')
            module.flush()
            imported=f'use {Path(module.name).stem}\nmain:\n    print module_secret(1)\n'
            case('cross-module-private-rejected',imported,'',reject=True)
        with tempfile.NamedTemporaryFile(mode='w',dir=ROOT/'library',prefix='ips_',suffix='.sov') as module:
            module.write('public_target x:\n    return x + 1\nprivate module_secret x:\n    return public_target(x)\n')
            module.flush()
            imported=f'use {Path(module.name).stem}\nmain:\n    print module_secret(1)\n'
            case('private-forward-wrapper-rejected',imported,'',reject=True)
        private_runtime="""private Bias: 7
private allocate n:
    p: _sov_heap_alloc(n)
    poke_i64(p, 0, Bias)
    result: peek_i64(p, 0)
    _sov_free(p)
    return result
private dead_private:
    print 999
    return 0
public_entry n:
    return allocate(n)
main:
    print public_entry(32)
"""
        case('private-runtime-reachability',private_runtime,'7\n')
        with tempfile.NamedTemporaryFile(mode='w',dir=ROOT/'library',prefix='ips_',suffix='.sov') as module:
            module.write(unsafe_tasks(private_runtime[:private_runtime.index('main:')]))
            module.flush()
            imported=f'use {Path(module.name).stem}\nmain:\n    print public_entry(32)\n'
            case('module-private-runtime-reachability',imported,'7\n')
        basic='''enum Color:
    Red
    Green
    Blue
pick value:
    c: Red
    if value is 1
        c: Green
    if value is 2
        c: Blue
    match c:
        Red:
            return 10
        Green:
            return 20
        Blue:
            return 30
main:
    print pick(0)
    print pick(1)
    print pick(2)
'''
        case('enum-table',basic,'10\n20\n30\n')
        case('negative-catchall',basic.replace('    match c:', '    c: value\n    match c:').replace('        Blue:', '        _:' ).replace('print pick(0)','print pick(0 - 1)'),'30\n20\n30\n')
        invalid=basic.replace('    match c:', '    poke_i64(addr_of c, 0, value)\n    match c:')
        case('enum-corrupt-negative-trap',invalid.replace('print pick(0)','print pick(0 - 1)'),'',trap=True)
        case('enum-corrupt-high-trap',invalid.replace('print pick(0)','print pick(3)'),'',trap=True)
        case('missing-arm',basic.replace('        Blue:\n            return 30\n',''),'',reject=True)
        case('duplicate-arm',basic.replace('        Blue:','        Red:'),'',reject=True)
        catch='''enum Choice:
    A
    B
    C
main:
    c: C
    match c:
        _:
            print 99
        A:
            print 1
    print 42
'''
        case('catchall-first',catch,'99\n42\n')
        case('catchall-specific-first',catch.replace('c: C','c: A'),'1\n42\n')
        nested='''enum Outer:
    OA
    OB
enum Inner:
    IA
    IB
main:
    o: OA
    i: IB
    match o:
        OA:
            match i:
                IA:
                    print 1
                IB:
                    print 2
            print 3
        OB:
            print 4
    print 5
'''
        case('nested-table',nested,'2\n3\n5\n')
        case('wrong-owner',nested.replace('        OB:','        IB:'),'',reject=True)
        case('arm-inline-body-rejected',catch.replace('        A:\n            print 1','        A: print 1'),'',reject=True)
        leave='''enum Flag:
    Yes
    No
main:
    i: 0
    flag: Yes
    as long as i < 10
        match flag:
            Yes:
                i: i + 1
                leave
            No:
                print 99
        print 98
    print i
'''
        case('leave-outer-loop',leave,'1\n')
        defer='''show n:
    print n
main:
    c: Red
    match c:
        Red:
            defer show(7)
            print 1
        Green:
            defer show(8)
            print 2
        Blue:
            print 3
    print 9
'''
        case('arm-local-defer',basic[:basic.index('pick value:')]+defer,'1\n7\n9\n')
        case('second-arm-local-defer',(basic[:basic.index('pick value:')]+defer).replace('c: Red','c: Green'),'2\n8\n9\n')
        case('blank-comment-lines',catch.replace('        A:', '\n        # arm comment\n        A:'),'99\n42\n')
        many='enum Many:\n'+''.join(f'    V{i}\n' for i in range(64))
        many+='main:\n    c: V63\n    match c:\n'+''.join(f'        V{i}:\n            print {i}\n' for i in range(64))+'    print 99\n'
        case('64-entry-relaxed-table',many,'63\n99\n')
        constants='''Low: 0 - 2
High: 1000
main:
    n: Low
    match n:
        Low:
            print 1
        High:
            print 2
        _:
            print 3
    print 9
'''
        case('sparse-signed-constants',constants,'1\n9\n')
        case('sparse-catchall',constants.replace('n: Low','n: 77'),'3\n9\n')
        constants=constants.replace('High: 1000','High: 0 - 1')
        case('dense-negative-constants',constants,'1\n9\n')
        case('dense-negative-last',constants.replace('n: Low','n: High'),'2\n9\n')
        case('dense-negative-default',constants.replace('n: Low','n: 1'),'3\n9\n')
        print(f'{len(rows)}/{len(rows)} specialization/match cases passed')
        if a.output:
            Path(a.output).write_text(json.dumps({'compiler_sha256':hashlib.sha256((ROOT/a.compiler).read_bytes()).hexdigest(),'cases':rows},indent=2)+'\n')

if __name__=='__main__':
    main()
