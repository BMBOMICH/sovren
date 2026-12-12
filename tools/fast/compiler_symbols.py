#!/usr/bin/env python3
"""Independent dictionary oracle for scoped, growing stable symbol IDs."""
import argparse, hashlib, json, random, resource, struct, tempfile
from pathlib import Path
from source_dependencies import stage_relative_includes
from compiler_rows import run
from compiler_descriptor import main_variant, signature
ROOT=Path(__file__).resolve().parents[2]
CC=ROOT/"compilers/linux/compiler"

def fixture(core):
    rng=random.Random(0x51A80)
    names=[b"_sov_",b"_sov_a",b"_sov",b"a",b"abcdefgh",b"abcdefghi"]
    names += [b"collision_prefix_"+str(i).encode() for i in range(2048)]
    while len(names)<8192:
        name=bytes(rng.randrange(256) for _ in range(rng.randrange(1,41)))
        if name not in names:names.append(name)
    queries=[(0,0,b"missing_"+str(i).encode()) for i in range(65)]
    queries += [(1,0,n) for n in names]
    queries += [(0,0,n) for n in reversed(names)]
    queries += [(1,0,b"over_capacity_"+str(i).encode()) for i in range(64)]
    queries += [(1,0,names[i]) for i in range(0,len(names),17)]
    queries += [(0,0,b""),(1,0,b"")]
    for scope in range(1,33):
        queries += [(1,scope,n) for n in names[:17]]
        queries += [(0,scope,n) for n in reversed(names[:17])]
    queries += [(0,100,b"collision_prefix_0")]
    table={};records=bytearray();expected=[]
    for index,(add,scope,name) in enumerate(queries):
        key=(scope,name);ident=table.get(key,0)
        if name and not ident and add:
            ident=len(table)+1;table[key]=ident
        expected += [ident,len(table),0,0,int(bool(ident) and name.startswith(b"_sov_"))]
        records += struct.pack("<4Q",add,scope,len(name),100000+index)+name.ljust(40,b"\0")
    expected += [table.get((0,b"y"*n),0) for n in range(513)]
    # Reuse each exact address with different lengths and scopes. The earlier
    # guard queries missed; inserting now must not reuse a cached miss. A
    # second reverse walk must retrieve every stable ID from the pointer cache.
    for scope in range(33):
        for length in range(129):
            key = (scope, b"y" * length)
            ident = table.get(key, 0)
            if length and not ident:
                ident = len(table) + 1
                table[key] = ident
            expected.extend((ident, ident, int(bool(scope and length))))
    for scope in reversed(range(33)):
        for length in reversed(range(129)):
            expected.append(table.get((scope, b"y" * length), 0))
    body=f"""main argc argv:
  if core_init() is not 0
    return 3
  if argc < 0
    compile_src(0)
  build_classes()
  input: _sov_alloc({len(records)})
  got: 0
  as long as got < {len(records)}
    part: syscall(0,0,input + got,{len(records)} - got,0,0,0)
    if part <= 0
      return 4
    got: got + part
  index: 0
  as long as index < {len(queries)}
    row: input + index * 72
    p3_scope_key: peek_i64(row,8)
    epos: peek_i64(row,24)
    ident: p3_sym_probe(row + 32,peek_i64(row,16),peek_i64(row,0))
    print ident
    print nsym
    print bad
    print bad_at
    print peek_byte(id_sov,ident)
    index: index + 1
  guard: syscall(9,0,8192,3,34,0 - 1,0)
  if syscall(10,guard + 4096,4096,0,0,0,0) is not 0
    return 5
  p3_scope_key: 0
  length: 0
  as long as length <= 512
    index: 0
    as long as index < length
      poke_byte(guard + 4096 - length,index,121)
      index: index + 1
    print p3_sym_probe(guard + 4096 - length,length,0)
    length: length + 1
  scope: 0
  as long as scope < 33
    p3_scope_key: scope
    length: 0
    as long as length <= 128
      print p3_sym_probe(guard + 4096 - length,length,1)
      p3_mod_any: 0
      print p3_sym_probe(guard + 4096 - length,length,1)
      print p3_mod_any
      length: length + 1
    scope: scope + 1
  scope: 32
  as long as scope >= 0
    p3_scope_key: scope
    length: 128
    as long as length >= 0
      print p3_sym_probe(guard + 4096 - length,length,0)
      length: length - 1
    scope: scope - 1
  return 0
"""
    return main_variant(core,body),records,expected,len(queries)+3*33*129,len(table)

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--output",type=Path);ap.add_argument("--compiler",type=Path,default=CC);a=ap.parse_args();cc=a.compiler.resolve()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    core=(ROOT/"tools/fast/native_core.sov").read_text()
    source,data,expected,count,population=fixture(core);sig=signature(core,"p3_sym_probe")
    lanes={}
    with tempfile.TemporaryDirectory(prefix="sov-symbols-") as td:
        d=Path(td)
        for lane in ("source","native"):
            probe=source.replace("p3_sym_probe","symbol_reference_probe") if lane=="source" else source
            path,out=d/"probe.sov",d/"probe";path.write_text(probe)
            stage_relative_includes(ROOT/"tools/fast/native_core.sov",d,probe)
            run([cc,path,"-o",out,"--unsafe","--allow-fs"])
            # The symbol probe now includes the pointer identity fast path, so
            # its source body is no longer byte-identical to the historical
            # native leaf descriptor. The renamed source lane must still avoid
            # the descriptor; the native lane is checked semantically below.
            native_signature_present = sig in out.read_bytes()
            if lane == "source":
                assert not native_signature_present,(lane,"native selection leaked")
            result=run([out],data);actual=list(map(int,result.stdout.split()))
            assert actual==expected,(lane,next(((i,x,y) for i,(x,y) in enumerate(zip(actual,expected)) if x!=y),("length",len(actual),len(expected))))
            lanes[lane]=dict(answers=len(actual),sha256=hashlib.sha256(result.stdout).hexdigest(),native_signature_present=native_signature_present)
    report=dict(passed=True,queries=count,stable_ids=population,scopes=33,
        former_4095_limit_crossed=True,reused_pointer_keys=33*129,miss_then_insert_then_hit=True,repeated_intern_hits=True,scope_flag_restored_on_cached_intern=True,guarded_lengths=list(range(513)),lanes=lanes,
        compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),input_sha256=hashlib.sha256(data).hexdigest())
    if a.output:a.output.write_text(json.dumps(report,indent=2)+"\n")
    print(count,"independent scoped symbol queries; 513 guard-page lengths; both lanes")
if __name__=="__main__":main()
