#!/usr/bin/env python3
"""Rebuild both PE compilers and join cross output to native Windows proof."""
from pathlib import Path
import argparse,hashlib,json,resource,shutil,struct,tempfile
import build_windows_full as build
ROOT=Path(__file__).resolve().parents[2]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('native_stage',type=Path);a=ap.parse_args()
 resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
 native=json.loads((a.native_stage/'evidence.json').read_text())
 assert native['fixed_point'] and all(r['rc']==0 for r in native['generations'])
 with tempfile.TemporaryDirectory(prefix='sov8-win-promote-') as td:
  d=Path(td);driver=d/'compiler';exe=d/'compiler.exe';receipt=build.build(driver,native_output=exe)
  assert receipt['native_compiler_sha256']==native['compiler_sha256']
  assert receipt['source_sha256']==native['source_sha256']
  images={}
  for item in native['rows']:
   name=item['fixture'];src=a.native_stage/(name+'.sov');out=d/(name+'.exe')
   assert sha(src)==item['source_sha256']
   build.run([driver,src,'-o',out]);assert sha(out)==item['image_sha256']
   b=out.read_bytes();h=struct.unpack_from('<I',b,60)[0]+24
   assert struct.unpack_from('<H',b,h+70)[0]==0x4160
   assert all(r['rc']==0 for r in item['native'])
   images[name]=dict(bytes=len(b),sha256=sha(out),dll_characteristics='0x4160')
  assert images['hello']['bytes']<=2560
  shutil.copy2(driver,ROOT/'compilers/windows/compiler');shutil.copy2(exe,ROOT/'compilers/windows/compiler.exe')
 receipt.update(schema=2,date='2026-11-27',images=images,entropy='ADVAPI32!SystemFunction036',dll_characteristics='0x4160',native_verified=True)
 evidence=ROOT/'tools/fast/evidence'
 (evidence/'agent8-pe-2026-11-27.json').write_text(json.dumps(receipt,indent=2)+'\n')
 native.update(driver='compilers/windows/compiler',driver_sha256=receipt['compiler_sha256'],fixture_sha256=sha(ROOT/'tools/fast/fixtures/rollout_hello.sov'),entropy_fixture_sha256=sha(ROOT/'tools/fast/fixtures/windows_entropy.sov'))
 (evidence/'agent8-windows-native-2026-11-27.json').write_text(json.dumps(native,indent=2)+'\n')
 (evidence/'agent8-windows-bootstrap-2026-11-27.json').write_text(json.dumps(dict(schema=2,date='2026-11-27',host='Windows kernel',driver='compilers/windows/compiler.exe',driver_sha256=receipt['native_compiler_sha256'],derived_source_sha256=receipt['source_sha256'],rc=0,promoted=True,fixed_point=True,generations=native['generations']),indent=2)+'\n')
 print('Windows cross/native promotion: fixed point, identical fixture bytes, native gates passed')
if __name__=='__main__':main()
