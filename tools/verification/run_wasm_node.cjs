"use strict";

const fs = require("node:fs");
const { WASI } = require("node:wasi");
const os = require("node:os");
const path = require("node:path");

async function main() {
  if (process.argv.length !== 3) {
    throw new Error("usage: run_wasm_node.cjs module.wasm");
  }
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), "sov-wasi-run-"));
  const stdoutPath = path.join(directory, "stdout"), stderrPath = path.join(directory, "stderr");
  const stdout = fs.openSync(stdoutPath, "w"), stderr = fs.openSync(stderrPath, "w");
  try {
  const wasi = new WASI({
    version: "preview1",
    args: [],
    env: {},
    preopens: {},
    returnOnExit: true, stdout, stderr,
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
  const rc = wasi.start(instance) ?? 0;
  fs.closeSync(stdout);fs.closeSync(stderr);
  const result = {valid:true, executed:true, rc, stdout:fs.readFileSync(stdoutPath,"utf8"),
    stderr:fs.readFileSync(stderrPath,"utf8"), exports};
  process.stdout.write(JSON.stringify(result) + "\n");
  } finally {
    try {fs.closeSync(stdout);} catch {}
    try {fs.closeSync(stderr);} catch {}
    fs.rmSync(directory, {recursive:true, force:true});
  }
}

main().catch((error) => {
  process.stderr.write(`${error.stack || String(error)}\n`);
  process.exitCode = 1;
});
