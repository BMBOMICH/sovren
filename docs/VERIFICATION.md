# Verification receipts

Generated from one matching source receipt. **CANDIDATE — release qualification incomplete.**
Source commit: `1f6f148f8df71660495074a4da37bac74ae9ffbb`.
Working tree at capture: modified candidate inputs.
Source/engine/package identity: `a5d1004a4911d6ef7009fa38e2f9f1ddc1916d350d6260ec60b37f36c100d7c1`.

| Gate | Passing controls | Current matching receipt |
| --- | --- | --- |
| debugger | 9/9 | PASS |
| developer-tools | 73/73 | PASS |
| library-publication | 494/494 | PASS |
| lsp-modules | 24/24 | PASS |
| release-metadata | 28/28 | PASS |
| upgrade-tls | 1/1 | PASS |

Each gate refers to fresh execution in its stated host and scope. A passing subset does not establish an integrated release.
Input mismatches, failed controls and missing evidence remain open; previous PASS flags are rechecked against current source and package bytes.

- debugger: [tools/fast/evidence/developer-tools-2026-11-30/debugger.json](../tools/fast/evidence/developer-tools-2026-11-30/debugger.json); tested commit `345af3952b3b65d67d74744d51d71a3cf22f497b`; scope: ELF64 x64 with actual GDB; PE/Mach-O/Wasm debug formats remain separately unqualified.
- developer-tools: [tools/fast/evidence/developer-tools-2026-11-30/developer-tools.json](../tools/fast/evidence/developer-tools-2026-11-30/developer-tools.json); tested commit `856353a7c0007aa7d193fe0d152f2b461fb433ee`; scope: native host CLI and stdio protocol; mocked host routing is labeled separately; no performance claim.
- library-publication: [tools/fast/evidence/developer-tools-2026-11-30/library-publication.json](../tools/fast/evidence/developer-tools-2026-11-30/library-publication.json); tested commit `4aee8bfe396644d892cee7a6ba6fde29239638c8`; scope: unauthenticated-public-library-publication.
- lsp-modules: [tools/fast/evidence/developer-tools-2026-11-30/lsp-modules.json](../tools/fast/evidence/developer-tools-2026-11-30/lsp-modules.json); tested commit `856353a7c0007aa7d193fe0d152f2b461fb433ee`; scope: actual stdio protocol; canonical module/index binding behavior independent of target code generation.
- release-metadata: [tools/fast/evidence/developer-tools-2026-11-30/release-metadata.json](../tools/fast/evidence/developer-tools-2026-11-30/release-metadata.json); tested commit `856353a7c0007aa7d193fe0d152f2b461fb433ee`; scope: snapshot bytes/provenance and report freshness/refusal controls; no release publication.
- upgrade-tls: [tools/fast/evidence/developer-tools-2026-11-30/upgrade-tls.json](../tools/fast/evidence/developer-tools-2026-11-30/upgrade-tls.json); tested commit `856353a7c0007aa7d193fe0d152f2b461fb433ee`; scope: see raw receipt.

- D01/D02 integrated L05/L08 prerequisite qualification
- D03 optimized compiler producer and target debug formats
- D02 native supported-host fleet
- D04 historical 13-facade membership and API execution
- Q02 combined frozen full sweep
- Q03 public compiler release assets after acceptance
- Q04 final integrated receipt and target matrix

Receipt: [qualification.json](../tools/fast/evidence/developer-tools-2026-11-30/qualification.json).
