#!/usr/bin/env python3
"""Frameless entry versions: exact four-lane bytes, effects, scopes and traps."""
import argparse,hashlib,json,re,resource,subprocess,tempfile
from pathlib import Path
from fixture_source import unsafe_tasks
ROOT=Path(__file__).resolve().parents[2]
def run(cmd):return subprocess.run(['timeout','-k','2s','15s','bash','-c','"$@"; status=$?; exit "$status"','sov-entry-test',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/'tools/fast/native_core.sov').read_text();rows=[]
    # Entry guards survive until arl_apply, concurrently with its graph slabs.
    # The merged high-symbol self-host exposed an 864-byte overlap here.
    spans=[]
    for name,count in [('IR_LEAF_AT',8192),('IFW_T',8192),('ARL_HEAD',8192),
                       ('ARL_NEXT',8192),('ARL_FROM',8192),('ARL_QUEUE',8192)]:
        match=re.search(r'^'+name+r': ([0-9]+)$',core,re.M)
        assert match,name
        start=int(match[1]);spans.append((name,start,start+count*4))
    for i,(name,start,end) in enumerate(spans):
        for other,a0,a1 in spans[i+1:]:
            assert end<=a0 or a1<=start,(name,other,'scratch overlap')
    key='  lxo_fast: lir_x_entry_leaf(ir_fn_start,ir_body_n,lxo_arb,lxo_tid,lxo_mark)'
    assert core.count(key)==1
    with tempfile.TemporaryDirectory(prefix='sov-entry-leaf-') as td:
        t=Path(td);lanes={'native':cc}
        for lane,source in [('disabled',core.replace(key,'  lxo_fast: 0',1).replace('    dummy: lir_x_entry_path(ir_fn_start,ir_body_n,lxo_arb,lxo_tid,lxo_mark)','    dummy: 0',1)),('ssa',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),('dump',core.replace('CFG_DUMP: 0','CFG_DUMP: 1',1))]:
            src=t/(lane+'.sov');src.write_text(source);out=t/lane;p=run([cc,src,'-o',out,'--unsafe','--allow-fs']);assert p.returncode==0,(lane,p.returncode,p.stderr);lanes[lane]=out
        def case(name,source,want,changed=None,trap=False):
            src=t/(name+'.sov');src.write_text(unsafe_tasks(source));images={};codes={}
            for lane,builder in lanes.items():
                out=t/(name+'-'+lane);p=run([builder,src,'-o',out]);assert p.returncode==0,(name,lane,'compile',p.returncode,p.stderr);images[lane]=out.read_bytes();p=run([out]);codes[lane]=p.returncode
                assert p.stdout==want.encode(),(name,lane,p.returncode,p.stdout,p.stderr)
                assert (p.returncode==139 if trap=="segv" else p.returncode in (132,136)) if trap else p.returncode==0,(name,lane,p.returncode,p.stderr)
            assert len(set(codes.values()))==1,(name,codes)
            assert images['native']==images['ssa']==images['dump'],(name,'diagnostic drift')
            if changed is not None:assert (images['native']!=images['disabled'])==changed,(name,'version selection',changed)
            rows.append(dict(name=name,source_sha256=hashlib.sha256(source.encode()).hexdigest(),entry_version=images['native']!=images['disabled'],passed=True));print('ok',name,flush=True)
        for op in ('is','is not','<','<=','>','>='):
            pred={'is':lambda x:x==3,'is not':lambda x:x!=3,'<':lambda x:x<3,'<=':lambda x:x<=3,'>':lambda x:x>3,'>=':lambda x:x>=3}[op]
            source=f'calc a b c d e f:\n    if f {op} 3\n        return 701\n    return a + b + c + d + e + f\nmain argc argv:\n'
            vals=(-8,0,1,3,4,9223372036854775807)
            # Extreme slow values cannot overflow the sum.
            vals=vals[:-1]
            for x in vals:source+=f'    print calc(argc,2,3,4,5,{x})\n'
            want=''.join(str(701 if pred(x) else 15+x)+'\n' for x in vals)
            case('six-arguments-'+op.replace(' ','-').replace('<','lt').replace('>','gt').replace('=','eq'),source,want,True)
        for intrinsic,value,width in [('peek_byte',255,1),('peek_i32',4294967295,4),('peek_i64',-19,8),('peek_ptr',-19,8)]:
            # peek_ptr scales its element index by eight.
            ix=1 if intrinsic=='peek_ptr' else 8
            source=f'''use mem
calc p:
    x: {intrinsic}(p,{ix})
    if x is {value}
        return 718
    return x
main:
    p: mem_new(32)
    poke_i64(p,8,{value})
    print calc(p)
    poke_i64(p,8,17)
    print calc(p)
'''
            case('load-'+intrinsic,source,'718\n17\n',True)
        case('checked-slow-tail','''calc n:
    if n < 1
        return 11
    return calc(n - 1) + n
main argc argv:
    print calc(argc + 13)
    print calc(0 - argc)
''','116\n11\n',True)
        case('memory-leaf-recursion','''use mem
count p:
    l: peek_i64(p,0)
    if l is 0
        return 1
    return 1 + count(l) + count(peek_i64(p,8))
main:
    p: mem_new(48)
    poke_i64(p,0,p + 16)
    poke_i64(p,8,p + 32)
    poke_i64(p,16,0)
    poke_i64(p,32,0)
    print count(p)
''','3\n',True)
        case('prior-global-effect-retained','''g: 0
calc n:
    g: g + 1
    if n is 1
        return 8
    return n
main argc argv:
    print calc(argc)
    print g
''','8\n1\n',True)
        case('prior-load-fault-retained','''use mem
dump_off:
    return syscall(157,4,0,0,0,0,0)
calc p n:
    ignored: peek_i64(p,0)
    if n is 1
        return 8
    return ignored
main argc argv:
    dump_off()
    print calc(0,argc)
''','',trap='segv')
        case('scope-observer-allocation-bearing','''use mem
calc n:
    if n is 1
        return 8
    p: mem_new(32)
    return peek_i64(p,0)
main argc argv:
    print calc(argc)
''','8\n')
        case('secret-retains-wipe','''calc n:
    secret key: n
    if n is 1
        return 8
    return 9
main argc argv:
    print calc(argc)
''','8\n',False)
        case('other-memory-read-retained','''use mem
calc p n:
    x: peek_i64(p,0)
    if n is 1
        return 8
    return x
main argc argv:
    p: mem_new(16)
    poke_i64(p,0,19)
    print calc(p,argc)
''','8\n',False)
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),cases=rows,checks=len(rows),lanes=4,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(len(rows),'frameless entry cases x four lanes')
if __name__=='__main__':main()
