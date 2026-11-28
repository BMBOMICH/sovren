# R19: November 17 fixture provenance

Recorded 2026-11-28. The November 17 baseline in `04_MASTER_PLAN.md` is retained
as historical planning context. Its original fixture population and complete
raw outputs have not been recovered. It is not current release qualification.

| Historical material | Evidence status |
| --- | --- |
| Translation timings, process floors, profiles and counters in section 1.2 | Unverified original workload/input and measurement record |
| Execution, output-equality and cross-language ratios in section 1.3 | Unverified original Sovren and reference fixtures/oracles |
| Sizes, RSS, privacy and hardening observations in section 1.4 | Historical artifact observations; require a current hash and rerun |
| 233 conformance, 82 workloads, 131 tests, 233 libraries and fleet counts in section 3.1 | Historical populations and outcomes; no current coverage claim |
| Defect ledger, baseline columns, rankings and speed comparisons in sections 2–7 | Historical observations or planning estimates; no current certification |
| Hardware ceilings, security requirements and acceptance budgets | Goals; measured results must identify a workload and host |

A historical compiler digest is useful identification, but cannot establish a
missing source, input size, expected output, sample population or timing method.
A replacement fixture receives its own identity and evidence; it never silently
closes an original November 17 row. In particular, later Goose sources and
later tree, dictionary, I/O, LCG or FNV fixtures are independently qualified.

Dated source-pinned reports are preserved. For example,
`tools/fast/evidence/T1-2026-11-28.json`, `T2-2026-11-28.json` and
`T3-2026-11-28.json` identify their compiler/source inputs and measured samples.
Their results apply to those inputs only. Later dated master-plan sections and
the historical verification log retain their own execution scope, including
QEMU versus native execution and explicit misses. They do not certify later
compiler bytes automatically.

New qualification must record the commit, compiler/source hashes, exact commands,
input sizes, independent output/exit oracles, host/runner, timeouts, all samples
and failures. A queued CI run is a pending observation, never a passing lane.
