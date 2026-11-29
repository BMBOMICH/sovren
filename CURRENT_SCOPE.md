# Current verification scope

Updated November 29, 2026 (Asia/Baku), for the architecture candidate based on
PR #93, `fc85b41ac1f3edc4ffbd61ee9a8572b5ee96fa86`.
**The requested architecture upgrade is INCOMPLETE and is not ready to merge.**
The [architecture report](docs/audits/2026-11-29-architecture-upgrade.md) records
the actual implementation, passing checks and unmet requirements.

Fresh candidate receipts show **233/233 conformance on x86 and ARM64 QEMU**,
**367/367 crypto/TLS checks**, **282 B Z1**, and both shipped/gen1/gen2/gen3
bootstrap fixed points. Native scanner feature facts match explicit guarded
oracles across 5,209 cases. Source/native forwarding and allocation states
match across 256 cases. The selected compiler suite is **16/27**, against
**4/26** on untouched PR #93, with no baseline passing check lost. Eleven
failures remain open; this is not a new full cold sweep.

The acceptance budgets still fail: **T1 13.927036 MB/s** versus
30 MB/s; **E1 5.285 ms** versus 5.15 ms; Linux compiler
**1,550,532 B** and Windows native PE **1,227,264 B** versus 100,000 B each.
The ARM64 image remains 996,916 B and the Windows ELF driver 1,177,972 B.
The allocators remain **9 x86 / 24 ARM64 GPR homes**, below the requested
14/27, and full vector allocation is not implemented. No driver packs were
introduced. All 39 registry entries remain; this does not newly qualify the
full fleet.

The implemented work repairs native generation and scanner feature facts,
refreshes the Linux compiler, repairs two verification fixtures, and makes T1
a fresh default-optimization measurement. E1 now enforces the requested
5.15 ms ceiling. No acceptance threshold was relaxed. Self-host permissions
remain explicit; optimization defaults remain on.

All work was done in `/tmp/sovren-arch-upgrade` on tmpfs without sub-agents.
The manifests pin delivered files; matching hashes do not close failed gates.
See [the matrix](FINAL_VERIFICATION_MATRIX.md) and
[the machine-readable status](tools/fast/evidence/architecture-upgrade-2026-11-29/architecture-status.json).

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
