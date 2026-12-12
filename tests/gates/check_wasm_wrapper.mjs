import fs from 'node:fs';
import vm from 'node:vm';
import {webcrypto} from 'node:crypto';

const path = process.argv[2];
const kind = process.argv[3];
const text = fs.readFileSync(path, 'utf8');
let returned, called = false;
const printed = [];
const out = {textContent: 'loading...'};
const originalInstantiate = WebAssembly.instantiate;
const wasm = Object.create(WebAssembly);
wasm.instantiate = async (bytes, imports) => {
  if (imports?.env?.sovren_print) {
    const printer = imports.env.sovren_print;
    imports.env.sovren_print = (n) => { printed.push(String(n)+'\n'); printer(n); };
  }
  const result = await originalInstantiate(bytes, imports);
  const exports = {...result.instance.exports};
  const main = exports.main;
  exports.main = (...args) => { called = true; returned = main(...args); return returned; };
  return {...result, instance: {exports}};
};
const context = vm.createContext({
  document: {getElementById: () => out}, WebAssembly: wasm,
  console: {log: () => {}, error: () => {}}, performance, crypto: webcrypto,
  TextEncoder, TextDecoder, Uint8Array, Int8Array, Uint16Array, Int16Array,
  Uint32Array, Int32Array, Float32Array, Float64Array, Math, Date, Promise,
});
try {
  if (kind === 'js') {
    // Evaluate the actual generated module after adapting its exports for vm.
    const code = text.replace('export async function main()', 'async function main()')
      .replace('export default {', 'const defaultExport = {');
    vm.runInContext(code, context, {timeout: 5000});
    await vm.runInContext('main()', context, {timeout: 5000});
  } else {
    const script = text.match(/<script>([\s\S]*?)<\/script>/);
    if (!script) throw new Error('missing generated script');
    vm.runInContext(script[1], context, {timeout: 5000});
    if (context.Module?.ready) await context.Module.ready;
    else for (let i=0; i<100 && !called; ++i) await new Promise(r=>setTimeout(r, 10));
  }
  if (!called) throw new Error('wrapper did not invoke the module: '+out.textContent);
  if (kind === 'html' && printed.length && out.textContent !== printed.join(''))
    throw new Error('wrapper hides printed output: '+out.textContent);
  process.stdout.write(JSON.stringify({executed:true,stdout:printed.join(''),exit_code:returned||0}));
} catch (error) {
  process.stdout.write(JSON.stringify({executed:false,error:String(error)}));
  process.exitCode = 1;
}
