import { WASI } from 'wasi';
import fs from 'fs';
const file = process.argv[2];
// Node >= 20 requires options.version; Node 18 has no such option.  Probe once
// so the same runner works on both without pinning a Node version.
let wasi;
try {
  wasi = new WASI({ version: 'preview1', args: ['sovren'], env: {}, preopens: {} });
} catch {
  wasi = new WASI({ args: ['sovren'], env: {}, preopens: {} });
}
const bytes = fs.readFileSync(file);
if (!WebAssembly.validate(bytes)) {
  console.error('invalid wasm');
  process.exit(97);
}
const mod = await WebAssembly.compile(bytes);
const inst = await WebAssembly.instantiate(mod, { wasi_snapshot_preview1: wasi.wasiImport });
try {
  wasi.start(inst);
} catch (e) {
  if (e && e.code === 'EXIT') process.exit(e.exitCode ?? 0);
  throw e;
}
