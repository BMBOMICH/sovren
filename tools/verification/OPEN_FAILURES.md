# Open failures and unverified scope — 2026-11-28

## Current CI evidence

- Matching-main run `46092054306` for commit `99a4b3ba83d3d5d892837a38a1c65d23ab965338` was queued when this file was refreshed; no conclusion is claimed for it.
- Run `46089913636` is the most recent completed full-verification artifact available in this checkout. It is for older commit `b85cdf5043ed0527b819ec3e03b811133a8845e2`, completed with overall cancellation, and its artifact records **49/50 checks**, `complete_sweep: false`, and `pass_all: false`.
- On that older run, ARM64 BTI and native ARM64 fleet, Windows native-fleet lanes, FreeBSD, OpenBSD, NetBSD, and Haiku failed. Redox, illumos, macOS execution and the full sweep were cancelled. Eight-core/CET and external image-backed guest jobs were skipped.
- Local `python3 tools/fast/fast_verify.py` on the integrated line reported the array-sum compiler invocation and self-host time-bounded gate as failures; native semantic conformance passed 58/58. No local failure is waived by a CI job from a different commit.

## Current-main foreign target evidence

R18's dated gate evidence on commit `99a4b3ba83d3d5d892837a38a1c65d23ab965338` found all eight audited foreign drivers failed before emitting an ELF: six hit the current lexical-`unsafe` check at `poke_i64`, and two hit duplicate `hw_tab` definitions. No foreign kernel was exercised. A SovrenOS scalar smoke run passed only with the pinned, patched local kernel inputs; it does not establish unmodified-kernel support or extended ABI behavior.

## Residual risks

1. Complete current-main full sweep and master gate are not green or complete; current-main CI has no completed verdict in the recorded snapshot.
2. Native platform security and execution remain unproven across the retained target inventory, especially BTI/CET enforcement, macOS execution, foreign kernels, and eight-core scaling.
3. The release/update channel has no published release in this task; a local bundle check cannot establish a production distribution trust chain or publisher signature.

The exact commands, source hashes, host details, and per-target logs for R18 are in `tools/fast/evidence/R18-2026-11-28.json`. Full-suite data from run `46089913636` is preserved under `tools/fast/evidence/ci/46089913636/`.
