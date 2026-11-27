#!/usr/bin/env python3
"""Inspect the actual compression schedule and vector state after return."""
import argparse
import ctypes as C
import hashlib
import json
from pathlib import Path
import resource
import tempfile
from compiler_rows import run
from keyword_ids import function
ROOT = Path(__file__).resolve().parents[2]
WRAPPER = r"""
.text
.globl sov_sha_state
.type sov_sha_state,@function
sov_sha_state:
    endbr64
    pushq %rbp
    movq %r8,%rbp
    subq $1024,%rsp
    movabs $0xa5a5a5a5a5a5a5a5,%rax
    leaq 24(%rsp),%r10
    movl $100,%r11d
1:
    movq %rax,(%r10)
    addq $8,%r10
    decl %r11d
    jne 1b
    addq $880,%rsp
    call k_sha256_sw@PLT
    leaq -856(%rsp),%r10
    xorl %r11d,%r11d
2:
    movq (%r10,%r11,8),%rax
    movq %rax,(%rbp,%r11,8)
    incl %r11d
    cmpl $100,%r11d
    jne 2b
"""
for _i in range(9):
    WRAPPER += f"    vmovdqu %ymm{_i},{800+_i*32}(%rbp)\n"
WRAPPER += """    vzeroupper
    addq $144,%rsp
    popq %rbp
    ret
.size sov_sha_state,.-sov_sha_state
.section .note.GNU-stack,"",@progbits
"""

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output",type=Path)
    a=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    core=(ROOT/"tools/fast/native_core.sov").read_text()
    # Constants are reconstructed independently from the retained FIPS table.
    import re
    table=function(core,"bid_k")
    constants=[(int(i),int(v)) for i,v in re.findall(r"if i is ([0-9]+)\s+return ([0-9]+)",table)]
    assert [i for i,v in constants]==list(range(64))
    values=[v for i,v in constants]
    key=(C.c_uint*64)(*values)
    initial=(0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19)
    rows=[]
    with tempfile.TemporaryDirectory(prefix="sov-sha-state-") as td:
        t=Path(td)
        cap_source=t/"cap.sov";cap_source.write_text("main:\n  print hw_avx2_have()\n")
        cap=t/"cap";run([ROOT/"compilers/linux/compiler",cap_source,"-o",cap])
        supported=run([cap]).stdout.strip()==b"1"
        if not supported:
            report=dict(passed=True,avx2_host=False,unverified="AVX2 schedule stack/vector state requires enabled AVX2 OS state")
        else:
            wrapper=t/"wrapper.S";wrapper.write_text(WRAPPER)
            library=t/"state.so"
            run(["gcc","-shared","-fPIC",ROOT/"tools/fast/kernels_sha256.S",wrapper,"-o",library])
            lib=C.CDLL(str(library))
            compress=lib.sov_sha_state
            compress.argtypes=[C.c_void_p,C.c_void_p,C.c_long,C.c_void_p,C.c_void_p]
            for n in (0,1,55,56,63,64,65,119,120,127,128,129,192,255,256,1024):
                raw=bytes((i*37+n)%256 for i in range(n))
                padded=raw+b"\x80"+bytes((55-n)%64)+(8*n).to_bytes(8,"big")
                data=C.create_string_buffer(padded)
                state=(C.c_uint*8)(*initial)
                out=(C.c_ubyte*1088)()
                blocks=len(padded)//64
                compress(state,data,blocks,key,out)
                got=b"".join(v.to_bytes(4,"big") for v in state)
                assert got==hashlib.sha256(raw).digest(),("digest",n)
                scratch=bytes(out[:800])
                assert scratch[512:]==bytes(288),("scalar scratch wipe",n)
                if blocks>=2:
                    assert scratch==bytes(800),("pair scratch wipe",n)
                    assert bytes(out[800:])==bytes(288),("full YMM scratch wipe",n)
                else:
                    assert scratch[:512]==bytes([165])*512,("one block touched pair scratch",n)
                    for i in range(9):
                        assert bytes(out[800+i*32:816+i*32])==bytes(16),("XMM scratch wipe",n,i)
                rows.append(dict(source_bytes=n,blocks=blocks,digest=got.hex(),pair_used=blocks>=2))
            report=dict(passed=True,avx2_host=True,cases=rows,
                        inspected="800 exact stack bytes after return and XMM0..8; full YMM0..8 on pair path",
                        implementation_sha256=hashlib.sha256((ROOT/"tools/fast/kernels_sha256.S").read_bytes()).hexdigest())
    if a.output:
        a.output.write_text(json.dumps(report,indent=2)+"\n")
    print("actual SHA stack schedule and vector state inspected after return" if supported else report["unverified"])
if __name__=="__main__":
    main()
