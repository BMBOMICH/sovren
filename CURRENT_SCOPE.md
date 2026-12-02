# Current verification scope

Updated December 2, 2026 (Asia/Baku), on branch `agent/full-completion`.
This records the completion pass, not a release qualification. The accepted
clean-commit master run is **56 PASS / 1 FAIL / 0 UNVERIFIED** after the
driver-pack, corpus and fleet refresh below. The one remaining master failure is
**E4**, an absolute copy-timing gate on this four-core WSL host. No speed flag,
default-pass reduction, test removal, or cache shortcut was used; infrastructure
fixes are limited to the blob reader, snapshot roots, and per-check time budgets
noted below.

The self-hosted cores are **87,426 B Linux x64**, **99,216 B ARM64**, and
**76,288 B Windows PE**, each below the unchanged 100,000 B ceiling. The native
conformance oracle passes **58/58 x86-64 and 58/58 ARM64 (QEMU emulated)**, the
retained corpus passes **82/82** with pinned images and stdout, the 39-target
language certificate inventory is rebuilt from the current drivers, and the
no-cache source review passes with 51 reviewed constructs unchanged. The root
`runtime.sov` legacy file is deleted; the production runtime is
`tools/fast/rt.sov`. Snapshotting and cache review now hash the production
runtime rather than the removed file.

Standalone timing evidence from the same tree records **T1 passing three of
three runs at 30.556-32.765 MB/s** (56.037-60.088 ms, 11 fresh
default-optimization self-builds). **E1 is load-sensitive**: the accepted master
run is **5.093 ms** against 5.15 ms, but three separate standalone runs failed
at 5.768-6.029 ms and an earlier accepted result was 4.966 ms; the accepted run
is not a promise for a loaded host. **E4 passes one of five standalone runs at
29.878 ms**, with the other four at 32.023-37.123 ms; the accepted master run is
36.716 ms. Its 30 ms ceiling is absolute and all 540,818 guarded cases pass.
Two later clean-commit master repeats returned 55/2 (E1/E4) and 55/2 (a
transient ARM64 QEMU canary trap plus E4), so the 56/1 result is retained as a
measured run, not a guarantee. No failing row is waived.

Twenty fast optimizer-marker checks remain red and are not counted as passing:
`booljoins` (passes in isolation, fails under the loaded suite), `matrixi64`,
`gemm`, `trigdispatch`, the four `stencil` widths, `loop_unroll`,
`affine_wrap`, `buf_append`, `record_specialization`,
`readonly_call_motion`, `call_sites`, `text_lifetime`, `byte_count`,
`fnv_uniform`, `lowering_barriers`, `printbuffer`, and `keyword_ids`. At HEAD,
`stencil`, `loop_unroll`, and `keyword_ids` fail identically; the others need
a dedicated optimizer investigation. The complete cold sweep was therefore
**not** run to completion and `complete_sweep`/`pass_all` remain false. No
full-suite PASS is claimed.

What did change in this pass: the generator blob readers now copy `.text` to a
real temporary file before reading (the host `objcopy ... /dev/stdout` path
returns zero bytes), the core/backend/pins were regenerated deterministically,
corpus images were re-pinned from the regenerated compiler, the fleet ledger
was rebuilt, and conformance/cache snapshots were retargeted to the production
runtime. The full master and the selected reports below are reproducible from
the commit named in `evidence/final-completion/manifest.json`.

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
