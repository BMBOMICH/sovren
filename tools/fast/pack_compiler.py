#!/usr/bin/env python3
"""Deterministic flat ELF package; kernel mapping without runtime decompression.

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
def flat_receipt(original):
 # Let the kernel map the complete static PIE directly. The maintenance
 # package is an identity transform; no runtime decoder or segment copy runs.
 if original[:6] != b'\x7fELF\x02\x01' or len(original) < 64:
  raise ValueError('expected ELF64 little-endian image')
 if struct.unpack_from('<HH',original,16) != (3,62):
  raise ValueError('expected x86-64 static PIE')
 ph=struct.unpack_from('<Q',original,32)[0]
 stride,count=struct.unpack_from('<HH',original,54)
 if stride != 56 or ph > len(original) or count > (len(original)-ph)//stride:
  raise ValueError('invalid program headers')
 entry=struct.unpack_from('<Q',original,24)[0]
 loads=[];nx=False;property_note=False;entry_pad=False
 for i in range(count):
  kind,flags,off,va,pa,fs,ms,align=struct.unpack_from('<IIQQQQQQ',original,ph+i*stride)
  if kind in (2,3):raise ValueError('dynamic loader/relocations are not supported')
  if kind==0x6474e551:nx=flags==6
  if kind==0x6474e553:
   if flags!=4 or align!=8 or fs!=32 or off+32>len(original):
    raise ValueError('invalid PT_GNU_PROPERTY')
   expected=(4,16,5,b'GNU\0',0xc0000002,4,3,0)
   if struct.unpack_from('<III4sIIII',original,off)!=expected:
    raise ValueError('IBT and SHSTK GNU property required')
   property_note=True
  if kind!=1:continue
  if flags&3==3 or fs>ms or off>len(original) or fs>len(original)-off or align<4096 or (off-va)%4096:
   raise ValueError('invalid or writable executable load segment')
  if flags&1 and va<=entry<va+fs:
   at=off+entry-va
   entry_pad=original[at:at+4]==bytes.fromhex('f30f1efa')
  loads.append((va,ms,flags))
 for va,ms,flags in loads:
  for vb,ns,other in loads:
   if va//4096 < (vb+ns+4095)//4096 and vb//4096 < (va+ms+4095)//4096 and (flags|other)&3==3:
    raise ValueError('load segments alias writable executable pages')
 if not nx or not property_note or not entry_pad or not any(va<=entry<va+ms and flags&1 for va,ms,flags in loads):
  raise ValueError('missing NX stack, control-flow note, or executable entry')
 return dict(format='flat-elf',raw_bytes=len(original),raw_sha256=sha(original),
  bytes=len(original),sha256=sha(original),envelope_bytes=0,payload_offset=0,
  payload_bytes=len(original),compressed_bytes=0,compiler_size_cap=False,compiler_100kb_goal_met=None,
  raw_payload_unchanged=True,wx=True,pie=True,nx_stack=True,
  runtime_decoder=False,runtime_segment_copy=False,disk_files_at_runtime=False)
def pack(original,output):
 receipt=flat_receipt(original)
 output.write_bytes(original);output.chmod(0o755)
 return receipt
def unpack(path):
 b=path.read_bytes()
 try:
  flat_receipt(b)
  return b
 except ValueError:pass
 # Legacy LZMA envelopes remain readable by the maintenance tool.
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
