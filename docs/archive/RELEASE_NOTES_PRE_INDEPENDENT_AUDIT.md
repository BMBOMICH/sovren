# Sovren close-out notes — 2026-11-28

This close-out is a regular commit on `main`. No Git tag and no GitHub Release were created.

## Verified benchmark and delivery results

| Receipt | Exact result | Run or evidence ID |
| --- | --- | --- |
| AVX2 `array_sum` | 456.845 ms baseline median; **6.183 ms optimized median** over three fresh processes | E1, `tools/fast/evidence/e1-2026-11-28.json` |
| One-million-symbol lookup | **18.771895 ns** sequential median; **7.604868 ns** hot-key median | S2, `tools/fast/evidence/s2-2026-11-28.json` |
| Zero-return hardened ELF | **282 bytes**, PIE, NX/W^X, IBT note, no dynamic loader | Z1, `tools/fast/evidence/z1-2026-11-28.json` |
| Target census | **39/39 emitted** in three pinned runs; 2/39 loaded and executed, 1/39 native verified | `local-r10-20261128-2c65e2ca8541`, R10 |
| Registry capability matrix | **39/39 emit; 16/39 load; 7/39 execute; 2/39 native verified**; zero blank capability cells | `local-r21-shared-20261128T151759Z`, R21 |
| Local bundle upgrade | **3/3 passed** (`R14b-1`, `R14b-2`, `R14b-3`); ZIP 1,910,240 bytes, SHA-256 `75a20df1809fab9ca4d659547a5261cb849430d9f5bb75f25e600339cadd05ea` | R14b, `tools/fast/evidence/R14b-2026-11-28.json` |

The final SHA-256 manifest covers 937 live release/support files and all 984 retained evidence JSON records. The R13 hash audit reports zero mismatches against the bytes in this checkout.

## Verification and CI run IDs

- The requested full-sweep close-out invocation was started with 1,690 planned checks. The retained progress checkpoint is **472/500**; the complete current sweep was not awaited and is not presented as a release qualification.
- `master_gate.py --quick` was bounded to 30 seconds after restoring the README inventory section: 27 rows were observed (8 PASS, 19 FAIL) before capture ended. The incomplete run is recorded in `tools/fast/evidence/R13-2026-11-28.json`; it is not converted into a pass.
- Main CI runs queued for the close-out commit: `46166036499` (`sovren CI`) and `46166036334` (`crypto and TLS acceptance`). Historical mixed CI run: `46089913636`.
- Local pinned receipts: `R14b-1..3`, `local-r10-20261128-2c65e2ca8541`, `local-r21-shared-20261128T151759Z`, E1, S2 and Z1.

## Remaining risks

1. The 1,690-check full sweep is incomplete; the 472/500 checkpoint is progress evidence only, and unresolved or unsupported checks remain outside release qualification.
2. Native ARM64, Apple, foreign-kernel, CET/IBT and BTI enforcement are not certified by this WSL2 host; QEMU and Linux/Windows smoke coverage do not replace those lanes.
3. Target execution coverage remains partial (7/39 execute and 2/39 native verified), while the latest main CI lanes are still queued.
