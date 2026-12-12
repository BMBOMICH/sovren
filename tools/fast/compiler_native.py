#!/usr/bin/env python3
"""Differential full-state oracle for source and native forwarding/allocation.

The reference entries are the retained Sovren algorithms, already covered by
independent CFG, reaching-store and interval gates. Callback stubs expose call
order and ABI arguments in the compared state, including allocation pressure.
Every case starts with a fresh deterministic state; no result is persisted
between verification runs.
"""
import argparse
import hashlib
import json
from pathlib import Path
import random
import re
import resource
import struct
import tempfile

from compiler_rows import support, run
from keyword_ids import function
from gen_compiler_native import NAMES, compile_kernels

ROOT=Path(__file__).resolve().parents[2]
LOW=73728
HEADER=12
ROWS=4096
MASK=(1<<64)-1


def put(buf,at,value):
    struct.pack_into("<Q",buf,at,value&MASK)


def longest_signature(data,relocs):
    spans=[];start=0
    for at,*_ in sorted(relocs):
        spans.append(data[start:at]);start=at+4
    spans.append(data[start:])
    return max(spans,key=len)


def fixture(core):
    rng=random.Random(0xA110CF)
    records=bytearray()
    for kind in range(4):
        for case in range(64):
            f=rng.randrange(5);n=f+rng.choice((0,1,2,15,31,63))
            locals=rng.choice((0,1,4,16,31));top=rng.choice((0,1,8,16,63))
            cfg=8
            low=bytearray([0xA5])*LOW
            for i in range(64):
                put(low,65536+i*8,rng.randrange(64))
                put(low,66048+i*8,rng.randrange(n+5))
                struct.pack_into("<I",low,66560+i*4,rng.randrange(10))
            for i in range(32):
                low[67584+i]=rng.randrange(16)
            for i in range(9):
                put(low,67072+i*8,rng.randrange(top+1))
            for row in range(f,n):
                op=rng.choice((1,26,26,27,27,30,34 if case%7==0 else 27,39,40,41,46,47,rng.randrange(3,61)))
                d=rng.randrange(top+3)
                if op in (26,30):d=rng.randrange(locals+3)
                x=rng.randrange(top+3);y=rng.randrange(top+3)
                if op==27:x=rng.randrange(locals+3)
                a=op|(65<<8)|(rng.randrange(cfg)<<24)|(d<<48)
                b=(d>>16)|(x<<8)|(y<<32)
                put(low,ROWS+row*16,a);put(low,ROWS+row*16+8,b)
            features=rng.choice((0,1<<34,1<<61,(1<<34)|(1<<61)))
            header=(kind,f,n,locals,top,case%2,rng.randrange(1,9),features,
                    rng.randrange(8),rng.randrange(8),rng.randrange(8),rng.randrange(8))
            records+=struct.pack("<12Q",*header)+low
    fields=set(re.findall(r"\bG\((\w+)\)",(ROOT/"tools/fast/kernels_compiler_native.c").read_text()))-{"name"}
    values=dict(IR_VMAX=63,IR_LROW_AT=716800,IR_SFORWARD_AT=901120,P3_LROW_SLOTS=901120,IPS_TMP=16384,IPS_FACT=24576,
                IR_KNOWN_AT=65024,IR_VDEF_AT=65536,IR_VLU_AT=66048,
                IR_VLOC_AT=66560,IR_ROCC_AT=67072,LIR_REGN=9,NONE32=0xffffffff,
                CONST_PASS=1,CFG_MAX=2048,
                P3_CFG_24576=131072+24576,P3_CFG_32768=131072+32768,
                P3_CFG_557056=131072+557056,P3_CFG_819200=131072+819200,
                P3_CFG_843776=131072+843776)
    values.update({name:int(value) for name,value in re.findall(r"^(IROP_\w+): ([0-9]+)$",core,re.M)})
    text=support(core)
    fields -= set(re.findall(r"^([A-Za-z_]\w*): [^\n]*$",text,re.M))
    text+="".join(f"{name}: {value}\n" for name,value in values.items() if (name.startswith("IROP_") or name=="P3_LROW_SLOTS") and name not in fields)
    text+="".join(f"{name}: {values.get(name,0)}\n" for name in sorted(fields))
    text+="mock: 0\natomic_prom_step: 0\n"
    text+="".join(re.sub(r"^[A-Za-z_]\w*: [^\n]*\n","",function(core,name),flags=re.M) for name in
                  ("lir_x_dominates","lir_x_defs","lir_x_iscall",
                   "lir_x_sforward","lir_x_bforward","lir_x_sr","lir_x_alloc","lir_x_atomic_callrow"))
    text+="""mock_log tag a b c d e:
  if mock < 64
    p: arena + 512 + mock * 48
    poke_i64(p,0,tag)
    poke_i64(p,8,a)
    poke_i64(p,16,b)
    poke_i64(p,24,c)
    poke_i64(p,32,d)
    poke_i64(p,40,e)
  mock: mock + 1
  return 0
lir_x_cnst f n:
  return mock_log(1,f,n,lir_iv_ok,0,0)
lir_x_ivals f n:
  return mock_log(2,f,n,0,0,0)
lir_x_argscan f n:
  return mock_log(3,f,n,0,0,0)
lir_x_lprom f n bits:
  return mock_log(4,f,n,bits,0,0)
lir_x_pprom f n:
  return mock_log(9,f,n,0,0,0)
lir_x_atomic_pprom f n:
  return mock_log(10,f,n,0,0,0)
lir_x_atomic_iprom f n:
  atomic_prom_step: atomic_prom_step + 1
  lir_ip_home: 7
  lir_ip_hold: 11
  dummy: mock_log(11,f,n,atomic_prom_step,0,0)
  if atomic_prom_step <= f % 6
    return 1
  return 0
lir_x_atomic_name id pk:
  if id >= 0 and id % 2 is 0 and pk % 2 is 0
    return 1
  return 0
lir_x_fvals f n:
  return mock_log(5,f,n,0,0,0)
lir_x_take i d end n nc:
  h: d % 9 + 1
  poke_i32(arena + IR_VLOC_AT,d * 4,h)
  poke_i64(arena + IR_ROCC_AT,(h - 1) * 8,d)
  return mock_log(6,i,d,end,n,nc)
lir_x_iprom f n:
  lir_ip_home: 7
  lir_ip_hold: 11
  return mock_log(7,f,n,0,0,0)
lir_x_sr1 i word kind:
  return mock_log(8,i,word,kind,lir_sr_slot,lir_sr_guard)
"""
    text+="""main:
  dummy: oracle_init()
  # Source and native forwarding share their own exact slot region. A moved
  # label descriptor must not redirect that scratch into another allocation.
  if IR_SFORWARD_AT is not P3_LROW_SLOTS
    return 6
  arena: syscall(9,0,1048576,3,34,0 - 1,0)
  if arena < 0
    return 3
  # The obsolete label-relative address is a guard page: native templates
  # that still derive scratch from IR_LROW_AT fail before comparison.
  if syscall(10,arena + IR_LROW_AT + 131072,4096,0,0,0,0) is not 0
    return 7
  ir_base: arena + 4096
  loc_t: arena + 67584
  cfg_base: arena + 131072
  cfg_n: 8
"""
    text+=f"  input: _sov_alloc({len(records)})\n  got: 0\n"
    text+=f"  as long as got < {len(records)}\n"
    text+=f"    part: syscall(0,0,input + got,{len(records)} - got,0,0,0)\n"
    text+="    if part <= 0\n      return 4\n    got: got + part\n  at: 0\n"
    text+=f"  as long as at < {len(records)}\n"
    text+="""    rec: input + at
    kind: peek_i64(rec,0)
    f: peek_i64(rec,8)
    n: peek_i64(rec,16)
    loc_n: peek_i64(rec,24)
    ir_vn: peek_i64(rec,32) - 1
    CONST_PASS: peek_i64(rec,40)
    lir_iv_ok: peek_i64(rec,48)
    features: peek_i64(rec,56)
    lcr_mask: peek_i64(rec,64)
    lir_sr_slot: peek_i64(rec,72)
    lir_sr_scale: peek_i64(rec,80)
    lir_sr_guard: peek_i64(rec,88)
    ir_n: n
    lir_task_atomic: band(lir_iv_ok,1)
    atomic_prom_step: 0
    mock: 0
    i: 0
"""
    text+=f"    as long as i < {LOW}\n"
    text+="      poke_i64(arena,i,peek_i64(rec,96 + i))\n      i: i + 8\n"
    # Sparse CFG representation: same predecessor graph in both lanes, rooted
    # binary tree with unreachable nodes and one/zero/multiple incoming edges.
    text+="""    i: 0
    as long as i < 8
      poke_i32(cfg_base + 819200,i * 4,(i - 1) / 2)
      poke_i32(cfg_base + 843776,i * 4,1)
      if i is 7
        poke_i32(cfg_base + 843776,i * 4,0)
      poke_i32(cfg_base + 24576,i * 4,i)
      poke_i32(cfg_base + 32768,i * 4,i - 1)
      poke_i32(cfg_base + 557056,i * 4,4294967295)
      if i is 3
        poke_i32(cfg_base + 557056,i * 4,2)
      i: i + 1
    result: 0
    if kind is 0
      result: lir_x_sforward(f,n)
    if kind is 1
      result: lir_x_bforward(f,n)
    if kind is 2
      result: lir_x_sr(f,n)
    if kind is 3
      result: lir_x_alloc(f,n,features)
    poke_i64(arena,0,result)
    poke_i64(arena,8,lir_iv_ok)
    poke_i64(arena,16,mock)
    poke_i64(arena,24,lcr_mask)
    poke_i64(arena,32,lcr_pad)
    poke_i64(arena,40,lir_ip_home)
    poke_i64(arena,48,lir_ip_hold)
    poke_i64(arena,56,lir_sr_slot)
    poke_i64(arena,64,lir_sr_scale)
    poke_i64(arena,72,lir_sr_guard)
"""
    text+=f"    if syscall(1,1,arena,{LOW},0,0,0) is not {LOW}\n      return 5\n"
    text+=f"    at: at + {96+LOW}\n  return 0\n"
    return text,records


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--compiler",type=Path,default=ROOT/"compilers/linux/compiler")
    ap.add_argument("--output",type=Path)
    a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    core=(ROOT/"tools/fast/native_core.sov").read_text()
    source,payload=fixture(core)
    kernels=compile_kernels();outputs={};lanes={}
    with tempfile.TemporaryDirectory(prefix="sov-native-state-") as td:
        t=Path(td)
        for lane in ("source","native","bootstrap"):
            src,out=t/(lane+".sov"),t/lane
            src.write_text(source.replace("compile_src","probe_compile") if lane=="source" else source)
            # A retained seed may select an older native body. The protected
            # label-relative scratch page must also hold for that first build.
            cc=ROOT/"compilers/linux/compiler" if lane=="bootstrap" else a.compiler
            run([cc,src,"-o",out,"--unsafe","--allow-fs"])
            if lane!="bootstrap":
                for key in ("sforward","bforward","sr","alloc"):
                    data,relocs=kernels[key]
                    assert (longest_signature(data,relocs) in out.read_bytes())==(lane=="native"),(lane,key,"missing native body")
            result=run([out],payload)
            outputs[lane]=result.stdout
            assert len(result.stdout)==256*LOW,(lane,len(result.stdout))
            lanes[lane]=dict(bytes=len(result.stdout),sha256=hashlib.sha256(result.stdout).hexdigest())
        for lane in ("native","bootstrap"):
            if outputs["source"]!=outputs[lane]:
                for i,(x,y) in enumerate(zip(outputs["source"],outputs[lane])):
                    if x!=y:
                        case,offset=divmod(i,LOW)
                        raise AssertionError(("native state mismatch",lane,"kind",case//64,"case",case%64,"offset",offset,"source",x,"actual",y))
    result=dict(passed=True,cases=256,lanes=lanes,callbacks="ordered ABI arguments and observable state",
                source_sha256=hashlib.sha256(core.encode()).hexdigest(),
                compiler_sha256=hashlib.sha256(a.compiler.read_bytes()).hexdigest())
    if a.output:a.output.write_text(json.dumps(result,indent=2)+"\n")
    print("256 complete-state source/native/bootstrap pass cases; 18 MiB compared in each lane")

if __name__=="__main__":
    main()
