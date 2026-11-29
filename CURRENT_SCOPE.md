# Current verification scope

Updated November 29, 2026 (Asia/Baku), for the architecture continuation on
PR #94's merged baseline, `d94428463cfe666a2e44f434aec17ded314096aa`.
**Architecture qualification is INCOMPLETE; the size/driver-pack requirement
and other failing master checks remain open. This candidate is not ready for
an acceptance admin merge.** The
[architecture report](docs/audits/2026-11-29-architecture-upgrade.md) and
[machine-readable status](tools/fast/evidence/architecture-completion-2026-11-29/architecture-status.json)
record the implementation and its limits.

The expanded allocation check **P2.4 passes**: 14 x86-64 and 27 ARM64 GPR homes,
explicit instruction/call clobber constraints, callee-saved handling, final-use
coalescing and use-density spill eviction. Scalar XMM allocation uses
`xmm2..xmm15`. The vector SSA path has fourteen YMM homes, two reload temporaries,
pressure spills, final-use coalescing, alias/CPU guards and scalar tails.
Both architectures pass **shipped == gen1 == gen2 == gen3** and **233/233
canonical conformance**, with ARM64 run through QEMU. This establishes the
recorded execution lanes, not physical ARM hardware performance.

Fresh default self-build throughput is **36.293532 MB/s**,
**50.507292 ms** over eleven fresh processes, so **T1 passes** its
30 MB/s floor. Every output equals the installed image and input drift is false.
All default optimizations remain enabled; `--unsafe --allow-fs` are the existing
self-host permissions. No speed or optimization flag is used. The
[requested live receipt](tools/fast/evidence/T1-2026-11-29.json) pins the exact
compiler, core and include inputs. This self-source rate does not establish
universal speed parity with the assembler.

The latest full `master_gate.py --freeze` run is **52 PASS / 4 FAIL /
0 UNVERIFIED** in 164.9 seconds. The selected compiler component
suite is **34/34**. E1 passes at **4.959 ms** against 5.15 ms. The four master
failures are **Z2**, **Z3**, **language-fleet** and **E4**. Linux is
**1,387,604 B**, ARM64 **940,204 B**, and Windows native PE **1,264,640 B**,
against the existing **100,000 B** ceiling for each measured image. The Windows
ELF cross driver is 850,996 B. **No loadable foreign driver packs have been
implemented.** E4 remains **35.088 ms >30 ms**, despite passing all 540,818
page-boundary/forward-overlap cases. Scratch copy variants were not promoted.

All **39 registry entries** remain, and their current artifact/source pins and
release pins were refreshed. The fleet ledger still contains only **two
qualified Linux execution lanes**; eleven structural cross facades do not
qualify all 39 targets. Windows-kernel smoke checks, hardening and two native
self-generations pass for the installed PE. The exact-byte manifests pin this
candidate; matching hashes do not close the size, fleet or copy failures.

The selected suite now includes independent source/native scanner, symbol,
metadata, graph, packed-template, pass-state, scalar/vector allocation and
unsigned-division checks. Extended call-chain and edited-helper cases exposed
and repaired native copy/DCE argument truncation, CSE generation state and
incomplete exact-body guards. There is no claim of a new complete 1,703-entry
cold sweep or independent cryptographic certification. See
[the matrix](FINAL_VERIFICATION_MATRIX.md) for current and historical boundaries.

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
