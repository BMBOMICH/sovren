# Current verification scope

Updated November 29, 2026 (Asia/Baku), for the modular driver split on merged
PR #95, `78f29cdcf28cb37338733db90bc1381a2fd19408`. **Core-driver size budgets now pass.**
The complete master is **55 PASS / 2 FAIL / 0 UNVERIFIED**, exit 1; global
release qualification remains incomplete. See the
[packaging report](docs/audits/2026-11-29-modular-driver-packs.md) and
[machine-readable status](tools/fast/evidence/driver-split-2026-11-29/driver-split-status.json).

The self-hosted cores are **87,434 B Linux x64**,
**99,216 B ARM64**, and
**76,288 B Windows PE**, each below the unchanged
100,000 B ceiling. The 41 executable native-image packs contain the complete
frontend, optimizers, emitters, OS templates and runners. The full installation
is larger than 100 KB; the budget applies only to the core executables. Linux
x64 dispatches 39 target engines; native ARM64 and Windows cores load their
matching native engines. This does not certify native execution on 39 platforms.

The final full master passes **P2.4** (14 x86-64 / 27 ARM64 GPR homes, XMM and
14 YMM homes), **233/233 x64 and 233/233 ARM64 QEMU conformance**, separate exact
**shipped == gen1 == gen2 == gen3 core AND full-backend chains**, and the
**282 B ELF** gate. **T1 passes at 31.773602 MB/s** (57.767200 ms,
11 fresh default-optimization full-backend builds). **E1 passes at 4.966400 ms**
against 5.15 ms, with 4,240 independent integer-range cases. T1 compiles the
full `native_core.sov`, not the small loader; its only self-host permissions
remain `--unsafe --allow-fs`. No speed flag or default-pass reduction is used.

The exact **367/367 crypto/TLS closeout subset passes**, with no input drift.
This is a selected subset, not a new complete cold release sweep. Compiler
components pass **34/34**, and installers pass **19/19**. Windows-kernel checks
verify three exact core and backend generations, Unicode/quoted argv, files,
entropy and PE protections. Loader checks cover corrupt/missing/wrong-host
packs, immutable FD execution, explicit QEMU fallback, and a real unprivileged
installation with root-owned packs under a 1 MiB file-size limit. Ordinary
user-program seccomp policy remains unchanged.

Two existing failures remain: **language-fleet** has 2/39 native execution lane
certificates; **E4** is 33.609200 ms >30 ms despite all 540,818 guarded copy cases
passing. No row or threshold was waived. Earlier failing timings, input-drift
runs and the initial unprivileged-loader failure remain historical evidence;
they are not counted as passing qualification.

Registry/release profiles explicitly pin the packs. Both exact-byte manifests
are regenerated for the delivered tracked inventory and checked before merge.
Hash identity is not correctness or independent security certification. The
[verification matrix](FINAL_VERIFICATION_MATRIX.md) links the current receipts.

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
