from pathlib import Path
import sys,struct,random,json,hashlib,os
R=Path('/root/sovren-fast');D=Path(__file__).resolve().parent
sys.path.insert(0,str(R/'tools/fast'))
from keyword_ids import function
from compiler_rows import support,run
from compiler_descriptor import signature
SIZE=8192;ROW=512;LROW=2048;LOG=4096;MASK=(1<<64)-1

def put(a,p,v):struct.pack_into('<Q',a,p,v&MASK)
def get(a,p):return struct.unpack_from('<Q',a,p)[0]

def fixture(lazy):
 rng=random.Random(0x4C415A59);records=bytearray();expected=bytearray();traces=[]
 for case in range(512):
  a=bytearray([165])*SIZE;first=case%7;end=first+(0,1,2,8,31,64)[case%6];cfg=(0,1,8,64)[case%4];base=(0,5,1000)[case%3]
  for i in range(first,end):
   op=rng.choice((1,1,39,39,40,16,31,36,59,rng.randrange(256)));target=base+rng.randrange(cfg+6)
   if case%8==0:op=1 if (i-first)%4==0 else 39;target=base+(i-first)//4+1
   if case%8==1:op=1 if (i-first)%4==0 else 40;target=base+1
   if case%8==2:op=1 if (i-first)%4==0 else 39;target=base+(i-first)//4+5
   put(a,ROW+i*16,op|(65<<8)|(rng.randrange(256)<<16));put(a,ROW+i*16+8,target<<8)
  bits=0;label=-1
  for i in range(first,end):
   op=get(a,ROW+i*16)&255;target=(get(a,ROW+i*16+8)>>8)&0xffffff
   bits|=1<<(op&63)
   if op==1:label=max(label,target)
   if op in (39,40) and target<=label:bits|=1<<61
  records+=struct.pack('<8Q',first,end,cfg,base,0,0,0,bits)+a
  count=0;materialized=end>first and (not lazy or bool(bits&(1<<61)));events=[];total=0
  if materialized:
   for b in range(cfg+1):put(a,LROW+b*8,0)
   for i in range(first,end):
    if get(a,ROW+i*16)&255==1:
     target=((get(a,ROW+i*16+8)>>8)&0xffffff)-base
     if 1<=target<=cfg:put(a,LROW+target*8,i)
   for i in range(first,end):
    op=get(a,ROW+i*16)&255;target=(get(a,ROW+i*16+8)>>8)&0xffffff
    if op in (39,40) and target>0:
     b=target-base
     if 1<=b<=cfg:
      head=get(a,LROW+b*8)
      if 0<head<i:
       for k,x in enumerate((first,end,head,i)):put(a,LOG+count*32+k*8,x)
       events.append((first,end,head,i));total+=i-head;count+=1
  put(a,0,int(end>first));put(a,8,int(materialized));put(a,16,int(end>first));put(a,24,count)
  expected+=struct.pack('<8Q',total,int(end>first),int(materialized),int(end>first),cfg,base,count,bits)+a
  traces.append(events)
 return records,expected,traces

def source(core,n):
 call='lir_x_bce(first,end,peek_i64(rec,56))' if function(core,'lir_x_bce').splitlines()[0].endswith('features:') else 'lir_x_bce(first,end)'
 return support(core)+f'''arena: 0
ir_base: 0
ir_lab_base: 0
cfg_n: 0
IR_LROW_AT: {LROW}
IROP_LABEL: 1
IROP_JMP: 39
IROP_BR: 40
lir_x_rng_init:
  poke_i64(arena,0,peek_i64(arena,0) + 1)
  return 0
lir_x_ivals f n:
  poke_i64(arena,8,peek_i64(arena,8) + 1)
  i: 0
  as long as i <= cfg_n
    poke_i64(arena + IR_LROW_AT,i * 8,0)
    i: i + 1
  i: f
  as long as i < n
    if band(peek_i64(ir_base,i * 16),255) is IROP_LABEL
      id: band(bshr(peek_i64(ir_base,i * 16 + 8),8),16777215) - ir_lab_base
      if id >= 1 and id <= cfg_n
        poke_i64(arena + IR_LROW_AT,id * 8,i)
    i: i + 1
  return 0
lir_x_bc_loop f n head edge:
  at: peek_i64(arena,24)
  p: arena + {LOG} + at * 32
  poke_i64(p,0,f)
  poke_i64(p,8,n)
  poke_i64(p,16,head)
  poke_i64(p,24,edge)
  poke_i64(arena,24,at + 1)
  return edge - head
lir_x_rng_fold f n:
  poke_i64(arena,16,peek_i64(arena,16) + 1)
  return 0
'''+function(core,'lir_x_bce')+f'''main:
  dummy: oracle_init()
  IROP_LABEL: 1
  IROP_JMP: 39
  IROP_BR: 40
  records: _sov_alloc({n})
  got: 0
  as long as got < {n}
    part: syscall(0,0,records + got,{n} - got,0,0,0)
    if part <= 0
      return 4
    got: got + part
  at: 0
  as long as at < {n}
    rec: records + at
    first: peek_i64(rec,0)
    end: peek_i64(rec,8)
    cfg_n: peek_i64(rec,16)
    ir_lab_base: peek_i64(rec,24)
    arena: rec + 64
    ir_base: arena + {ROW}
    poke_i64(arena,0,0)
    poke_i64(arena,8,0)
    poke_i64(arena,16,0)
    poke_i64(arena,24,0)
    result: {call}
    poke_i64(rec,0,result)
    poke_i64(rec,8,peek_i64(arena,0))
    poke_i64(rec,16,peek_i64(arena,8))
    poke_i64(rec,24,peek_i64(arena,16))
    poke_i64(rec,32,cfg_n)
    poke_i64(rec,40,ir_lab_base)
    poke_i64(rec,48,peek_i64(arena,24))
    sent: 0
    as long as sent < {SIZE+64}
      part: syscall(1,1,rec + sent,{SIZE+64} - sent,0,0,0)
      if part <= 0
        return 5
      sent: sent + part
    at: at + {SIZE+64}
  return 0
'''

os.chdir(R);out={};traces={}
for label,cc,core,lazy in [('baseline',R/'work/completion-20261207/range-consumers-work/maintained-2',R/'tools/fast/native_core.sov',False),('candidate',D/'scratch5',D/'native_core.sov',True)]:
 text=core.read_text();records,want,trace=fixture(lazy);traces[label]=trace
 for lane in ('source','native'):
  src=D/(label+'-dispatch-'+lane+'.sov');image=src.with_suffix('');probe=source(text,len(records));src.write_text(probe.replace('compile_src','probe_compile') if lane=='source' else probe)
  run([cc,src,'-o',image,'--unsafe','--allow-fs'])
  assert (signature(text,'lir_x_bce') in image.read_bytes())==(lane=='native'),(label,lane,'replacement')
  actual=run([image],records).stdout
  assert actual==want,(label,lane,next(((i,a,b) for i,(a,b) in enumerate(zip(actual,want)) if a!=b),('length',len(actual),len(want))))
  out[label+'-'+lane]=dict(bytes=len(actual),sha256=hashlib.sha256(actual).hexdigest());print(label,lane,'complete dispatch state passed',flush=True)
assert traces['baseline']==traces['candidate'],'changed loop-proof dispatch trace'
(D/'dispatch-state.json').write_text(json.dumps(dict(passed=True,cases_per_lane=512,lanes=out,backward_edge_proof_traces_identical=True,coverage=['empty spans','acyclic and forward-only control flow','nested and repeated labels','unknown/out-of-range targets','zero target','label bases','source/native selection']),indent=2)+'\n')
