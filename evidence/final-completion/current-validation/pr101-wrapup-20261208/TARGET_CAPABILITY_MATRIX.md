# PR #101 target capability matrix

Candidate: e4c6d7ee5bd15a2e70f328ecd9563de265fb62e5. All 39 fleet entries emitted hello. Remote fixtures have separate scopes; JSON retains exact compiler/image hashes.

| Target | Source rebuild | Format validation | Candidate local execution | Remote scope |
| --- | --- | --- | --- | --- |
| android | PROMOTED | ELF PIE, machine=183, entry=0x2000, loads=3 | emulated: PASS | QEMU/Linux sysroot only |
| android/shared-object | PROMOTED | ELF ET_DYN shared object, machine=183, loads=3 | unsupported: UNVERIFIED | UNVERIFIED |
| apple/arm64_32 | PROMOTED | Mach-O cputype=0x200000c, filetype=2, commands=12 | unsupported: UNVERIFIED | UNVERIFIED |
| apple/arm64e | PROMOTED | Mach-O cputype=0x100000c, filetype=2, commands=12 | unsupported: UNVERIFIED | UNVERIFIED |
| apple/ios | PROMOTED | Mach-O cputype=0x100000c, filetype=2, commands=12 | unsupported: UNVERIFIED | UNVERIFIED |
| apple/ios-simulator | PROMOTED | Mach-O cputype=0x100000c, filetype=2, commands=12 | unsupported: UNVERIFIED | UNVERIFIED |
| apple/macos | PROMOTED | Mach-O cputype=0x1000007, filetype=2, commands=12 | unsupported: UNVERIFIED | macos-x64: PASS; macOS language 137/137; exact macOS hello |
| apple/macos-arm64 | PROMOTED | Mach-O cputype=0x100000c, filetype=2, commands=12 | unsupported: UNVERIFIED | macOS language 137/137; exact macOS hello |
| apple/tvos | PROMOTED | Mach-O cputype=0x100000c, filetype=2, commands=12 | unsupported: UNVERIFIED | UNVERIFIED |
| apple/tvos-simulator | PROMOTED | Mach-O cputype=0x100000c, filetype=2, commands=12 | unsupported: UNVERIFIED | UNVERIFIED |
| apple/visionos | PROMOTED | Mach-O cputype=0x100000c, filetype=2, commands=12 | unsupported: UNVERIFIED | UNVERIFIED |
| apple/visionos-simulator | PROMOTED | Mach-O cputype=0x100000c, filetype=2, commands=12 | unsupported: UNVERIFIED | UNVERIFIED |
| apple/watchos | PROMOTED | Mach-O cputype=0x100000c, filetype=2, commands=12 | unsupported: UNVERIFIED | UNVERIFIED |
| apple/watchos-simulator | PROMOTED | Mach-O cputype=0x100000c, filetype=2, commands=12 | unsupported: UNVERIFIED | UNVERIFIED |
| linux/arm64 | PROMOTED | ELF PIE, machine=183, entry=0x2000, loads=3 | emulated: PASS | linux-arm64: PASS |
| linux/arm64-shared-object | PROMOTED | ELF ET_DYN shared object, machine=183, loads=3 | unsupported: UNVERIFIED | UNVERIFIED |
| linux | PROMOTED | ELF PIE, machine=62, entry=0x280, loads=2 | native: PASS | linux-x64: PASS |
| operating-systems/dragonfly | PROMOTED | ELF PIE, machine=62, entry=0x280, loads=2 | emulated: PASS | UNVERIFIED |
| operating-systems/freebsd | PROMOTED | ELF PIE, machine=62, entry=0x280, loads=2 | emulated: PASS | freebsd-x64: PASS |
| operating-systems/haiku | PROMOTED | ELF PIE, machine=62, entry=0x1000, loads=2 | emulated: PASS | UNVERIFIED |
| operating-systems/illumos | PROMOTED | ELF PIE, machine=62, entry=0x280, loads=2 | unsupported: UNVERIFIED | UNVERIFIED |
| operating-systems/menuetos | BLOCKED | MENUET64 header, 4600 bytes | emulated: PASS | UNVERIFIED |
| operating-systems/netbsd | PROMOTED | ELF PIE, machine=62, entry=0x280, loads=2 | emulated: PASS | netbsd-x64: PASS |
| operating-systems/openbsd | PROMOTED | ELF PIE, machine=62, entry=0x1000, loads=2 | unsupported: UNVERIFIED | openbsd-x64: PASS |
| operating-systems/redox | PROMOTED | ELF ET_2, machine=62, entry=0x400280, loads=2 | unsupported: UNVERIFIED | UNVERIFIED |
| operating-systems/serenityos | PROMOTED | ELF PIE, machine=62, entry=0x1000, loads=2 | emulated: PASS | UNVERIFIED |
| operating-systems/sovrenos | PROMOTED | SXE header, 8216 bytes | unsupported: UNVERIFIED | UNVERIFIED |
| webassembly/browser | PROMOTED | Wasm core module parses | unsupported: UNVERIFIED | Wasm engine 137/137; no native kernel claim |
| webassembly/component-model | PROMOTED | Wasm component magic/version | host-engine: PASS | Wasm engine 137/137; no native kernel claim |
| webassembly/edge | PROMOTED | Wasm core module parses | unsupported: UNVERIFIED | Wasm engine 137/137; no native kernel claim |
| webassembly/emscripten | PROMOTED | Wasm core module parses | unsupported: UNVERIFIED | Wasm engine 137/137; no native kernel claim |
| webassembly/wasm32-single-instruction-multiple-data | PROMOTED | Wasm core module parses | unsupported: UNVERIFIED | Wasm engine 137/137; no native kernel claim |
| webassembly/wasm32-threads-atomics | PROMOTED | Wasm core module parses | unsupported: UNVERIFIED | Wasm engine 137/137; no native kernel claim |
| webassembly/wasm32-unknown-unknown | PROMOTED | Wasm core module parses | unsupported: UNVERIFIED | Wasm engine 137/137; no native kernel claim |
| webassembly/wasm64-memory64 | PROMOTED | Wasm core module parses | unsupported: UNVERIFIED | Wasm engine 137/137; no native kernel claim |
| webassembly/webassembly-system-interface | PROMOTED | Wasm core module parses | host-engine: PASS | Wasm engine 137/137; no native kernel claim |
| webassembly/webassembly-text | PROMOTED | WAT textual module, 365 chars | unsupported: UNVERIFIED | Wasm engine 137/137; no native kernel claim |
| windows | PROMOTED | PE machine=0x8664, entry=0x2000, sections=2 | WSL PowerShell interop: PASS | windows-arm64 (x64 OS emulation): PASS; windows-x64: PASS |
| windows/store | BLOCKED | PE machine=0x8664, entry=0x1000, sections=3 | WSL PowerShell interop: PASS | UNVERIFIED |
