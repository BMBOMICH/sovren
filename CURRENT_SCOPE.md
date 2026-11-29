# Current verification scope

Generated from one matching source receipt. **CANDIDATE — release qualification incomplete.**
Source commit: `4aee8bfe396644d892cee7a6ba6fde29239638c8`.
Working tree at capture: modified candidate inputs.
Source/engine/package identity: `b558ce9347b5e06f182611daba9000e6f2cd757cb4216da68daad4151e35702f`.

| Gate | Passing controls | Current matching receipt |
| --- | --- | --- |
| arena-arm64-qemu | 1/1 | PASS |
| arena-x64 | 1/1 | PASS |
| debugger | 8/9 | OPEN / FAIL |
| developer-tools-linux | 73/73 | PASS |
| developer-tools-windows | 73/73 | PASS |
| library-apis-arm64-qemu | 7/7 | PASS |
| library-apis-x64 | 7/7 | PASS |
| library-publication | 494/494 | PASS |
| library-roots | 248/248 | PASS |
| library-surface-x64 | 230/230 | PASS |
| lsp-modules-linux | 24/24 | PASS |
| lsp-modules-windows | 24/24 | PASS |
| native-windows | 6/6 | PASS |
| posix-installers | 19/19 | PASS |
| release-metadata | 28/28 | PASS |
| tls | 1/1 | PASS |
| tooling | 8/8 | PASS |

## Compiler footprint

| Profile | Loader bytes | Native backend bytes | Loader + backend bytes | Pinned installed payload bytes |
| --- | ---: | ---: | ---: | ---: |
| linux-x64 | 87434 | 1388916 | 1476350 | 52709877 |
| linux-arm64 | 99216 | 942236 | 1041452 | 4897513 |
| windows-x64 | 76288 | 1266688 | 1342976 | 5348109 |

The loader is not the complete compiler: frontend, optimizer and emitter reside in executable backend packs.
The complete-compiler <=100 KB obligation remains open; a small loader cannot satisfy it.
All 41 packs total 49417326 bytes.
Installed payload totals include pinned libraries and profile inputs; archive metadata, documentation and launchers add bytes.

## Open acceptance

- D01/D02 integrated L05/L08 prerequisite qualification
- D03 optimized compiler producer and target debug formats
- D02 native supported-host fleet
- D04 historical 13-facade membership and API execution
- Q02 combined frozen full sweep
- Q03 public compiler release assets after acceptance
- Q04 final integrated receipt and target matrix

Native Windows/POSIX installation fixtures, protocol sessions and loopback TLS checks have their own bounded receipts.
They do not establish public compiler-release installation, a full cold sweep, native foreign kernels or physical hardware performance.
Historical scores, R18 results, old ARM images and Wasm timings retain their original source/output identities.
No result is promoted across changed engine hashes or from emulation to native execution.

Receipt: [qualification.json](tools/fast/evidence/developer-tools-2026-11-30/qualification.json).
