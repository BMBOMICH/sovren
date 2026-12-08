// A fresh engine process reports load and execute separately, including errors.
import fs from 'node:fs';
import {Runtime, MemoryFS} from '../wasm/sovren-runtime.mjs';
const result = {loaded: false, executed: false, rc: null, stdout: '', stderr: ''};
try {
  const module = await WebAssembly.compile(fs.readFileSync(process.argv[2]));
  if (WebAssembly.Module.imports(module).some(i => i.module === 'wasi_snapshot_preview1')) {
    const {WASI} = await import('node:wasi');
    // WASI writes to real descriptors; give its stdout a private file so the
    // structured gate output cannot be confused with program output.
    const output = process.argv[3];
    const fd = fs.openSync(output, 'w');
    const errfd = fs.openSync(output + '.stderr', 'w');
    const actual = new WASI({version: 'preview1', args: ['sovren'], env: {}, preopens: {}, stdout: fd, stderr: errfd, returnOnExit: true});
    const instance = await WebAssembly.instantiate(module, {wasi_snapshot_preview1: actual.wasiImport});
    result.loaded = true;
    result.rc = actual.start(instance) ?? 0;
    fs.closeSync(fd);fs.closeSync(errfd);
    result.stdout = fs.readFileSync(output, 'utf8');
    result.stderr = fs.readFileSync(output + '.stderr', 'utf8');
  } else {
    const runtime = await new Runtime({filesystem: new MemoryFS(), cwd: '/'}).instantiate(module);
    result.loaded = true;
    Object.assign(result, await runtime.run([]));
  }
  result.executed = true;
} catch (error) {
  result.error = String(error);
}
process.stdout.write(JSON.stringify(result) + '\n');
