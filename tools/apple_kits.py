"""Generate retained Apple ARM64 variants from the qualified macOS core.

Device execution and signing authorization are separate validation stages.
The arm64_32 kit has a distinct Mach-O and pointer ABI generator.
"""
import argparse,hashlib,json,re
from pathlib import Path
R=Path(__file__).resolve().parents[1]
TARGETS={
 'ios':(2,0,(12,0,0),(18,0,0)),
 'tvos':(3,0,(12,0,0),(18,0,0)),
 'watchos':(4,0,(7,0,0),(11,0,0)),
 'visionos':(11,0,(1,0,0),(2,0,0)),
 'ios-simulator':(7,0,(12,0,0),(18,0,0)),
 'tvos-simulator':(8,0,(12,0,0),(18,0,0)),
 'watchos-simulator':(9,0,(7,0,0),(11,0,0)),
 'visionos-simulator':(12,0,(1,0,0),(2,0,0)),
 'arm64e':(2,2,(12,0,0),(18,0,0)),
}
def pack(v):return v[0]*65536+v[1]*256+v[2]
def once(s,a,b):
 if s.count(a)!=1:raise ValueError((a,s.count(a)))
 return s.replace(a,b)
def derive(name):
 platform,subtype,minimum,sdk=TARGETS[name]
 s=(R/'compilers/apple/macos-arm64/compiler.sov').read_text()
 s=s.replace('apple/macos-arm64','apple/'+name)
 for off,old,new in ((8,0,subtype),(592,1,platform),(596,720896,pack(minimum)),(600,983040,pack(sdk))):
  s=once(s,f'    poke4(flat, {off}, {old})\n',f'    poke4(flat, {off}, {new})\n')
 return s
def main():
 raise SystemExit("Retired frontend derivation; use tools/fast/build_macho.py from native_core*.sov")
 p=argparse.ArgumentParser();p.add_argument('--check',action='store_true');p.add_argument('--target',choices=list(TARGETS));a=p.parse_args()
 failed=False
 for name in ([a.target] if a.target else TARGETS):
  want=derive(name);path=R/'compilers/apple'/name/'compiler.sov';same=path.is_file() and path.read_text()==want
  if a.check:failed|=not same
  else:
   path.parent.mkdir(parents=True,exist_ok=True);path.write_text(want)
   (path.parent/'runtime.sov').write_bytes((R/'compilers/apple/macos-arm64/runtime.sov').read_bytes())
  print(json.dumps({'target':'apple/'+name,'generated':not a.check,'matches':same,'source_sha256':hashlib.sha256(want.encode()).hexdigest(),'native_device_validated':False}))
 return int(failed)
if __name__=='__main__':raise SystemExit(main())
