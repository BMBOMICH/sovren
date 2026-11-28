"""Development host for compiled Wasm blocks and modeled Linux service selectors."""
from pathlib import Path
import errno
import os
import struct
import time
import wasmtime

class Exited(Exception):pass

class Host:
    def __init__(self,path,args=()):
        cfg=wasmtime.Config();cfg.wasm_memory64=True
        self.engine=wasmtime.Engine(cfg);self.store=wasmtime.Store(self.engine)
        module=wasmtime.Module.from_file(self.engine,str(path))
        ty=wasmtime.FuncType([wasmtime.ValType.i32()]+[wasmtime.ValType.i64()]*7,[wasmtime.ValType.i64()])
        call=wasmtime.Func(self.store,ty,self.syscall,access_caller=True)
        self.instance=wasmtime.Instance(self.store,module,[call]);self.exports=self.instance.exports(self.store)
        self.memory=self.exports['memory'];self.heap=0x8000000;self.stdout=bytearray();self.stderr=bytearray();self.exit=0
        self.files={};self.nextfd=3;self.calls=[]
        self.ctx=self.exports['context'](self.store);self.stack=self.exports['stack'](self.store)
        values=[];textpos=self.stack+4096
        for arg in [str(path),*args]:
            data=arg.encode()+b'\0';self.memory.write(self.store,data,textpos);values.append(textpos);textpos+=len(data)
        stack=[len(values),*values,0,0]
        self.memory.write(self.store,struct.pack('<'+'Q'*len(stack),*stack),self.stack)
        self.memory.write(self.store,struct.pack('<Q',self.stack),self.ctx+32)

    def read(self,caller,p,n):return bytes(self.memory.read(caller,p,p+n))
    def text(self,caller,p):
        result=bytearray()
        while True:
            b=self.read(caller,p+len(result),1)
            if not b or b==b'\0':return os.fsdecode(bytes(result))
            result.extend(b)
            if len(result)>16384:raise OSError(errno.ENAMETOOLONG,'path too long')
    def syscall(self,caller,ctx,n,a,b,c,d,e,f):
        self.calls.append((n,a,b,c,d,e,f))
        try:
            if n in (60,231):self.exit=a&255;raise Exited()
            if n==1:
                data=self.read(caller,b,c)
                if a==1:self.stdout.extend(data);return len(data)
                if a==2:self.stderr.extend(data);return len(data)
                return os.write(self.files[a],data)
            if n==0:
                data=os.read(self.files[a],c);self.memory.write(caller,data,b);return len(data)
            if n in (2,257):
                path,flags,mode=(a,b,c) if n==2 else (b,c,d)
                fd=os.open(self.text(caller,path),flags,mode);number=self.nextfd;self.nextfd+=1;self.files[number]=fd;return number
            if n==3:
                if a not in self.files:return -9
                os.close(self.files.pop(a));return 0
            if n==8:return os.lseek(self.files[a],b,c)
            if n==9:
                if c&~7:return -22
                p=a if d&16 else self.heap
                size=(b+4095)&-4096
                if not d&16:self.heap=p+size+4096
                needed=p+size
                current=self.memory.data_len(caller)
                if needed>current:self.memory.grow(caller,(needed-current+65535)//65536)
                return p
            if n in (10,11,28):return 0
            if n==39:return os.getpid()
            if n==186:return os.getpid()
            if n==110:return os.getppid()
            if n in (102,104,107,108):return {102:os.getuid,104:os.getgid,107:os.geteuid,108:os.getegid}[n]()
            if n in (4,5,6):
                st=os.fstat(self.files[a]) if n==5 else os.lstat(self.text(caller,a)) if n==6 else os.stat(self.text(caller,a))
                data=bytearray(144);struct.pack_into('<QQQIIIIQQQQqqqqqq',data,0,st.st_dev,st.st_ino,st.st_nlink,st.st_mode,st.st_uid,st.st_gid,0,st.st_rdev,st.st_size,st.st_blksize,st.st_blocks,st.st_atime_ns//10**9,st.st_atime_ns%10**9,st.st_mtime_ns//10**9,st.st_mtime_ns%10**9,st.st_ctime_ns//10**9,st.st_ctime_ns%10**9);self.memory.write(caller,data,b);return 0
            if n in (32,33):
                fd=os.dup(self.files[a]);number=self.nextfd if n==32 else b
                if n==32:self.nextfd+=1
                if number in self.files:os.close(self.files[number])
                self.files[number]=fd;return number
            if n in (74,75):os.fsync(self.files[a]);return 0
            if n==77:os.ftruncate(self.files[a],b);return 0
            if n==79:
                data=os.fsencode(os.getcwd())+b'\0'
                if len(data)>b:return -34
                self.memory.write(caller,data,a);return len(data)
            if n==80:os.chdir(self.text(caller,a));return 0
            if n==82:os.rename(self.text(caller,a),self.text(caller,b));return 0
            if n==83:os.mkdir(self.text(caller,a),b);return 0
            if n==84:os.rmdir(self.text(caller,a));return 0
            if n==87:os.unlink(self.text(caller,a));return 0
            if n==90:os.chmod(self.text(caller,a),b);return 0
            if n==91:os.fchmod(self.files[a],b);return 0
            if n==21:return 0 if os.access(self.text(caller,a),b) else -13
            if n==228:
                nanos=time.time_ns() if a==0 else time.monotonic_ns();self.memory.write(caller,struct.pack('<qq',nanos//10**9,nanos%10**9),b);return 0
            if n in (13,14,218,273):return 0
            return -38
        except Exited:raise
        except KeyError:return -9
        except OSError as error:return -error.errno

    def run(self):
        try:self.exports['__resume'](self.store,self.ctx,self.exports['entry'](self.store))
        except Exited:pass
        finally:
            for fd in self.files.values():os.close(fd)
        return self.exit,self.stdout.decode(errors='replace'),self.stderr.decode(errors='replace')

if __name__=='__main__':
    import sys
    host=Host(sys.argv[1],sys.argv[2:]);rc,out,err=host.run();print(out,end='');print(err,end='',file=sys.stderr);raise SystemExit(rc)
