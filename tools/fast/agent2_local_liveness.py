#!/usr/bin/env python3
"""CFG local-store liveness against an independent set-based fixed point."""
import argparse, hashlib, json, random, resource, signal, subprocess, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
MASK=(1<<64)-1
CALL='  ir_body_n: lir_x_localdse(ir_fn_start,ir_body_n)\n  ir_n: ir_body_n\n'
def run(cmd):
    return subprocess.run(['timeout','-k','2s','15s',*map(str,cmd)],cwd=ROOT,capture_output=True,timeout=18)
def signed(x):
    x &= MASK
    return str(x) if x < 1<<63 else '(0 - '+str((1<<64)-x)+')'
def reference(rows, successors, flags, opaque=False):
    if opaque or any(a&255 in (34,47) for a,b in rows):return list(rows)
    uses=[set() for _ in successors];defs=[set() for _ in successors]
    for a,b in rows:
        op=a&255;block=(a>>24)&0xffffff
        slot=(((b>>8)&0xffffff)-1 if op==27 else ((a>>48)|((b&255)<<16))-1)
        if 0<=slot<len(flags):
            if op==27 and slot not in defs[block]:uses[block].add(slot)
            if op in (26,30):defs[block].add(slot)
    live=[set() for _ in successors]
    while True:
        new=[uses[i]|(set().union(*(live[j] for j in js))-defs[i]) for i,js in enumerate(successors)]
        if new==live:break
        live=new
    out=[set().union(*(live[j] for j in js)) for js in successors]
    kept=[]
    for a,b in reversed(rows):
        op=a&255;block=(a>>24)&0xffffff
        slot=(((b>>8)&0xffffff)-1 if op==27 else ((a>>48)|((b&255)<<16))-1)
        keep=True
        if 0<=slot<len(flags):
            if op==27:out[block].add(slot)
            if op in (26,30):
                if op==26 and slot not in out[block] and not flags[slot]&8:keep=False
                out[block].discard(slot)
        if keep:kept.append((a,b))
    return list(reversed(kept))
def helper_probe(cc,t,core):
    helper=core.split('lir_x_localdse f n:\n',1)[1].split('\noptimize_task:\n',1)[0]
    source='''arena: 0
ir_base: 0
cfg_base: 0
loc_t: 0
loc_n: 0
cfg_n: 0
lir_iv_ok: 0
hi: 0
hc_at: 0
IPS_TMP: 4096
IROP_LEA_LOC: 34
IROP_LD_LOC: 27
IROP_ST_LOC: 26
IROP_PARAM: 30
IROP_MEM_ST: 47
ips_recfg f n:
    return 0
lir_x_localdse f n:
'''+helper+'''main:
    arena: _sov_alloc(2097152)
    ir_base: arena + 1048576
    cfg_base: arena + 1200000
    loc_t: arena + 1500000
'''
    consts=''.join('P3_CFG_'+x.split(chr(58))[0][7:]+': '+str(1200000+int(x.split(chr(58))[0][7:]))+chr(10) for x in core.splitlines() if x.startswith('P3_CFG_'))
    head=source.split('ips_recfg f n:',1)
    source=head[0]+consts+'ips_recfg f n:'+head[1]
    rng=random.Random(2702);expected=[];removed=0
    for case in range(48):
        count=(1,3,63,64,65,70)[case%6]
        flags=[8 if rng.randrange(9)==0 else 0 for _ in range(count)]
        succ=([1,2],[3],[0,3],[])
        def row(op,block,slot=0):
            d=slot+1 if op in (26,30) else 110
            u=slot+1 if op==27 else 117
            return op|(block<<24)|((d&65535)<<48),(d>>16)|(u<<8)
        rows=[]
        for block in range(4):
            rows.append(row(1,block))
            for _ in range(7):rows.append(row(rng.choice([26,26,27,30,25]),block,rng.randrange(count)))
        if case%13==0:rows.insert(2,row(34,0))
        if case%11==0:rows.insert(3,row(47,0))
        opaque=case%17==0
        source+=f'    hi: {int(opaque)}\n    cfg_n: 4\n    loc_n: {count}\n    lir_iv_ok: 1\n'
        for i,js in enumerate(succ):
            source+=f'    poke_i32(cfg_base,{16384+i*4},{len(js)})\n'
            for k,j in enumerate(js):source+=f'    poke_i32(cfg_base,{i*16+k*4},{j})\n'
        for i,flag in enumerate(flags):source+=f'    poke_byte(loc_t,{i},{flag})\n'
        prefix=[(1234567,9876543),(7654321,3456789)]
        for i,(a,b) in enumerate(prefix+rows):
            source+=f'    poke_i64(ir_base,{i*16},{signed(a)})\n    poke_i64(ir_base,{i*16+8},{signed(b)})\n'
        want=reference(rows,succ,flags,opaque);removed+=len(rows)-len(want)
        source+=f'    print lir_x_localdse(2,{len(rows)+2})\n    print lir_iv_ok\n'
        expected += [len(want)+2,int(len(want)==len(rows))]
        for i in range(len(want)+2):
            source+=f'    print peek_i64(ir_base,{i*16})\n    print peek_i64(ir_base,{i*16+8})\n'
        expected += [v if v<1<<63 else v-(1<<64) for pair in prefix+want for v in pair]
    src=t/'raw-cfg.sov';src.write_text(source);out=t/'raw-cfg'
    p=run([cc,src,'-o',out,'--unsafe']);assert p.returncode==0,('helper compile',p.returncode,p.stderr[-500:])
    p=run([out]);assert p.returncode==0,('helper run',p.returncode,p.stderr)
    got=list(map(int,p.stdout.split()));assert got==expected,('independent liveness reference',next(((i,a,b) for i,(a,b) in enumerate(zip(got,expected)) if a!=b),None),len(got),len(expected))
    return dict(cases=48,independent_reference=True,removed_rows=removed,slots_through=70)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler',default='compilers/linux/compiler');ap.add_argument('--output');a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=ROOT/a.compiler;core=(ROOT/'tools/fast/native_core.sov').read_text();assert core.count(CALL)==1;rows=[]
    with tempfile.TemporaryDirectory(prefix='sov-local-liveness-') as td:
        t=Path(td);proof=helper_probe(cc,t,core);print('ok independent CFG local-store reference',flush=True)
        lanes={'native':cc}
        for lane,source in [('off',core.replace(CALL,'')),('ssa',core.replace('SSA_CHECK: 0','SSA_CHECK: 1',1)),('dump',core.replace('CFG_DUMP: 0','CFG_DUMP: 1',1))]:
            src=t/(lane+'.sov');src.write_text(source);out=t/lane
            p=run([cc,src,'-o',out,'--unsafe','--allow-fs']);assert p.returncode==0,(lane,p.returncode,p.stderr[-500:]);lanes[lane]=out
        def case(name,source,want,argv=(),trap=False):
            src=t/(name+'.sov');src.write_text(source);images={}
            for lane,builder in lanes.items():
                out=t/(name+'-'+lane);p=run([builder,src,'-o',out]);assert p.returncode==0,(name,lane,p.returncode,p.stderr)
                images[lane]=out.read_bytes();p=run([out,*argv])
                assert p.stdout==want.encode(),(name,lane,p.returncode,p.stdout,p.stderr)
                assert p.returncode in (-signal.SIGILL,-signal.SIGFPE,132,136) if trap else p.returncode==0,(name,lane,p.returncode)
            assert images['native']==images['ssa']==images['dump'],(name,'diagnostic byte drift')
            rows.append(dict(name=name,source_sha256=hashlib.sha256(source.encode()).hexdigest(),trap=trap,passed=True));print('ok',name,flush=True)
        branch='''work n:
    x: n + 10
    if n > 1
        x: n + 20
    if not
        x: n + 30
    return x
main argc argv:
    print work(argc)
'''
        case('both-join-edges',branch,'31\n');case('other-join-edge',branch,'22\n',('extra',))
        case('backedge-carried-snapshots','''work n:
    i: 0
    s: 1
    as long as i < n
        old: s
        s: s + i
        i: i + 1
        if i < n
            s: s + old
    return s
main argc argv:
    print work(argc + 5)
''','63\n')
        case('ordered-side-effects','''g: 0
work n:
    x: n
    g: x
    x: n + 2
    g: g + x
    x: n + 4
    return g + x
main argc argv:
    print work(argc)
''','9\n')
        case('dead-store-checked-producer-still-traps','''work n:
    x: 9223372036854775807 + n
    x: 4
    return x
main argc argv:
    print work(argc)
''','',trap=True)
        case('loop-leave-and-join','''main argc argv:
    x: argc
    i: 0
    as long as i < 9
        x: i + 3
        if i is argc
            leave
        i: i + 1
    print x
''','4\n')
    report=dict(compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),helper=proof,lanes=4,cases=rows,passed=True)
    if a.output:(ROOT/a.output).write_text(json.dumps(report,indent=2)+'\n')
    print(len(rows),'liveness semantics x four lanes; 48 independent CFG cases')
if __name__=='__main__':main()