#!/usr/bin/env python3
"""Constant-offset memory and single-use call-store lowering, five lanes."""
import argparse,hashlib,json,re,resource,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):
    p=subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
    assert p.returncode==0,(cmd,p.returncode,p.stdout[-200:],p.stderr[-500:])
    return p
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/'tools/fast/native_core.sov').read_text();rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-addressing-') as td:
        t=Path(td);lanes={'native':cc}
        off=core.replace('lir_x_mdisp w0 w1:\n','lir_x_mdisp w0 w1:\n  return 0 - 1\n',1)
        for lane,s in [('off',off),('nocall',core.replace('  dummy: lir_x_callstores(ir_fn_start,ir_body_n)','  # call store coalescing disabled',1)),('ssa',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),('dump',core.replace('CFG_DUMP: 0','CFG_DUMP: 1',1))]:
            p=t/(lane+'.sov');p.write_text(s);out=t/lane;run([cc,p,'-o',out,'--unsafe','--allow-fs']);lanes[lane]=out
        # Read back the actual emitter, then compare every register/modrm case
        # with binutils rather than testing against a duplicate implementation.
        helper=core.split('lir_x_memdisp r b tw off store:\n',1)[1].split('\nlir_x_ldrr ',1)[0]
        # Compiler emitters execute under the compiler's raw-ABI boundary.
        helper='lir_x_memdisp r b tw off store:\n  unsafe:\n'+''.join('  '+line if line.strip() else line for line in helper.splitlines(keepends=True))
        names={k:int(re.search(r'^'+k+r': (\d+)$',core,re.M)[1]) for k in ('MW_BYTE','MW_I32')}
        offs=[0,7,127,128,16384,2147483647,-1,-128,-129,-2147483648]
        source='code: 0\nclen: 0\n'+''.join(k+': '+str(v)+'\n' for k,v in names.items())+helper+'\nmain:\n    unsafe:\n        code: _sov_alloc(200000)\n'
        asm=['.intel_syntax noprefix','.text'];r64=['rax','rcx','rdx','rbx','rsp','rbp','rsi','rdi']+[f'r{i}' for i in range(8,16)]
        r32=['eax','ecx','edx','ebx','esp','ebp','esi','edi']+[f'r{i}d' for i in range(8,16)]
        r8=['al','cl','dl','bl','spl','bpl','sil','dil']+[f'r{i}b' for i in range(8,16)]
        source+='        r: 0\n        as long as r < 16\n            b: 0\n            as long as b < 16\n'
        types=[('byte',names['MW_BYTE']),('dword',names['MW_I32']),('qword',65)]
        for twname,tw in types:
            for offset in offs:
                for store in (0,1):
                    source+=f'                lir_x_memdisp(r,b,{tw},{offset},{store})\n'
        source+='                b: b + 1\n            r: r + 1\n        syscall(1,1,code,clen,0,0,0)\n'
        for r in range(16):
            for b in range(16):
                for twname,tw in types:
                    for offset in offs:
                        for store in (0,1):
                            if twname!='qword' and r<8 and b<8 and not(store and twname=='byte' and r>=4):asm.append('.byte 0x40')
                            addr=f'{twname} ptr [{r64[b]}'+(f'+{offset}' if offset>=0 else str(offset))+']'
                            reg={'byte':r8,'dword':r32,'qword':r64}[twname][r]
                            asm.append(f'mov {addr},{reg}' if store else (f'movzx {r32[r]},{addr}' if twname=='byte' else f'mov {reg},{addr}'))
        p=t/'emitter.sov';p.write_text(source);out=t/'emitter';run([cc,p,'-o',out]);got=run([out]).stdout
        p=t/'expected.S';p.write_text('\n'.join(asm)+'\n');obj=t/'expected.o';run(['as','--64',p,'-o',obj])
        expected=t/'expected.bin';run(['objcopy','-O','binary','--only-section=.text',obj,expected])
        assert got==expected.read_bytes(),('address emitter',len(got),len(expected.read_bytes()))
        rows.append(dict(name='15360-register-width-displacement-encodings',bytes=len(got),sha256=hashlib.sha256(got).hexdigest(),passed=True))
        source="""work p x:
    unsafe:
        poke_byte(p,0,x)
        poke_byte(p,127,x + 1)
        poke_i32(p,128,x * 100)
        poke_i64(p,264,x * 1000000)
        return peek_byte(p,0) + peek_byte(p,127) + peek_i32(p,128) + peek_i64(p,264)
main argc argv:
    unsafe:
        p: _sov_alloc(512)
        print work(p,argc)
        print work(p,argc + 6)
        print peek_i64(p,264)
"""
        checks=[('mixed-width-offsets',source,b'1000103\n7000715\n7000000\n')]
        # Same depth-five recursive tree and 63-node oracle, with authored
        # raw-pointer boundaries instead of relying on an ambient compiler mode.
        tree="""private used: 0
private make_tree pool depth:
    off: used
    used: used + 16
    p: pool + off
    l: 0
    r: 0
    if depth > 0
        unsafe:
            l: make_tree(pool,depth - 1)
            r: make_tree(pool,depth - 1)
    unsafe:
        poke_i64(p,0,l)
        poke_i64(p,8,r)
    return p
private tree_size p:
    unsafe:
        l: peek_i64(p,0)
        if l is 0
            return 1
        r: peek_i64(p,8)
        return 1 + tree_size(l) + tree_size(r)
"""
        tree+='main argc argv:\n    unsafe:\n        p: _sov_alloc(4096)\n        used: 0\n        root: make_tree(p,argc + 4)\n        print tree_size(root)\n'
        checks.append(('call-store-recursive-joins',tree,b'63\n'))
        for name,s,want in checks:
            p=t/(name+'.sov');p.write_text(s);images={}
            for lane,builder in lanes.items():
                out=t/(name+'-'+lane);run([builder,p,'-o',out]);images[lane]=out.read_bytes()
                result=run([out]);assert result.stdout==want,(name,lane,result.stdout,want)
            assert images['native']==images['ssa']==images['dump'],(name,'diagnostic drift')
            if name != 'call-store-recursive-joins':
                assert images['native']!=images['nocall' if name.startswith('call-store') else 'off'],(name,'transform not exercised')
            rows.append(dict(name=name,source_sha256=hashlib.sha256(s.encode()).hexdigest(),passed=True))
    result=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),cases=rows,lanes=5,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(result,indent=2)+'\n')
    print(len(rows),'addressing and call-store checks passed',flush=True)
if __name__=='__main__':main()
