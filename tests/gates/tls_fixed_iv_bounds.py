#!/usr/bin/env python3
"""TLS 1.2 four-byte fixed IV at a guard-page end, with a faulting read control."""
import argparse,hashlib,json,os,sys
from pathlib import Path
R=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(R/'tests/gates'));sys.path.insert(0,str(R/'tools/verification'))
from crypto_tls_gate import val
from fixture_source import unsafe_tasks
from tls_record_gate import check,wire12,CHECKS
from case_batch import run_batch
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 os.environ['SOVREN_ARM64_KERNEL']='/root/sovren-arm64-test-kernel'
 os.environ['TMPDIR']='/tmp'
 w=a.output.parent/(a.output.stem+'-artifacts');w.mkdir(exist_ok=False)
 assert str(w.resolve()).startswith(('/tmp/','/var/tmp/'))
 check([wire12(0,23,b'hello'),wire12(1,21,b'\1\0')],b'hello',version=12)
 source,want,_=CHECKS.pop()
 old=val('iv','01020304')
 guard='''    mmap_no: 9
    protect_no: 10
    if arch_arm64() is 1
        mmap_no: 222
        protect_no: 226
    guard: syscall(mmap_no, 0, 8192, 3, 34, 0 - 1, 0)
    if guard < 0
        return 90
    if syscall(protect_no, guard + 4096, 4096, 0, 0, 0, 0) is not 0
        return 91
    iv: guard + 4092
    poke_byte(iv, 0, 1)
    poke_byte(iv, 1, 2)
    poke_byte(iv, 2, 3)
    poke_byte(iv, 3, 4)
'''
 assert source.count(old)==1
 source=source.replace(old,guard)
 # The negative control performs exactly the former invalid initialization.
 # A crash proves that padding/allocator slack cannot conceal a 12-byte read.
 control=source.replace("    print tl_step_read(tc, rd, key, iv, out, 100)\n",
     '    cx: gi_begin(key, 16, iv)\n    gi_drop(cx)\n    print tl_step_read(tc, rd, key, iv, out, 100)\n')
 assert control!=source
 cases=[dict(name='four-byte-fixed-IV',source=unsafe_tasks(source),flags=['--allow-net']),
        dict(name='twelve-byte-read-negative-control',source=unsafe_tasks(control),flags=['--allow-net'])]
 lanes={}
 for lane,compiler in [('x86','compilers/linux/compiler'),('arm64','compilers/linux/arm64/compiler.arm64')]:
  rows=run_batch(compiler=R/compiler,cases=cases,lane=lane,evidence=w/lane,
                 kernel=Path(os.environ['SOVREN_ARM64_KERNEL']),child_timeout=15)
  outcomes=[]
  for i,row in enumerate(rows):
   b,e=row['build'],row['execute'];success=b['rc']==0 and e is not None
   ok=success and ((e['rc']==0 and e['stdout'].encode()==want and not e['stderr']) if i==0 else e['rc'] in (-11,139))
   outcomes.append(dict(name=row['name'],passed=ok,build=b,execute=e,source_sha256=row['source_sha256'],
     image_sha256=hashlib.sha256(row['image']).hexdigest() if row['image'] else None))
  lanes[lane]=dict(compiler_sha256=sha(R/compiler),passed=all(x['passed'] for x in outcomes),rows=outcomes)
  print(lane,lanes[lane]['passed'],flush=True)
 report=dict(schema=1,property='TLS 1.2 fixed IV is read for four bytes only; reused GCM context receives a complete initialized nonce',
   tls_sha256=sha(R/'library/net/tls.sov'),gcm_sha256=sha(R/'library/crypto/gcm.sov'),lanes=lanes,
   arm64_scope='full-system QEMU ARM64 Linux guest, no native hardware claim',passed=all(x['passed'] for x in lanes.values()))
 a.output.write_text(json.dumps(report,indent=2)+'\n')
 return 0 if report['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
