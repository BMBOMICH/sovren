# Final verification matrix

Scope: 2026-11-27, one fresh hello fixture per registered target on WSL2,
plus a native Windows x64 package probe. The same fixture prints
`42` and exits 0. This is an emission and launch audit, not a
full-language or OS certification. A recognized header alone does not
count as loading. Node module loading means WebAssembly validation and
compilation; execution requires the exact stdout and exit status.

Fresh emission: **21/39** expected containers, **14** failed builds, **4** format mismatches.
Bounded fast sweep: **71/71** checks passed.
No checks failed in this sweep.

Fixture SHA-256: `14b5a393ebc3a00dd09c6f7109e4cdc68b2405ba8bea39c73991da1a9e604e9b`.

| Target | Can Emit | Can Load | Can Execute | Native Verified |
| --- | --- | --- | --- | --- |
| `android` | No (out of memory at 1 GiB) | unverified | unverified | Unverified |
| `android/shared-object` | No (out of memory at 1 GiB) | unverified | unverified | Unverified |
| `apple/arm64_32` | No (out of memory at 1 GiB) | unverified | unverified | Unverified |
| `apple/arm64e` | No (out of memory at 1 GiB) | unverified | unverified | Unverified |
| `apple/ios` | No (out of memory at 1 GiB) | unverified | unverified | Unverified |
| `apple/ios-simulator` | No (out of memory at 1 GiB) | unverified | unverified | Unverified |
| `apple/macos` | Yes (Mach-O) | unverified | unverified | Unverified |
| `apple/macos-arm64` | No (out of memory at 1 GiB) | unverified | unverified | Unverified |
| `apple/tvos` | No (out of memory at 1 GiB) | unverified | unverified | Unverified |
| `apple/tvos-simulator` | No (out of memory at 1 GiB) | unverified | unverified | Unverified |
| `apple/visionos` | No (out of memory at 1 GiB) | unverified | unverified | Unverified |
| `apple/visionos-simulator` | No (out of memory at 1 GiB) | unverified | unverified | Unverified |
| `apple/watchos` | No (out of memory at 1 GiB) | unverified | unverified | Unverified |
| `apple/watchos-simulator` | No (out of memory at 1 GiB) | unverified | unverified | Unverified |
| `linux/arm64` | Yes (ELF) | QEMU user mode | QEMU user mode | Unverified |
| `linux/arm64-shared-object` | No (out of memory at 1 GiB) | unverified | unverified | Unverified |
| `linux` | Yes (ELF) | Linux kernel | Linux kernel | Yes (hello) |
| `operating-systems/dragonfly` | Yes (ELF) | unverified | unverified | Unverified |
| `operating-systems/freebsd` | Yes (ELF) | unverified | unverified | Unverified |
| `operating-systems/haiku` | Yes (ELF) | unverified | unverified | Unverified |
| `operating-systems/illumos` | Yes (ELF) | unverified | unverified | Unverified |
| `operating-systems/menuetos` | Yes (Menuet) | unverified | unverified | Unverified |
| `operating-systems/netbsd` | Yes (ELF) | unverified | unverified | Unverified |
| `operating-systems/openbsd` | Yes (ELF) | unverified | unverified | Unverified |
| `operating-systems/redox` | Yes (ELF) | unverified | unverified | Unverified |
| `operating-systems/serenityos` | Yes (ELF) | unverified | unverified | Unverified |
| `operating-systems/sovrenos` | Yes (ELF) | unverified | unverified | Unverified |
| `webassembly/browser` | No (unexpected other) | unverified | unverified | Unverified |
| `webassembly/component-model` | No (unexpected other) | unverified | unverified | Unverified |
| `webassembly/edge` | No (unexpected other) | unverified | unverified | Unverified |
| `webassembly/emscripten` | No (unexpected other) | unverified | unverified | Unverified |
| `webassembly/wasm32-single-instruction-multiple-data` | Yes (Wasm) | Node WebAssembly.Module | unverified | Unverified |
| `webassembly/wasm32-threads-atomics` | Yes (Wasm) | Node WebAssembly.Module | unverified | Unverified |
| `webassembly/wasm32-unknown-unknown` | Yes (Wasm) | Node WebAssembly.Module | unverified | Unverified |
| `webassembly/wasm64-memory64` | Yes (Wasm) | unverified | unverified | Unverified |
| `webassembly/webassembly-system-interface` | Yes (Wasm) | Node WebAssembly.Module | unverified | Unverified |
| `webassembly/webassembly-text` | Yes (WAT) | unverified | unverified | Unverified |
| `windows` | Yes (PE) | Windows loader | Windows kernel | Yes (hello) |
| `windows/store` | Yes (PE) | unverified | unverified | Unverified |

Raw [fleet evidence](tools/fast/evidence/rollout-2026-11-27.json),
[fast sweep](tools/fast/evidence/final-fast-2026-11-27.json), and
[Windows package probe](tools/fast/evidence/rollout-windows-native.json).

## ARM64 backend qualification update — November 27, 2026

The linux/arm64 row above remains **Native Verified: Unverified**. The current
compiler is `00a7e9b76d85339ad86afc6f20dc9d3ac30ba16e29fbc8106afdc2fc61031a7a`
(619,664 bytes). The
[ARM64 acceptance index](tools/fast/evidence/arm64-agent3-2026-11-27-summary.json)
records fresh shipped == gen1 == gen2 == gen3, conformance **58/58**, and
Goose **16/16** against independent C twins, all under qemu-aarch64 on an
x86-64 WSL2 host. All **18/18** registered ARM64 gates passed. Its ten
backend sections and five added optimizer proof sections (76 checks total)
cover register/spill allocation, consumed IR optimizations,
native FP/f32, NEON, SHA/AES/CRC dispatch, dense match and deep self tail
calls, including balanced automatic-arena tail calls. The added gates also
verify exact IEEE sign/payload results and unrolled checked-store ordering.
These results extend the
ARM64 emulation row and do not change other target rows or qualify native
ARM64 hardware/performance.

| ARM64 execution path | Observed status |
| --- | --- |
| Explicit ELF image | Executes correctly under QEMU user mode |
| Anonymous sealed run under QEMU | memfd/chmod/F_ADD_SEALS(0x0f) succeed; execveat(AT_EMPTY_PATH) returns ENOENT; cleanup executes |
| Real ARM64 hardware | Unavailable; not tested |
| Native ARM64 sealed-memory run / execveat | **Not tested — no real ARM64 hardware available** |
| Native Verified | **Unverified** |

The legacy ARM64 compiler is unchanged. The earlier 71-check fleet snapshot
remains historical; no new whole-fleet certification is implied.
