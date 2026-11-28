import os
from pathlib import Path
def _sovren_root():
    return Path(os.environ.get('SOVREN_ROOT', str(Path(__file__).resolve().parents[2])))
def _sovrenos_root():
    return Path(os.environ.get('SOVRENOS_ROOT', str(_sovren_root().parent/'sovrenos')))

"""Execute emitted Apple instructions under Unicorn, with an explicit XNU ABI.

This validates CPU output and the modeled services. It is not device, dyld,
entitlement, App Store signing or native-platform qualification.
"""
import ctypes,errno,hashlib,json,os,struct,sys,time
from pathlib import Path
R=_sovren_root()
sys.path.insert(0,str(R/'work/repair/deps'))
from unicorn import *
from unicorn.arm64_const import *

class DarwinCPU:
    def __init__(self,path,args,runtime_contract=None):
        self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM);self.regions=[];self.arenas=[];self.top=0x10000000;self.code=None;self.log=[];self.fds=set()
        self.host=ctypes.CDLL(None,use_errno=True);self.host.mmap.restype=ctypes.c_void_p
        self.host.mmap.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_long]
        self.host.munmap.argtypes=[ctypes.c_void_p,ctypes.c_size_t]
        self.host.madvise.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_int]
        data=Path(path).read_bytes();magic,cpu,subtype,filetype,ncmd,size=struct.unpack_from('<6I',data)
        self.ilp32=cpu==0x0200000c;head=28 if self.ilp32 else 32
        self.heap_base=self.top if self.ilp32 else 0x1000000000
        if not self.ilp32:self.top=0x1000000000
        assert magic==(0xfeedface if self.ilp32 else 0xfeedfacf) and filetype==2
        at=head;entry=None;text=None
        for i in range(ncmd):
            cmd,sz=struct.unpack_from('<II',data,at);assert at+sz<=head+size
            if cmd in (1,25):
                if cmd==1:va,mem,off,length,maxprot,prot=struct.unpack_from('<6I',data,at+24)
                else:va,mem,off,length,maxprot,prot=struct.unpack_from('<4Q2I',data,at+24)
                if prot and mem:
                    assert off+length<=len(data)
                    self.map(va,mem,7);self.u.mem_write(va,data[off:off+length]);self.protect(va,mem,prot)
                    if off==0:text=va
            if cmd==0x80000028:entry=struct.unpack_from('<Q',data,at+8)[0]
            at+=sz
        assert at==head+size and entry is not None and text is not None
        self.entry=text+entry
        stack=0xf0000000 if self.ilp32 else 0x700000000000
        self.map(stack,0x1000000,3);sp=stack+0xff0000;vec=sp+256;strings=vec+8*(len(args)+2)
        for i,arg in enumerate(args):
            b=arg.encode()+b'\0';self.u.mem_write(strings,b)
            self.u.mem_write(vec+i*(4 if self.ilp32 else 8),struct.pack('<I' if self.ilp32 else '<Q',strings));strings+=len(b)
        self.u.mem_write(vec+len(args)*(4 if self.ilp32 else 8),b'\0'*(4 if self.ilp32 else 8))
        self.u.reg_write(UC_ARM64_REG_SP,sp);self.u.reg_write(UC_ARM64_REG_X0,len(args));self.u.reg_write(UC_ARM64_REG_X1,vec)
        self.u.hook_add(UC_HOOK_INTR,self.trap)
        self.runtime_calls={}
        if runtime_contract:
            contract=json.loads(Path(runtime_contract).read_text())
            assert contract['instruction_contracts_validated'], 'runtime instruction contracts not checked'
            for fn in contract['functions']:
                body=data[fn['file_offset']:fn['file_offset']+fn['bytes']]
                assert hashlib.sha256(body).hexdigest()==fn['sha256'], 'runtime primitive instruction identity changed'
                self.u.hook_add(UC_HOOK_CODE,self.runtime_primitive,fn['name'],fn['address'],fn['address'])
    def checked_read(self,a,n):
        at=a
        while at<a+n:
            region=self.region(at)
            if region is None or not region[2]&1:raise RuntimeError('primitive reached unreadable guest memory')
            at=min(a+n,region[1])
        return bytes(self.u.mem_read(a,n))
    def checked_write(self,a,raw):
        at=a;n=len(raw)
        while at<a+n:
            region=self.region(at)
            if region is None or not region[2]&2:raise RuntimeError('primitive reached unwritable guest memory')
            at=min(a+n,region[1])
        self.u.mem_write(a,raw)
    def runtime_primitive(self,u,address,size,name):
        self.runtime_calls[name]=self.runtime_calls.get(name,0)+1
        a,b,c=[self.reg(i) for i in (1,2,3)];result=a
        if name=='_sov_strlen':
            result=0
            if 4096<=a<1<<63:
                while True:
                    region=self.region(a+result)
                    if region is None:raise RuntimeError('strlen reached unmapped memory')
                    raw=self.checked_read(a+result,min(4096,region[1]-a-result));at=raw.find(b'\0')
                    if at>=0:result+=at;break
                    result+=len(raw)
        elif name=='_sov_bzero':
            n=b if b<1<<63 else b-(1<<64)
            for off in range(0,max(n,0),65536):self.checked_write(a+off,b'\0'*min(65536,n-off))
        elif name=='_sov_memcpy':
            n=c if c<1<<63 else c-(1<<64)
            if a>b and a<b+n:
                off=0
                while off+8<=n:self.checked_write(a+off,self.checked_read(b+off,8));off+=8
                while off<n:self.checked_write(a+off,self.checked_read(b+off,1));off+=1
            else:
                for off in range(0,max(n,0),65536):self.checked_write(a+off,self.checked_read(b+off,min(65536,n-off)))
        else:raise RuntimeError('unknown primitive')
        # All x1..x17 registers and NZCV are caller-saved under this ABI.
        # Clearing them also exposes accidental reliance on their old values.
        for i in range(1,18):self.setreg(i,0)
        self.setreg(0,result);u.reg_write(UC_ARM64_REG_NZCV,0);u.reg_write(UC_ARM64_REG_PC,u.reg_read(UC_ARM64_REG_X30))
    def reg(self,n):return self.u.reg_read(UC_ARM64_REG_X0+n)
    def setreg(self,n,v):self.u.reg_write(UC_ARM64_REG_X0+n,v&((1<<64)-1))
    def map(self,a,n,prot):
        n=(n+4095)//4096*4096
        if n<=0 or a%4096:raise OSError(errno.EINVAL,'mapping alignment')
        if self.ilp32 and a+n>0x100000000:raise OSError(errno.ENOMEM,'32-bit address limit')
        ptr=self.host.mmap(None,n,3,16418,-1,0)
        if ptr==ctypes.c_void_p(-1).value:raise OSError(ctypes.get_errno(),'host mmap')
        self.arenas.append((a,ptr,n));self.u.mem_map_ptr(a,n,prot,ptr)
        self.regions.append((a,a+n,prot))
        return a
    def region(self,a):
        return next((r for r in self.regions if r[0]<=a<r[1]),None)
    def change(self,a,n,prot):
        out=[]
        for lo,hi,p in self.regions:
            if hi<=a or lo>=a+n:out.append((lo,hi,p));continue
            if lo<a:out.append((lo,a,p))
            if prot is not None:out.append((max(lo,a),min(hi,a+n),prot))
            if hi>a+n:out.append((a+n,hi,p))
        self.regions=out
    def protect(self,a,n,prot):
        n=(n+4095)//4096*4096
        if a%4096:raise OSError(errno.EINVAL,'unaligned range')
        self.u.mem_protect(a,n,prot)
        self.change(a,n,prot)
    def cstr(self,a):
        b=bytearray()
        while len(b)<8192:
            ch=self.u.mem_read(a+len(b),1)[0]
            if ch==0:return bytes(b).decode()
            b.append(ch)
        raise OSError(errno.ENAMETOOLONG,'path')
    def flags(self,f):
        out=f&3
        for a,b in [(0x200,64),(0x400,512),(0x800,128),(8,1024),(4,2048),(0x1000000,0x80000)]:
            if f&a:out|=b
        return out
    def trap(self,u,interrupt,user):
        n=self.reg(16);a,b,c,d,e,f=[self.reg(i) for i in range(6)];ret=-errno.ENOSYS
        self.log.append((n,a,b,c));self.log[:]=self.log[-24:]
        try:
            if n>=1<<63:
                n-=1<<64
                if n==-89:self.u.mem_write(a,struct.pack('<II',1,1));ret=0
                elif n==-90:ret=0
                else:raise RuntimeError('unknown Mach trap '+str(n))
                self.setreg(0,ret);return
            if n==1:self.code=a;u.emu_stop();return
            if n==3:raw=os.read(a,c);u.mem_write(b,raw);ret=len(raw)
            elif n==4:ret=os.write(a,bytes(u.mem_read(b,c)))
            elif n==5:ret=os.open(self.cstr(a),self.flags(b),c);self.fds.add(ret)
            elif n==463:ret=os.open(self.cstr(b),self.flags(c),d);self.fds.add(ret)
            elif n==6:os.close(a);self.fds.discard(a);ret=0
            elif n==199:ret=os.lseek(a,b if b<1<<63 else b-(1<<64),c)
            elif n==197:
                length=(b+16383)//16384*16384
                if d&16:
                    self.protect(a,length,c);ret=a
                else:
                    candidate=self.heap_base
                    while True:
                        overlap=[hi for lo,hi,p in self.regions if lo<candidate+length and hi>candidate]
                        if not overlap:break
                        candidate=(max(overlap)+16383)//16384*16384
                    ret=self.map(candidate,length,c);self.top=max(self.top,candidate+length)
            elif n==74:self.protect(a,b,c);ret=0
            elif n==73:
                length=(b+4095)//4096*4096;u.mem_unmap(a,length)
                self.change(a,length,None)
                ret=0
            elif n==78:
                if any(self.region(at) is None for at in range(a,a+b,4096)):raise OSError(errno.ENOMEM,'mincore')
                u.mem_write(c,b'\1'*((b+16383)//16384));ret=0
            elif n==75:
                if c==4:
                    for va,ptr,length in self.arenas:
                        if va<=a and a+b<=va+length:self.host.madvise(ptr+a-va,b,4);break
                ret=0
            elif n==500:u.mem_write(a,os.urandom(b));ret=0
            elif n==46:ret=0
            elif n==195:ret=0
            elif n==20:ret=os.getpid()
            elif n==15:os.chmod(self.cstr(a),b);ret=0
            elif n==116:
                ns=time.time_ns()
                if a:
                    raw=struct.pack('<ii' if self.ilp32 else '<qi',ns//10**9,(ns%10**9)//1000)
                    u.mem_write(a,raw)
                self.setreg(1,time.monotonic_ns());ret=0
            elif n in (338,339,340,470):
                st=os.fstat(a) if n==339 else os.stat(self.cstr(b if n==470 else a))
                ptr=c if n==470 else b;raw=bytearray(144)
                struct.pack_into('<IHHQII',raw,0,st.st_dev,st.st_mode,st.st_nlink,st.st_ino,st.st_uid,st.st_gid)
                struct.pack_into('<Q',raw,96,st.st_size);struct.pack_into('<Q',raw,104,st.st_blocks);struct.pack_into('<I',raw,112,st.st_blksize)
                u.mem_write(ptr,bytes(raw));ret=0
            elif n==336:
                region=self.region(d)
                if a!=2 or c!=7 or region is None:raise OSError(errno.EFAULT,'proc_info')
                start,end,pv=region
                raw=bytearray(96);struct.pack_into('<I',raw,0,pv);struct.pack_into('<QQ',raw,80,start,end-start);u.mem_write(e,bytes(raw));ret=96
            else:raise RuntimeError('unmodeled Darwin service '+str(n))
        except OSError as ex:ret=-ex.errno
        cf=ret<0
        if cf:
            ret=-ret
            if ret==38:ret=78
        self.setreg(0,ret);flags=u.reg_read(UC_ARM64_REG_NZCV);u.reg_write(UC_ARM64_REG_NZCV,(flags&~(1<<29))|(int(cf)<<29))
    def run(self,timeout_seconds=600):
        start=time.monotonic()
        try:self.u.emu_start(self.entry,0,timeout=timeout_seconds*1000000)
        except Exception as ex:print(json.dumps({'error':str(ex),'pc':self.u.reg_read(UC_ARM64_REG_PC),'traps':self.log}),file=sys.stderr);raise
        finally:
            for fd in self.fds:
                try:os.close(fd)
                except OSError:pass
        if self.code is None:
            print(json.dumps({'timeout_seconds':timeout_seconds,'pc':self.u.reg_read(UC_ARM64_REG_PC),'traps':self.log,'runtime_calls':self.runtime_calls,'mapped_bytes':sum(hi-lo for lo,hi,p in self.regions)}),file=sys.stderr)
            raise RuntimeError('guest did not exit')
        return self.code
if __name__=='__main__':
    args=sys.argv[1:];contract=None;timeout_seconds=600
    if args[0]=='--timeout-seconds':timeout_seconds=int(args[1]);args=args[2:]
    if args[0]=='--runtime-contract':contract=args[1];args=args[2:]
    cpu=DarwinCPU(args[0],args,contract);raise SystemExit(cpu.run(timeout_seconds))
