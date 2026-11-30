# Retained nonportable and legacy sources

Generated from one matching source receipt. **CANDIDATE — release qualification incomplete.**
Source commit: `905c979431a03fd62dd7c7309b657cc0d5f5fac6`.
Working tree at capture: modified candidate inputs.
Source/engine/package identity: `e0f0d4716a429bae99b5cfed5d238ec48f84ef9011cd467357a86f500363e330`.

498 recursive source pins, 230 root modules (204 standard-library roots and 26 provider integrations), and 18 retained facades are different populations.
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
| `mmio.sov` | 270 | Qualified | privileged per-OS raw-memory facade |
| `sovrenos_cx86.sov` | 59 | Not qualified | retired compiler backend facade; not standard library |
| `suite.sov` | 165 | Qualified | legacy self-test checks split into source files within 64 KiB; complete archived behavior unqualified |
| `testrun.sov` | 11035 | Qualified | legacy self-test harness; lazy source-list initialization and selected APIs qualified separately |
| `ui.sov` | 6918 | Not qualified | unavailable winx11 platform provider |
| `windows_cx86.sov` | 58 | Not qualified | retired compiler backend facade; not standard library |
| `x86run.sov` | 5516 | Qualified | standalone emulator entry point; not an importable library |

suite.sov includes complete-task fragments within 64 KiB. Literal fixture extraction follows those includes; selected harness APIs and complete historical-suite execution are separate qualifications.
Historical bytes, failure reasons and the old 222-root claim are preserved under docs/archive/pre-2026-11-30-release-reconciliation/library/nonportable/README.md.

Receipt: [qualification.json](../../tools/fast/evidence/developer-tools-2026-11-30/qualification.json).
