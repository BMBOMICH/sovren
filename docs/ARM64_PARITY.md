# Linux ARM64 parity qualification — L12

The canonical AArch64 compiler is `tools/fast/native_core_arm64.sov`; its
shipped image is `compilers/linux/arm64/compiler.arm64` (ELF machine 183).
Programs lower directly to AArch64 machine code. QEMU executes both the
compiler and target images. The compiler/runtime receives no network opt-in.

`tools/fast/l12_arm64_parity.py` runs the same assertions against Linux x86-64
and Linux ARM64, using fresh sources/images and time-bounded child processes:

- Exceptions: typed integer/f32/enum payloads, nested handlers, recursion,
  closures, propagation from nested expressions, rethrowing, deferred cleanup,
  owned payloads crossing scopes, handler binding lifetime, uncaught status 79,
  and invalid syntax/throwing-defer refusals.
- UTF-8: owned immutable copies, source mutation independence, byte/scalar
  lengths, scalar indexing, all width boundaries through U+10FFFF, U+0000,
  overlong encodings, surrogates, invalid leads/continuations, truncations,
  and bounds/type refusals. Invalid encoding/index exits 76.
- C ABI: signed/unsigned scalars, separate integer/FP classes, binary32/64,
  exact signatures, local pointer mutation, callbacks including mixed floats,
  callbacks calling C again, preserved register/stack checks, worker TLS and
  malloc, worker exceptions, async callers, PT_INTERP, RELRO and BIND_NOW.

ARM64 uses AAPCS64 for foreign calls and C adapters. Direct native task
addresses use Sovren's stack convention; pass `cfn(task)` to C. In a program
with extern declarations, `addr_of task` also emits the ARM64 C adapter. The bounded
interface supports up to six fixed scalar arguments and a scalar result.
Variadic and by-value aggregate C signatures and C++ exception unwinding are
outside this interface. The generic FFI gate now cross-compiles its independent
C library with `aarch64-linux-gnu-gcc` and honors compiler/runtime runners.
The AArch64 signature parser also rejects duplicate parameter bindings.

Each parity run checks the shipped ARM compiler against two further identical
self-host generations and exercises `sov build/test --target linux-arm64`.
Dynamic images run with `qemu-aarch64 -L /usr/aarch64-linux-gnu`; use an
appropriate local sysroot when running elsewhere. The three dated evidence
samples record compiler/runtime hashes, the identical case contracts, CPU
pinning, and the CLI check. No tags or releases are needed.

Run the focused lane (the alias selects ten entries, each with the existing
15-second verifier deadline):

```sh
taskset -c 0 python3 -B tools/fast/fast_verify.py --only arm64_parity
```

This qualifies the listed contracts under QEMU. It does not certify all P5
features, new x86-only borrow/f16 features, native ARM hardware, or an entire
release. Historical scope disclaimers still apply outside these contracts.
