// Engine execution is separate from container validation and OS certification.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {pathToFileURL,fileURLToPath} from 'node:url';
import {Worker,isMainThread,workerData,parentPort} from 'node:worker_threads';
const sha=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
if(!isMainThread){
 const {root,file,memory,barrier,index}=workerData;
 const {Runtime,MemoryFS}=await import(pathToFileURL(path.join(root,'tools/wasm/sovren-runtime.mjs')));
 const runtime=await new Runtime({filesystem:new MemoryFS(),cwd:'/',memory}).instantiate(fs.readFileSync(file));
 runtime.exports={...runtime.exports,context:()=>0x4000000+index*4096,stack:()=>0x6000000+index*65536};
 parentPort.postMessage('ready');Atomics.wait(new Int32Array(barrier),0,0);
 const result=await runtime.run([]);parentPort.postMessage(result);
}else if(process.argv[2]==='--concurrent'){
 const [root,file]=process.argv.slice(3);
 const memory=new WebAssembly.Memory({initial:2048,maximum:65536,shared:true}),barrier=new SharedArrayBuffer(4);
 const ready=[],done=[],workers=[];
 for(let index=0;index<4;index++){
  const w=new Worker(new URL(import.meta.url),{workerData:{root,file,memory,barrier,index}});workers.push(w);
  ready.push(new Promise((resolve,reject)=>{w.once('message',m=>m==='ready'?resolve():reject(Error('bad ready')));w.once('error',reject);}));
  done.push(new Promise((resolve,reject)=>{w.on('message',m=>{if(m!=='ready'){if(m.rc||m.stdout||m.stderr)reject(Error(JSON.stringify(m)));else resolve();}});w.once('error',reject);}));
 }
 await Promise.all(ready);Atomics.store(new Int32Array(barrier),0,1);Atomics.notify(new Int32Array(barrier),0);
 await Promise.all(done);const value=new DataView(memory.buffer).getBigUint64(0x7000000,true);
 await Promise.all(workers.map(w=>w.terminate()));if(value!==4000n)throw Error('lost concurrent updates: '+value);
 process.stdout.write(JSON.stringify({workers:4,iterations_each:1000,atomic_sum:value.toString()})+'\n');
}else if(process.argv[2]==='--child') {
 const [root,file]=process.argv.slice(3),bytes=fs.readFileSync(file);
 const module=await WebAssembly.compile(bytes);
 if(WebAssembly.Module.imports(module).some(i=>i.module==='wasi_snapshot_preview1')) {
  const {WASI}=await import('node:wasi');
  const wasi=new WASI({version:'preview1',args:['sovren'],env:{},preopens:{},returnOnExit:true});
  const instance=await WebAssembly.instantiate(module,{wasi_snapshot_preview1:wasi.wasiImport});
  process.exitCode=wasi.start(instance)??0;
 }else{
  const {Runtime,MemoryFS}=await import(pathToFileURL(path.join(root,'tools/wasm/sovren-runtime.mjs')));
  const runtime=await new Runtime({filesystem:new MemoryFS(),cwd:'/'}).instantiate(module);
  if(file.includes('--concurrent_atomics.'))runtime.memory.grow(448);
  const result=await runtime.run([]);
  process.stdout.write(result.stdout);process.stderr.write(result.stderr);process.exitCode=result.rc;
 }
} else {
 const [root,stage,wasmtime,output]=process.argv.slice(2);
 if(!output)throw Error('repository, exported images, wasmtime executable and report path required');
 const evidence=path.join(root,'tools/fast/evidence'),rows=[];
 for(const filename of fs.readdirSync(evidence).filter(n=>/^agent8-wasm-direct-.*-2026-11-27\.json$/.test(n))){
  const receipt=JSON.parse(fs.readFileSync(path.join(evidence,filename),'utf8'));
  for(const item of receipt.rows){
   const file=path.join(stage,receipt.profile+'--'+item.fixture+'.wasm');
   const component=receipt.profile==='component-model';
   const exe=component?wasmtime:process.execPath;
   const args=component?['run',file]:[fileURLToPath(import.meta.url),'--child',root,file];
   const started=performance.now();
   const p=spawnSync(exe,args,{encoding:'utf8',timeout:15000,windowsHide:true,maxBuffer:4*1024*1024,env:{...process.env,NODE_NO_WARNINGS:'1'}});
   const row={profile:receipt.profile,fixture:item.fixture,driver_sha256:receipt.driver_sha256,image_sha256:item.sha256,payload_sha256:sha(file),engine:component?'Wasmtime 50.0.1':'Node '+process.version,host:process.platform+' '+process.arch,rc:p.status,stdout:(p.stdout??'').replaceAll('\r\n','\n'),stderr:(p.stderr??'').replaceAll('\r\n','\n'),ms:performance.now()-started,native_verified:false};
   if(p.error||p.signal||row.rc!==0||row.stdout!==item.expected_stdout||row.stderr!=='')throw Error(JSON.stringify({...row,error:String(p.error??p.signal??'')}));
   if(receipt.profile!=='webassembly-text'&&row.payload_sha256!==item.sha256)throw Error('stale exported image');
   if(item.fixture==='concurrent_atomics'){
    const c=spawnSync(process.execPath,[fileURLToPath(import.meta.url),'--concurrent',root,file],{encoding:'utf8',timeout:15000,windowsHide:true});
    if(c.error||c.signal||c.status||c.stderr)throw Error('Concurrent atomic gate: '+c.stdout+c.stderr+String(c.error??''));
    row.concurrent_workers=JSON.parse(c.stdout);
   }
   rows.push(row);
  }
 }
 fs.writeFileSync(output,JSON.stringify({schema:2,date:'2026-11-27',deadline_seconds:15,virtual_address_limit:'Windows native engines; POSIX RLIMIT_AS does not apply',wasmtime_sha256:sha(wasmtime),rows},null,2)+'\n');
 process.stdout.write('Engine execution passed: '+rows.length+' fresh processes\n');
}
