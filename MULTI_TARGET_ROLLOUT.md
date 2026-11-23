# Multi-target rollout — Part 1 core (2026-11-16)

## Completed this sprint

The Linux x86-64 core now includes automatic scoped arenas, `defer`,
`scoped`, `keep`, and `arena_alloc`; see STATE.md for the gate results.  `tools/fast/port_target.py` regenerates **11 additional
x86-64 targets** from that same core:

* ELF64: FreeBSD, OpenBSD, NetBSD, DragonFly, illumos, SovrenOS, Redox,
  Haiku, SerenityOS.
* Mach-O64: macOS x86-64.
* PE32+: Windows x86-64.

Each target has a core-only `compiler.sov` (so a self-compile does not
append a second runtime), a target `rt.sov`, and a Linux-hosted compiler.
The target-specific backend tasks live in
`tools/fast/targets/tasks_<target>.json`; the runtime mmap ABI is generated
from the one `tools/fast/rt.sov` source.

`python3 tools/fast/port_target.py --self ...` additionally emits
`<target>/compiler.native`.  All nine ELF targets close `gen1 == gen2` on
that native image; because the native image uses target syscalls, running
it on the Linux host may fault after it writes the output.  The shipped
`<target>/compiler` remains the host cross-compiler used by the gates.

Verification: `tools/fast/cross_gate.py` reports **64 compiled + 18 refused
+ 8/8 autores** for every target, with correct ELF OSABI / e_machine,
Mach-O cputype/filetype, or PE32+ `0x8664` headers.  Plain ELF targets are
size-equal to the Linux image; remaining byte deltas are the classified
syscall immediates (max 51).

## ARM64 Linux — Part 1 port, self-host closed

The Linux ARM64 backend now lives in `tools/fast/arm64_tasks.sov` and is
grafted by `tools/fast/port_arm64.py`.  It emits ELF64 `EM_AARCH64`
(`0xB7`), uses AArch64 syscalls (write 64, exit 93, mmap 222, madvise
233), and implements the Part 1 frontend: `defer` LIFO, task/`scoped`
arena marks, `keep`/`arena_alloc`, and escape detection.

Artefacts: `compilers/linux/arm64/compiler.sov` (56,839 B,
`2cbb2813…`) and the self-compiled `compilers/linux/arm64/compiler.arm64`
(115,068 B, `342b582c…`).  `compilers/linux/arm64/compiler` remains the
untouched legacy x86-hosted cross compiler used only as bootstrap.
`compilers/android/compiler.arm64` is the same ELF64 image; legacy
Android/Apple/Windows ARM64 compilers were not overwritten.

Fixed point: `compiler.arm64 == gen1 == gen2 == gen3` at `342b582c…`.
The self-compiled image is 115,068 B vs 251,944 B for the legacy-built
bootstrap, confirming the single-pass size envelope.

Verified under `qemu-aarch64`: 64/18 corpus compile/refusal parity,
15/15 focused semantics, 8/8 autores (the two stress cases scaled to
10k / 200×100), and 131,073 locals returning `7`.  `tests/hello.sov` and
`tests/exec/{fib,hello2,bitprobe,divbench}.sov` run green.

Apple ARM64 Mach-O and Windows ARM64 PE32+ are still not emitted by this
backend; they need their own syscall seams/containers and remain on the
legacy compilers.  RISC-V and i386/x32 remain unported.

## WebAssembly wasm32 — Part 1 frontend, WASI + browser

The Wasm32 target keeps the Part 1 frontend unchanged and lowers its
single-pass x86-64 image through the first-party static x86→Wasm backend
in `tools/wasm/wasm_backend.c`.  `tools/fast/port_wasm.py` builds the
driver in a temporary directory (no cache in the tree) and
`compilers/webassembly/wasm32-part1/compiler` is the entry point.

`compiler tests/hello.sov -o hello.wasm` emits a WASI module
(`00 61 73 6d 01 00 00 00`) importing `wasi_snapshot_preview1` and
exporting `_start`; `--browser` emits the browser variant importing
`sovren.syscall` and exporting `memory`, `entry`, `context`, `stack`,
`__resume`, `__step`.  The encoder emits LEB128
type/import/function/table/memory/global/export/element/code/data
sections and helper bodies.

Verified with Node v18.19.1 (`WebAssembly.validate` and the Node WASI
host): 64/18 corpus parity, 15/15 focused semantics, 8/8 autores
(`scoped_loop` 10k, `task_churn` 200×100), and 131,073 locals returning
`7`.  `tests/hello.sov` and `tests/exec/{fib,hello2,bitprobe,divbench}.sov`
run green.  `wasmtime`/`wasm-validate` were not installed; no claim is
made for those hosts.

## Reproduction

```sh
python3 tools/fast/port_target.py all
python3 tools/fast/cross_gate.py
python3 tools/fast/autores_gate.py
python3 tools/fast/port_arm64.py --out-dir .tmpbuild/a64final
compilers/webassembly/wasm32-part1/compiler tests/hello.sov -o /tmp/hello.wasm
node tools/fast/run_wasi.mjs /tmp/hello.wasm
compilers/webassembly/wasm32-part1/compiler tests/hello.sov --browser -o /tmp/hello-browser.wasm
```

All commands run from the repository root; no build cache is retained.
