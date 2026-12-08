from pathlib import Path
import sys,os,random,struct,json,hashlib,subprocess,tempfile,importlib.util
R=Path('/root/sovren-fast');D=Path(__file__).resolve().parent
sys.path.insert(0,str(R/'tools/fast'))
from keyword_ids import function
from compiler_rows import support,run
from compiler_descriptor import signature,main_variant
MASK=(1<<64)-1;LIMIT=(1<<60)-1;SIZE=16384;ROW=512;TMP=4096;KNOWN=8192

def qget(a,p):return struct.unpack_from('<Q',a,p)[0]
def signed(v):return v-(1<<64) if v>>63 else v
def qput(a,p,v):struct.pack_into('<Q',a,p,v&MASK)

def reference(a,f,n,top,iv,disabled=False):
 changed=0
 def bound(v):return -1 if disabled or not 0<v<=top else signed(qget(a,TMP+v*8))-1
 def immediate(v):return signed(qget(a,KNOWN+v*8)) if 0<v<=top else -1
 for row in range(f,n):
  p=ROW+row*16;w0,w1=struct.unpack_from('<QQ',a,p)
  op=w0&255;d=(w0>>48)|((w1&255)<<16);x=(w1>>8)&0xffffff;y=(w1>>32)&0xffffff
  hi=-1
  if op==31:hi=immediate(d)
  if op==36:hi=bound(x)
  if 3<=op<=10:hi=1
  # Deliberately read both facts for every opcode, matching the old semantics.
  left,right=bound(x),bound(y)
  if op==13 and immediate(y)>=0:hi=immediate(y)
  if left>=0 and right>=0:
   if op in (16,22) and left<=LIMIT-right:hi=left+right
   if op in (18,24):
    if right==0:hi=0
    elif left<=LIMIT//right:hi=left*right
   if op in (19,20) and immediate(y)>0:
    hi=left//immediate(y) if op==19 else min(left,immediate(y)-1)
  if op in (19,20) and 0<=left<=2147483647 and immediate(y)>0:qput(a,p,qget(a,p)|(128<<16))
  if hi>=0:
   if 0<d<=top and hi<=LIMIT:qput(a,TMP+d*8,hi+1)
   if op in (16,18):
    flags=(w0>>16)&255
    qput(a,p,w0-op-((flags&64)<<16)+(0 if flags&8 else 8<<16)+(22 if op==16 else 24))
    changed+=1
 return changed,0 if changed else iv

def fixture():
 rng=random.Random(0x535041525345);records=bytearray();expected=bytearray();fallback=bytearray();mutant=bytearray()
 values=(-1,-2,0,1,2,3,31,2147483647,2147483648,LIMIT//3,LIMIT//2,LIMIT-1,LIMIT,LIMIT+1)
 for case in range(768):
  a=bytearray([0xa5])*SIZE;top=(0,1,8,64,128)[case%5];first=case%7;count=(0,1,2,8,31,64)[case%6];end=first+count;iv=case%9+1
  for v in range(137):
   qput(a,TMP+v*8,rng.choice(values)+1);qput(a,KNOWN+v*8,rng.choice(values))
  if top>=8:
   # Seed facts as the loop-proving caller does, including exact proof edges.
   for v,hi in enumerate((0,LIMIT,1,2,2147483647,2147483648,-1,3),1):qput(a,TMP+v*8,hi+1)
   for v,imm in enumerate((0,1,2,3,-1,LIMIT,LIMIT+1,2147483648),1):qput(a,KNOWN+v*8,imm)
  for row in range(first,end):
   op=case%256 if row==first else rng.choice((rng.randrange(256),3,10,13,16,16,18,19,20,22,24,26,27,31,36,39,41))
   d,x,y=[rng.randrange(top+9) for _ in range(3)]
   if row-first<8 and top>=8:
    x,y=((1,2),(2,3),(3,4),(4,1),(5,2),(6,3),(7,4),(8,8))[row-first]
   flags=rng.randrange(256);tw=rng.randrange(256);block=rng.randrange(1<<24)
   qput(a,ROW+row*16,op|(tw<<8)|(flags<<16)|(block<<24)|((d&65535)<<48))
   qput(a,ROW+row*16+8,(d>>16)|(x<<8)|(y<<32)|(rng.randrange(256)<<56))
  header=struct.pack('<8Q',0,iv,first,end,top,case,0,0);records+=header+a
  for dest,disabled in ((expected,False),(fallback,True)):
   b=bytearray(a);changed,final_iv=reference(b,first,end,top,iv,disabled)
   dest+=struct.pack('<8Q',changed,final_iv,first,end,top,case,0,0)+b
  mutant+=struct.pack('<8Q',17,iv,first,end,top,case,0,0)+a
 return records,expected,fallback,mutant

def source(core,nbytes):
 globals=f"arena: 0\nir_base: 0\nIR_VMAX: 0\nlir_iv_ok: 0\nIPS_TMP: {TMP}\nIR_KNOWN_AT: {KNOWN}\nIROP_CONST_I: 31\nIROP_MOV: 36\nF_CHK: 64\nF_WRAP: 8\nF_U31: 128\n"
 src=support(core)+globals+''.join(function(core,n) for n in ('lir_x_rng_get','lir_x_rng_put','lir_x_imv','lir_x_rng_fold'))
 return src+f"""main:
  dummy: oracle_init()
  records: _sov_alloc({nbytes})
  got: 0
  as long as got < {nbytes}
    part: syscall(0,0,records + got,{nbytes} - got,0,0,0)
    if part <= 0
      return 4
    got: got + part
  at: 0
  as long as at < {nbytes}
    rec: records + at
    arena: rec + 64
    ir_base: arena + {ROW}
    IR_VMAX: peek_i64(rec,32)
    lir_iv_ok: peek_i64(rec,8)
    first: peek_i64(rec,16)
    end: peek_i64(rec,24)
    result: lir_x_rng_fold(first,end)
    poke_i64(rec,0,result)
    poke_i64(rec,8,lir_iv_ok)
    sent: 0
    as long as sent < {SIZE+64}
      part: syscall(1,1,rec + sent,{SIZE+64} - sent,0,0,0)
      if part <= 0
        return 5
      sent: sent + part
    at: at + {SIZE+64}
  return 0
"""

def main():
 os.chdir(R);os.sched_setaffinity(0,{0,2,4,6})
 cc=D/'scratch5';core=(D/'native_core.sov').read_text()
 import compiler_passes
 compiler_passes.CORE=D/'native_core.sov'
 sys.argv=['compiler_passes.py','--compiler',str(cc),'--output',str(D/'passes.json')]
 receipt=D/'passes.json'
 if not receipt.exists() or json.loads(receipt.read_text())['compiler_sha256']!=hashlib.sha256(cc.read_bytes()).hexdigest():compiler_passes.main()
 else:print('Reuse completed pass receipt for identical compiler',flush=True)
 records,expected,fallback,mutant=fixture();lanes={}
 for label,compiler,text in [('baseline',R/'work/completion-20261207/apple-threads/x64-record-5',(R/'tools/fast/native_core.sov').read_text()),('candidate',cc,core)]:
  src=source(text,len(records)).replace('main:\n','main:\n  IROP_CONST_I: 31\n  IROP_MOV: 36\n  F_CHK: 64\n  F_WRAP: 8\n  F_U31: 128\n',1);sig=signature(text,'lir_x_rng_fold')
  for lane in ('source','native','edited-helper','edited-pass'):
   probe=src;want=expected;replaced=lane in ('native','edited-helper')
   if lane=='source':probe=probe.replace('compile_src','probe_compile')
   if lane=='edited-helper':
    old=function(probe,'lir_x_rng_get');probe=probe.replace(old,old.split('\n',1)[0]+'\n  return 0 - 1\n');want=fallback
   if lane=='edited-pass':
    old=function(probe,'lir_x_rng_fold');probe=probe.replace(old,old.split('\n',1)[0]+'\n  return 17\n');want=mutant
   path=D/(label+'-'+lane+'.sov');image=D/(label+'-'+lane);path.write_text(probe)
   run([compiler,path,'-o',image,'--unsafe','--allow-fs'])
   assert (sig in image.read_bytes())==replaced,(label,lane,'replacement signature')
   if lane=='edited-helper':assert signature(text,'lir_x_rng_get') not in image.read_bytes(),(label,'edited helper must use source body')
   actual=run([image],records).stdout
   assert actual==want,(label,lane,'state mismatch',next(((i,a,b) for i,(a,b) in enumerate(zip(actual,want)) if a!=b),('length',len(actual),len(want))))
   lanes[label+'-'+lane]=dict(bytes_checked=len(actual),sha256=hashlib.sha256(actual).hexdigest(),native_replaced=replaced)
   print(label,lane,'range-fold full state passed',flush=True)
 result=dict(passed=True,cases_per_lane=768,independent_reference='Python packed-state model with unconditional operand-bound reads',lanes=lanes,compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),source_sha256=hashlib.sha256(core.encode()).hexdigest())
 (D/'range-fold.json').write_text(json.dumps(result,indent=2)+'\n')
 for name in ('conformance','libraries'):
  cmd=['python3','-B',str(R/f'tools/verification/{name}.py'),'--compiler',str(cc),'--output',str(D/(name+'.json'))]
  p=subprocess.run(cmd,cwd=R,capture_output=True,text=True,timeout=240);(D/(name+'.log')).write_text(p.stdout+p.stderr);print(name,p.returncode,p.stdout[-1000:],p.stderr[-1000:],flush=True);assert p.returncode==0
if __name__=='__main__':main()
