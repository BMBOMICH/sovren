#!/usr/bin/env python3
"""Compare complete ID-indexed graph state in fresh source/native processes.

Retains the historical lexical corpus and malformed class cases. Initial line
capacities now grow, matching the production frontend contract. No previous
result or executable is used as an oracle or a build cache.
"""
import argparse,hashlib,json,random,re,resource,struct,tempfile
from pathlib import Path
from source_dependencies import stage_relative_includes
from compiler_rows import run
from compiler_descriptor import main_variant,signature
from keyword_ids import function
ROOT=Path(__file__).resolve().parents[2]
CORE=ROOT/"tools/fast/native_core.sov"

def cases():
    rows = [
        b"main:\n  return 0\n",
        b"G: 2\nH: G + 1\nf x:\n  return x + H\nmain:\n  return f(G)\n",
        b"#~\nprivate exported x:\n  return x\nmain:\n  return 0\n",
        b"f:\n\treturn g()\ng:\n  return 1\nmain:\n  return f()\n",
        b"f:\r\n  return g()\r\ng:\r\n  return 1\r\n",
        b"main:\n  print 'f() _sov_missing() # : '\n  return 0\n",
        b'main:\n  print "escaped \\" _sov_missing() f()"\n  return 0\n',
        b"main:\n  return _sov_missing()\n",
        b"main:\n  return addr_of(later)\nlater:\n  return 2\n",
        b"main:\n  p: fn(later)\n  return 0\nlater:\n  return 2\n",
        b"main:\n  return 0\nasync worker:\n  return 1\n",
        b"struct Sample:\n  value: i64\nmain:\n  return 0\n",
        b"impl Trait Type:\n  method target\ntarget:\n  return 42\nmain:\n  return 0\n",
        b"dead:\n  return absent()\nmain:\n  return 0\n",
        b"#~\none:\n  addr_of two\ntwo:\n  return one()\n",
        b"main:\n  syscall(1,2,0,0,0,0,0)\n  syscall(1,1,0,0,0,0,0)\n",
        b"main:\n  as long as 1\n    leave\n  wipe 0\n",
        b"main:\n  return 0 #~\n#~\nnext:\n  return 2\n",
        b"\n#~\n\n# comment\nmain:\n  return 0\n\n",
    ]
    # Length bits are only a rejection filter; equal modulo-64 lengths and
    # changes between task/global definitions must retain exact graph state.
    for lengths in ((1,63,64,65), (127,128,129), (2,66,130)):
        names = [chr(65+i) * n for i,n in enumerate(lengths)]
        row = "".join(name + ": 1\n" for name in names)
        row += "1234: 7\nmain:\n  return " + " + ".join(names + ["1234"]) + "\n"
        rows.append(row.encode())
    rows.append(b"A: 1\nA:\n  return 2\nmain:\n  return A()\n")
    rng = random.Random(0xDCEC0DE)
    words = ["print", "secret", "scoped", "match", "wipe", "syscall", "wrap_add",
             "atomic_add", "simd_memmem", "str_eq", "hw_sha256", "hw_sin_fma",
             "hw_exp_fma", "array_sum", "write_out", "keep"]
    for case in range(40):
        lines = ["A: 1", "B: A + 2"]
        count = rng.randrange(1, 18)
        for i in range(count):
            lines += ["#~"] if rng.randrange(13) == 0 else []
            lines.append(("private " if i % 5 == 0 else "") + f"node_{i} x:")
            for _ in range(rng.randrange(1, 7)):
                target = rng.randrange(count)
                choice = rng.randrange(7)
                lines.append((" " if choice == 6 else "  ") + (
                    f"return node_{target}(x)" if choice < 2 else
                    f"v: node_{target}(B)" if choice == 2 else
                    f'print "node_{target}() # _sov_absent()"' if choice == 3 else
                    f"# node_{target}() \\" if choice == 4 else
                    f"v: {rng.choice(words)}(x)" if choice == 5 else
                    "return B"))
        lines += ["main:", f"  return node_{rng.randrange(count)}(A)"]
        rows.append(("\n".join(lines) + "\n").encode())
    # Candidate lists cross their first capacity boundary and preserve enum
    # members, indented module/entry markers, tabs/CR and impl obligations.
    rows += [("enum Wide:\n" + "".join(f"  member_{i}\n" for i in range(300))
              + "main:\n  return 0\n").encode(),
             ("".join(f"node_{i}:\n  return {i}\n" for i in range(300))
              + "main:\n  return node_299()\n").encode(),
             b"impl Trait Type:\n  invoke target\ntarget:\n  return 42\nmain:\n  return 0\n",
             b"impl Trait Type:\n  invoke target\n  #@0\nmain:\n  return 0\ntarget:\n  return 1\n",
             b"dead:\n  x: 1\n  #~\n\t#@0\nmain:\r\n  return 0\n"]
    return rows

def fixture(core):
    body = """main argc argv:
  if core_init() is not 0
    return 3
  if argc < 0
    compile_src(0)
  build_classes()
  input: _sov_alloc(65536)
  got: syscall(0,0,input,65536,0,0,0)
  if got < 16
    return 4
  length: peek_i32(input,0)
  if length + 16 is not got
    return 5
  src: input + 16
  slen: length
  flags: peek_i32(input,4)
  shape: peek_i32(input,8)
  LINE_MAX: peek_i32(input,12)
  if shape is 1
    poke_byte(cls,95,0)
  if shape is 2
    poke_byte(cls,33,1)
  if shape is 3
    poke_byte(cls,255,1)
  source_lines(src,slen,0,0)
  p3_mod_index(slen)
  psc: 0
  need_rt: band(flags,1)
  saw_use: band(flags,2)
  NOOPT: band(bshr(flags,2),1)
  result: dce_scan(slen)
  out: _sov_alloc(128)
  poke_i64(out,0,result)
  poke_i64(out,8,bad)
  poke_i64(out,16,psc)
  poke_i64(out,24,need_rt)
  poke_i64(out,32,pre_p)
  poke_i64(out,40,pre_v)
  poke_i64(out,48,pre_h)
  poke_i64(out,56,pre_r)
  poke_i64(out,64,pre_f)
  poke_i64(out,72,pre_w)
  poke_i64(out,80,buf_on)
  poke_i64(out,88,p3_dce_n)
  poke_i64(out,96,p3_mod_en)
  syscall(1,1,out,104,0,0,0)
  i: 0
  as long as i < p3_dce_n
    row: arena + DCE_HASH + i * 16
    name: peek_i64(p3_symnames,i * 16)
    if name is not 0
      name: name - src
    poke_i64(out,0,i)
    poke_i64(out,8,name)
    poke_i64(out,16,peek_i32(p3_symnames,i * 16 + 8))
    poke_i64(out,24,peek_i64(row,0))
    poke_i64(out,32,peek_i64(row,8))
    poke_i64(out,40,peek_byte(p3_decl_kind,i))
    poke_i64(out,48,peek_i32(p3_decl_pos,i * 4))
    syscall(1,1,out,56,0,0,0)
    i: i + 1
  syscall(1,1,arena + DCE_EDGE,p3_mod_en * 8,0,0,0)
  return 0
"""
    return main_variant(core,body)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output",type=Path);ap.add_argument("--shard",default="1/1")
    ap.add_argument("--compiler",type=Path,default=ROOT/"compilers/linux/compiler")
    a=ap.parse_args();cc=a.compiler.resolve();part,total=map(int,a.shard.split("/"));assert 1<=part<=total
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    core=CORE.read_text();rows=[(r,0) for r in cases()]
    rows += [(b"A_B: 1\nnode_one:\n  return A_B + node_two()\nnode_two:\n  return 2\nmain:\n  return node_one()\n",1),
             (b"A!B: 1\nnode!one:\n  return A!B\nmain:\n  return node!one()\n",2),
             (b"A\xffB: 1\nmain:\n  return A\xffB\n",3)]
    work=[(i,r,shape,cap) for i,(r,shape) in enumerate(rows) if i%total==part-1 for cap in (3,16,131072)]
    sig=signature(core,"dce_scan");source=fixture(core);lanes={};reference=[]
    with tempfile.TemporaryDirectory(prefix="sov-compiler-graph-") as td:
        d=Path(td)
        for lane in ("source-full","source","native","body-mutant"):
            probe=source
            if lane.startswith("source"):
                probe=probe.replace("dce_scan","graph_reference_scan")
            if lane=="source-full":
                probe=probe.replace("  p3_mod_index(slen)\n", "  p3_index_ready: 0\n  p3_mod_index(slen)\n", 1)
            if lane=="body-mutant":
                old=function(probe,"dce_scan")
                probe=probe.replace(old,old.replace("\n","\n  # exact-body guard mutant\n",1),1)
            path,out=d/"probe.sov",d/"probe";path.write_text(probe)
            stage_relative_includes(ROOT/"tools/fast/native_core.sov",d,probe)
            run([cc,path,"-o",out,"--unsafe","--allow-fs"])
            assert (sig in out.read_bytes())==(lane=="native"),(lane,"native graph selection")
            digest=hashlib.sha256();size=0
            for index,(i,row,shape,cap) in enumerate(work):
                result=run([out],struct.pack("<4I",len(row),i%8,shape,cap)+row)
                state=result.stdout
                assert len(state)>=104
                count,edges=struct.unpack_from("<2Q",state,88)
                assert len(state)==104+count*56+edges*8,(lane,i,len(state),count,edges)
                if lane=="source-full":reference.append(state)
                assert state==reference[index],(lane,i,cap,"complete graph state")
                digest.update(state);size+=len(state)
            lanes[lane]=dict(graphs=len(work),state_bytes=size,sha256=digest.hexdigest())
    report=dict(passed=True,corpus_cases=len(rows),shard=a.shard,
        initial_line_capacities=[3,16,131072],state="all flags, every stable-ID record, every live edge byte",
        lanes=lanes,compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),
        source_sha256=hashlib.sha256(core.encode()).hexdigest())
    if a.output:a.output.write_text(json.dumps(report,indent=2)+"\n")
    print(len(work),"complete ID-indexed graph states in full-walk/source/native/body-mutant lanes")
if __name__=="__main__":main()
