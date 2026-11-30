# Current verification scope

Generated from one matching source receipt. **CANDIDATE — release qualification incomplete.**
Source commit: `c9155c06659c9bc253ef3cd52da0d0074a63659d`.
Working tree at capture: modified candidate inputs.
Source/engine/package identity: `a4528eab79250a886d5093294fbba80d0eefaf78ad002031e494d2acac6add31`.

| Gate | Passing controls | Current matching receipt |
| --- | --- | --- |
| debugger | 9/9 | PASS |
| developer-tools | 73/73 | PASS |
| library-publication | 494/494 | PASS |
| lsp-modules | 24/24 | PASS |
| release-metadata | 28/28 | PASS |
| upgrade-tls | 1/1 | PASS |

## Compiler footprint

| Profile | Loader bytes | Native backend bytes | Loader + backend bytes | Pinned installed payload bytes |
| --- | ---: | ---: | ---: | ---: |
| linux-x64 | 87434 | 1565460 | 1652894 | 52890821 |
| linux-arm64 | 99216 | 942236 | 1041452 | 4901913 |
| windows-x64 | 76288 | 1266688 | 1342976 | 5352509 |

The loader is not the complete compiler: frontend, optimizer and emitter reside in executable backend packs.
The complete-compiler <=100 KB obligation remains open; a small loader cannot satisfy it.
All 41 packs total 49593870 bytes.
Installed payload totals include pinned libraries and profile inputs; archive metadata, documentation and launchers add bytes.

## Open acceptance

- D01/D02 integrated L05/L08 prerequisite qualification
- D03 PE/CodeView, Mach-O/dSYM, WebAssembly and foreign target debug formats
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
