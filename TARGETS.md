# Retained compiler targets

All 39 registered compilers support the documented Sovren language and pass 233 checks each, reproducible builds, and four-image self fixed points. Linux-hosted cross drivers are installed under `compilers/`. Both Windows variants also have native `compiler.exe` companions.

| Target | Language checks | Self images | Execution boundary |
|---|---:|---:|---|
| android | 233/233 | 4 identical | QEMU AArch64 Linux services |
| android/shared-object | 233/233 | 4 identical | QEMU AArch64 dynamic shared-object loader |
| apple/arm64_32 | 233/233 | 4 identical | QEMU AArch64 with modeled Darwin ABI |
| apple/arm64e | 233/233 | 4 identical | QEMU AArch64 with modeled Darwin ABI |
| apple/ios | 233/233 | 4 identical | QEMU AArch64 with modeled Darwin ABI |
| apple/ios-simulator | 233/233 | 4 identical | QEMU AArch64 with modeled Darwin ABI |
| apple/macos | 233/233 | 4 identical | Sovren x86 interpreter with modeled Darwin ABI |
| apple/macos-arm64 | 233/233 | 4 identical | QEMU AArch64 with modeled Darwin ABI |
| apple/tvos | 233/233 | 4 identical | QEMU AArch64 with modeled Darwin ABI |
| apple/tvos-simulator | 233/233 | 4 identical | QEMU AArch64 with modeled Darwin ABI |
| apple/visionos | 233/233 | 4 identical | QEMU AArch64 with modeled Darwin ABI |
| apple/visionos-simulator | 233/233 | 4 identical | QEMU AArch64 with modeled Darwin ABI |
| apple/watchos | 233/233 | 4 identical | QEMU AArch64 with modeled Darwin ABI |
| apple/watchos-simulator | 233/233 | 4 identical | QEMU AArch64 with modeled Darwin ABI |
| linux/arm64 | 233/233 | 4 identical | QEMU AArch64 Linux services |
| linux/arm64-shared-object | 233/233 | 4 identical | QEMU AArch64 dynamic shared-object loader |
| linux | 233/233 | 4 identical | native Linux x86-64 |
| operating-systems/dragonfly | 233/233 | 4 identical | Unicorn x86-64 with modeled dragonfly kernel ABI |
| operating-systems/freebsd | 233/233 | 4 identical | Unicorn x86-64 with modeled freebsd kernel ABI |
| operating-systems/haiku | 233/233 | 4 identical | Unicorn x86-64 with modeled haiku kernel ABI |
| operating-systems/illumos | 233/233 | 4 identical | Unicorn x86-64 with modeled illumos kernel ABI |
| operating-systems/menuetos | 233/233 | 4 identical | Unicorn x86-64 with Menuet ABI; OS termination has no status argument |
| operating-systems/netbsd | 233/233 | 4 identical | Unicorn x86-64 with modeled netbsd kernel ABI |
| operating-systems/openbsd | 233/233 | 4 identical | Unicorn x86-64 with modeled openbsd kernel ABI |
| operating-systems/redox | 233/233 | 4 identical | Unicorn x86-64 with modeled redox kernel ABI |
| operating-systems/serenityos | 233/233 | 4 identical | Unicorn x86-64 with modeled serenityos kernel ABI |
| operating-systems/sovrenos | 233/233 | 4 identical | QEMU CPU/MMU, shipping SovrenOS kernel and native INT 0x80 services |
| webassembly/browser | 233/233 | 4 identical | Actual emitted HTML module with browser DOM/files modeled in Node |
| webassembly/component-model | 233/233 | 4 identical | Wasmtime Component Model with WASI 0.2 |
| webassembly/edge | 233/233 | 4 identical | Actual emitted edge wrapper in Node |
| webassembly/emscripten | 233/233 | 4 identical | Actual emitted Emscripten wrapper in Node |
| webassembly/wasm32-single-instruction-multiple-data | 233/233 | 4 identical | Wasmtime SIMD module with modeled Linux services |
| webassembly/wasm32-threads-atomics | 233/233 | 4 identical | Node WebAssembly and cooperative JavaScript thread services |
| webassembly/wasm32-unknown-unknown | 233/233 | 4 identical | Wasmtime with modeled Linux services |
| webassembly/wasm64-memory64 | 233/233 | 4 identical | Wasmtime memory64 module with modeled Linux services |
| webassembly/webassembly-system-interface | 233/233 | 4 identical | Wasmtime with standard WASI |
| webassembly/webassembly-text | 233/233 | 4 identical | Wasmtime after parsing emitted WAT |
| windows | 233/233 | 4 identical | native Windows x86-64 through WSL interoperability |
| windows/store | 233/233 | 4 identical | native Windows x86-64 through WSL interoperability |

Actual platform/device certification is separate from the repository evidence. Translation speed work remains paused.
