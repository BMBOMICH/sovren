import os
from pathlib import Path
def _sovren_root():
    return Path(os.environ.get('SOVREN_ROOT', str(Path(__file__).resolve().parents[2])))
def _sovrenos_root():
    return Path(os.environ.get('SOVRENOS_ROOT', str(_sovren_root().parent/'sovrenos')))

"""Independent CPU probe for the foreign self-build failure; no compiler cache."""
from pathlib import Path
import sys,struct,os,errno,json,time,resource,ctypes
R=_sovren_root()
sys.path.insert(0,str(R/'work/repair/deps'))
from unicorn import *
from unicorn.x86_const import *
abi=json.loads((R/'tools/bsd_abi.json').read_text())
target=sys.argv[1];path=Path(sys.argv[2]);args=sys.argv[2:]
table=abi['targets'][target]['syscalls']
mapping={v['bsd']:int(k) for k,v in table.items() if v.get('bsd') is not None and v.get('kind','exact') not in ('probe','enosys')}
# OpenBSD getentropy(2) is syscall 7, accepts at most 256 bytes and
# returns zero on success. It is an entropy operation, not a Linux-style
# count-returning syscall. The generic table marks its old row as a probe.
if target=='openbsd':
    mapping[7]=318
entropy_mode=os.environ.get('SOVREN_MODEL_ENTROPY','normal')
if entropy_mode not in ('normal','error','eof','partial'):
    raise ValueError('unknown modeled entropy mode')
entropy_fds=set()
sr=None
rx=None
if target=='redox':
    rx=json.loads((R/'tools/abi/redox-0.5.4/native_calls.json').read_text())
    linux={'SYS_READ':0,'SYS_WRITE':1,'SYS_OPEN':2,'SYS_CLOSE':3,'SYS_FSTAT':5,'SYS_LSEEK':8,'SYS_FMAP':9,'SYS_MPROTECT':10,'SYS_FUNMAP':11,'SYS_GETPID':39,'SYS_EXIT':60,'SYS_FSYNC':74,'SYS_FTRUNCATE':77,'SYS_FCHMOD':91,'SYS_CLOCK_GETTIME':228}
    mapping={rx[k]:v for k,v in linux.items()}
if target=='serenityos':
    sr=json.loads((R/'tools/abi/serenityos/native_calls.json').read_text())
    linux={'read':0,'write':1,'open':257,'close':3,'fstat':5,'stat':262,'lseek':8,'mmap':9,'mprotect':10,'munmap':11,'madvise':28,'getpid':39,'gettid':186,'exit':60,'fsync':74,'ftruncate':77,'getrandom':318,'get_stack_bounds':65536,'fchmod':91,'chmod':90,'clock_gettime':228}
    mapping={sr['syscalls'][k]:v for k,v in linux.items()}
u=Uc(UC_ARCH_X86,UC_MODE_64)
# Bound the translator cache before the first guest mapping. The default on
# Unicorn 2.1 can consume the entire qualification process address-space cap.
if hasattr(u, "ctl_set_tcg_buffer_size"):
    u.ctl_set_tcg_buffer_size(16 * 1024 * 1024)
pages={};top=0x10000000;fds={0,1,2};code=None;log=[]
host=ctypes.CDLL(None,use_errno=True)
host.mmap.restype=ctypes.c_void_p
host.mmap.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_long]
arenas=[]
def lazy_map(a,n,prot):
    ptr=host.mmap(None,n,3,16418,-1,0)
    if ptr==ctypes.c_void_p(-1).value:raise OSError(ctypes.get_errno(),'host mmap')
    arenas.append((ptr,n));u.mem_map_ptr(a,n,prot,ptr)
def mapmem(a,n,prot=7):
    n=(n+4095)//4096*4096
    if not any(at in pages for at in range(a,a+n,4096)):
        lazy_map(a,n,prot)
        for at in range(a,a+n,4096):pages[at]=prot
    else:
        for at in range(a,a+n,4096):
            if at not in pages:lazy_map(at,4096,prot);pages[at]=prot
            else:u.mem_protect(at,4096,prot);pages[at]=prot
    return a
def readstr(a):
    b=bytearray()
    while len(b)<8192:
        c=u.mem_read(a+len(b),1)[0]
        if c==0:return bytes(b).decode()
        b.append(c)
    raise OSError(errno.ENAMETOOLONG,'guest path')
data=path.read_bytes();entry,phoff=struct.unpack_from('<QQ',data,24);phsize,phnum=struct.unpack_from('<HH',data,54)
for i in range(phnum):
    pt,pf,off,va,pa,sz,mem,align=struct.unpack_from('<IIQQQQQQ',data,phoff+i*phsize)
    if pt!=1:continue
    a=va&-4096;mapmem(a,mem+va-a,7);u.mem_write(va,data[off:off+sz])
stack=0x700000000000;stack_size=0x800000;mapmem(stack,stack_size);sp=stack+stack_size-0x10000;strings=sp+1024
u.mem_write(sp,struct.pack('<Q',len(args)))
for i,arg in enumerate(args):
    b=arg.encode()+b'\0';u.mem_write(strings,b);u.mem_write(sp+8+i*8,struct.pack('<Q',strings));strings+=len(b)
u.mem_write(sp+8+len(args)*8,b'\0'*8);u.reg_write(UC_X86_REG_RSP,sp);u.reg_write(UC_X86_REG_RDI,len(args) if target in ('haiku','serenityos') else sp);u.reg_write(UC_X86_REG_RSI,sp+8 if target in ('haiku','serenityos') else 0)
def openflags(f):
    if rx:
        out=max(0,((f>>16)&3)-1)
        if f&0x20000000:out|=os.O_PATH
        if f&0xc0000000:out|=os.O_NOFOLLOW
        for bit,value in ((0x02000000,64),(0x08000000,128),(0x04000000,512),(0x00080000,1024),(0x00040000,2048),(0x01000000,524288)):
            if f&bit:out|=value
        return out
    if target=='serenityos':
        out=0 if f&3==1 else 1 if f&3==2 else 2
        for bit,value in ((8,64),(16,128),(64,512),(128,1024),(256,2048),(2048,524288)):
            if f&bit:out|=value
        return out
    if target=='haiku':
        out=f&3
        for bit,value in ((512,64),(1024,512),(256,128),(2048,1024),(128,2048)):
            if f&bit:out|=value
        return out
    out=f&3
    for a,b in [(512,64),(1024,512),(2048,128),(8,1024),(4,2048)]:
        if f&a:out|=b
    return out
def trap(uc,user):
    global top,code
    nr=u.reg_read(UC_X86_REG_RAX);a,b,c,d,e,f=[u.reg_read(x) for x in (UC_X86_REG_RDI,UC_X86_REG_RSI,UC_X86_REG_RDX,UC_X86_REG_R10,UC_X86_REG_R8,UC_X86_REG_R9)]
    if sr:a,b,c,d=[u.reg_read(x) for x in (UC_X86_REG_RDX,UC_X86_REG_RDI,UC_X86_REG_RBX,UC_X86_REG_RSI)]
    n=mapping.get(nr,-1);ret=-errno.ENOSYS
    if rx:
        if n==2:b,c=c&~0xffff,c&0xfff
        if n==9:
            fd=a;off,length,fl,addr=struct.unpack('<4Q',u.mem_read(b,32));a,b,c,d,e,f=addr,length,((fl&0x40000)>>18)|((fl&0x20000)>>16)|((fl&0x10000)>>14),(fl&3)|(16 if fl&4 else 0)|(32 if fd==(1<<64)-1 else 0),fd,off
        if n==10:c=((c&0x40000)>>18)|((c&0x20000)>>16)|((c&0x10000)>>14)
    offset_ptr=None
    if sr:
        if n==65536:
            u.mem_write(a,struct.pack('<Q',stack));u.mem_write(b,struct.pack('<Q',stack_size));u.reg_write(UC_X86_REG_RAX,0);return
        if n==257:
            p=a;a=struct.unpack('<i',u.mem_read(p,4))[0];b=struct.unpack('<Q',u.mem_read(p+8,8))[0];c,d=struct.unpack('<IH',u.mem_read(p+24,6))
        elif n==262:
            p=a;b=struct.unpack('<Q',u.mem_read(p,8))[0];c=struct.unpack('<Q',u.mem_read(p+16,8))[0];a=struct.unpack('<i',u.mem_read(p+24,4))[0]
        elif n==9:
            p=a;a,b,align,c,d,e,pad,f=struct.unpack('<QQQiiiIq',u.mem_read(p,48));d=(d&0x33)|(0x4000 if d&128 else 0)
        elif n==8:
            offset_ptr=b;b=struct.unpack('<q',u.mem_read(b,8))[0]
        elif n==90:
            p=a;a=struct.unpack('<Q',u.mem_read(p+8,8))[0];b=struct.unpack('<H',u.mem_read(p+24,2))[0]
    if target in ('dragonfly','netbsd') and n==8:b,c=c,d
    if target=='haiku':
        if nr in (149,151):b,c=c,d
        if nr==114:
            n=257
        if nr==214:
            pointer=b;desired=struct.unpack('<Q',u.mem_read(pointer,8))[0]
            ret=mapmem(desired if c==1 else top,d,e&7)
            if c!=1:top+=((d+4095)//4096*4096)
            u.mem_write(pointer,struct.pack('<Q',ret));u.reg_write(UC_X86_REG_RAX,1);return
        if nr==219:
            prot=pages.get(b&-4096)
            if prot is None:ret=-2147478783
            else:u.mem_write(c,struct.pack('<I',prot));u.mem_write(d,b'\0'*4);ret=0
            u.reg_write(UC_X86_REG_RAX,ret&((1<<64)-1));return
        if nr==157:
            mode=struct.unpack_from('<I',u.mem_read(d,128),16)[0];os.chmod(readstr(b),mode);u.reg_write(UC_X86_REG_RAX,0);return
    log.append((nr,n,a,b,c));log[:]=log[-30:]
    if os.environ.get('SOVREN_EMULATOR_TRACE'):print('TRAP',nr,n,a,b,c,'RIP',u.reg_read(UC_X86_REG_RIP),file=sys.stderr,flush=True)
    try:
        if n==60 or n==231:code=(a>>8)&255 if rx else a;u.emu_stop();return
        if n==0:
            take=min(c,3) if a in entropy_fds and entropy_mode=='partial' else c
            raw=b'' if a in entropy_fds and entropy_mode=='eof' else os.read(a,take)
            u.mem_write(b,raw);ret=len(raw)
        if n==1:ret=os.write(a,bytes(u.mem_read(b,c)))
        if n==2:
            name=readstr(a)
            if rx and name=='rand:':
                if entropy_mode=='error':raise OSError(errno.EIO,'modeled entropy scheme failure')
                ret=os.open('/dev/urandom',os.O_RDONLY);entropy_fds.add(ret)
            else:ret=os.open(name,openflags(b),c)
            fds.add(ret)
        if n==257:ret=os.open(readstr(b),openflags(c),d);fds.add(ret)
        if n==3:os.close(a);fds.discard(a);entropy_fds.discard(a);ret=0
        if n==8:
            ret=os.lseek(a,b if b<2**63 else b-2**64,c)
            if offset_ptr is not None:u.mem_write(offset_ptr,struct.pack('<q',ret));ret=0
        if n==9:
            length=(b+4095)//4096*4096
            if d&16:ret=mapmem(a,length,c)
            else:ret=mapmem(top,length,c);top+=length
        if n==10:
            length=(b+4095)//4096*4096
            if any(at not in pages for at in range(a,a+length,4096)):ret=-errno.ENOMEM
            else:
                u.mem_protect(a,length,c)
                for at in range(a,a+length,4096):pages[at]=c
                ret=0
        if n==11:
            length=(b+4095)//4096*4096
            for at in range(a,a+length,4096):
                if at in pages:u.mem_unmap(at,4096);del pages[at]
            ret=0
        if n==27:
            if any(at not in pages for at in range(a,a+b,4096)):ret=-errno.ENOMEM
            else:u.mem_write(c,b'\1'*((b+4095)//4096));ret=0
        if n==28:ret=0
        if n==318:
            if target=='openbsd' and b>256:raise OSError(errno.EIO,'getentropy request exceeds 256 bytes')
            if entropy_mode!='normal':raise OSError(errno.EIO,'modeled entropy syscall failure')
            u.mem_write(a,os.urandom(b));ret=0 if target=='openbsd' else b
        if n==13:ret=0
        if n==160:ret=0
        if n==39:ret=os.getpid()
        if n==90:os.chmod(readstr(a),b);ret=0
        if n==91:os.fchmod(a,b);ret=0
        if n==74:os.fsync(a);ret=0
        if n==77:os.ftruncate(a,b);ret=0
        if n==5 or n==262:
            st=os.fstat(a) if n==5 else os.stat(readstr(b));ptr=b if n==5 else c
            raw=bytearray(144);struct.pack_into('<Q',raw,48,st.st_size);struct.pack_into('<I',raw,24,st.st_mode);struct.pack_into('<I',raw,112,4096)
            if sr:
                raw=bytearray(120);struct.pack_into('<QQH',raw,0,st.st_dev,st.st_ino,st.st_mode);struct.pack_into('<QIIQQQQ',raw,24,st.st_nlink,st.st_uid,st.st_gid,st.st_rdev,st.st_size,st.st_blksize,st.st_blocks)
            if rx:
                raw=bytearray(104);struct.pack_into('<QQH',raw,0,st.st_dev,st.st_ino,st.st_mode);struct.pack_into('<IIIQI',raw,20,st.st_nlink,st.st_uid,st.st_gid,st.st_size,st.st_blksize);struct.pack_into('<Q',raw,48,st.st_blocks)
            u.mem_write(ptr,bytes(raw));ret=0
        if n==-1:raise RuntimeError(f'unmapped syscall {nr}: {log}')
    except OSError as ex:ret=-ex.errno
    cf=ret<0
    if target=='haiku':
        errors={12:-2147483648,5:-2147483647,13:-2147483646,22:-2147483643,14:-2147478783,9:-2147459072,17:-2147459070,2:-2147459069,38:-2147454967}
        if ret<0:ret=errors.get(-ret,-2147483647)
        cf=False
    elif sr:
        if ret<0:ret=-sr['errno'].get(errno.errorcode.get(-ret,'EIO'),sr['errno']['EIO'])
        cf=False
    elif rx:cf=False
    elif cf:ret=-ret
    flags=u.reg_read(UC_X86_REG_EFLAGS);u.reg_write(UC_X86_REG_RAX,ret&((1<<64)-1));u.reg_write(UC_X86_REG_EFLAGS,(flags&~1)|int(cf))
    u.reg_write(UC_X86_REG_RCX,u.reg_read(UC_X86_REG_RIP)+2);u.reg_write(UC_X86_REG_R11,flags)
u.hook_add(UC_HOOK_INSN,trap,None,1,0,UC_X86_INS_SYSCALL)
start=time.monotonic()
try:u.emu_start(entry,0,timeout=600000000)
except Exception as ex:print(json.dumps({'error':str(ex),'rip':u.reg_read(UC_X86_REG_RIP),'log':log}),file=sys.stderr);raise
if os.environ.get('SOVREN_EMULATOR_TRACE'):print(json.dumps({'code':code,'seconds':time.monotonic()-start,'rss_kb':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'log':log}),file=sys.stderr)
sys.exit(code if code is not None else 125)
