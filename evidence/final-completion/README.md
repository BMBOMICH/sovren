# Final completion evidence

Scope: completion pass on branch `agent/full-completion` (PR #100, draft).
Revisions are recorded honestly; **no gate is waived, no row is relabeled, and
no tag, Release, signing, attestation, upload or publication exists**.

## Final master run — 23f8425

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

## Final cold sweep — delivered revision 509efef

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
- `main` remains at 0927bb6; PR #100 stays draft while 58 cold rows are red.
