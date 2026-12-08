# Final completion evidence

Scope: PR #101 audit remediation on branch `fix/audit-blockers-20261208`.
The PR #101 receipt below supersedes the earlier current-status summaries.
Revisions are recorded honestly; **no gate is waived, no row is relabeled, and
no tag, Release, signing, attestation, upload or publication exists**.

## December 8 PR #101 final verification receipts

Candidate e4c6d7e passes strict master 57/57; E4 copy is 29.606222 ms against
the unchanged 30.0 ms ceiling. The complete local cold sweep is
**1,653 PASS / 7 FAIL / 3 BLOCKED across 1,663 rows**, with no input drift.
The complete GitHub cold sweep is **1,648 PASS / 12 FAIL / 3 BLOCKED**.
GitHub Actions is not green; merge and Desktop synchronization are not complete.

The [final audit receipt](current-validation/pr101-wrapup-20261208/README.md)
retains both full sweeps, exact failure diagnostics and 33 platform receipts.
The [39-target capability matrix](current-validation/pr101-wrapup-20261208/TARGET_CAPABILITY_MATRIX.md)
records 37 current-source promotions and two retained builders. It keeps
registration, format inspection, load, execution, native kernel and native ISA
qualification separate. The protected legacy ARM64 hash is unchanged.
No threshold was weakened in this wrap-up.

## December 8 PR #100 completion handoff

This is the current receipt summary; the dated checkpoints below retain their
historical scope. The saved full master stdout reports **53 PASS / 4 NEW FAIL /
0 KNOWN OPEN / 0 UNVERIFIED in 333.7 s**. The regressions are `lock`,
`retained-corpus`, `language-fleet` and `translation`. Its original JSON was not
found; the preserved log and explicitly derived JSON retain the exact 57 rows.

The background full sweep exited before completing. Its atomic JSON checkpoint
records **1,477 PASS / 23 FAIL across 1,500/1,663 required rows**,
`complete_sweep=false`, `input_drift=false`, `pass_all=false`. The saved log
continues through **1,520/1,663**, with 20 additional PASS rows available only
in stdout. The last 143 rows have no completion observation. The checkpoint's
input pins match the recovered candidate; its commit field is `cf4b772` with
the existing source/artifact edits present. The sweep was not rerun.

**Post-merge Master Plan item: parallel scaling.** The observed ceiling on this
**4-core/8-thread Intel Core i3-10100** is **1.89x** (exact
1.8918012317194721x), below the unchanged `-j 4` target of **3.5x**.
Three-sample medians are 2,158.901354 ms (`-j 1`) and 1,141.188259 ms (`-j 4`).
Correctness, worker isolation and byte-identical images pass; performance remains
failed. Profile and improve scaling after merge, then remeasure this retained
workload. This measured candidate/host ceiling is not a universal hardware limit.

The four master regressions, 23 saved sweep failures, missing sweep evidence
and fresh CI/release qualification also remain post-merge work. The merge does
not imply green master or complete-sweep qualification. Exact diagnostics, raw
receipts, hashes and the complete open-item list are in
`evidence/final-completion/current-validation/completion-20261208-resumed/README.md`.

## Historical final master run — 23f8425

- **57/57 PASS** (0 FAIL, 0 UNVERIFIED) in **195.55 s**, `dirty=[]`:
  `master-final2.json` / `master-final2.log`.
- E4 passed in this run. Earlier clean runs measured E4 at
  30.478/30.736/31.030/31.082 ms against the absolute 30 ms ceiling with all
  540,818 page-boundary and forward-overlap controls passing; standalone E4
  passes were 29.878/29.886 ms. The 8 MiB x32 lane is at the host's memory
  bandwidth wall, so pass/fail is load-dependent. No benchmark was
  special-cased, no guard was skipped and no control count was reduced.

The delivered revision `509efef` differs from `23f8425` only in evidence/docs
plus regenerated registry and release pins (no core, compiler or runtime bytes
changed), so this 57/57 receipt remains valid for the delivered tree.

## Historical final cold sweep — delivered revision 509efef

- **1,571 / 1,629 PASS; 58 FAIL; `complete_sweep=true`; `input_drift=false`;
  `pass_all=false`** (`cold-final3.json` / `cold-final3.log`; started
  2026-12-03T20:50:15Z). Every row was executed; nothing is waived.
- The post-delivery release subset at `509efef` passes **5/5**
  (`release-installers`, `release-policy`, `workflow-policy`, `release-pins`,
  `compiler-registry-pins`; `postfinal-subset.json`, `input_drift=false`;
  `complete_sweep=false` because it is a `--only` selection).
- The 23f8425 cold sweep remains historical (`cold-final2.json`, 1,570/1,629):
  its only extra red row was `compiler-registry-pins`, fixed by the regenerated
  `compilers/registry.json` (`stale=0`) committed in the delivered revision.

### Remaining failures (open work)

- Performance: hello-compile 3.96 ms vs 0.6 ms; self-compile 33.52 MB/s vs
  50 MB/s (assembler parity 25.14x vs <=1.0x).
- Size/layout/front end (`fast-sizes`, 0/3): hello 4.8 KB > 4.3 KB; the
  runtime-free hello image has 2 PT_LOADs where the Option-B design requires
  one RX load; the production self output differs from the shipped raw
  payload.
- Twenty fast optimizer-marker rows, including the stencil family (stencil,
  10, 17, wide), loop_unroll, affine_wrap, record_specialization,
  readonly_call_motion, call_sites, text_lifetime, byte_count,
  intrinsic_effects, irreloads, irjoins, irstores, constant_addressing,
  ir_schedule, memory, tls_records, runtime_x86_privacy/output,
  path_independent, p5_scaling and trigdispatch.
- Backend fleet: the master's core fixed point is green, but the per-section
  `backend-*` rows reject the shipped `compiler.hosted`, Android driver and
  foreign target drivers as stale after the deterministic rebuild;
  rehost/foreign promotion reproducibility is the open gap. PE rejects the
  generated Windows runtime source as stale.
- Acceptance wrappers: integer-alloc/dict100k/io 4/5, matmul256 3/4, gemm,
  stencil, loop-array_sum, domain-inventory 47/64, cfi-hardware (hardware
  CET/IBT not enforceable on this kernel; QEMU user mode only).
- `output-failure-paths`: an injected short write aborts with rc=2 instead of
  retrying and producing the exact golden image (11/12).
- `security-runtime-x86-privacy` fails; ARM64 seccomp cannot be installed
  under QEMU (EINVAL), so it is reported unverified, never passed.
- `scale-phase3-*`: jobs/jobs8 remain red because the cold-compile disk
  oracle forbids reads of the new driver pack/index; that oracle predates the
  driver split.

## Fixes landed in this pass

- Derived artifacts regenerated from maintained sources:
  `kernels_compiler_algorithms.inc` (1000 integer algorithms),
  `native_core.sov` native pass templates (569,312 B, audited relocations),
  driver packs and `compilers/registry.json` (39 entries, `stale=0`).
  `tools/release_pins.py` regenerated `release-files.json` (494 library
  pins / 68 release files / 3 profiles; `--check` exit 0).
- `tools/verification/common.run` now forwards a timeout and the sweep passes
  each master row's own budget instead of silently truncating every child at
  15 s. `cross-fleet` now runs to completion: **11/11 facades PASS in
  22.65 s** (previously 7 facades were counted because the killed child
  stopped early).
- The sweep's per-check subprocess cap was raised from 60 s to 300 s so
  slow rows run to completion; `scale-phase3-jobs8` now fails on the stale
  disk-read oracle instead of being killed at 60 s.
- Regenerated the ARM64 hosted driver and the Android driver from the current
  compiler. The section gates still reject them (documented above); they are
  not claimed green.

## Historical receipts

`master-final.json`/`.log` (56/1, E4 30.478 ms), `master-accepted.json`
(56/1, E4 36.716 ms), `master-head.json`/`.log` (post-commit repeat, 56/1),
`master-99be9d6.json`, `fast-verify-*.log`, `cold-final2.json` (1,570/1,629 at 23f8425, registry row red),
`cold-final.json` (1,569/1,629 before the generator/pin refresh) and
`agent2-2026-11-29/cold-suite.json` (1,548/1,703 baseline).
`FINAL_SHA256_MANIFEST.md` pins the delivered bytes.

## Scope caveats

- No tag, Release, signing, attestation, upload or publication: this is not a
  release qualification.
- ARM64 execution is QEMU emulation, not native throughput.
- Hash identity is not independent security certification.
- The earlier draft/main status was historical. The December 8 handoff
  retains its current failures and incomplete sweep as post-merge Master Plan work.
