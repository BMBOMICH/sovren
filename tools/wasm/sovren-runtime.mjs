/* Host services for statically compiled Sovren WebAssembly programs.
 * Node uses its filesystem. Browsers can supply a filesystem adapter.
 * Threads run through a cooperative OS model; shared-memory modules contain
 * genuine Wasm atomics and can also be hosted by a worker-based runtime.
 */
const encoder=new TextEncoder(), decoder=new TextDecoder();
class Yield extends Error {}
class Done extends Error {}
const node=typeof process==='object'&&!!process.versions?.node;
const fs=node?await import('node:fs'):null;
const path=node?await import('node:path'):null;
const nativeFs=fs;
function virtualPath(filename){const parts=[];for(const part of String(filename).split('/')){if(!part||part==='.')continue;if(part==='..')parts.pop();else parts.push(part);}return '/'+parts.join('/');}
function fsError(code){return Object.assign(new Error(code),{code});}

export class MemoryFS {
  constructor(files={}){this.files=new Map();this.dirs=new Set(['/','/tmp']);this.handles=new Map();this.next=1;this.changed=new Set();for(const [name,data] of Object.entries(files))this.add(name,data);}
  add(name,data){name=virtualPath(name);const bytes=typeof data==='string'?encoder.encode(data):new Uint8Array(data);this.files.set(name,bytes.slice());const parts=name.split('/');for(let i=1;i<parts.length;i++)this.dirs.add(parts.slice(0,i).join('/')||'/');}
  open(name,flags){name=virtualPath(name);if(flags&65536){if(!this.dirs.has(name))throw fsError('ENOTDIR');const h=this.next++;this.handles.set(h,{name,pos:0,dir:true});return h;}
    if(this.dirs.has(name))throw fsError('EISDIR');if(flags&128&&this.files.has(name))throw fsError('EEXIST');
    if(!this.files.has(name)){if(!(flags&64))throw fsError('ENOENT');const parent=name.slice(0,name.lastIndexOf('/'))||'/';if(!this.dirs.has(parent))throw fsError('ENOENT');this.files.set(name,new Uint8Array());this.changed.add(name);}
    if(flags&512){this.files.set(name,new Uint8Array());this.changed.add(name);}const h=this.next++;this.handles.set(h,{name,pos:0,flags});return h;
  }
  handle(h){const item=this.handles.get(h);if(!item)throw fsError('EBADF');return item;}
  read(h,n){const item=this.handle(h);if(item.dir)throw fsError('EISDIR');if((item.flags&3)===1)throw fsError('EBADF');const bytes=this.files.get(item.name),data=bytes.slice(item.pos,item.pos+n);item.pos+=data.length;return data;}
  write(h,data){const item=this.handle(h);if(item.dir)throw fsError('EISDIR');if(!(item.flags&3))throw fsError('EBADF');const old=this.files.get(item.name);if(item.flags&1024)item.pos=old.length;const next=new Uint8Array(Math.max(old.length,item.pos+data.length));next.set(old);next.set(data,item.pos);item.pos+=data.length;this.files.set(item.name,next);this.changed.add(item.name);return data.length;}
  seek(h,offset,whence){const item=this.handle(h),size=this.files.get(item.name)?.length??0;const pos=Number(offset)+(whence===0?0:whence===1?item.pos:size);if(pos<0)throw fsError('EINVAL');item.pos=pos;return pos;}
  close(h){this.handle(h);this.handles.delete(h);}
  sync(h){this.handle(h);}
  truncate(h,n){const item=this.handle(h),old=this.files.get(item.name),data=new Uint8Array(n);data.set(old.subarray(0,n));this.files.set(item.name,data);this.changed.add(item.name);}
  stat(value,isFd){const name=isFd?this.handle(value).name:virtualPath(value);const dir=this.dirs.has(name),data=this.files.get(name);if(!dir&&!data)throw fsError('ENOENT');const size=data?.length??0;return {dev:1n,ino:1n,nlink:1n,mode:dir?16877n:33188n,uid:0n,gid:0n,rdev:0n,size:BigInt(size),blksize:4096n,blocks:BigInt(Math.ceil(size/512)),atimeNs:0n,mtimeNs:0n,ctimeNs:0n,isDirectory:()=>dir};}
  mkdir(name){name=virtualPath(name);if(this.dirs.has(name)||this.files.has(name))throw fsError('EEXIST');if(!this.dirs.has(name.slice(0,name.lastIndexOf('/'))||'/'))throw fsError('ENOENT');this.dirs.add(name);}
  remove(name,dir=false){name=virtualPath(name);if(dir){if(!this.dirs.has(name))throw fsError('ENOENT');if([...this.files.keys(),...this.dirs].some(p=>p.startsWith(name+'/')))throw fsError('ENOTEMPTY');this.dirs.delete(name);}else{if(!this.files.delete(name))throw fsError('ENOENT');this.changed.add(name);}}
  rename(from,to){from=virtualPath(from);to=virtualPath(to);const data=this.files.get(from);if(!data)throw fsError('ENOENT');if(!this.dirs.has(to.slice(0,to.lastIndexOf('/'))||'/'))throw fsError('ENOENT');this.files.delete(from);this.files.set(to,data);this.changed.add(from);this.changed.add(to);}
}

// Validate and copy the forward-only classic BPF instructions emitted by the
// guest runtime. A module can mutate its linear memory after installation.
function readGuestFilter(view, pointer) {
  const count=view.getUint16(pointer,true);
  const base=Number(view.getBigUint64(pointer+8,true));
  if(!count || count>4096 || !Number.isSafeInteger(base) || base+count*8>view.byteLength) return null;
  const program=[];
  for(let i=0; i<count; i++) {
    const at=base+i*8, op=view.getUint16(at,true), yes=view.getUint8(at+2), no=view.getUint8(at+3), k=view.getUint32(at+4,true);
    switch(op) {
      case 32: if(k!==0 && k!==4 && (k<16 || k>60 || k%4!==0)) return null; break;
      case 2: case 96: if(k!==0) return null; break;
      case 0: case 7: case 84: case 124: break;
      case 116: if(k>31) return null; break;
      case 5: if(i+1+k>=count) return null; break;
      case 21: case 37: case 53: if(i+1+Math.max(yes,no)>=count) return null; break;
      case 6: if(k!==0x7fff0000 && k!==0x50001) return null; break;
      default: return null;
    }
    program.push({op,yes,no,k});
  }
  return program[count-1].op===6 ? program : null;
}
function guestFilterAllows(program, number, args) {
  let a=0, x=0, tmp=0;
  for(let i=0; i<program.length; i++) {
    const {op,yes,no,k}=program[i];
    switch(op) {
      case 32: a=k===0 ? number>>>0 : k===4 ? 0xc000003e :
        Number(BigInt.asUintN(32, args[(k-16)>>3] >> BigInt((k&4)*8))); break;
      case 0: a=k; break;
      case 2: tmp=a; break;
      case 96: a=tmp; break;
      case 7: x=a; break;
      case 84: a=(a & k)>>>0; break;
      case 116: a=a>>>k; break;
      case 124: a=x<32 ? a>>>x : 0; break;
      case 5: i+=k; break;
      case 21: i+=a===k ? yes : no; break;
      case 37: i+=a>k ? yes : no; break;
      case 53: i+=a>=k ? yes : no; break;
      case 6: return k===0x7fff0000;
      default: return false;
    }
  }
  return false;
}

export class Runtime {
  constructor(options={}) {
    if(!node&&!options.filesystem)options={...options,filesystem:new MemoryFS()};
    this.options=options;this.cwd=options.cwd??(node?process.cwd():'/');
    this.native=node&&!options.filesystem;
    this.guestFilters=[];this.noNewPrivileges=false;
    this.files=new Map();this.nextfd=3;this.jobs=[];this.nexttid=2;
    this.heap=0x8000000;this.regions=new Map();this.free=[];
    this.stdout=[];this.stderr=[];this.exitCode=0;
    this.input=options.stdin??new Uint8Array();this.inputAt=0;
  }
  async instantiate(bytes) {
    this.module=bytes instanceof WebAssembly.Module?bytes:await WebAssembly.compile(bytes);
    const imports={sovren:{syscall:this.syscall.bind(this)}};
    if(WebAssembly.Module.imports(this.module).some(i=>i.kind==='memory')) {
      imports.sovren.memory=this.options.memory??new WebAssembly.Memory({initial:1600,maximum:65536,shared:true});
    }
    this.instance=await WebAssembly.instantiate(this.module,imports);
    this.exports=this.instance.exports;this.memory=this.exports.memory;
    this.directIR=typeof this.exports.context!=='function';
    try{this.memory.grow(0);this.memory64=false;}
    catch(error){if(!(error instanceof TypeError))throw error;this.memory64=true;}
    return this;
  }
  view(){return new DataView(this.memory.buffer);}
  rawRead(p,n){p=Number(p);n=Number(n);if(p<0||n<0||p+n>this.memory.buffer.byteLength)throw new RangeError('invalid guest memory');return new Uint8Array(this.memory.buffer,p,n).slice();}
  rawWrite(p,data){new Uint8Array(this.memory.buffer,Number(p),data.length).set(data);}
  // The compiler reserves this map outside all guest mappings. The static
  // memory guard reads the same bytes before every guest load/store.
  pageRange(pointer,length) {
    const p=Number(pointer),n=Number(length);
    if(!Number.isSafeInteger(p)||!Number.isSafeInteger(n)||p<0||n<0||p+n>this.memory.buffer.byteLength||p+n>0x400000000)throw new RangeError('invalid guest memory');
    return [Math.floor(p/4096),Math.ceil((p+n)/4096)];
  }
  check(pointer,length,permission) {
    const [first,last]=this.pageRange(pointer,length);
    // Direct semantic-IR modules own fixed Wasm data memory and have no
    // translated address space or page table. Wasm keeps code separate;
    // host reads/writes must still fit entirely within that data memory.
    if(this.directIR){if(Number(pointer)+Number(length)>this.memory.buffer.byteLength)throw new RangeError('invalid guest memory');return;}
    const table=new Uint8Array(this.memory.buffer,0x5000000,0x400000);
    for(let page=first;page<last;page++)if((table[page]&permission)!==permission)throw new RangeError('protected guest memory');
  }
  read(p,n){this.check(p,n,1);return this.rawRead(p,n);}
  write(p,data){this.check(p,data.length,2);this.rawWrite(p,data);}
  protection(pointer,length,permission) {
    const p=Number(pointer),n=Number(length),prot=Number(permission);
    if(!Number.isSafeInteger(p)||p%4096||!Number.isSafeInteger(n)||n<=0||prot<0||prot>3)return -22n;
    const [first,last]=this.pageRange(p,Math.ceil(n/4096)*4096);
    const table=new Uint8Array(this.memory.buffer,0x5000000,0x400000);
    for(let page=first;page<last;page++)if(!(table[page]&8))return -12n;
    table.fill(8|prot,first,last);return 0n;
  }
  finish(job) {
    if(job.clearTid){this.check(job.clearTid,4,2);this.view().setInt32(job.clearTid,0,true);for(const waiter of this.jobs)if(waiter.wait===job.clearTid)waiter.wait=null;}
    job.done=true;
  }
  q(p){return this.view().getBigUint64(Number(p),true);}
  putq(p,n){this.view().setBigUint64(Number(p),BigInt.asUintN(64,BigInt(n)),true);}
  text(p){p=Number(p);let end=p;const data=new Uint8Array(this.memory.buffer);while(end<data.length){this.check(end,1,1);if(!data[end])break;if(end-p>=16384)throw Object.assign(new Error('path too long'),{code:'ENAMETOOLONG'});end++;}return decoder.decode(data.subarray(p,end));}
  pathname(p,dir=-100){const s=this.text(p),base=dir===-100?this.cwd:this.files.get(dir)?.path??this.cwd;return this.native?path.resolve(base,s):virtualPath(s.startsWith('/')?s:base+'/'+s);}
  grow(end){const current=this.memory.buffer.byteLength;if(end>current)this.memory.grow(this.memory64?BigInt(Math.ceil((end-current)/65536)):Math.ceil((end-current)/65536));}
  allocate(size,permission=3){size=Math.ceil(Number(size)/4096)*4096;if(!Number.isSafeInteger(size)||size<=0||size>0x400000000-this.heap||permission<0||permission>3)return -22n;
    let p;const hit=this.free.findIndex(r=>r.size>=size);
    if(hit>=0){const r=this.free[hit];p=r.p;r.p+=size;r.size-=size;if(!r.size)this.free.splice(hit,1);}else{p=this.heap;}
    try{this.grow(p+size);}catch{return -12n;}
    this.heap=Math.max(this.heap,p+size);
    new Uint8Array(this.memory.buffer,p,size).fill(0);
    new Uint8Array(this.memory.buffer,0x5000000,0x400000).fill(8|permission,p/4096,(p+size)/4096);
    this.regions.set(p,{size});return BigInt(p);
  }
  errno(error){if(error instanceof RangeError)return -14n;const codes={E2BIG:7,EACCES:13,EAGAIN:11,EBADF:9,EBUSY:16,EEXIST:17,EFAULT:14,EFBIG:27,EINTR:4,EINVAL:22,EIO:5,EISDIR:21,ELOOP:40,EMFILE:24,ENAMETOOLONG:36,ENFILE:23,ENODEV:19,ENOENT:2,ENOMEM:12,ENOSPC:28,ENOSYS:38,ENOTDIR:20,ENOTEMPTY:39,ENOTSUP:95,EPERM:1,EPIPE:32,ERANGE:34,EROFS:30,ESPIPE:29,ETIMEDOUT:110,EXDEV:18};return -BigInt(codes[error.code]??5);}
  descriptor(fd){const entry=this.files.get(Number(fd));if(!entry)throw Object.assign(new Error('bad descriptor'),{code:'EBADF'});return entry;}
  open(filename,flags,mode) {
    const fs=this.native?nativeFs:null;
    if(!fs) {if(this.options.filesystem?.open){const fd=this.options.filesystem.open(filename,flags,mode),guest=this.nextfd++;this.files.set(guest,{fd,path:filename,position:0,append:!!(flags&1024)});return guest;}throw Object.assign(new Error('filesystem adapter required'),{code:'ENOSYS'});}
    let nativeFlags=flags&3;
    for(const [bit,name] of [[64,'O_CREAT'],[128,'O_EXCL'],[512,'O_TRUNC'],[1024,'O_APPEND'],[2048,'O_NONBLOCK'],[65536,'O_DIRECTORY']])if(flags&bit)nativeFlags|=fs.constants[name]??0;
    const fd=fs.openSync(filename,nativeFlags,mode);const guest=this.nextfd++;
    this.files.set(guest,{fd,path:filename,position:0,append:!!(flags&1024)});return guest;
  }
  stat(caller,fdOrPath,isFd,follow=true) {
    const fs=this.native?nativeFs:null;
    if(!fs) {if(this.options.filesystem?.stat)return this.options.filesystem.stat(fdOrPath,isFd,follow);throw Object.assign(new Error('filesystem adapter required'),{code:'ENOSYS'});}
    return isFd?fs.fstatSync(this.descriptor(fdOrPath).fd,{bigint:true}):follow?fs.statSync(fdOrPath,{bigint:true}):fs.lstatSync(fdOrPath,{bigint:true});
  }
  storeStat(p,s){p=Number(p);const data=new Uint8Array(144),v=new DataView(data.buffer);
    for(const [off,key] of [[0,'dev'],[8,'ino'],[16,'nlink'],[40,'rdev'],[48,'size'],[56,'blksize'],[64,'blocks']])v.setBigUint64(off,BigInt(s[key]??0),true);
    for(const [off,key] of [[24,'mode'],[28,'uid'],[32,'gid']])v.setUint32(off,Number(s[key]??0),true);
    for(const [off,key] of [[72,'atimeNs'],[88,'mtimeNs'],[104,'ctimeNs']]){const n=BigInt(s[key]??0);v.setBigInt64(off,n/1000000000n,true);v.setBigInt64(off+8,n%1000000000n,true);}
    this.write(p,data);
  }
  suspend(ctx,result=0n,wait=null,wakeAt=0){const pc=this.view().getUint32(ctx+136,true);this.putq(ctx,result);this.putq(ctx+8,pc);this.putq(ctx+88,this.view().getUint32(ctx+128,true));this.active.pc=pc;this.active.wait=wait;this.active.wakeAt=wakeAt;throw new Yield();}
  syscall(ctx,n,a,b,c,d,e,f){ctx=Number(ctx);n=Number(n);const A=Number(a),B=Number(b),C=Number(c),fs=this.native?nativeFs:null;
    try {
      if(!this.guestFilters.every(filter => guestFilterAllows(filter,n,[a,b,c,d,e,f]))) return -1n;
      if(n===60||n===231){this.finish(this.active);if(this.active.id===1)this.exitCode=A&255;if(n===231)for(const job of this.jobs)this.finish(job);throw new Done();}
      // The in-memory guest has no process dump or ptrace interface and cannot
      // open a host /proc file. It is permanently non-dumpable in that model.
      // A Node process with native filesystem access cannot make that promise.
      // No Linux host prctl, seccomp or host-process protection is implied.
      if(n===157 && this.options.filesystem instanceof MemoryFS) {
        if(A===4) return B===0 && c===0n && d===0n && e===0n ? 0n : -22n;
        if(A===3) return 0n;
        if(A===38 && b===1n && c===0n && d===0n && e===0n) {this.noNewPrivileges=true;return 0n;}
        if(A===39) return this.noNewPrivileges ? 1n : 0n;
        if(A===21) return this.guestFilters.length ? 2n : 0n;
        if(A===22 && B===2) {
          if(!this.noNewPrivileges) return -13n;
          const filter=readGuestFilter(this.view(),C);
          if(!filter || this.guestFilters.length>=8) return -22n;
          this.guestFilters.push(filter);
          return 0n;
        }
      }
      if(n===158) {
        // Offsets match effective() in wasm_backend.c; clone inherits the
        // register file but subsequent changes belong to its own context.
        const slot=(A===0x1001 || A===0x1004) ? 160 : 168;
        if(A===0x1001 || A===0x1002) {
          if(b<0n || b>=BigInt(this.memory.buffer.byteLength)) return -22n;
          this.putq(ctx+slot,b);return 0n;
        }
        if(A===0x1003 || A===0x1004) {this.check(B,8,2);this.putq(B,this.q(ctx+slot));return 0n;}
        return -22n;
      }
      if(n===56){if(!(A&256))return -38n;if(this.nexttid>=64)return -11n;
        if(A&0x100000)this.check(C,4,2);if(A&(0x200000|0x1000000))this.check(Number(d),4,2);
        const id=this.nexttid++,child=this.exports.context()+(id-1)*4096;
        this.rawWrite(child,this.rawRead(ctx,512));this.putq(child,0);this.putq(child+32,b);const pc=this.view().getUint32(ctx+136,true);
        if(A&0x100000)this.view().setInt32(C,id,true);if(A&0x1000000)this.view().setInt32(Number(d),id,true);
        this.jobs.push({id,ctx:child,pc,done:false,wait:null,wakeAt:0,clearTid:A&0x200000?Number(d):0});return BigInt(id);}
      if(n===202){this.check(A,4,1);const op=B&127;if(op===0){if(this.view().getInt32(A,true)!==C)return -11n;this.suspend(ctx,0n,A);}
        if(op===1){let count=0;for(const job of this.jobs)if(job.wait===A&&count<C){job.wait=null;count++;}return BigInt(count);}return -38n;}
      if(n===35){this.check(A,16,1);const nanos=this.q(A)*1000000000n+this.q(A+8);this.suspend(ctx,0n,null,Date.now()+Number(nanos)/1e6);}
      if(n===1){const data=this.read(B,C);if(A===1){this.stdout.push(data);this.options.onStdout?.(data);return BigInt(data.length);}if(A===2){this.stderr.push(data);this.options.onStderr?.(data);return BigInt(data.length);}
        const item=this.descriptor(A);if(fs){const count=fs.writeSync(item.fd,data,0,data.length,item.explicitPosition&&!item.append?item.position:null);item.position=item.append?Number(fs.fstatSync(item.fd).size):item.position+count;return BigInt(count);}return BigInt(this.options.filesystem.write(item.fd,data));}
      if(n===0){let data;if(A===0){data=this.input.slice(this.inputAt,this.inputAt+C);this.inputAt+=data.length;}else{const item=this.descriptor(A);if(fs){data=new Uint8Array(C);const count=fs.readSync(item.fd,data,0,C,item.explicitPosition?item.position:null);item.position+=count;data=data.slice(0,count);}else data=this.options.filesystem.read(item.fd,C);}this.write(B,data);return BigInt(data.length);}
      if(n===2||n===257){const filename=n===2?this.pathname(a):this.pathname(b,A);return BigInt(this.open(filename,n===2?B:C,Number(n===2?c:d)));}
      if(n===3){const item=this.descriptor(A);if(fs)fs.closeSync(item.fd);else this.options.filesystem.close(item.fd);this.files.delete(A);return 0n;}
      if(n===8){const item=this.descriptor(A);if(!fs)return BigInt(this.options.filesystem.seek(item.fd,b,C));
        // Node's positional read/write APIs are used after an explicit seek.
        const base=C===0?0:C===1?item.position:Number(fs.fstatSync(item.fd).size);item.position=base+B;item.explicitPosition=true;return BigInt(item.position);}
      if(n===9){if(!(Number(d)&32)||a!==0n)return -38n;return this.allocate(b,C);}
      if(n===10)return this.protection(a,b,c);
      if(n===28)return -38n;
      if(n===11){const size=Math.ceil(B/4096)*4096;
        if(A%4096||!Number.isSafeInteger(size)||size<=0)return -22n;
        const found=[...this.regions].find(([p,r])=>A>=p&&A+size<=p+r.size);if(!found)return -22n;
        const [base,region]=found;new Uint8Array(this.memory.buffer,A,size).fill(0);
        new Uint8Array(this.memory.buffer,0x5000000,0x400000).fill(0,A/4096,(A+size)/4096);
        this.regions.delete(base);if(A>base)this.regions.set(base,{size:A-base});
        if(A+size<base+region.size)this.regions.set(A+size,{size:base+region.size-A-size});
        this.free.push({p:A,size});return 0n;}
      if(n===39)return BigInt(node?process.pid:1);
      if(n===186)return BigInt(this.active.id);
      if(n===110)return BigInt(node?process.ppid:0);
      if([102,104,107,108].includes(n))return BigInt(node?({102:process.getuid,104:process.getgid,107:process.geteuid,108:process.getegid}[n]?.()??0):0);
      if(n===4||n===5||n===6){this.storeStat(B,this.stat(null,n===5?A:this.pathname(a),n===5,n!==6));return 0n;}
      if(n===74||n===75){const item=this.descriptor(A);if(fs)fs.fsyncSync(item.fd);else this.options.filesystem.sync(item.fd);return 0n;}
      if(n===77){const item=this.descriptor(A);if(fs)fs.ftruncateSync(item.fd,B);else this.options.filesystem.truncate(item.fd,B);return 0n;}
      if(n===79){const data=encoder.encode(this.cwd+'\0');if(data.length>B)return -34n;this.write(A,data);return BigInt(data.length);}
      if(n===80){const filename=this.pathname(a);if(!this.stat(null,filename,false).isDirectory())return -20n;this.cwd=filename;return 0n;}
      if(n===82){if(fs)fs.renameSync(this.pathname(a),this.pathname(b));else this.options.filesystem.rename(this.pathname(a),this.pathname(b));return 0n;}
      if(n===83){if(fs)fs.mkdirSync(this.pathname(a),{mode:B});else this.options.filesystem.mkdir(this.pathname(a),B);return 0n;}
      if(n===84||n===87){if(fs){if(n===84)fs.rmdirSync(this.pathname(a));else fs.unlinkSync(this.pathname(a));}else this.options.filesystem.remove(this.pathname(a),n===84);return 0n;}
      if(n===90){if(!fs)return -38n;fs.chmodSync(this.pathname(a),B);return 0n;}
      if(n===91){if(!fs)return -38n;fs.fchmodSync(this.descriptor(A).fd,B);return 0n;}
      if(n===21){if(!fs)return -38n;fs.accessSync(this.pathname(a),B);return 0n;}
      if(n===228||n===96){const nanos=n===96||A===0?BigInt(Date.now())*1000000n:node?process.hrtime.bigint():BigInt(Math.floor(performance.now()*1e6));const out=n===96?A:B;this.check(out,16,2);this.putq(out,nanos/1000000000n);this.putq(out+8,n===96?nanos%1000000000n/1000n:nanos%1000000000n);return 0n;}
      if(n===318){const data=new Uint8Array(B);globalThis.crypto?.getRandomValues(data);if(!globalThis.crypto)return -38n;this.write(A,data);return BigInt(B);}
      return -38n;
    } catch(error){if(error instanceof Yield||error instanceof Done)throw error;return this.errno(error);}
  }
  async run(args=[]) {
    // Pure semantic-IR roots need neither a machine context nor host memory.
    // Their exported main retains Sovren's integer process result.
    if(typeof this.exports.context!=='function') {
      if(typeof this.exports.main!=='function')throw new Error('missing Sovren entry');
      const value=this.exports.main();
      return {rc:Number(BigInt.asUintN(8,BigInt(value))),stdout:this.stdout.map(p=>decoder.decode(p)).join(''),stderr:this.stderr.map(p=>decoder.decode(p)).join('')};
    }
    const fs=this.native?nativeFs:null;
    const ctx=this.exports.context(),stack=this.exports.stack();let p=stack+4096;const values=[];
    for(const arg of [this.options.programName??'sovren',...args]){const data=encoder.encode(String(arg)+'\0');this.write(p,data);values.push(p);p+=data.length;}
    this.putq(stack,values.length);values.forEach((v,i)=>this.putq(stack+8+i*8,v));this.putq(stack+8+values.length*8,0);this.putq(stack+16+values.length*8,0);this.putq(ctx+32,stack);
    this.jobs=[{id:1,ctx,pc:this.exports.entry(),done:false,wait:null,wakeAt:0}];
    while(this.jobs.some(j=>!j.done)) {
      let progressed=false,soon=Infinity;
      for(const job of this.jobs){if(job.done||job.wait!==null)continue;if(job.wakeAt>Date.now()){soon=Math.min(soon,job.wakeAt);continue;}
        progressed=true;this.active=job;
        try{job.pc=this.exports.__step?this.exports.__step(job.ctx,job.pc,this.options.slice??10000):Number(this.exports.__resume(job.ctx,job.pc));if(!job.pc)this.finish(job);}
        catch(error){if(!(error instanceof Yield||error instanceof Done))throw error;}
      }
      if(!progressed){if(Number.isFinite(soon))await new Promise(resolve=>setTimeout(resolve,Math.max(0,soon-Date.now())));else throw new Error('modeled threads are deadlocked');}
    }
    for(const item of this.files.values()){try{if(this.native)fs.closeSync(item.fd);else this.options.filesystem.close(item.fd);}catch{}}
    this.files.clear();const combine=parts=>{const total=parts.reduce((n,p)=>n+p.length,0),data=new Uint8Array(total);let at=0;for(const part of parts){data.set(part,at);at+=part.length;}return decoder.decode(data);};
    return {rc:this.exitCode,stdout:combine(this.stdout),stderr:combine(this.stderr)};
  }
}

if(node&&process.argv[1]&&import.meta.url===new URL('file://'+process.argv[1]).href){
  const runtime=await new Runtime({programName:process.argv[2]}).instantiate(fs.readFileSync(process.argv[2]));
  const result=await runtime.run(process.argv.slice(3));process.stdout.write(result.stdout);process.stderr.write(result.stderr);process.exitCode=result.rc;
}
