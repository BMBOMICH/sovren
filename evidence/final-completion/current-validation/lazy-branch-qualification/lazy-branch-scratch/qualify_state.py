from pathlib import Path
import sys,struct,random,re,json,hashlib
r=Path('/root/sovren-fast');sys.path.insert(0,str(r/'tools/fast'))
from compiler_rows import support,run
from keyword_ids import function
from compiler_descriptor import signature
SIZE=16384;ROW=512;KNOWN=2048;REACH=3072;SCRATCH=4096;LOG=8192;MASK=(1<<64)-1

def put(a,at,v):struct.pack_into('<Q',a,at,v&MASK)
def pair(a,at):return tuple(struct.unpack_from('<2Q',a,at))
def oracle(a,f,n,flags,lazy):
    a=bytearray(a);src=[pair(a,ROW+i*16) for i in range(f,n)];out=[];changed=False
    for w0,w1 in src:
        op=w0&255;keep=True
        v=(w1>>32)&0xffffff
        value=struct.unpack_from('<q',a,KNOWN+v*8)[0] if op==39 and 0<v<=64 else -1
        fl=(w0>>16)&255
        if op==39 and value>=0 and fl in flags:
            taken=(fl==flags[0] and value==0) or (fl==flags[1] and value!=0)
            changed=True
            if not taken:keep=False
            else:
                block=(w0>>24)&0xffffff;w0=40+(block<<24);w1=((w1>>8)&0xffffff)<<8
                if out and (out[-1][0]&255)==1 and ((out[-1][0]>>24)&0xffffff)!=block:
                    old=out[-1];out[-1]=(w0,w1);w0,w1=old
        if keep:out.append((w0,w1))
    if changed or not lazy:
        for i,(x,y) in enumerate(out):put(a,SCRATCH+i*16,x);put(a,SCRATCH+i*16+8,y)
    if not changed:return n,71,a
    compact=[];live=True
    for x,y in out:
        op=x&255
        if op==1:live=True
        if live:compact.append((x,y))
        if op in (40,25):live=False
    for i,(x,y) in enumerate(compact):put(a,SCRATCH+i*16,x);put(a,SCRATCH+i*16+8,y);put(a,ROW+(f+i)*16,x);put(a,ROW+(f+i)*16+8,y)
    put(a,0,1);put(a,LOG,f);put(a,LOG+8,f+len(compact))
    live_rows=[(x,y) for x,y in compact if struct.unpack_from('<I',a,REACH+((x>>24)&0xffffff)*4)[0]==1]
    for i,(x,y) in enumerate(live_rows):put(a,ROW+(f+i)*16,x);put(a,ROW+(f+i)*16+8,y)
    put(a,0,2);put(a,LOG+16,f);put(a,LOG+24,f+len(live_rows))
    return f+len(live_rows),0,a

def fixture(core,lazy):
    flags=tuple(int(re.search('^'+x+r': ([0-9]+)$',core,re.M)[1]) for x in ('F_IFZ','F_IFNZ'))
    rng=random.Random(0x42525343);records=bytearray();expected=bytearray();semantic=[];counts={'changed':0,'unchanged':0}
    for case in range(768):
        a=bytearray([165])*SIZE;f=case%7;n=f+(0,1,2,8,31,64)[case%6];put(a,0,0)
        for i in range(65):put(a,KNOWN+i*8,rng.choice((-1,0,1,2,123)))
        if case%8==0:
            for i in range(65):put(a,KNOWN+i*8,-1)
        for b in range(8):struct.pack_into('<I',a,REACH+b*4,rng.randrange(2))
        for i in range(f,n):
            op=rng.choice((1,1,40,39,39,39,25,16,26,27,46,47,255));block=rng.randrange(8);fl=rng.choice((*flags,0,255))
            x=op|(65<<8)|(fl<<16)|(block<<24)|(rng.randrange(64)<<48);y=rng.randrange(1,9)<<8|rng.randrange(1,65)<<32
            put(a,ROW+i*16,x);put(a,ROW+i*16+8,y)
        result,iv,after=oracle(a,f,n,flags,lazy);counts['changed' if iv==0 else 'unchanged']+=1
        records+=struct.pack('<4Q',f,n,71,case)+a
        expected+=struct.pack('<4Q',result,iv,71,case)+after
        semantic.append((result,bytes(after[ROW:KNOWN])))
    return records,expected,semantic,counts

def source(core,size):
    defs=''.join(name+': '+v+'\n' for name,v in re.findall(r'^(IROP_[A-Z0-9_]+|F_IFZ|F_IFNZ): ([0-9]+)$',core,re.M))
    return support(core)+defs+f'''arena: 0
ir_base: 0
ir_vn: 63
IR_VMAX: 64
IR_KNOWN_AT: {KNOWN}
P3_CFG_843776: {REACH}
IPS_TMP: {SCRATCH}
lir_iv_ok: 0
ips_recfg f n:
  at: peek_i64(arena,0)
  poke_i64(arena,{LOG} + at * 16,f)
  poke_i64(arena,{LOG} + at * 16 + 8,n)
  poke_i64(arena,0,at + 1)
  lir_iv_ok: 0
  return 0
'''+''.join(function(core,name) for name in ('ips_value','ips_put','lir_x_deadbranches'))+f'''main:
  dummy: oracle_init()
  ir_vn: 63
  IR_VMAX: 64
  IR_KNOWN_AT: {KNOWN}
  P3_CFG_843776: {REACH}
  IPS_TMP: {SCRATCH}
  input: _sov_alloc({size})
  got: 0
  as long as got < {size}
    k: syscall(0,0,input + got,{size} - got,0,0,0)
    if k <= 0
      return 3
    got: got + k
  at: 0
  as long as at < {size}
    rec: input + at
    f: peek_i64(rec,0)
    n: peek_i64(rec,8)
    lir_iv_ok: 71
    arena: rec + 32
    ir_base: arena + {ROW}
    result: lir_x_deadbranches(f,n)
    poke_i64(rec,0,result)
    poke_i64(rec,8,lir_iv_ok)
    sent: 0
    as long as sent < {SIZE+32}
      k: syscall(1,1,rec + sent,{SIZE+32} - sent,0,0,0)
      if k <= 0
        return 4
      sent: sent + k
    at: at + {SIZE+32}
  return 0
'''

def verify(core,cc,d):
    lazy='Materialize the unchanged prefix' in function(core,'lir_x_deadbranches')
    records,want,meaning,counts=fixture(core,lazy);_,_,eager,_=fixture(core,False);assert meaning==eager
    text=source(core,len(records));sig=signature(core,'lir_x_deadbranches');lanes={}
    for lane in ('source','native','edited-pass'):
        src=d/(lane+'.sov');out=d/lane;body=text
        if lane=='source':body=body.replace('compile_src','probe_compile')
        if lane=='edited-pass':body=body.replace('  ldb_changed: 0\n','  ldb_changed: 0 + 0\n',1)
        src.write_text(body);run([cc,src,'-o',out,'--unsafe','--allow-fs'])
        assert (sig in out.read_bytes())==(lane=='native'),('selection',lane)
        got=run([out],records).stdout
        assert got==want,(lane,next(((i,x,y) for i,(x,y) in enumerate(zip(got,want)) if x!=y),('length',len(got),len(want))))
        lanes[lane]=dict(bytes_checked=len(got),sha256=hashlib.sha256(got).hexdigest())
    return dict(passed=True,cases=768,distribution=counts,lanes=lanes,lazy=lazy,eager_rows_equal=True,compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest())
if __name__=='__main__':
    d=Path(__file__).resolve().parent;core=(d/'native_core.sov').read_text();v=verify(core,d/'scratch5',d);(d/'state.json').write_text(json.dumps(v,indent=2)+'\n');print(json.dumps(v))
