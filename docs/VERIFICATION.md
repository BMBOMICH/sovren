# Verification receipts

Generated from one matching source receipt. **CANDIDATE — release qualification incomplete.**
Source commit: `905c979431a03fd62dd7c7309b657cc0d5f5fac6`.
Working tree at capture: modified candidate inputs.
Source/engine/package identity: `e0f0d4716a429bae99b5cfed5d238ec48f84ef9011cd467357a86f500363e330`.

| Gate | Passing controls | Current matching receipt |
| --- | --- | --- |
| arena-arm64-qemu | 1/1 | PASS |
| arena-x64 | 1/1 | PASS |
| debugger | 9/9 | PASS |
| developer-tools | 73/73 | PASS |
| developer-tools-windows | 73/73 | PASS |
| library-apis-arm64-qemu | 11/12 | OPEN / FAIL |
| library-apis-x64 | 12/12 | PASS |
| library-publication | 498/498 | PASS |
| library-roots | 248/248 | PASS |
| library-surface-x64 | 230/230 | PASS |
| lsp-modules | 24/24 | PASS |
| lsp-modules-windows | 24/24 | PASS |
| posix-installers | 19/19 | PASS |
| release-metadata | 33/33 | PASS |
| release-metadata-windows | 33/33 | PASS |
| tooling | 8/8 | PASS |
| upgrade-tls | 1/1 | PASS |

Each gate refers to fresh execution in its stated host and scope. A passing subset does not establish an integrated release.
Input mismatches, failed controls and missing evidence remain open; previous PASS flags are rechecked against current source and package bytes.

- arena-arm64-qemu: [tools/fast/evidence/developer-tools-2026-11-30/arena-arm64-qemu.json](../tools/fast/evidence/developer-tools-2026-11-30/arena-arm64-qemu.json); tested commit `905c979431a03fd62dd7c7309b657cc0d5f5fac6`; scope: x86-64 WSL/Linux; ARM64 only where an explicit QEMU runner is recorded.
- arena-x64: [tools/fast/evidence/developer-tools-2026-11-30/arena-x64.json](../tools/fast/evidence/developer-tools-2026-11-30/arena-x64.json); tested commit `905c979431a03fd62dd7c7309b657cc0d5f5fac6`; scope: x86-64 WSL/Linux; ARM64 only where an explicit QEMU runner is recorded.
- debugger: [tools/fast/evidence/developer-tools-2026-11-30/debugger.json](../tools/fast/evidence/developer-tools-2026-11-30/debugger.json); tested commit `905c979431a03fd62dd7c7309b657cc0d5f5fac6`; scope: ELF64 x64 with actual GDB; PE/Mach-O/Wasm debug formats remain separately unqualified.
- developer-tools: [tools/fast/evidence/developer-tools-2026-11-30/developer-tools.json](../tools/fast/evidence/developer-tools-2026-11-30/developer-tools.json); tested commit `905c979431a03fd62dd7c7309b657cc0d5f5fac6`; scope: native host CLI and stdio protocol; mocked host routing is labeled separately; no performance claim.
- developer-tools-windows: [tools/fast/evidence/developer-tools-2026-11-30/developer-tools-windows.json](../tools/fast/evidence/developer-tools-2026-11-30/developer-tools-windows.json); tested commit `905c979431a03fd62dd7c7309b657cc0d5f5fac6`; scope: native host CLI and stdio protocol; mocked host routing is labeled separately; no performance claim.
- library-apis-arm64-qemu: [tools/fast/evidence/developer-tools-2026-11-30/library-apis-arm64-qemu.json](../tools/fast/evidence/developer-tools-2026-11-30/library-apis-arm64-qemu.json); tested commit `905c979431a03fd62dd7c7309b657cc0d5f5fac6`; scope: explicit API fixtures, 198 independent libm fma comparisons; ARM64 is QEMU only.
- library-apis-x64: [tools/fast/evidence/developer-tools-2026-11-30/library-apis-x64.json](../tools/fast/evidence/developer-tools-2026-11-30/library-apis-x64.json); tested commit `905c979431a03fd62dd7c7309b657cc0d5f5fac6`; scope: explicit API fixtures, 198 independent libm fma comparisons; ARM64 is QEMU only.
- library-publication: [tools/fast/evidence/developer-tools-2026-11-30/library-publication.json](../tools/fast/evidence/developer-tools-2026-11-30/library-publication.json); tested commit `f37658c75b3a2a1844a77890c44f81d8c4c59793`; scope: unauthenticated-public-library-publication.
- library-roots: [tools/fast/evidence/developer-tools-2026-11-30/library-roots.json](../tools/fast/evidence/developer-tools-2026-11-30/library-roots.json); tested commit `905c979431a03fd62dd7c7309b657cc0d5f5fac6`; scope: x86-64 WSL/Linux; ARM64 only where an explicit QEMU runner is recorded.
- library-surface-x64: [tools/fast/evidence/developer-tools-2026-11-30/library-surface-x64.json](../tools/fast/evidence/developer-tools-2026-11-30/library-surface-x64.json); tested commit `905c979431a03fd62dd7c7309b657cc0d5f5fac6`; scope: x86-64 WSL/Linux; ARM64 only where an explicit QEMU runner is recorded.
- lsp-modules: [tools/fast/evidence/developer-tools-2026-11-30/lsp-modules.json](../tools/fast/evidence/developer-tools-2026-11-30/lsp-modules.json); tested commit `905c979431a03fd62dd7c7309b657cc0d5f5fac6`; scope: actual stdio protocol; canonical module/index binding behavior independent of target code generation.
- lsp-modules-windows: [tools/fast/evidence/developer-tools-2026-11-30/lsp-modules-windows.json](../tools/fast/evidence/developer-tools-2026-11-30/lsp-modules-windows.json); tested commit `905c979431a03fd62dd7c7309b657cc0d5f5fac6`; scope: actual stdio protocol; canonical module/index binding behavior independent of target code generation.
- posix-installers: [tools/fast/evidence/developer-tools-2026-11-30/posix-installers.json](../tools/fast/evidence/developer-tools-2026-11-30/posix-installers.json); tested commit `905c979431a03fd62dd7c7309b657cc0d5f5fac6`; scope: Linux x64; Windows PowerShell syntax and native installation need a separate Windows probe.
- release-metadata: [tools/fast/evidence/developer-tools-2026-11-30/release-metadata.json](../tools/fast/evidence/developer-tools-2026-11-30/release-metadata.json); tested commit `905c979431a03fd62dd7c7309b657cc0d5f5fac6`; scope: snapshot bytes/provenance and report freshness/refusal controls; no release publication.
- release-metadata-windows: [tools/fast/evidence/developer-tools-2026-11-30/release-metadata-windows.json](../tools/fast/evidence/developer-tools-2026-11-30/release-metadata-windows.json); tested commit `905c979431a03fd62dd7c7309b657cc0d5f5fac6`; scope: snapshot bytes/provenance and report freshness/refusal controls; no release publication.
- tooling: [tools/fast/evidence/developer-tools-2026-11-30/tooling.json](../tools/fast/evidence/developer-tools-2026-11-30/tooling.json); tested commit `905c979431a03fd62dd7c7309b657cc0d5f5fac6`; scope: see raw receipt.
- upgrade-tls: [tools/fast/evidence/developer-tools-2026-11-30/upgrade-tls.json](../tools/fast/evidence/developer-tools-2026-11-30/upgrade-tls.json); tested commit `905c979431a03fd62dd7c7309b657cc0d5f5fac6`; scope: see raw receipt.

- D01/D02 integrated L05/L08 prerequisite qualification
- D03 PE/CodeView, Mach-O/dSYM, WebAssembly and foreign target debug formats
- D02 native supported-host fleet
- D04 historical 13-facade membership and API execution
- Q02 combined frozen full sweep
- Q03 public compiler release assets after acceptance
- Q04 final integrated receipt and target matrix

Receipt: [qualification.json](../tools/fast/evidence/developer-tools-2026-11-30/qualification.json).
