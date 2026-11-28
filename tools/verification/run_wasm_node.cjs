"use strict";

const fs = require("node:fs");
const { WASI } = require("node:wasi");

async function main() {
  if (process.argv.length !== 3) {
    throw new Error("usage: run_wasm_node.cjs module.wasm");
  }
  const wasi = new WASI({
    version: "preview1",
    args: [],
    env: {},
    preopens: {},
    returnOnExit: true,
  });
  const module = await WebAssembly.compile(fs.readFileSync(process.argv[2]));
  const instance = await WebAssembly.instantiate(
    module,
    wasi.getImportObject(),
  );
  const exports = WebAssembly.Module.exports(module).map((item) => item.name);
  if (typeof instance.exports._start !== "function" || !exports.includes("memory")) {
    throw new Error("WASI module lacks the required _start or memory export");
  }
  process.stdout.write(JSON.stringify({ valid: true, exports }) + "\n");
}

main().catch((error) => {
  process.stderr.write(`${error.stack || String(error)}\n`);
  process.exitCode = 1;
});
