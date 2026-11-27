# Agent 8 status - 2026-11-27

**Partial implementation: 25/39 expected containers; 11 failed builds; 3 format mismatches. The requested 39/39 is not achieved.**

Branch wt-8 is based on 43018ab. All compile/test activity uses the shared WSL flock; tests use a 15 second deadline, 1 GiB address-space limit and disabled core dumps. Windows native runs use a 15 second process deadline; POSIX RLIMIT_AS does not apply there. No QNX, alternate tiny mode, syntax additions, or persisted build caches were introduced.

## Delivered and measured

- Linux x64 DWARF v4 task-entry source locations and .symtab: real GDB breakpoint, line lookup and execution. Statement stepping and local-variable locations remain open; no invented optimized locations.
- Stateless formatter, UTF-16 incremental stdio LSP, project new/init/discovery, CLI checks and no-overwrite behavior. The LSP provides lexical syntax diagnostics and navigation, not full compiler semantic diagnostics.
- Pinned HTTPS upgrade distribution with safe ZIP extraction, hash validation, deterministic release ZIPs and SOVREN_NO_UPDATE=1 before update I/O. Mocked and real loopback TLS install/run passed, including certificate, tamper, traversal and downgrade refusal. No production endpoint or remote publication was supplied.
- Linux compiler fixed point: 626,017 B. Hardened ELF empty 1,285 B, hello 1,300 B, mutable fixture 4,584 B. W^X, PIE and NX stack checks pass; the <=100 KB compiler goal remains open.
- Direct Linux-hosted PE32+ cross writer: hello 2,048 B; DllCharacteristics 0x160; separate RW/RX; PIC imports, relocation directory and ADVAPI32!SystemFunction036 entropy. Fresh Windows hello/entropy runs are hash-linked. The native Windows compiler.exe is unchanged and still emits the historical 24,576 B hello. Windows argc/argv and full POSIX mapping semantics remain open; unsupported syscall services fail with ENOSYS.
- Rehosted ARM64 and proper shared-object writers: QEMU Linux hello prints 42; ARM glibc dlopen loads the exact fleet image and executes its exported sovren_main. Android/Bionic native execution is unverified.
- Nine foreign-OS drivers rebuilt against the maintained frontend and explicit syscall bridges. ELF/OSABI/W^X/PIE/NX checks and a Linux SysV argument-preservation harness pass. Target loaders, kernels and sandbox policies remain unverified; the historical foreign crashes are not declared solved.
- Retained Wasm audit: 11 core payloads pass wasm-validate, including actual atomic and SIMD-runtime instructions. Windows Node executes WASI, generic, shared-memory, atomic-add and SIMD-runtime fixtures; Chrome executes the existing browser bundle. A simd_eq intrinsic source probe is rejected. Component v13 header recognition is Can Emit only.

## Remaining requested work

- Direct .sov Wasm32 emitter, <=200 B empty output and 3-5 ms compile target are not implemented. The Python/C wrapper remains.
- Eleven Apple ARM drivers fail with rc 7/ENOMEM under the required 1 GiB cap. The retained x64 macOS writer emits a 1,021 B Mach-O but was not executed on Apple hardware. The new ~600 B hardened Mach-O writer and Apple hardening remain open.
- Browser, edge and emscripten drivers still put HTML/JavaScript bundles in a requested .wasm output. Browser execution of its HTML bundle does not repair that output-format mismatch. The old component mismatch was a detector error; the v13 component container is now recognized, without a component-aware validation claim.
- No native verification for Android, Apple, BSD or the other foreign kernels. No claim of complete language or security conformance follows from this hello census.

## Fresh 39-target capability matrix

Can Emit means the expected raw container for the exact fleet fixture. Native Verified means target OS machine code actually ran on its kernel. QEMU and WebAssembly engine executions are named explicitly and are not foreign-kernel native verification.

| Target | Can Emit | Bytes | Can Load | Can Execute | Native Verified |
|---|---|---:|---|---|---|
| android | yes | 5596 | unverified | unverified | no |
| android/shared-object | yes | 9692 | unverified | unverified | no |
| apple/arm64_32 | fail | - | unverified | unverified | no |
| apple/arm64e | fail | - | unverified | unverified | no |
| apple/ios | fail | - | unverified | unverified | no |
| apple/ios-simulator | fail | - | unverified | unverified | no |
| apple/macos | yes | 1021 | unverified | unverified | no |
| apple/macos-arm64 | fail | - | unverified | unverified | no |
| apple/tvos | fail | - | unverified | unverified | no |
| apple/tvos-simulator | fail | - | unverified | unverified | no |
| apple/visionos | fail | - | unverified | unverified | no |
| apple/visionos-simulator | fail | - | unverified | unverified | no |
| apple/watchos | fail | - | unverified | unverified | no |
| apple/watchos-simulator | fail | - | unverified | unverified | no |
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
| webassembly/browser | wrong format | 26205 | Chrome HTML bundle | Chrome engine: prints 42; guest exits 0 | no |
| webassembly/component-model | yes | 55851 | unverified | unverified | no |
| webassembly/edge | wrong format | 25144 | unverified | unverified | no |
| webassembly/emscripten | wrong format | 24959 | unverified | unverified | no |
| webassembly/wasm32-single-instruction-multiple-data | yes | 6109 | Windows Node WebAssembly engine | Node engine: prints 42 | no |
| webassembly/wasm32-threads-atomics | yes | 9635 | Windows Node WebAssembly engine | Node engine: prints 42 | no |
| webassembly/wasm32-unknown-unknown | yes | 6109 | Windows Node WebAssembly engine | Node engine: prints 42 | no |
| webassembly/wasm64-memory64 | yes | 6261 | unverified | unverified | no |
| webassembly/webassembly-system-interface | yes | 10358 | Windows Node WebAssembly engine | Node engine: prints 42 | no |
| webassembly/webassembly-text | yes | 31943 | unverified | unverified | no |
| windows | yes | 2048 | Windows loader | Windows kernel: prints 42 | yes |
| windows/store | yes | 20480 | unverified | unverified | no |

The full machine-readable report retains each driver/image hash, original probe detail, and evidence link: [agent8-fleet-2026-11-27.json](tools/fast/evidence/agent8-fleet-2026-11-27.json).

## Reproduction

Run every WSL compile/test inside the required lock and resource limits, for example:

    flock -w 300 /tmp/sovren_wsl.lock bash -lc 'cd /root/wt_8 && ulimit -v 1048576 && ulimit -c 0 && export PYTHONDONTWRITEBYTECODE=1 && timeout -k 2s 15s python3 -B tools/fast/agent8_tooling_gate.py --section all --output /tmp/sov8-tooling.json'

Backend gates are split into bounded core, arm, shared, pe, bridge-abi, and per-OS foreign sections in tools/fast/agent8_backend_gate.py. The explicit generators are build_foreign.py, rehost_arm64.py, build_shared.py and build_windows_direct.py; the last can export its complete derived source with --source-output.

Use rollout_probe.py --target TARGET --output FILE once per registry target under the same guard; then agent8_report.py --census-dir DIRECTORY --output FILE --markdown AGENT8_STATUS.md. The report verifies every current driver hash and attaches execution proof only for matching images. agent8_wasm_audit.py requires an explicit installed --validator path and downloads nothing.

For distribution, run tools/release_pins.py --check, then tools/package_release.py --output RELEASE.zip. Publish the ZIP through the operator's HTTPS distribution service and pin its printed SHA-256 using SOVREN_UPDATE_URL and SOVREN_UPDATE_SHA256, or supply upgrade --url/--sha256. No production URL is guessed or automatically contacted.

For an editor, configure its stdio language client to run sovren lsp. Use sovren fmt --check PATH, sovren new PATH, and sovren build -g SOURCE -o IMAGE, then gdb IMAGE. Source debug currently supports Linux x64 only.

## Evidence and preservation

Evidence is under tools/fast/evidence/agent8-*-2026-11-27.json. The locked compiler.old-cport and legacy linux/arm64/compiler hashes are unchanged. Registry per-entry full-language certification records remain historical and do not certify the new artifacts. Driver/image hash links are checked in the final audit, which also records the current source hashes.

Automatic approval review rejected deletion of the temporary Chrome profile with the reason 'blocked by policy'. It remains outside Git in this chat's Windows work/chrome-agent8-profile directory; no alternate deletion method was attempted after rejection.
