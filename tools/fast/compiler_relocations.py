#!/usr/bin/env python3
"""Packed relocation callback/state oracle for application and both dry lanes."""
import argparse,hashlib,json,re,resource,struct,tempfile
from pathlib import Path
from compiler_rows import support,run
from compiler_pack import reference
from compiler_native import longest_signature
from gen_compiler_native import compile_kernels
from keyword_ids import function

ROOT=Path(__file__).resolve().parents[2]
MASK=(1<<64)-1
CODE_BYTES=65560

def records(core):
    init=function(core,'native_init')
    encoded,size=re.search(r'ni_bytes: native_unpack\("([^"]+)",(\d+),',init).groups()
    assert len(encoded)==int(size)
    count=int(re.findall(r'as long as ni_i < (\d+)',init)[-1])
    n,data=reference(encoded.encode(),1048576);data=bytes(data[:n])
    at=0
    for _ in range(count):
        at+=1+data[at]+12
    entries=[];kinds={}
    while at<n:
        _,code_size,meta_size=struct.unpack_from('<HII',data,at);at+=10
        meta=data[at+code_size:at+code_size+meta_size];at+=code_size+meta_size
        pos=0;groups=[]
        while pos<len(meta):
            tag=chr(meta[pos]);pos+=1
            symbol=argc=length=digest=0
            if tag=='G':
                length,digest=struct.unpack_from('<IQ',meta,pos);pos+=12
            if tag in 'BDC':
                symbol=struct.unpack_from('<H',meta,pos)[0];pos+=2
                if tag in 'DC':
                    kind=3 if tag=='D' else 1
                    assert symbol not in kinds or kinds[symbol]==kind
                    kinds[symbol]=kind
                if tag=='C':argc=meta[pos];pos+=1
            sites=struct.unpack_from('<H',meta,pos)[0];pos+=2
            locations=[]
            for _ in range(sites):
                offset=struct.unpack_from('<H',meta,pos)[0];pos+=2;delta=0
                if tag in 'DK':
                    delta=struct.unpack_from('<b',meta,pos)[0];pos+=1
                locations.append((offset,delta))
            groups.append((tag,symbol,argc,length,digest,locations))
        assert pos==len(meta)
        entries.append((meta,groups))
    assert at==n
    # A maximum-width location count followed by a guard catches skip-width
    # mistakes without reading any location in either validation-only lane.
    wide=b'K'+struct.pack('<H',65535)+b'\xff\xff\x80'*65535+b'G'+struct.pack('<IQH',7,19,0)
    return count,kinds,entries,wide

def expected(entries,wide):
    output=bytearray()
    for mode in range(4):
        for dry in range(3):
            log=[];code=bytearray(b'\xa5'*CODE_BYTES)
            def add(*values):log.append(struct.pack('<5Q',*(v&MASK for v in values)))
            for owner,(_,groups) in enumerate(entries,1):
                result=1
                for tag,symbol,argc,length,digest,sites in groups:
                    if tag=='G' and dry:
                        add(4,owner,length,digest,0)
                        if mode==1 and owner%17==0:result=0;break
                    if tag=='B' and dry:
                        add(5,symbol,dry,0,0)
                        if mode==2 and symbol%13==0:result=0;break
                    ref=0
                    if tag in 'DC':
                        if mode==3 and symbol%11==0:
                            if dry!=2:add(6,5001+symbol,9,0,0)
                            result=0;break
                        ref=100000+(symbol+1)*16 if tag=='D' else symbol+1
                    if tag=='K' and dry==0:add(3,0,0,0,0);ref=7331
                    if dry==0:
                        for offset,delta in sites:
                            if tag in 'DK':add(1,17+offset,ref-delta,0,0)
                            if tag=='C':add(2,17+offset,ref,owner,argc)
                            if tag=='T':struct.pack_into('<I',code,17+offset,(-offset-6)&0xffffffff)
                add(0,owner,dry,result,0)
            if dry:
                add(4,37,7,19,0);add(0,0,dry,1,0)
            output+=struct.pack('<Q',len(log))+b''.join(log)+code
    return bytes(output)

def fixture(core,count,kinds,entries,wide):
    data=struct.pack('<Q',len(entries))
    data+=b''.join(struct.pack('<Q',len(meta))+meta for meta,_ in entries)
    data+=struct.pack('<Q',len(wide))+wide
    text=support(core)+"""arena: 0
code: 0
n_kinds: 0
n_vals: 0
DCE_HASH: 131072
log: 0
log_n: 0
mode: 0
record tag a b c d:
  if log_n >= 200000
    syscall(60,9,0,0,0,0,0)
  at: log + log_n * 40
  poke_i64(at,0,tag)
  poke_i64(at,8,a)
  poke_i64(at,16,b)
  poke_i64(at,24,c)
  poke_i64(at,32,d)
  log_n: log_n + 1
  return 0
sym_find p n:
  dummy: record(6,p,n,0,0)
  return 0
p3_dce_slot p n:
  return 0 - 1
p3_dce_findat slot p n:
  return 0 - 1
native_bodyok owner length digest:
  dummy: record(4,owner,length,digest,0)
  if mode is 1 and owner % 17 is 0
    return 0
  return 1
native_dependency index dry:
  dummy: record(5,index,dry,0,0)
  if mode is 2 and index % 13 is 0
    return 0
  return 1
canary_data:
  dummy: record(3,0,0,0,0)
  return 7331
rf_at at value:
  return record(1,at,value,0,0)
native_callfix at id owner argc:
  return record(2,at,id,owner,argc)
"""
    text+=''.join(function(core,name) for name in ('kind_of','val_of','native_ref','native_gslot','native_reloc'))
    text+=f"""main:
  dummy: oracle_init()
  arena: syscall(9,0,4194304,3,34,0 - 1,0)
  n_kinds: arena + 65536
  n_vals: arena + 73728
  code: _sov_alloc({CODE_BYTES})
  log: _sov_alloc(8000000)
  input: _sov_alloc({len(data)})
  got: 0
  as long as got < {len(data)}
    part: syscall(0,0,input + got,{len(data)} - got,0,0,0)
    if part <= 0
      return 4
    got: got + part
  mode: 0
  as long as mode < 4
    dry: 0
    as long as dry < 3
      id: 0
      as long as id < {count}
        pool: arena + 880640 + id * 64
        poke_i64(pool,0,5001 + id)
        poke_i64(pool,8,9)
        ref: id + 1
        slot: id + 1
        if mode is 3 and id % 11 is 0
          ref: 0
          slot: 0 - 1
        poke_i64(pool,32,ref)
        poke_i64(pool,40,slot)
        poke_i64(n_vals,(id + 1) * 8,100000 + (id + 1) * 16)
        row: arena + DCE_HASH + (id + 1) * 32
        poke_byte(row,16,1)
        poke_byte(row,25,1)
        id: id + 1
"""
    for symbol,kind in sorted(kinds.items()):
        text+=f'      poke_byte(n_kinds,{symbol+1},{kind})\n      poke_byte(arena + DCE_HASH + {(symbol+1)*32},27,{int(kind==3)})\n'
    text+=f"""      i: 0
      as long as i < {CODE_BYTES}
        poke_byte(code,i,165)
        i: i + 1
      log_n: 0
      at: 8
      owner: 1
      as long as owner <= {len(entries)}
        size: peek_i64(input,at)
        at: at + 8
        result: native_reloc(input + at,size,17,owner,dry)
        dummy: record(0,owner,dry,result,0)
        at: at + size
        owner: owner + 1
      if dry is not 0
        size: peek_i64(input,at)
        result: native_reloc(input + at + 8,size,17,37,dry)
        dummy: record(0,0,dry,result,0)
      poke_i64(arena,0,log_n)
      dummy: syscall(1,1,arena,8,0,0,0)
      dummy: syscall(1,1,log,log_n * 40,0,0,0)
      dummy: syscall(1,1,code,{CODE_BYTES},0,0,0)
      dry: dry + 1
    mode: mode + 1
  return 0
"""
    return text,data

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--compiler',type=Path,default=ROOT/'compilers/linux/compiler')
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    core=(ROOT/'tools/fast/native_core.sov').read_text()
    count,kinds,entries,wide=records(core);source,data=fixture(core,count,kinds,entries,wide)
    want=expected(entries,wide)
    blob,relocs=compile_kernels()['auto_native_reloc'];signature=longest_signature(blob,relocs)
    lanes={}
    with tempfile.TemporaryDirectory(prefix='sov-relocations-') as td:
        t=Path(td)
        for lane in ('source','native'):
            src,image=t/'probe.sov',t/'probe'
            src.write_text(source if lane=='native' else source.replace('compile_src','probe_compile'))
            run([a.compiler.resolve(),src,'-o',image,'--unsafe','--allow-fs'])
            selected=signature in image.read_bytes()
            assert selected==(lane=='native'),(lane,'selection',selected)
            got=run([image],data).stdout
            assert got==want,(lane,len(got),len(want),next(((i,x,y) for i,(x,y) in enumerate(zip(got,want)) if x!=y),None))
            lanes[lane]=dict(native_selected=selected,bytes=len(got),sha256=hashlib.sha256(got).hexdigest())
    report=dict(passed=True,descriptors=len(entries),modes=4,dry_lanes=3,maximum_location_count=65535,
                complete_callback_order_and_code=True,lanes=lanes,
                compiler_sha256=hashlib.sha256(a.compiler.resolve().read_bytes()).hexdigest(),
                source_sha256=hashlib.sha256(core.encode()).hexdigest())
    if a.output:a.output.write_text(json.dumps(report,indent=2)+'\n')
    print(f"{len(entries)} descriptors x 4 rejection modes x 3 application/validation lanes; source/native callbacks and complete code exact")
if __name__=='__main__':main()
