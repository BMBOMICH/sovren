#!/usr/bin/env python3
"""Global CSE generations versus a reference map and observable runtime writes."""
import argparse,hashlib,json,random,resource,struct,subprocess,tempfile
from pathlib import Path
from frontend_schedule import function
ROOT=Path(__file__).resolve().parents[2]
BARRIERS={1,2,25,26,28,30,34,39,40,41,42,43,47,59,60}
def run(cmd):
    p=subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
    assert p.returncode==0,(cmd,p.returncode,p.stdout[-300:],p.stderr[-400:])
    return p
def helper(cc,t,core):
    names=['lir_x_cse_bar','lir_x_cse_pure','lir_x_cse_h','lir_x_cse_same','lir_x_cse']
    s='arena: 0\nir_base: 0\nir_n: 0\nlir_iv_ok: 0\nlir_cse_gen: 0\nIR_VMAX: 256\nIR_CSE_AT: 0\nIROP_ST_LOC: 26\nIROP_PARAM: 30\nIROP_LD_GLOB: 29\n'
    s+='\n'.join(function(core,n) for n in names)
    s+='main:\n    arena: _sov_alloc(131072)\n    ir_base: arena + 65536\n'
    rng=random.Random(271129);expected=[];removed=0
    for case in range(64):
        cache={};ordinary={};rows=[]
        for i in range(64):
            op=rng.choice([29]*9+list(BARRIERS)+[22,31])
            dest=i+1;u=rng.randrange(1,8)
            w0=op+(65<<8)+(dest<<48);w1=u<<8
            rows.append((w0,w1))
            if op in BARRIERS:
                ordinary.clear()
                if op not in (26,30):cache.clear()
            if op in (22,29):
                target=cache if op==29 else ordinary
                if u in target:
                    w0=w0-op+36;w1=target[u]<<8;removed+=1
                else:target[u]=dest
            expected.extend((w0,w1))
        s+='    ir_n: 64\n'
        for i,(a,b) in enumerate(rows):s+=f'    poke_i64(ir_base,{i*16},{a})\n    poke_i64(ir_base,{i*16+8},{b})\n'
        s+='    lir_x_cse(0,64)\n'
        s+='    syscall(1,1,ir_base,1024,0,0,0)\n'
    src=t/'map.sov';src.write_text(s);out=t/'map';run([cc,src,'-o',out,'--unsafe'])
    raw=run([out]).stdout;got=list(struct.unpack('<'+str(len(raw)//8)+'Q',raw))
    assert got==expected,('reference map',next(((i,x,y) for i,(x,y) in enumerate(zip(got,expected)) if x!=y),None),len(got),len(expected))
    assert removed>100,removed
    return dict(cfg_streams=64,rows=4096,replaced_loads=removed,independent_reference=True)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/'tools/fast/native_core.sov').read_text();rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-global-snapshots-') as td:
        t=Path(td);proof=helper(cc,t,core);lanes={'native':cc}
        for lane,source in [('off',core.replace('return band(bshr(703070200,op),1)','return band(bshr(166199288,op),1)',1)),('ssa',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),('dump',core.replace('CFG_DUMP: 0','CFG_DUMP: 1',1))]:
            src=t/(lane+'.sov');src.write_text(source);out=t/lane;run([cc,src,'-o',out,'--unsafe','--allow-fs']);lanes[lane]=out
        cases=[
          ('global-snapshots-across-local-stores','g: 17\nmain argc argv:\n    x: g\n    y: g + argc\n    print x + y + g\n','52\n'),
          ('global-store-is-a-barrier','g: 17\nmain argc argv:\n    x: g\n    g: argc\n    print x + g\n','18\n'),
          ('calls-observe-and-mutate','g: 17\nmutate x:\n    g: g + x\n    print g\n    return g\nmain argc argv:\n    old: g\n    x: mutate(argc)\n    print old + x + g\n','18\n53\n'),
          ('loop-and-branch-generations','g: 1\nmain argc argv:\n    i: 0\n    sum: 0\n    as long as i < argc + 4\n        before: g\n        if i % 2 is 0\n            g: g + 2\n        if not\n            g: g + 3\n        sum: sum + before + g\n        i: i + 1\n    print sum\n    print g\n','70\n13\n'),
          ('memory-stores-and-loads','g: 31\nmain argc argv:\n    p: _sov_alloc(16)\n    x: g\n    poke_i64(p,0,argc)\n    y: g\n    print x + y + peek_i64(p,0)\n','63\n'),
          ('unrelated-global-store-invalidates','g: 7\nh: 19\nmain argc argv:\n    old: g\n    h: argc\n    print old + g + h\n','15\n'),
        ]
        for name,s,want in cases:
            src=t/(name+'.sov');src.write_text(s);images={}
            for lane,builder in lanes.items():
                out=t/(name+'-'+lane);run([builder,src,'-o',out,'--unsafe']);images[lane]=out.read_bytes()
                got=run([out]).stdout
                assert got==want.encode(),(name,lane,got,want)
            assert images['native']==images['ssa']==images['dump'],(name,'diagnostic drift')
            rows.append(dict(name=name,source_sha256=hashlib.sha256(s.encode()).hexdigest(),passed=True))
    result=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),proof=proof,cases=rows,lanes=4,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(result,indent=2)+'\n')
    print('4096 rows against independent map;',len(rows),'global snapshots x four lanes')
if __name__=='__main__':main()
