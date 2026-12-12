#!/usr/bin/env python3
"""MPFR 256/384-bit agreement, full exponent coverage and native/portable math."""
import ctypes as ct,hashlib,json,math,random,re,struct,subprocess,tempfile
from pathlib import Path
from f64_transcendentals import ROOT,Reference,MP,inputs,IO,build_run,bits,value,ulps

def reciprocal_proof():
 from gen_payne_hanek import constant
 ref=Reference();mp=ref.mp
 mp.mpfr_const_pi.argtypes=[ct.POINTER(MP),ct.c_int]
 mp.mpfr_ui_div.argtypes=[ct.POINTER(MP),ct.c_ulong,ct.POINTER(MP),ct.c_int]
 mp.mpfr_get_str.argtypes=[ct.c_void_p,ct.POINTER(ct.c_long),ct.c_int,ct.c_size_t,ct.POINTER(MP),ct.c_int]
 mp.mpfr_get_str.restype=ct.c_void_p;mp.mpfr_free_str.argtypes=[ct.c_void_p]
 digits=[]
 for precision in [2304,2560]:
  pi=MP();q=MP();mp.mpfr_init2(ct.byref(pi),precision);mp.mpfr_init2(ct.byref(q),precision)
  mp.mpfr_const_pi(ct.byref(pi),0);mp.mpfr_ui_div(ct.byref(q),2,ct.byref(pi),0)
  exponent=ct.c_long();ptr=mp.mpfr_get_str(None,ct.byref(exponent),16,408,ct.byref(q),3)
  digits.append(ct.string_at(ptr).decode());mp.mpfr_free_str(ptr)
  assert exponent.value==0
  mp.mpfr_clear(ct.byref(pi));mp.mpfr_clear(ct.byref(q))
 expected=f'{constant(700):0408x}'
 assert digits==[expected,expected], 'independent reciprocal digits differ'
 ref.close();return dict(bits=1632,mpfr_precisions=[2304,2560],decimal_precisions=[600,700],
                         identical_floor=True,sha256=hashlib.sha256(bytes.fromhex(expected)).hexdigest())

def verify():
 ref=Reference();ref.mp.mpfr_sqrt.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_int]
 table=reciprocal_proof();cases=inputs();rng=random.Random(0xE320261128)
 for exponent in range(2047):
  for mantissa in [0,(1<<52)-1,rng.getrandbits(52)]:cases.append((5,(exponent<<52)|mantissa))
 for _ in range(8192):
  raw=rng.getrandbits(64)
  for op in [2,3,5]:cases.append((op,raw))
 for sign in [0,1]:
  for raw in [0,1,2,(1<<52)-1,1<<52,0x7fefffffffffffff,0x7ff0000000000000,0x7ff0000000000001,0x7ff8000000000001]:cases.append((5,raw|(sign<<63)))
 data=b''.join(struct.pack('<QQ',*r) for r in cases);io=IO.replace('CASE_COUNT',str(len(cases))).replace('        if op >= 2','        if op is 5\n            y: f64_sqrt(x)\n        if op >= 2',1)
 library=(ROOT/'library/core/f64.sov').read_text();lanes=[];failures=[]
 with tempfile.TemporaryDirectory(prefix='sovren-e3-fullrange-',dir='/tmp') as td:
  for lane,source in [('native',library),('portable-polynomial',library.replace('private f64_math_cap: 0 - 1','private f64_math_cap: 0',1))]:
   output,meta=build_run(Path(td),lane,source,io,data)
   disassembly=subprocess.run(['objdump','-D','-b','binary','-m','i386:x86-64','--start-address=4096',str(Path(td)/lane)],capture_output=True,text=True,check=True).stdout
   instructions=[line.strip() for line in disassembly.splitlines() if 'sqrtsd' in line]
   assert instructions, 'runtime-input sqrt has no hardware sqrtsd'
   meta['hardware_sqrt_instructions']=instructions
   worst={};maxima={name:0 for name in ['poly_sin','poly_cos','sin','cos','exp','sqrt']}
   for i,(op,raw) in enumerate(cases):
    actual,reduced,q=struct.unpack_from('<QQQ',output,i*24);got=value(actual);name=['poly_sin','poly_cos','sin','cos','exp','sqrt'][op];expected=ref.get(name.removeprefix('poly_'),raw)
    if math.isnan(expected):
     ok=math.isnan(got)
     if raw&0x7ff0000000000000==0x7ff0000000000000 and raw&0xfffffffffffff:
      ok &= actual==(raw|(1<<51) if op==5 else raw)
     if not ok:failures.append((lane,name,hex(raw),'NaN',hex(actual)))
     continue
    if not math.isfinite(expected):
     if got!=expected:failures.append((lane,name,hex(raw),got,expected))
     continue
    distance=ulps(got,expected) if math.isfinite(got) else (1<<64)
    if distance>maxima.get(name,0):maxima[name]=distance;worst[name]=dict(input=hex(raw),actual=got.hex(),reference=expected.hex())
    limit=0 if op==5 else 3
    if distance>limit:failures.append((lane,name,hex(raw),got.hex(),expected.hex(),distance))
    if expected==0 and actual!=bits(expected):failures.append((lane,name,hex(raw),'zero sign',hex(actual)))
   meta.update(max_ulp=maxima,worst=worst,cases=len(cases));lanes.append(meta)
   print(lane,maxima,'failures',len(failures),flush=True)
 ref.close();return dict(passed=not failures,mpfr_precisions=[256,384],reciprocal_constant=table,deterministic_sqrt_exponents=2047,sampled_accuracy_not_proof_of_correct_rounding=True,finite_ulp_ceiling=3,sqrt_ulp_ceiling=0,lanes=lanes,failures=failures[:30],failure_count=len(failures))
if __name__=='__main__':
 d=verify();Path('/tmp/sovren-agent3-e3-accuracy.json').write_text(json.dumps(d,indent=2)+'\n');print(d['failures']);assert d['passed'], 'full-range accuracy gate failed'
