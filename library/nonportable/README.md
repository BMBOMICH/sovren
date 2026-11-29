# Retained nonportable and legacy sources

Generated from one matching source receipt. **CANDIDATE — release qualification incomplete.**
Source commit: `4aee8bfe396644d892cee7a6ba6fde29239638c8`.
Working tree at capture: modified candidate inputs.
Source/engine/package identity: `b558ce9347b5e06f182611daba9000e6f2cd757cb4216da68daad4151e35702f`.

494 recursive source pins, 230 root modules (204 standard-library roots and 26 provider integrations), and 18 retained facades are different populations.
Import qualification, materialized public task bodies and actual API execution are separate evidence scopes.
The master plan names 13 historical OS facades without supplying their individual names. The current 18-file set must not be relabeled as that historical set; named membership remains an explicit open reconciliation.

These retained sources are outside the standard-library root population. A reviewed classification is not a successful import or API execution.
The import column reports only the bounded control in the matching library-qualification receipt; it does not certify the source's complete behavior.

| Retained source | Working-tree bytes | Current import control | Classification |
| --- | ---: | --- | --- |
| `a64run.sov` | 1300 | Qualified | standalone emulator entry point; not an importable library |
| `bsd_cx86.sov` | 54 | Not qualified | retired compiler backend facade; not standard library |
| `carm.sov` | 127 | Not qualified | retired compiler backend facade; not standard library |
| `carm2.sov` | 54 | Not qualified | retired compiler backend facade; not standard library |
| `carm2_darwin.sov` | 617132 | Not qualified | retired compiler backend facade; not standard library |
| `ccore.sov` | 128 | Not qualified | retired compiler backend facade; not standard library |
| `cx86.sov` | 127 | Not qualified | retired compiler backend facade; not standard library |
| `darwin_cx86.sov` | 57 | Not qualified | retired compiler backend facade; not standard library |
| `discord.sov` | 5232 | Qualified | retained application integration, not standard library |
| `game.sov` | 6782 | Not qualified | unavailable winx11 platform provider |
| `menuet_cx86.sov` | 57 | Not qualified | retired compiler backend facade; not standard library |
| `mmio.sov` | 258 | Qualified | privileged per-OS raw-memory facade |
| `sovrenos_cx86.sov` | 59 | Not qualified | retired compiler backend facade; not standard library |
| `suite.sov` | 216272 | Not qualified | legacy standalone self-test program |
| `testrun.sov` | 10947 | Qualified | legacy self-test harness with runtime global initialization |
| `ui.sov` | 6918 | Not qualified | unavailable winx11 platform provider |
| `windows_cx86.sov` | 58 | Not qualified | retired compiler backend facade; not standard library |
| `x86run.sov` | 5516 | Qualified | standalone emulator entry point; not an importable library |

suite.sov retains the legacy self-test driver and embedded fixtures. Its <=64 KiB split remains open; classifying it does not waive that size requirement.
Historical bytes, failure reasons and the old 222-root claim are preserved under docs/archive/pre-2026-11-30-release-reconciliation/library/nonportable/README.md.

Receipt: [qualification.json](../../tools/fast/evidence/developer-tools-2026-11-30/qualification.json).
