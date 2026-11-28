# Compiler architecture upgrade: incomplete qualification

This candidate is based on `fc85b41ac1f3edc4ffbd61ee9a8572b5ee96fa86` (PR #93).
All implementation and verification work occurred in the tmpfs checkout
`/tmp/sovren-arch-upgrade`. No sub-agents were used. **The requested architecture
upgrade is incomplete and must not be admin-merged as a qualified upgrade.**

## Current acceptance

| Requirement | Current result | Receipt |
| --- | --- | --- |
| Full global register allocation | **NOT IMPLEMENTED:** 9 x86 GPR homes; 24 ARM64 GPR homes. Required: 14 and 27 plus full vector allocation. | [Status](../../tools/fast/evidence/architecture-upgrade-2026-11-29/architecture-status.json) |
| Default optimized self-build / T1 | **FAIL: 13.927036 MB/s**, 114.938308 ms; required ≥30 MB/s | [Live 11-process receipt](../../tools/fast/evidence/T1-2026-11-29.json) |
| Linux compiler / Z2 | **FAIL: 1,550,532 B**; required ≤100,000 B | [Selected master cells](../../tools/fast/evidence/architecture-upgrade-2026-11-29/master-cells.json) |
| ARM64 compiler (existing Z2 coverage) | **FAIL: 996,916 B**; existing 100,000 B gate retained | Same selected master cells |
| Windows native compiler / Z3 | **FAIL: 1,227,264 B**; required ≤100,000 B. ELF cross driver: 1,177,972 B. | Same selected master cells |
| AVX2 array sum / E1 | **FAIL: 5.285 ms**; required ≤5.15 ms. An earlier 7-sample run was 5.514 ms. | [Master cells](../../tools/fast/evidence/architecture-upgrade-2026-11-29/master-cells.json), [earlier E1](../../tools/fast/evidence/architecture-upgrade-2026-11-29/e1.json) |
| Minimal executable / Z1 | **PASS: 282 B**, with executable-security controls | [Receipt](../../tools/fast/evidence/architecture-upgrade-2026-11-29/z1.json) |
| Bootstrap fixed point | **PASS: shipped == gen1 == gen2 == gen3**, x86 and ARM64 through QEMU | [Bootstrap log](../../tools/fast/evidence/architecture-upgrade-2026-11-29/bootstrap.log) |
| Canonical conformance | **PASS: 233/233 x86 and 233/233 ARM64 QEMU** | [x86](../../tools/fast/evidence/architecture-upgrade-2026-11-29/conformance-x86.json), [ARM64](../../tools/fast/evidence/architecture-upgrade-2026-11-29/conformance-arm64.json) |
| Crypto/TLS acceptance | **PASS: 367/367**; ordered gate inventory and every exit code checked | [Receipt](../../tools/fast/evidence/architecture-upgrade-2026-11-29/crypto367.json), [full compressed log](../../tools/fast/evidence/architecture-upgrade-2026-11-29/crypto367.log.gz) |

The target registry retains all 39 entries. External driver packs were not
implemented, and the full target fleet was not newly qualified. Neither a
launcher substitution nor a receipt edit is used to satisfy a size or speed
budget. The selected master-cell run is not a full master-gate sweep.

## Implemented prerequisites

The native generator now reads signatures and globals from relative source
includes. It can regenerate the maintained algorithms after the compiler's
borrow-checking and floating-point helpers were split into include files.
Generated literals occupy read-only ELF sections; ordinary RIP-relative
relocations bring them into their kernel. The instruction audit still rejects
REP memory instructions in executable compiler code. Local data relocation
addends are bounded by their target section; external relocation constraints
remain checked.

Refreshing the stale native templates exposed a correctness defect in the
maintained fused line scanner: it omitted line-head feature facts needed to
retain exception, borrow, secret and type analyses. The scanner now matches the
retained Sovren implementation. A separate guarded-input oracle checks **5,209
cases** with explicit expected masks, token boundaries, indentation, quoted and
commented tokens, and an EOF sentinel against a protected page. Native selection
is asserted rather than assumed.

The forwarding/allocation full-state fixture now uses the production descriptor
relationships after arena relocation. It retains the native data descriptor as
a live fixture dependency and checks that the two slot addresses agree. It
compares **18,874,368 bytes per lane across 256 cases**, including ordered
callback arguments. Both lanes have SHA-256
`5638fea74a109d684aa222118d2f39b86125a1e2def29868417598dad4d1d3f4`.
These are verification-fixture repairs; the allocator itself is not expanded.

T1 now runs a live measurement whenever `master_gate.py` evaluates T1. Eleven
fresh processes parse, optimize, allocate and emit the entire self-host source;
each output must equal the shipped compiler byte for byte. Timing includes
parent spawn-to-reap wall time. Compiler, core and include hashes are checked
before and after. All twelve default optimization switches must be on and
`NOOPT` must be zero. The self-host's existing `--unsafe --allow-fs` permissions
are recorded; no optimization or speed flags are added. A stale timing receipt
cannot make T1 pass. E1 enforces the requested **5.15 ms** ceiling in both the
standalone check and master gate; the previous 15 ms ceiling cannot qualify this
request.

## Remaining implementation work

The x86 lowering reserves `rax`, `rcx`, `rdx`, `r10` and `r11` for operations.
Several helpers use physical register zero as the absence sentinel. A full
14-register allocator needs an unambiguous home representation and explicit
instruction/call clobber constraints, followed by register-aware lowering,
coalescing and spill-cost validation. Raising `LIR_REGN` alone would miscompile
live values. ARM64 has a separate allocator and lowering implementation; it
requires its own equivalent work. Existing specialized vector homes do not
establish the requested full XMM/YMM allocator or GCC performance parity.

The current self-build is still more than twice the target latency. Its profile
has distributed parser, symbol, graph and lowering costs; a single lexer change
cannot be claimed to close that gap. The retained core already contains bounded
SIMD scanning, source slices, symbol hashing and loop-pass feature gates. Those
features are not relabeled as newly implemented upgrades.

The candidate Linux image grew from 1,479,860 B to 1,550,532 B when the stale
native implementations were refreshed. The baseline already contained over
1 MB of executable load-segment bytes. Removing foreign lookup tables alone
cannot establish a 100 KB compiler. A genuine loadable-pass/driver boundary and
its deterministic bootstrap, path, missing-pack and all-target tests remain to
be designed and implemented.

## Broader checks and historical boundary

The selected compiler checks pass **16/27**, compared with **4/26** in an
untouched clone of PR #93. The new check is the feature-fact oracle. Every check
that passed on the baseline still passes on the candidate; eleven previously
failing checks now pass. **Eleven checks still fail**, including stale fixtures
and unresolved source/oracle disagreements. None is waived or reported as a
pass. [Comparison](../../tools/fast/evidence/architecture-upgrade-2026-11-29/compiler-checks-comparison.json),
[candidate results](../../tools/fast/evidence/architecture-upgrade-2026-11-29/compiler-checks.json),
[baseline results](../../tools/fast/evidence/architecture-upgrade-2026-11-29/compiler-checks-baseline.json).

The earlier 1,703-entry cold sweep belongs to the PR #91 qualification and is
historical evidence. This branch does not claim a new complete cold sweep,
independent cryptographic certification, native ARM hardware verification or
universal execution on all 39 targets. Exact-byte manifest checks establish
inventory identity, not architecture or performance qualification.
