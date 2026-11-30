# Current master-plan evidence

Generated from one matching source receipt. **CANDIDATE — release qualification incomplete.**
Source commit: `905c979431a03fd62dd7c7309b657cc0d5f5fac6`.
Working tree at capture: modified candidate inputs.
Source/engine/package identity: `e0f0d4716a429bae99b5cfed5d238ec48f84ef9011cd467357a86f500363e330`.

Target scores are goals, not measurements. PASS means only the exact controls and inputs in the named receipt.
A correct output does not certify a speed budget. No timing from QEMU or unrelated hardware closes a physical-hardware threshold.
The old R16/R18/Wasm/ARM tables and changed source/test/library populations remain historical, not current acceptance.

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

- D01/D02 integrated L05/L08 prerequisite qualification
- D03 PE/CodeView, Mach-O/dSYM, WebAssembly and foreign target debug formats
- D02 native supported-host fleet
- D04 historical 13-facade membership and API execution
- Q02 combined frozen full sweep
- Q03 public compiler release assets after acceptance
- Q04 final integrated receipt and target matrix

Receipt: [qualification.json](../tools/fast/evidence/developer-tools-2026-11-30/qualification.json).
