# Retained nonportable and legacy sources

Generated from one matching source receipt. **CANDIDATE — release qualification incomplete.**
Source commit: `c9155c06659c9bc253ef3cd52da0d0074a63659d`.
Working tree at capture: modified candidate inputs.
Source/engine/package identity: `a4528eab79250a886d5093294fbba80d0eefaf78ad002031e494d2acac6add31`.

494 recursive source pins, 230 root modules (204 standard-library roots and 26 provider integrations), and 18 retained facades are different populations.
Import qualification, materialized public task bodies and actual API execution are separate evidence scopes.
The master plan names 13 historical OS facades without supplying their individual names. The current 18-file set must not be relabeled as that historical set; named membership remains an explicit open reconciliation.

These retained sources are outside the standard-library root population. A reviewed classification is not a successful import or API execution.
The import column reports only the bounded control in the matching library-qualification receipt; it does not certify the source's complete behavior.

| Retained source | Working-tree bytes | Current import control | Classification |
| --- | ---: | --- | --- |
| `a64run.sov` | 1300 | Not present in receipt | See the matching roots/facade receipt |
| `bsd_cx86.sov` | 54 | Not present in receipt | See the matching roots/facade receipt |
| `carm.sov` | 127 | Not present in receipt | See the matching roots/facade receipt |
| `carm2.sov` | 54 | Not present in receipt | See the matching roots/facade receipt |
| `carm2_darwin.sov` | 617132 | Not present in receipt | See the matching roots/facade receipt |
| `ccore.sov` | 128 | Not present in receipt | See the matching roots/facade receipt |
| `cx86.sov` | 127 | Not present in receipt | See the matching roots/facade receipt |
| `darwin_cx86.sov` | 57 | Not present in receipt | See the matching roots/facade receipt |
| `discord.sov` | 5232 | Not present in receipt | See the matching roots/facade receipt |
| `game.sov` | 6782 | Not present in receipt | See the matching roots/facade receipt |
| `menuet_cx86.sov` | 57 | Not present in receipt | See the matching roots/facade receipt |
| `mmio.sov` | 258 | Not present in receipt | See the matching roots/facade receipt |
| `sovrenos_cx86.sov` | 59 | Not present in receipt | See the matching roots/facade receipt |
| `suite.sov` | 216272 | Not present in receipt | See the matching roots/facade receipt |
| `testrun.sov` | 10947 | Not present in receipt | See the matching roots/facade receipt |
| `ui.sov` | 6918 | Not present in receipt | See the matching roots/facade receipt |
| `windows_cx86.sov` | 58 | Not present in receipt | See the matching roots/facade receipt |
| `x86run.sov` | 5516 | Not present in receipt | See the matching roots/facade receipt |

suite.sov retains the legacy self-test driver and embedded fixtures. Its <=64 KiB split remains open; classifying it does not waive that size requirement.
Historical bytes, failure reasons and the old 222-root claim are preserved under docs/archive/pre-2026-11-30-release-reconciliation/library/nonportable/README.md.

Receipt: [qualification.json](../../tools/fast/evidence/developer-tools-2026-11-30/qualification.json).
