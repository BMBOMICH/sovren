#!/usr/bin/env python3
"""Parallel ABI copies: every six-register permutation, duplicates and stack arg."""
import argparse, hashlib, itertools, json, resource, subprocess, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
CALL='                dummy: lir_x_callargs(lxe_ac,lxe_k)\n'
OLD='''      lxe_j: 0
      as long as lxe_j < lxe_ac
        lir_x_get((peek_i32(arena + IR_ARG_AT,lxe_k * 4) + 1))
        poke_byte(code,clen,80)
        clen: clen + 1
        lxe_k: peek_i32(arena + IR_ARG_PV,lxe_k * 4) - 1
        lxe_j: lxe_j + 1
      lxe_j: 0
      as long as lxe_j < lxe_ac
        if lxe_j < 6
          dummy: pop_reg(lxe_j)
        lxe_j: lxe_j + 1
'''
OLD=''.join('          '+line if line.strip() else line for line in OLD.splitlines(True))
def run(cmd):
    return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def fixture():
    source='''sink a b c d e f g:
    unsafe:
        ignored: syscall(39,0,0,0,0,0,0)
    return a + b * 10 + c * 100 + d * 1000 + e * 10000 + f * 100000 + g * 1000000
'''
    permutations=list(itertools.permutations(range(6)))
    permutations += [(0,0,1,1,2,2),(5,5,5,5,5,5),(1,0,3,2,5,4)]
    expected=[]
    for i,order in enumerate(permutations):
        args=','.join('abcdef'[j] for j in order)
        source+=f'perm{i} a b c d e f g:\n    unsafe:\n        return sink({args},g)\n'
        expected.append(sum((j+1)*10**k for k,j in enumerate(order))+7000000)
    source+='main argc argv:\n    unsafe:\n'
    args=','.join('argc'+(' + '+str(j) if j else '') for j in range(7))
    source+=''.join(f'        print perm{i}({args})\n' for i in range(len(permutations)))
    return source,''.join(str(n)+'\n' for n in expected),len(permutations)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/'tools/fast/native_core.sov').read_text();assert core.count(CALL)==1;rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-call-arguments-') as td:
        t=Path(td);lanes={'native':cc}
        for lane,source in [('stack',core.replace(CALL,OLD)),('ssa',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),('dump',core.replace('CFG_DUMP: 0','CFG_DUMP: 1',1))]:
            src=t/(lane+'.sov');src.write_text(source);out=t/lane
            p=run([cc,src,'-o',out,'--unsafe','--allow-fs']);assert p.returncode==0,(lane,p.returncode,p.stderr[-500:]);lanes[lane]=out
        def case(name,source,want,count,selected=True):
            src=t/(name+'.sov');src.write_text(source);images={}
            for lane,builder in lanes.items():
                out=t/(name+'-'+lane);p=run([builder,src,'-o',out]);assert p.returncode==0,(name,lane,'compile',p.returncode,p.stderr[-500:])
                images[lane]=out.read_bytes();p=run([out]);assert p.returncode==0 and p.stdout==want.encode(),(name,lane,p.returncode,p.stdout[:500],p.stderr)
            assert images['native']==images['ssa']==images['dump'],(name,'diagnostic byte drift')
            assert (images['native']!=images['stack'])==selected,(name,'parallel-copy selection',selected)
            rows.append(dict(name=name,source_sha256=hashlib.sha256(source.encode()).hexdigest(),cases=count,passed=True));print('ok',name,count,flush=True)
        source,want,count=fixture();case('all-register-permutations-plus-stack-and-duplicates',source,want,count)
        cycle='''rotate n a b c d e:
    if n <= 0
        return a + b * 10 + c * 100 + d * 1000 + e * 10000
    return rotate(n - 1,b,c,d,e,a)
main argc argv:
    print rotate(argc + 10000,1,2,3,4,5)
'''
        case('self-tail-cycle-reuses-frame',cycle,'15432\n',1)
        for arity in range(8):
            params=' '.join('abcdefg'[:arity]);expr=' + '.join(f'{p} * {10**i}' for i,p in enumerate('abcdefg'[:arity])) or '19'
            source=f'sink {params}:\n    unsafe:\n        ignored: syscall(39,0,0,0,0,0,0)\n    return {expr}\nmain argc argv:\n    unsafe:\n        print sink('+','.join('argc + '+str(i) for i in range(arity))+')\n'
            want=str(sum((i+1)*10**i for i in range(arity)) if arity else 19)+'\n'
            case('arity-'+str(arity),source,want,1,arity>0)
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),lanes=4,cases=rows,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print('723 register permutations/duplicates, stack argument, tail cycle and all arities')
if __name__=='__main__':main()