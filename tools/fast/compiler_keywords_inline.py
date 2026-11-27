#!/usr/bin/env python3
"""The actual inlined C packed classifier versus independent exact identities."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import resource
import struct
import tempfile
from compiler_rows import run
from gen_compiler_keywords import c_kernel, INTRINSICS as GENERATED
from keyword_ids import INTRINSICS
ROOT=Path(__file__).resolve().parents[2]
SUPPORT=r"""
#include <stdio.h>
#include <stdint.h>
#include <sys/mman.h>
typedef long I;
typedef unsigned long U;
typedef unsigned char B;
typedef unsigned int AW __attribute__((aligned(1),may_alias));
typedef unsigned long AU __attribute__((aligned(1),may_alias));
typedef unsigned short AH __attribute__((aligned(1),may_alias));
I src;
static inline B r8(I p,I o){return *(const B*)(p+o);}
static inline U r64(I p,I o){return *(const AU*)(p+o);}
static inline unsigned r32(I p,I o){return *(const AW*)(p+o);}
"""
MAIN=r"""
int main(void){
  B *mapping=mmap(0,8192,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
  if(mapping==MAP_FAILED||mprotect(mapping+4096,4096,PROT_NONE))return 2;
  unsigned n,i=0;
  while(fread(&n,4,1,stdin)==1){
    if(n>4096-32)return 3;
    B *start=mapping+4096-n;
    if(n&&fread(start,1,n,stdin)!=n)return 4;
    I q=i++&31;
    src=(I)start-q;
    unsigned got=(unsigned)k_compiler_auto_intrinsic_id(q,n);
    if(fwrite(&got,4,1,stdout)!=1)return 5;
  }
  return ferror(stdin)?6:0;
}
"""
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output",type=Path)
    a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    text=c_kernel("intrinsic_id",GENERATED)
    expected_inline=text.replace("I k_compiler_auto_intrinsic_id(",
          "static inline __attribute__((always_inline)) I compiler_inline_intrinsic_id(",1)
    assert expected_inline in (ROOT/"tools/fast/kernels_compiler_algorithms.inc").read_text()
    rows=[b"",b"a",bytes(17),b"ordinary_identifier"]
    for word in INTRINSICS:
        b=word.encode()
        rows += [b,b+b"_",b[:-1],b"x"+b,b.upper()]
        for pos in range(len(b)):
            for value in (0,1,35,65,95,127,128,255):
                rows.append(b[:pos]+bytes([value])+b[pos+1:])
    for width in (3,4,7,8,9,15,16):
        for pos in range(width):
            for value in range(256):
                rows.append(b"a"*pos+bytes([value])+b"a"*(width-pos-1))
    rng=random.Random(0xC1A551F1)
    rows += [bytes(rng.randrange(256) for _ in range(rng.randrange(18))) for _ in range(4096)]
    ids={name.encode():i for i,name in enumerate(INTRINSICS,1)}
    payload=b"".join(struct.pack("<I",len(row))+row for row in rows)
    expected=b"".join(struct.pack("<I",ids.get(row,0)) for row in rows)
    with tempfile.TemporaryDirectory(prefix="sov-inline-keywords-") as td:
        t=Path(td);source=t/"probe.c";out=t/"probe"
        source.write_text(SUPPORT+text+MAIN)
        run(["gcc","-O3","-fno-strict-aliasing","-fwrapv","-fno-jump-tables",
             "-fno-tree-switch-conversion",source,"-o",out])
        result=run([out],payload)
        assert result.stdout==expected,("C packed IDs",len(result.stdout),len(expected),
            next((i//4 for i,(x,y) in enumerate(zip(result.stdout,expected)) if x!=y),None))
    report=dict(passed=True,cases=len(rows),guard="every exact span ends at PROT_NONE, with 32 source offsets",
                c_sha256=hashlib.sha256(text.encode()).hexdigest(),
                output_sha256=hashlib.sha256(expected).hexdigest())
    if a.output:a.output.write_text(json.dumps(report,indent=2)+"\n")
    print(len(rows),"exact inlined packed keyword identities at guard pages")
if __name__=="__main__":main()
