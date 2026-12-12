import assert from 'node:assert/strict';
import { Runtime, MemoryFS } from '../../tools/wasm/sovren-runtime.mjs';

const r = new Runtime({filesystem:new MemoryFS()});
r.memory = new WebAssembly.Memory({initial:1600});
// The synthetic service fixture owns one guest page; contexts and the
// protection map retain the same private locations as a generated module.
new Uint8Array(r.memory.buffer,0x5000000,0x400000)[0]=11;
const ctx=0x4000000, call=(n,...args)=>r.syscall(ctx,BigInt(n),...[...args,...Array(6).fill(0)].slice(0,6).map(BigInt));
assert.equal(call(157,4,0),0n);
assert.equal(call(157,4,1),-22n);
assert.equal(call(158,0x1001,2048),0n);
assert.equal(call(158,0x1004,512),0n);
assert.equal(r.q(512),2048n);
// Unsupported host page locking and operations must remain errors.
assert.notEqual(call(149,2048,16),0n);
const v=r.view(), set=(i,op,jt,jf,k)=>{const p=512+8*i;v.setUint16(p,op,true);v.setUint8(p+2,jt);v.setUint8(p+3,jf);v.setUint32(p+4,k,true);};
v.setUint16(256,4,true);r.putq(264,512);
set(0,32,0,0,0);set(1,21,3,0,39);set(2,6,0,0,0x7fff0000);set(3,6,0,0,0x50001);
assert.equal(call(157,22,2,256),-13n); // no_new_privs is required
assert.equal(call(157,38,1),0n);
assert.equal(call(157,22,2,256),-22n); // invalid forward jump
set(1,21,0,1,39);assert.equal(call(157,22,2,256),0n);
assert.equal(call(39),BigInt(process.pid));
assert.equal(call(157,3),-1n);
set(3,6,0,0,0x7fff0000);assert.equal(call(157,3),-1n); // kernel-style copy at install
console.log('guest TLS, permanent guest dump restriction, filter validation, allow/deny and policy copy passed');
