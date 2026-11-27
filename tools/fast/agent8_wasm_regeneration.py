#!/usr/bin/env python3
"""Rebuild typed writer and SSE2 encoder from retained source, never reuse results."""
from pathlib import Path
import hashlib,json,resource,subprocess,tempfile
import translate_wasm
ROOT=Path(__file__).resolve().parents[2]
def run(args,**kw):
 p=subprocess.run(['timeout','-k','2s','15s',*map(str,args)],cwd=ROOT,capture_output=True,**kw)
 if p.returncode:raise AssertionError((args,p.returncode,p.stdout,p.stderr))
 return p.stdout
def main():
 resource.setrlimit(resource.RLIMIT_AS,(1024**3,1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
 with tempfile.TemporaryDirectory(prefix='sov8-wasm-regen-') as td:
  d=Path(td)
  tree=json.loads(run(['clang','-Xclang','-ast-dump=json','-fsyntax-only',ROOT/'tools/wasm/wasm_backend.c']))
  text=translate_wasm.Translator(tree).translate()
  assert text==(ROOT/'tools/fast/wasm_writer.sov').read_text(),'typed writer source is stale'
  run(['as',ROOT/'tools/fast/wasm_simd.S','-o',d/'simd.o'])
  assert b'There are no relocations' in run(['readelf','-r',d/'simd.o'])
  run(['objcopy','-O','binary','-j','.text',d/'simd.o',d/'simd.bin'])
  raw=(d/'simd.bin').read_bytes()
  sov='# Retained SSE2 intrinsic encoder; source: tools/fast/wasm_simd.S.\nwb_emit_sse_eq:\n  veq_addr: clen\n'
  i=0
  while i+8<=len(raw):
   sov+='  poke_i64(code,clen,'+str(int.from_bytes(raw[i:i+8],'little'))+')\n  clen: clen + 8\n';i+=8
  while i<len(raw):
   sov+='  poke_byte(code,clen,'+str(raw[i])+')\n  clen: clen + 1\n';i+=1
  sov+='  return 0\n'
  assert sov==(ROOT/'tools/fast/wasm_simd.sov').read_text(),'retained SIMD encoder differs from assembly'
  result=dict(schema=1,date='2026-11-27',typed_translation_rebuilt=True,simd_encoding_rebuilt=True,
              writer_sha256=hashlib.sha256(text.encode()).hexdigest(),simd_bytes=len(raw),simd_sha256=hashlib.sha256(raw).hexdigest())
  (ROOT/'tools/fast/evidence/agent8-wasm-regeneration-2026-11-27.json').write_text(json.dumps(result,indent=2)+'\n')
 print('Wasm typed writer and SSE2 encoder regeneration: passed')
if __name__=='__main__':main()
