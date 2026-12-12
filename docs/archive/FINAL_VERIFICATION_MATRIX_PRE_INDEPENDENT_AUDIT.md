# Final verification matrix

Generated from live `main` commit `af9d50aefeea37707da79706294c5484660a1974` on 2026-11-28.

Release qualification: **UNVERIFIED**. The hash audit is green, but the complete 1,690-check sweep and native hardware lanes were not completed in this close-out.

| Final close-out check | Result | Evidence / scope |
| --- | --- | --- |
| Live artifact inventory | PASS — 0 hash mismatches | FINAL_SHA256_MANIFEST.md; 937 live files across compilers/, library/, bin/, and release support |
| Retained evidence index | PASS — 988 JSON records indexed | R13 hash audit; current bytes and SHA-256 are recorded |
| README standard-library inventory | PASS — 230 top-level modules listed; 0 missing | master_gate.py inventory parser now has Standard library/Security boundaries |
| R14b local bundle `sov upgrade` | PASS — 3/3 pinned runs | R14b-1, R14b-2, R14b-3; local ZIP + SHA-256 manifest; no publication |
| R10 target census | PASS — 39/39 emitted in three pinned runs | local-r10-20261128-2c65e2ca8541; load 2/39, execute 2/39, native 1/39 |
| R21 registry capability matrix | COMPLETE — 0 blank cells | 39/39 emit, 16/39 load, 7/39 execute, 2/39 native verified |
| E1 AVX2 `array_sum` | PASS — 6.183 ms optimized median | Three fresh pinned samples; 456.845 ms baseline median |
| S2 one-million-symbol lookup | PASS — 18.771895 ns sequential / 7.604868 ns hot | Three pinned run medians; both below 20 ns target |
| Z1 zero-return hardening | VERIFIED — 282 B | PIE, NX/W^X and IBT note recorded; no dynamic loader |
| `full_sweep.py` | CHECKPOINT ONLY — 472/500 supplied checkpoint | Current plan has 1,690 checks; bounded invocation was not awaited and does not qualify a release |
| `master_gate.py --quick` | BOUNDED — 27 rows observed (8 PASS / 19 FAIL), incomplete | 30-second capture; README inventory parsed, but p19 and other known findings remain |
| Main CI | QUEUED | 46170889759 (sovren CI), 46170889653 (crypto/TLS), and 46170892324 (hardware qualification), all queued on main; historical mixed run 46089913636 |

### Residual qualification limits

- Native ARM64, Apple, foreign-kernel and CET/BTI enforcement remain unverified on this WSL2 host.
- Full sweep completion is pending; the 472/500 checkpoint is retained as progress evidence only.
- The registry capability matrix records emission broadly, while load/execute/native coverage remains partial by target.
