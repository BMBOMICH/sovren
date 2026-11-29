# Current master-plan evidence

Generated from one matching source receipt. **CANDIDATE — release qualification incomplete.**
Source commit: `4aee8bfe396644d892cee7a6ba6fde29239638c8`.
Working tree at capture: modified candidate inputs.
Source/engine/package identity: `b558ce9347b5e06f182611daba9000e6f2cd757cb4216da68daad4151e35702f`.

Target scores are goals, not measurements. PASS means only the exact controls and inputs in the named receipt.
A correct output does not certify a speed budget. No timing from QEMU or unrelated hardware closes a physical-hardware threshold.
The old R16/R18/Wasm/ARM tables and changed source/test/library populations remain historical, not current acceptance.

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

- D01/D02 integrated L05/L08 prerequisite qualification
- D03 optimized compiler producer and target debug formats
- D02 native supported-host fleet
- D04 historical 13-facade membership and API execution
- Q02 combined frozen full sweep
- Q03 public compiler release assets after acceptance
- Q04 final integrated receipt and target matrix

Receipt: [qualification.json](../tools/fast/evidence/developer-tools-2026-11-30/qualification.json).
