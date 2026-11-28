# Agent 8 verification — 2026-11-27

**39/39 expected containers; 0 failed builds; 0 format mismatches. 2 target OSes native verified; 10 Wasm profiles engine verified.**

Branch wt-8 is based on 43018ab. Every WSL compile/test is serialized with the shared lock; individual test processes have a 15 second deadline, 1 GiB address-space ceiling and disabled core dumps. Lock timeouts are retried. Windows processes have 15 second deadlines; POSIX RLIMIT_AS does not apply there. One shipping mode, canonical syntax, zero QNX and no persisted translation caches.

## Implemented and verified

- DWARF v4 task-entry source locations and .symtab on Linux x64: actual GDB source breakpoint, line lookup and execution. Statement/local-variable locations are outside this emitted debug information; no locations are invented.
- Stateless fmt, incremental UTF-16 stdio LSP with fresh compiler semantic diagnostics, symbols/definitions, project new/init/discovery and CLI checks. Unsaved overlays are removed after diagnostics. Full tooling gates passed.
- SHA-pinned HTTPS upgrade, safe ZIP extraction, deterministic release packages, certificate/tamper/traversal/downgrade refusal and SOVREN_NO_UPDATE=1 before update I/O. Actual loopback TLS install/run passed. Production publication requires a release remote.
- Complete Linux compiler: **95,312 B** including the in-memory decoder. The unchanged raw self-hosted ELF is 626,017 B. Three raw and three complete generations reproduce exactly. The decoder uses anonymous RW/NX storage and final R/RW/RX mappings, with no executable temporary file, extra exec, memfd or runtime disk cache. The on-disk <=100,000 B goal is met.
- Hardened Linux ELF: empty 1,285 B, hello 1,300 B, mutable fixture 4,584 B; W^X, PIE and NX stack pass. The envelope increases hello compilation from 2.48 ms raw to 9.78 ms complete in seven fresh samples each; this size/speed tradeoff is retained explicitly.
- Direct PE32+ writer and native Windows compiler: **2,048 B hello**, DllCharacteristics 0x160, separate RW/RX sections, PIC imports and relocations. Native Windows hello, UTF-8 argv conversion (spaces/quotes/backslash/Unicode), SystemFunction036 entropy and file operations passed. The native compiler self-built twice byte-identically; cross/native emitted fixtures match exactly. The pinned Windows installation also verifies both launchers, Unicode/empty argv, fmt, semantic LSP, doctor, opt-out and tamper refusal.
- Direct Mach-O writers for all 12 Apple profiles: correct CPU/subtype/platform, arm64_32 ILP32 header, PAGEZERO, RX TEXT, optional RW DATA, R LINKEDIT, PIE/NX/no executable heap, LC_MAIN and ad-hoc SHA-256 CS_RUNTIME signatures. ARM empty material text ends at 672 B; signed/page-aligned file is 16,628 B. Independent page-hash and Linux differential instruction-harness checks passed. Apple loader execution remains unverified.
- Direct native .sov Wasm binary writer replaces the shipping Python/C wrapper, including the default wasm32 entry. The general path statically lowers the maintained frontend's in-memory x86 representation; a conservative semantic-IR root path emits **56 B empty modules**. This is not a claim that all lowering comes directly from semantic IR.
- All ten Wasm profiles validate: generic, WASI, raw browser/edge/emscripten, SIMD, threads/atomics, real memory64, WAT round trips and component-model. 63 exact-image fresh Node/Wasmtime processes and six Chrome raw-module fixtures passed. Four simultaneous workers performed 4,000 atomic adds with no lost updates. Typed writer and SSE2 source regeneration match the retained .sov sources.
- ARM executable/shared-object emission and glibc dlopen under QEMU passed. Android/Bionic qualification remains external. Nine maintained foreign ELF drivers include explicit syscall/ABI bridges and a SysV argument-preservation harness. The historical foreign-kernel crashes and SovrenOS silent exit require their actual kernels.

## Measured limits and external qualification

The requested Wasm ~3–5 ms target is workload/profile dependent: fresh hello medians span 3.074–5.173 ms. The per-profile evidence retains all samples, including outliers and misses. No all-workload timing guarantee is claimed. The native Windows compiler itself is 663,040 B; the <=100 KB complete-compiler result is Linux x64 only.

VERIFICATION.md records the remaining native Apple/device-signing, Android/Bionic, real ARM, foreign kernel/loader and production distribution requirements. Structural emission does not certify those environments. A hello census also does not certify every library or target-specific security policy.

## Fresh 39-target capability matrix

Can Emit means the expected raw container for the exact fixture. Native Verified means the emitted target machine code ran on that target kernel. QEMU instruction execution and WebAssembly engines are identified explicitly.

| Target | Can Emit | Bytes | Can Load | Can Execute | Native Verified |
|---|---|---:|---|---|---|
| android | yes | 5596 | unverified | unverified | no |
| android/shared-object | yes | 9692 | unverified | unverified | no |
| apple/arm64_32 | yes | 16628 | unverified | unverified | no |
| apple/arm64e | yes | 16628 | unverified | unverified | no |
| apple/ios | yes | 16628 | unverified | unverified | no |
| apple/ios-simulator | yes | 16628 | unverified | unverified | no |
| apple/macos | yes | 8372 | unverified | unverified | no |
| apple/macos-arm64 | yes | 16628 | unverified | unverified | no |
| apple/tvos | yes | 16628 | unverified | unverified | no |
| apple/tvos-simulator | yes | 16628 | unverified | unverified | no |
| apple/visionos | yes | 16628 | unverified | unverified | no |
| apple/visionos-simulator | yes | 16628 | unverified | unverified | no |
| apple/watchos | yes | 16628 | unverified | unverified | no |
| apple/watchos-simulator | yes | 16628 | unverified | unverified | no |
| linux/arm64 | yes | 5596 | QEMU user mode | QEMU user mode | no |
| linux/arm64-shared-object | yes | 9692 | glibc dlopen under QEMU | QEMU: prints 42; sovren_main returns 0 | no |
| linux | yes | 1300 | Linux kernel | Linux kernel | yes |
| operating-systems/dragonfly | yes | 4946 | unverified | unverified | no |
| operating-systems/freebsd | yes | 5073 | unverified | unverified | no |
| operating-systems/haiku | yes | 2309 | unverified | unverified | no |
| operating-systems/illumos | yes | 1881 | unverified | unverified | no |
| operating-systems/menuetos | yes | 4600 | unverified | unverified | no |
| operating-systems/netbsd | yes | 4978 | unverified | unverified | no |
| operating-systems/openbsd | yes | 2028 | unverified | unverified | no |
| operating-systems/redox | yes | 2555 | unverified | unverified | no |
| operating-systems/serenityos | yes | 3700 | unverified | unverified | no |
| operating-systems/sovrenos | yes | 1329 | unverified | unverified | no |
| webassembly/browser | yes | 11638 | Chrome: raw Wasm module | Chrome and Node: prints 42 | no |
| webassembly/component-model | yes | 61376 | Wasmtime 50.0.1 | Wasmtime 50.0.1: prints 42 | no |
| webassembly/edge | yes | 11638 | Node v24.21.0 | Node v24.21.0: prints 42 | no |
| webassembly/emscripten | yes | 11638 | Node v24.21.0 | Node v24.21.0: prints 42 | no |
| webassembly/wasm32-single-instruction-multiple-data | yes | 11638 | Node v24.21.0 | Node v24.21.0: prints 42 | no |
| webassembly/wasm32-threads-atomics | yes | 17567 | Node v24.21.0 | Node v24.21.0: prints 42 | no |
| webassembly/wasm32-unknown-unknown | yes | 11638 | Node v24.21.0 | Node v24.21.0: prints 42 | no |
| webassembly/wasm64-memory64 | yes | 11861 | Node v24.21.0 | Node v24.21.0: prints 42 | no |
| webassembly/webassembly-system-interface | yes | 15883 | Node v24.21.0 | Node v24.21.0: prints 42 | no |
| webassembly/webassembly-text | yes | 55835 | Node v24.21.0 after WAT conversion | Node v24.21.0: prints 42 | no |
| windows | yes | 2048 | Windows loader | Windows kernel: prints 42 | yes |
| windows/store | yes | 20480 | unverified | unverified | no |

Machine-readable evidence: tools/fast/evidence/agent8-fleet-2026-11-27.json. Every row retains exact driver/image hashes and its original Linux-host probe result.

## Reproduction

Run each command inside flock -E 75 -w 300 /tmp/sovren_wsl.lock bash -lc with ulimit -v 1048576, ulimit -c 0 and PYTHONDONTWRITEBYTECODE=1. Retry lock exit 75. Bound every individual compile/test with timeout -k 2s 15s. Do not run the master quick mode.

- bootstrap.sh: exact raw and complete Linux fixed points; ARM fixed point under QEMU.
- tools/fast/agent8_backend_gate.py: core, arm, shared, pe, bridge-abi and per-OS foreign sections.
- tools/fast/agent8_macho_gate.py: independent per-profile structure/signature and instruction checks.
- tools/fast/agent8_wasm_direct_gate.py and agent8_wasm_regeneration.py: direct writer, oracle, validators and source regeneration.
- tools/fast/agent8_tooling_gate.py --section all: fmt/LSP/project/GDB/update and loopback TLS.
- tools/fast/rollout_probe.py: fresh per-target census; agent8_report.py joins matching evidence.
- tools/fast/agent8_final_audit.py: pins, executable modes, protected artifacts, source and evidence links.

Configure editor stdio clients with sovren lsp. Use sovren fmt --check PATH, sovren new PATH and sovren build -g SOURCE -o IMAGE, then gdb IMAGE. For publication, package_release.py emits the deterministic ZIP and hash. The operator supplies SOVREN_UPDATE_URL/SOVREN_UPDATE_SHA256 or upgrade --url/--sha256.

## Preservation and cleanup

Protected compiler.old-cport and legacy linux/arm64/compiler are unchanged. The new native Windows compiler is authorized and backed by native fixed-point receipts. Historical registry full-language certifications are not certifications for these new artifacts.

Automatic approval review rejected deletion of both temporary Chrome profiles with 'blocked by policy'. They remain outside Git in the Windows chat's work/chrome-agent8-profile and work/browser-current/profile directories. No alternate deletion mechanism was attempted.
