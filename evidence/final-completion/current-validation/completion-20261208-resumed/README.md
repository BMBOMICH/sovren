# December 8 PR #100 completion handoff

This preserves the measured, uncommitted candidate on top of `cf4b772fba65dae7d3590eac204ba5ce1c2b00be`.
The compiler/verification input pins in the saved sweep match the worktree at
recovery. Existing compiler/source edits are retained with their generated
artifacts; closeout makes no further compiler changes. `summary.json` records
the recovered worktree status, input continuity, receipt hashes and open items.

## Master gate

The exact saved stdout is `master-gate-final.log`: **53 PASS / 4 NEW FAIL /
0 KNOWN OPEN / 0 UNVERIFIED in 333.7 s**. The four regressions are `lock`,
`retained-corpus`, `language-fleet` and `translation`. Their original diagnostics
are preserved. E1 is 4.310 ms, E4 is 29.587 ms and T1 is 46.057 MB/s.

No original JSON for this run was found. `master-gate-final.from-log.json`
explicitly derives its 57 rows and printed elapsed time from that stdout;
original command/provenance metadata is unavailable. The older 302.31 s master
at `952ee7a` is a different run and is not substituted for this receipt.

## Interrupted full sweep

The resumed-work directory retained `full-sweep-final.log`; the actual atomic
JSON checkpoint was at the harness default `tools/fast/evidence/final-suite.json`.
Its exact bytes are preserved as `full-sweep-partial.json`: **1,477 PASS / 23 FAIL
across 1,500 of 1,663 required rows**, `complete_sweep=false`, `input_drift=false`,
`pass_all=false`. It started at `2026-12-08T07:33:42.311014+00:00` and records base revision
`cf4b772fba65dae7d3590eac204ba5ce1c2b00be` plus the actual measured input hashes. It is not evidence
of a clean committed build or of complete qualification.

The process was absent after reconnect, and the log has no completion line.
Its last row is **1,520/1,663 PASS `crypto-closeout-tls-027`**. Rows 1,501-1,520
are 20 additional PASS observations in stdout only, beyond the every-25-row JSON
checkpoint. Thus 163 required rows lack structured receipts, including those
20 log-only rows; the last 143 rows have no completion observation. The cause of
exit is unknown. The sweep was not restarted and no missing result is inferred.

The checkpoint's 23 failed IDs are: `corpus-82-01`, `corpus-82-02`, `corpus-82-03`, `corpus-82-04`, `corpus-82-05`, `corpus-82-06`, `corpus-82-07`, `corpus-82-08`, `performance-hello-compile`, `performance-self-compile`, `release-installers`, `fast-tooling_registry`, `fast-compiler_template_storage`, `fast-compiler_metadata`, `fast-compileralgorithmsgen`, `fast-compilernativegen`, `fast-install_local`, `fast-sizes`, `p5-arm64-values-1`, `p5-arm64-values-2`, `acceptance-memory-64m`, `acceptance-domain-inventory`, `acceptance-cfi-hardware`.

## Post-merge Master Plan

1. **Parallel scaling remains open:** the observed final-candidate ceiling is
   **1.89x** (exactly **1.8918012317194721x**) on this **4-core/8-thread Intel
   Core i3-10100** host. Retained three-sample medians are 2,158.901354 ms at
   `-j 1` and 1,141.188259 ms at `-j 4`, against the unchanged **3.5x** target.
   `target-regenerated-current.json` preserves all 18 targeted checks (17 PASS,
   one failed scaling row), raw samples and worker isolation controls.
   Correctness and byte-identical images passed; the performance target failed.
   This is a measured ceiling for this candidate/host, not a universal upper
   bound. Profile and improve it after merge, then remeasure the retained workload.
2. Resolve `lock`, `retained-corpus`, `language-fleet` and `translation`, then
   obtain a fresh complete master receipt. Hash refresh does not repair those
   regressions or retroactively turn this run green.
3. Resolve the 23 recorded sweep failures and obtain the missing structured
   results and a complete stable-input sweep. The partial receipt remains
   incomplete. Fresh CI and release qualification remain open.

The merge carries these measured limitations forward. It does not claim green
master/full-sweep qualification. Earlier evidence retains its original scope.
