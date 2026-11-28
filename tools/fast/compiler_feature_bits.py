#!/usr/bin/env python3
"""Check native line-head analysis facts against retained source and explicit cases."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import struct
import tempfile
from compiler_descriptor import main_variant, signature
from compiler_rows import run
from source_dependencies import stage_relative_includes

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / "tools/fast/native_core.sov"
CC = ROOT / "compilers/linux/compiler"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (1024**3,1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0,0))
    # Expected masks are language analysis contracts, independent of generated C.
    cases = [(b"",0),(b"# try borrowed secret struct spawn chan",0),
             (b'print "spawn chan"',0),(b"print 'spawn chan'",0),
             (b"\tordinary",31),(b"\rordinary",31)]
    words = [(b"try",1),(b"raise",1),(b"async",1),(b"borrowed",2),
             (b"secret",4),(b"defer",4),(b"private",16),
             (b"struct",16),(b"enum",16),(b"spawn",8),(b"chan",8)]
    for width in range(65):
        for word,mask in words:
            for suffix in (b"",b" ",b"_suffix"):
                expected = 0 if suffix == b"_suffix" else mask
                if width and mask == 16: expected = 0
                cases.append((b" "*width+word+suffix,expected))
            # A matching prefix must stop at the reserved EOF byte rather
            # than letting an inlined keyword load cross the protected page.
            for end in range(1,len(word)):
                cases.append((b" "*width+word[:end],0))
    cases += [(b"try\nborrowed x\nsecret x\nstruct X:\nspawn f()",31),
              (b"xspawn xchan spawn_ chan_",0),
              (b'print "escaped \\" spawn" # chan',0)]
    data = b"".join(struct.pack("<I",len(raw))+raw for raw,_ in cases)
    expected = b"".join(struct.pack("<Q",mask) for _,mask in cases)
    core = CORE.read_text()
    body = f"""main argc argv:
  dummy: core_init()
  if argc < 0
    compile_src(0)
  build_classes()
  input: _sov_alloc({len(data)})
  got: 0
  as long as got < {len(data)}
    part: syscall(0,0,input + got,{len(data)} - got,0,0,0)
    if part <= 0
      return 4
    got: got + part
  guard: syscall(9,0,8192,3,34,0 - 1,0)
  if syscall(10,guard + 4096,4096,0,0,0,0) is not 0
    return 5
  at: 0
  result: _sov_alloc(8)
  as long as at < {len(data)}
    n: peek_i32(input,at)
    src: guard + 4095 - n
    i: 0
    as long as i < n
      poke_byte(src,i,peek_byte(input,at + 4 + i))
      i: i + 1
    poke_byte(src,n,0)
    p3_scan_features: 0
    bad: 0
    sug_n: 0
    dummy: source_lines(src,n,0,0)
    poke_i64(result,0,p3_scan_features)
    dummy: syscall(1,1,result,8,0,0,0)
    at: at + 4 + n
  return 0
"""
    source = main_variant(core,body)
    native = signature(core,"source_lines")
    lanes = {}
    with tempfile.TemporaryDirectory(prefix="sov-feature-bits-") as td:
        directory = Path(td)
        for lane in ("source","native"):
            probe = source.replace("compile_src","feature_probe_compile") if lane == "source" else source
            path,image = directory/"probe.sov",directory/"probe"
            path.write_text(probe)
            stage_relative_includes(CORE,directory,probe)
            run([CC,path,"-o",image,"--unsafe","--allow-fs"])
            assert (native in image.read_bytes()) == (lane=="native"),(lane,"native selection")
            actual = run([image],data).stdout
            assert actual == expected,(lane,len(actual),len(expected),
                next(((i//8,x,y) for i,(x,y) in enumerate(zip(actual,expected)) if x!=y),None))
            lanes[lane] = dict(passed=True,cases=len(cases),sha256=hashlib.sha256(actual).hexdigest())
    result = dict(passed=True,lanes=lanes,guard="input and one EOF byte end at PROT_NONE",
                  compiler_sha256=hashlib.sha256(CC.read_bytes()).hexdigest(),
                  source_sha256=hashlib.sha256(core.encode()).hexdigest())
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result))

if __name__ == "__main__":
    main()
