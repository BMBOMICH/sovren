# Current verification scope

Updated December 3, 2026 (Asia/Baku), on branch `agent/full-completion` at
revision `cdb59c5a020e7b6e3e88e66eb44f940c14385924`, provenance `dirty=[]`.
This records the completion pass, not a release qualification. The recorded
clean-commit master is **56 PASS / 1 FAIL / 0 UNVERIFIED** in **201.06 s**. The
only failure is **E4**, the absolute 8 MiB x32 copy-timing gate:
**30.478 ms against 30 ms**, with all **540,818** page-boundary and
forward-overlap cases passing. No speed flag, default-pass reduction, test
removal, waiver, or cache shortcut was used.

E4 is at this four-core WSL host's memory-bandwidth limit. Standalone runs
passed twice at **29.878/29.886 ms**; fresh clean-commit full runs measured
**30.478-31.082 ms**, and earlier accepted repeats measured 30.736-36.716 ms.
A 1 KiB-block variant of the same AVX2 kernel (four 256-byte groups per
iteration) was built from the maintained `.S` source, regenerated through the
exact-byte emitter, rebuilt through both self-host chains, and measured:
**8.954 ms on the 64 MiB x1 lane** (down from 9.863 ms) but **30.30-30.98 ms on
the 8 MiB x32 lane**, so it was reverted. No artifact, lock identity, or
evidence input changed. The shipped tree remains the measured
`cdb59c5` compiler.

The self-hosted cores are **87,426 B Linux x64**, **99,216 B Linux ARM64**, and
**76,288 B Windows PE**, each below the unchanged 100,000 B ceiling. The native
conformance oracle passes **233/233 x86-64 and 233/233 ARM64 (QEMU emulated)**,
the retained corpus passes **82/82** (75 executed with pinned image/stdout, 7
retained legacy refusals), the 39-target language certificate inventory passes
**39/39 dispatches** with **41 packs**, the lock passes with **60 artifacts**,
the no-cache source review passes with **51 reviewed constructs unchanged**,
and both exact core AND full-backend bootstrap chains pass on x86-64 and ARM64
QEMU. **E1 passes at 4.189 ms** (ceiling 5.15 ms; 4,240 integer-range cases) and
**T1 passes at 34.048 MB/s / 54.108 ms** (floor 30 MB/s). The root legacy
`runtime.sov` is deleted; the production runtime is `tools/fast/rt.sov`.

Twenty fast optimizer-marker checks remain red and are not counted as passing:
`booljoins` (passes in isolation, fails under the loaded suite), `matrixi64`,
`gemm`, `trigdispatch`, the four `stencil` widths, `loop_unroll`,
`affine_wrap`, `buf_append`, `record_specialization`,
`readonly_call_motion`, `call_sites`, `text_lifetime`, `byte_count`,
`fnv_uniform`, `lowering_barriers`, `printbuffer`, and `keyword_ids`. They
need a dedicated optimizer investigation. The complete cold sweep was therefore
**not** run to completion and `complete_sweep`/`pass_all` remain false. The
historical full sweep remains 1,703/1,703 attempted with 1,548 PASS / 155 FAIL
at the earlier baseline. No full-suite PASS is claimed.

The exact receipt is `evidence/final-completion/master-final.json` with
`master-final.log`. All standalone timing, corpus, conformance, crypto/TLS,
installer, fleet, Wasm and security receipts remain under
`evidence/final-completion/` and `tools/fast/evidence/`; the deterministic
byte inventory is `python3 -B tools/final_manifest.py --check`. Hashes do not
certify correctness, and no Git tag, GitHub Release, signing, attestation or
publication was performed.

## Historical PR #91 scope

Updated November 29, 2026 (Asia/Baku), on PR #91 baseline
`79178b3abf5ebdf89c8892c4dc25f170534827fb`.
The [post-PR #91 qualification report](docs/audits/2026-11-29-post-pr91-qualification.md)
and its fresh receipts describe this checkout. The
[November 28 independent audit](docs/audits/2026-11-28-independent-master-plan.md)
retains the earlier baseline and measurements.

The full, uncancelled cold sweep attempted **1,703/1,703 inventory entries**:
**1,548 PASS / 155 FAIL**, `complete_sweep=true`, `pass_all=false`,
and no input drift. Completing the inventory does not qualify the failed checks.
Canonical conformance passes **233/233 x86 and 233/233 ARM64 QEMU**; both full
bootstrap chains pass twice. The exact 367-gate crypto/TLS closeout subset is
**367/367**. Full commands and failures remain in
[the cold-sweep receipt](tools/fast/evidence/agent2-2026-11-29/cold-suite.json).

Fresh runs preserve PR #91's **282-byte ELF** and confirm **9.238094 ms array sum**
against the 15 ms ceiling. Remaining budgets still fail: Linux compiler
**1,479,860 B**, Windows driver/native PE
**1,177,972/1,227,264 B**
against 100,000 B each; self-build **165.140479 ms / 9.655222 MB/s**
against 30 MB/s; copy **36.368265 ms** against 30 ms. The immutable assembler
rejects the Sovren self-build input, so same-input parity is unproven.

Fresh Wasm execution passes all ten profiles, Component Model, atomic-add, SIMD
and guest-policy controls; six Node WASI fixture outputs match native execution.
See the distinct receipts in the qualification report.

The owner-gate import path and compiler profiler were repaired. A byte-identical
private symbol-dump build now labels 9,519 samples with a nonempty,
validated task-address map. Failed scratch copy-kernel alternatives were not
promoted. Production compiler/runtime source and executable bytes are unchanged
from the PR #91 baseline.

The initial missing-history registry and release-policy checks pass after fetching
their exact pinned commits; supplemental receipts retain those reruns separately.
The separate canonical library source-commit metadata check remains stale.
Other failed and timed-out checks remain open. Native ARM64 kernel enforcement,
Apple loader/OS execution, physical CET/BTI, eight-physical-core scaling, complete
foreign ABI coverage and independent cryptographic certification are not
established by this WSL/QEMU run. Queued or failed CI is not passing certification.

The 39-ID compiler registry is an inventory of capabilities, not universal native
execution. Standard library metadata remains in `library/stdlib.lock` and
`library/registry.json`. The exact-byte and security audit manifests pin the
delivered files; hashes do not close failed budgets. No Git tag or GitHub Release
was created. See [the matrix](FINAL_VERIFICATION_MATRIX.md).
