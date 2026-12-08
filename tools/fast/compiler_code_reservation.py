#!/usr/bin/env python3
"""Verify the native arena code slice, deferred release and two actual grows."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import struct
import subprocess
import tempfile
from compiler_descriptor import main_variant
from build_wasm_direct import frontend_policy

ROOT=Path(__file__).resolve().parents[2]
BODY="""main argc argv:
  if core_init() is not 0
    return 10
  if argc < 0
    compile_src(0)
  if code is not arena + CODE_AT or CODE_CAP is not 67108864
    return 11
  if p3_release_pending is not 1
    return 12
  original_cap: CODE_CAP
  neighbor: arena + CODE_AT + CODE_CAP
  neighbor2: arena + CFG_AT
  poke_i64(neighbor,0,1357911)
  poke_i64(neighbor2,0,2468022)
  poke_i64(code,0,1234567)
  poke_i64(code,original_cap - 8,7654321)
  round: 0
  as long as round < 2
    old_cap: CODE_CAP
    clen: old_cap - 16
    p3_code_room(32)
    if CODE_CAP is not old_cap * 2 or p3_release_pending is not 0
      return 13
    if peek_i64(code,0) is not 1234567 or peek_i64(code,original_cap - 8) is not 7654321
      return 14
    if peek_i64(code,old_cap) is not 0 or peek_i64(code,CODE_CAP - 8) is not 0
      return 15
    if peek_i64(neighbor,0) is not 1357911 or peek_i64(neighbor2,0) is not 2468022
      return 16
    round: round + 1
  out: arena + DIAG_AT
  poke_i64(out,0,original_cap)
  poke_i64(out,8,CODE_CAP)
  poke_i64(out,16,p3_release_pending)
  poke_i64(out,24,round)
  dummy: syscall(1,1,out,32,0,0,0)
  return 0
"""

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--compiler',type=Path,default=ROOT/'compilers/linux/compiler')
    ap.add_argument('--output',type=Path)
    args=ap.parse_args()
    resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    cc=args.compiler.resolve()
    core=(ROOT/'tools/fast/native_core.sov').read_text()
    wasm=frontend_policy(core)
    assert '    CODE_CAP: 268435456\n    code: p3_initial(CODE_CAP)\n' in wasm
    assert 'syscall(11,arena + 67108864,134217728,0,0,0,0)' in wasm
    anchor="p3_region old bytes need:\n"
    assert core.count(anchor)==1
    retained=core.replace(anchor,anchor+"  p3r_source_control: 0\n",1)
    lanes=[]
    with tempfile.TemporaryDirectory(prefix='sov-code-reservation-') as td:
        src,out=Path(td)/'probe.sov',Path(td)/'probe'
        for lane,text in [('native',core),('retained-region-body',retained)]:
            src.write_text(main_variant(text,BODY))
            build=subprocess.run([str(cc),str(src),'-o',str(out),'--unsafe','--allow-fs'],
                                 cwd=ROOT,capture_output=True,timeout=30)
            assert build.returncode==0,(lane,build.returncode,build.stderr[-2000:])
            got=subprocess.run([str(out)],cwd=ROOT,capture_output=True,timeout=15)
            assert got.returncode==0,(lane,got.returncode,got.stdout,got.stderr[-1000:])
            assert got.stdout==struct.pack('<4Q',67108864,268435456,0,2),(lane,got.stdout)
            lanes.append(lane)
    report=dict(passed=True,compiler_sha256=hashlib.sha256(cc.read_bytes()).hexdigest(),
                source_sha256=hashlib.sha256(core.encode()).hexdigest(),
                address_space_limit_bytes=1024**3,
                initial_code_bytes=67108864,final_code_bytes=268435456,
                actual_code_growths_per_lane=2,lanes=lanes,preserved_first_and_last_original_words=True,
                zero_filled_extensions=True,adjacent_arena_markers_preserved=True,
                pending_release_cleared_on_first_growth=True,
                wasm_separate_256MiB_mapping_policy_preserved=True)
    if args.output:args.output.write_text(json.dumps(report,indent=2)+'\n')
    print('native 64/128/256 MiB code reservations, adjacent mappings and Wasm policy passed')
    return 0
if __name__=='__main__':raise SystemExit(main())
