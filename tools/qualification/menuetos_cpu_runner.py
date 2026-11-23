import os
from pathlib import Path
def _sovren_root():
    return Path(os.environ.get('SOVREN_ROOT', str(Path(__file__).resolve().parents[2])))
def _sovrenos_root():
    return Path(os.environ.get('SOVRENOS_ROOT', str(_sovren_root().parent/'sovrenos')))

"""Execute MENUET64 instructions with Unicorn and a published Menuet ABI model.

This is not native MenuetOS verification. Process termination has no POSIX
exit-status argument in this ABI; the runner reports termination as zero.
"""
from pathlib import Path
import ctypes,errno,json,os,shlex,struct,sys,time
R=_sovren_root()
sys.path.insert(0,str(R/'work/repair/deps'))
from unicorn import *
from unicorn.x86_const import *
u=Uc(UC_ARCH_X86,UC_MODE_64);host=ctypes.CDLL(None,use_errno=True)
host.mmap.restype=ctypes.c_void_p;host.mmap.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_long]
host.munmap.argtypes=[ctypes.c_void_p,ctypes.c_size_t]
regions={};allocation={};top=0x10000000;free_ranges=[];terminated=False;log=[];last_text_y=20
def map_region(a,n):
 n=(n+4095)&~4095;ptr=host.mmap(None,n,3,16418,-1,0)
 if ptr==ctypes.c_void_p(-1).value:raise MemoryError('host mapping')
 u.mem_map_ptr(a,n,7,ptr);regions[a]=(n,ptr);return a
def string(a):
 out=bytearray()
 while len(out)<8192:
  c=u.mem_read(a+len(out),1)[0]
  if not c:return out.decode()
  out.append(c)
 raise OSError(errno.ENAMETOOLONG,'guest string')
def native_error(e):return {errno.ENOENT:5,errno.ENOTDIR:6,errno.EIO:10,errno.ENOSPC:18,errno.EROFS:12,errno.EISDIR:14,errno.EEXIST:16}.get(e,21)
def allocate_bytes(n):
 global top
 n=(n+15)&~15
 if not n:return 1
 for i,(a,size) in enumerate(free_ranges):
  if size>=n:
   del free_ranges[i]
   if size>n:free_ranges.append((a+n,size-n))
   allocation[a]=n;return a
 size=max(16*1024*1024,(n+4095)&~4095);a=map_region(top,size);top+=size
 if size>n:free_ranges.append((a+n,size-n))
 allocation[a]=n;return a
def free_bytes(p):
 if p not in allocation:return 1
 free_ranges.append((p,allocation.pop(p)))
 free_ranges.sort();merged=[]
 for a,n in free_ranges:
  if merged and merged[-1][0]+merged[-1][1]==a:merged[-1]=(merged[-1][0],merged[-1][1]+n)
  else:merged.append((a,n))
 free_ranges[:]=merged;return 0
image=Path(sys.argv[1]);data=image.read_bytes()
if data[:8]!=b'MENUET64':raise ValueError('not a native MENUET64 image')
version,entry,filesize,mainmem,sp,param,icon=struct.unpack_from('<7Q',data,8)
if version!=1 or filesize!=len(data) or not 64<=entry<filesize or not filesize<=param<mainmem or not param+8192<sp<mainmem:raise ValueError('bad MENUET64 bounds')
map_region(0,mainmem);u.mem_write(0,data)
parameters=' '.join('"'+s.replace('"','')+'"' if any(c.isspace() for c in s) else s for s in sys.argv[2:]).encode()+b'\0'
if len(parameters)>8192:raise ValueError('argument block overflow')
u.mem_write(param,parameters);u.reg_write(UC_X86_REG_RSP,sp)
def interrupt(uc,n,user):
 global top,terminated,last_text_y
 if n!=0x60:raise RuntimeError('unsupported native interrupt '+str(n))
 nr,a,b,c,d,e=[u.reg_read(r) for r in (UC_X86_REG_RAX,UC_X86_REG_RBX,UC_X86_REG_RCX,UC_X86_REG_RDX,UC_X86_REG_R8,UC_X86_REG_R9)]
 ret=0;second=a;log.append((nr,a,b,c,d,e));log[:]=log[-12:]
 try:
  if nr==512:terminated=True;u.emu_stop();return
  if nr==0:pass
  elif nr==4:
   if not e&(1<<60):raise RuntimeError('unmodeled non-UTF8 text')
   if c<last_text_y or (c-last_text_y)%14:raise RuntimeError('unmodeled text layout')
   os.write(1,b'\n'*((c-last_text_y)//14)+string(a).encode());last_text_y=c
  elif nr==63:
   if a not in (1,3):raise RuntimeError('unmodeled debug-board subcall')
   second=0 # ASCII diagnostic duplicates the UTF-8 window output.
  elif nr==111:ret=os.getpid()
  elif nr==64:
   if a==2:
    ret=allocate_bytes(b)
   elif a==3:
    ret=free_bytes(b)
   elif a==4:
    vals=[len(allocation),0]
    for p,n in sorted(allocation.items()):vals.extend((p,n))
    ret=vals[b] if b<len(vals) else 0
   else:raise RuntimeError('unmodeled memory-manager subcall')
  elif nr==58:
   path=string(e)
   if a==0:
    with open(path,'rb') as f:
     f.seek(0,2);second=f.tell();f.seek(b*512);raw=f.read(c*512)
     if d and c:u.mem_write(d,raw+b'\0'*(c*512-len(raw)))
   elif a==1:
    with open(path,'xb') as f:f.write(bytes(u.mem_read(d,c)))
    second=0
   elif a==2:os.unlink(path);second=0
   else:raise RuntimeError('unmodeled filesystem subcall')
  else:raise RuntimeError('unmodeled Menuet syscall '+str(nr))
 except OSError as ex:ret=native_error(ex.errno);second=0
 u.reg_write(UC_X86_REG_RAX,ret);u.reg_write(UC_X86_REG_RBX,second)
u.hook_add(UC_HOOK_INTR,interrupt)
try:u.emu_start(entry,0xffffffffffffffff,timeout=1200000000)
except Exception as ex:
 print(json.dumps({'error':str(ex),'pc':u.reg_read(UC_X86_REG_RIP),'log':log}),file=sys.stderr);sys.exit(125)
sys.exit(0 if terminated else 125)
