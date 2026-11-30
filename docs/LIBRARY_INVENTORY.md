# Library inventory and historical populations

Generated from one matching source receipt. **CANDIDATE — release qualification incomplete.**
Source commit: `c9155c06659c9bc253ef3cd52da0d0074a63659d`.
Working tree at capture: modified candidate inputs.
Source/engine/package identity: `a4528eab79250a886d5093294fbba80d0eefaf78ad002031e494d2acac6add31`.

494 recursive source pins, 230 root modules (204 standard-library roots and 26 provider integrations), and 18 retained facades are different populations.
Import qualification, materialized public task bodies and actual API execution are separate evidence scopes.
The master plan names 13 historical OS facades without supplying their individual names. The current 18-file set must not be relabeled as that historical set; named membership remains an explicit open reconciliation.

| Current retained facade | Classification |
| --- | --- |
| `a64run.sov` | Explicit non-stdlib/standalone/provider or retired compiler facade |
| `bsd_cx86.sov` | Explicit non-stdlib/standalone/provider or retired compiler facade |
| `carm.sov` | Explicit non-stdlib/standalone/provider or retired compiler facade |
| `carm2.sov` | Explicit non-stdlib/standalone/provider or retired compiler facade |
| `carm2_darwin.sov` | Explicit non-stdlib/standalone/provider or retired compiler facade |
| `ccore.sov` | Explicit non-stdlib/standalone/provider or retired compiler facade |
| `cx86.sov` | Explicit non-stdlib/standalone/provider or retired compiler facade |
| `darwin_cx86.sov` | Explicit non-stdlib/standalone/provider or retired compiler facade |
| `discord.sov` | Explicit non-stdlib/standalone/provider or retired compiler facade |
| `game.sov` | Explicit non-stdlib/standalone/provider or retired compiler facade |
| `menuet_cx86.sov` | Explicit non-stdlib/standalone/provider or retired compiler facade |
| `mmio.sov` | Explicit non-stdlib/standalone/provider or retired compiler facade |
| `sovrenos_cx86.sov` | Explicit non-stdlib/standalone/provider or retired compiler facade |
| `suite.sov` | Explicit non-stdlib/standalone/provider or retired compiler facade |
| `testrun.sov` | Explicit non-stdlib/standalone/provider or retired compiler facade |
| `ui.sov` | Explicit non-stdlib/standalone/provider or retired compiler facade |
| `windows_cx86.sov` | Explicit non-stdlib/standalone/provider or retired compiler facade |
| `x86run.sov` | Explicit non-stdlib/standalone/provider or retired compiler facade |

suite is retained as a standalone legacy self-test program, testrun as its legacy harness, and mmio as a privileged per-OS raw-memory facade. They are not counted as qualified standard-library APIs.
The historical suite <=64 KiB split and the original 13-facade mapping remain visible obligations; current aggregate import counts cannot close them.

Receipt: [qualification.json](../tools/fast/evidence/developer-tools-2026-11-30/qualification.json).
