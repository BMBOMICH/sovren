#!/usr/bin/env python3
"""Deterministic in-memory ELF envelope; retain the complete raw compiler.

The size receipt always reports both bytes. This is a maintenance build stage,
not a user compilation mode, source/result cache, or replacement frontend.
"""
from pathlib import Path
import argparse,hashlib,json,lzma,re,struct,subprocess,tempfile
ROOT=Path(__file__).resolve().parents[2]
SDK=ROOT/'tools/fast/packed'
def run(args,**kw):
 p=subprocess.run(['timeout','-k','2s','15s',*map(str,args)],cwd=ROOT,**kw)
 if p.returncode:raise AssertionError((list(map(str,args)),p.returncode,p.stdout,p.stderr))
 return p
def sha(b):return hashlib.sha256(b).hexdigest()
def leb(n):
 b=bytearray()
 while n>=128:b.append((n&127)|128);n>>=7
 b.append(n);return b
def normalize(original,d):
 b=bytearray(original);positions=0
 assert b[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<HH',b,16)==(3,62)
 # Reversible byte filter: recognized opcode bytes are never changed, and
 # all four transformed operand bytes are skipped in both directions.
 # Applying it to data too is safe; it requires no guessed instruction map.
 at=0
 while at+7<=len(b):
  if b[at]&240==64 and b[at+1] in (137,139,141) and b[at+2]&199==5:
   value=struct.unpack_from('<I',b,at+3)[0]
   struct.pack_into('<I',b,at+3,(value+at+7)&0xffffffff)
   positions+=1;at+=7
  else:at+=1
 raw=struct.pack('<I',len(b))+b
 candidates=[]
 for lc in (1,):
  for pb in (0,):
   filters=[{'id':lzma.FILTER_X86},{'id':lzma.FILTER_LZMA1,'dict_size':8388608,'lc':lc,'lp':0,'pb':pb,'mode':lzma.MODE_NORMAL,'mf':lzma.MF_BT4,'nice_len':273}]
   compressed=lzma.compress(raw,format=lzma.FORMAT_RAW,filters=filters)
   candidates.append((len(compressed),lc,pb,compressed,filters))
 _,lc,pb,compressed,filters=min(candidates)
 assert restore(lzma.decompress(compressed,format=lzma.FORMAT_RAW,filters=filters))==original
 return struct.pack('<IIB',len(raw),len(compressed),lc+pb*45)+compressed,dict(raw_bytes=len(original),raw_sha256=sha(original),rip_positions=positions,table_bytes=0,compressed_bytes=len(compressed),lzma_lc=lc,lzma_pb=pb)
def restore(raw):
 n=struct.unpack_from('<I',raw)[0];b=bytearray(raw[4:])
 assert n==len(b)
 at=0
 while at+7<=len(b):
  if b[at]&240==64 and b[at+1] in (137,139,141) and b[at+2]&199==5:
   value=struct.unpack_from('<I',b,at+3)[0]
   struct.pack_into('<I',b,at+3,(value-at-7)&0xffffffff);at+=7
  else:at+=1
 return bytes(b)
def pack(original,output):
 with tempfile.TemporaryDirectory(prefix='sov8-pack-') as td:
  d=Path(td);payload,receipt=normalize(original,d);(d/'payload').write_bytes(payload)
  (d/'payload.S').write_text('.section .packed,"a"\n.global packed_start,packed_end\npacked_start:\n.incbin "'+str(d/'payload')+'"\npacked_end:\n.section .note.GNU-stack,"",@progbits\n')
  flags=['-Oz','-fPIE','-fvisibility=hidden','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-asynchronous-unwind-tables','-fno-unwind-tables','-ffunction-sections','-fdata-sections','-fcf-protection=full','-DZ7_LZMA_SIZE_OPT']
  objects=[]
  for src in (SDK/'entry.S',SDK/'loader.c',SDK/'LzmaDec.c',SDK/'Bra86.c',d/'payload.S'):
   obj=d/(src.stem+'.o');run(['gcc','-c',*flags,'-I',SDK,src,'-o',obj],capture_output=True);objects.append(obj)
  (d/'blob.ld').write_text('SECTIONS { . = 320; .blob : { *(.text*) *(.rodata*) *(.packed) } /DISCARD/ : { *(.eh_frame*) *(.comment*) *(.note*) *(.data*) *(.bss*) } }')
  run(['ld','--gc-sections','-e','_start','-T',d/'blob.ld','-o',d/'blob.elf',*objects],capture_output=True)
  assert not run(['nm','-u',d/'blob.elf'],capture_output=True).stdout.strip()
  assert b'There are no relocations' in run(['readelf','-r',d/'blob.elf'],capture_output=True).stdout
  syms={v[2]:int(v[0],16) for line in run(['nm','-n',d/'blob.elf'],capture_output=True,text=True).stdout.splitlines() if len(v:=line.split())==3}
  run(['objcopy','-O','binary','-j','.blob',d/'blob.elf',d/'blob'])
  blob=(d/'blob').read_bytes();size=320+len(blob)
  header=bytearray(320);header[:16]=b'\x7fELF\x02\x01\x01'+bytes(9)
  struct.pack_into('<HHIQQQIHHHHHH',header,16,3,62,1,syms['_start'],64,0,0,64,56,4,0,0,0)
  struct.pack_into('<IIQQQQQQ',header,64,1,5,0,0,0,size,size,4096)
  struct.pack_into('<IIQQQQQQ',header,120,0x6474e551,6,0,0,0,0,0,16)
  struct.pack_into('<IIQQQQQQ',header,176,4,4,288,288,288,32,32,8)
  struct.pack_into('<IIQQQQQQ',header,232,0x6474e553,4,288,288,288,32,32,8)
  struct.pack_into('<III4sIIII',header,288,4,16,5,b'GNU\0',0xc0000002,4,3,0)
  result=bytes(header)+blob;output.write_bytes(result);output.chmod(0o755)
  receipt.update(bytes=len(result),sha256=sha(result),envelope_bytes=len(result)-len(payload),payload_offset=syms['packed_start'],payload_bytes=len(payload),compiler_100kb_goal_met=len(result)<=100000,raw_payload_unchanged=True,wx=True,pie=True,nx_stack=True,disk_files_at_runtime=False)
  return receipt
def unpack(path):
 b=path.read_bytes()
 # The immutable payload occupies the end of the load image. Its offset is
 # discovered from the exact size header, then the full decoder verifies it.
 for i in range(176,len(b)-8):
  raw,n=struct.unpack_from('<II',b,i)
  if i+9+n!=len(b) or raw>16777216 or raw<64:continue
  prop=b[i+8];lc=prop%9;pb=prop//45
  filters=[{'id':lzma.FILTER_X86},{'id':lzma.FILTER_LZMA1,'dict_size':8388608,'lc':lc,'lp':0,'pb':pb}]
  try:return restore(lzma.decompress(b[i+9:],format=lzma.FORMAT_RAW,filters=filters))
  except (ValueError,lzma.LZMAError,KeyError,AssertionError,IndexError):pass
 raise ValueError('not a valid complete compiler envelope')
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('source',type=Path);ap.add_argument('-o',required=True,type=Path);ap.add_argument('--receipt',type=Path);a=ap.parse_args()
 receipt=pack(a.source.read_bytes(),a.o)
 if a.receipt:a.receipt.write_text(json.dumps(receipt,indent=2)+'\n')
 print(json.dumps(receipt,indent=2))
if __name__=='__main__':main()
