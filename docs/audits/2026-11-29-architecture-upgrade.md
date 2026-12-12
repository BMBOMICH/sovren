# Compiler architecture upgrade: allocation and T1 pass, size remains open

Updated November 29, 2026, on merged PR #94 baseline
`d94428463cfe666a2e44f434aec17ded314096aa`. **This candidate is not ready for an
acceptance admin merge.** The implementation closes P2.4 and the live T1 floor;
it does not close the requested compact compiler/driver-pack architecture.

## Current acceptance

| Requirement | Latest result | Receipt |
| --- | --- | --- |
| Full global register allocation / P2.4 | **PASS:** 14 x86-64 and 27 ARM64 GPR homes, instruction/call banks, callee-saved handling, coalescing and spill-cost eviction | [Independent allocation and vector proofs](../../tools/fast/evidence/architecture-completion-2026-11-29/register-vector-allocation.json) |
| Scalar/vector allocation | **PASS:** reusable/evictable `xmm2..xmm15`; vector SSA/DAG with 14 YMM homes, 2 reload temporaries, real pressure spills, final-use coalescing, CPU/alias guards and scalar tails | Same P2.4 proof; the pressure DAG exercises fourteen homes and seven spills |
| Default optimized self-build / T1 | **PASS: 36.293532 MB/s**, 50.507292 ms; floor 30 MB/s | [Live 11-process receipt](../../tools/fast/evidence/T1-2026-11-29.json) |
| Linux compiler / Z2 | **FAIL: 1,387,604 B**, ceiling 100,000 B | [Current images](../../tools/fast/evidence/architecture-completion-2026-11-29/compiler-images.json) |
| ARM64 compiler / existing Z2 coverage | **FAIL: 940,204 B**, unchanged 100,000 B ceiling | Same image inventory |
| Windows native compiler / Z3 | **FAIL: 1,264,640 B**, ceiling 100,000 B; ELF cross driver 850,996 B | Same image inventory |
| Loadable foreign driver packs | **NOT IMPLEMENTED** | [Size investigation](../../tools/fast/evidence/architecture-completion-2026-11-29/size-analysis.json) |
| Target fleet | **FAIL: 2/39 qualified execution lanes** | All 39 registry entries retained and refreshed; structural cross facades do not establish full-language qualification |
| AVX2 array sum / E1 | **PASS: 4.959 ms <=5.15 ms** | [Latest integrated measurement](../../tools/fast/evidence/architecture-completion-2026-11-29/E1-final.json) |
| Exact copy / E4 | **FAIL: 35.088 ms >30 ms**; 540,818 guarded cases pass | [Latest integrated measurement](../../tools/fast/evidence/architecture-completion-2026-11-29/E4-final.json) |
| Bootstrap fixed point | **PASS: shipped == gen1 == gen2 == gen3**, x86 and ARM64 QEMU | [Generation hashes](../../tools/fast/evidence/architecture-completion-2026-11-29/bootstrap-final.json) |
| Canonical conformance | **PASS: 233/233 x86 and 233/233 ARM64 QEMU**, each 210 executions, 11 checked traps and 12 refusals | Fresh [full-master commands](../../tools/fast/evidence/architecture-completion-2026-11-29/master-final.json); detailed [x86](../../tools/fast/evidence/architecture-completion-2026-11-29/native-pass-conformance.json) and [same-image ARM64](../../tools/fast/evidence/architecture-completion-2026-11-29/conformance-arm64.json) supplements |
| Maintained compiler component suite | **34/34 PASS** | [Individual results](../../tools/fast/evidence/architecture-completion-2026-11-29/fast-final.json) |
| Full master gate | **52 PASS / 4 FAIL / 0 UNVERIFIED**, 164.9 seconds | [Complete latest receipt](../../tools/fast/evidence/architecture-completion-2026-11-29/master-final.json) |

## Allocation and frontend implementation

The GPR home representation distinguishes a missing home from physical register
zero. Instruction, divide, syscall, parameter and call clobber constraints are
checked explicitly. The x86 pool includes `rbx` with the other thirteen requested
registers, excludes `rsp`/`rbp`, and preserves the relevant callee-saved ABI rules.
ARM64 has its own 27-home bank and lowering checks. Both allocators use
last-use handoffs and use-density victim selection. A spilled dynamic memory-base
repair is covered by a regression that must print `55` and `314159`.

Scalar binary64 homes can be released and evicted. The generic vector SSA path
allocates independent live values across fourteen YMM homes, spills actual
pressure to stack slots, and handles XMM aliases, floating-point edge values,
CPU refusal, overlap guards and scalar tails. The scalar/native and retained
paths are compared rather than assuming native selection. These checks do not
claim universal vectorization of arbitrary control flow or native ARM throughput.

Frontend work includes bounded AVX2/SSE2 byte and delimiter scans, zero-copy
source spans, short-name word hashing, interned symbol IDs, and independently
bounded metadata/hash storage. Heavy loop and graph analyses consult per-function
loop facts. Maintained native implementations use size optimization with PIE and
ICF disabled, so all calls and data references retain audited relocation records.

T1 is measured live by the master gate. Every sample reparses, optimizes,
allocates and emits the complete source in a fresh process. All eleven outputs
must equal the shipped compiler; the compiler, core and include hashes must not
drift. Default optimization switches remain enabled. The existing
`--unsafe --allow-fs` self-host permissions are recorded, with no speed flags.
The measured input is the real self-host source, including maintained literals;
this rate is not evidence of universal parity with `sa` on unrelated workloads.

## Correctness repairs and maintained checks

Independent fixture repairs update current source layouts, hash/identifier
semantics, descriptor growth, build IDs and numeric grammar. They preserve full
state/sentinel comparisons and explicit native-selection checks. Extended packed
call chains exposed actual native copy/DCE truncation at fifteen arguments;
counts now use `p3_argcounts`. The native CSE implementation now preserves the
source generation state, including the distinct global-load generation.

All handwritten native pass substitutions now require exact authored bodies and
relevant helper bodies. Metadata eligibility uses the same helper guards as
final emission. The edited-helper differential initially failed and drove this
repair; declining only final emission left stale native-body optimization
eligibility. The final source/native pass fixture passes 480 dense cases,
including extended argument chains and edited pass/helper fallback.

The unsigned constant division/remainder lowering is restricted to proven
positive 31-bit dividends. It preserves the signed path for negative, wide or
unknown values. The proof covers 656,570 arithmetic cases, 4,240 executed cases
and twenty observed optimized lowerings. [Receipt](../../tools/fast/evidence/architecture-completion-2026-11-29/unsigned-division.json).
The latest integrated E1 result passes, while earlier noisy failures remain
preserved in their original receipts.

The 34 selected checks include scanners, feature facts, fused source lines,
delimiters, graph/body guards, metadata, template packing, source marks, quotes,
literal bytes, emitters, symbols, rows, fixups, locals, build IDs, intervals,
passes, numbers, native forwarding, inline guards, generator checks,
reachability, keywords, XMM values, loop vectors, generic vector values, unsigned
division, register banks and coalescing. This is not a replacement for the full
1,703-entry cold sweep. The latest full master also passes both Goose16 execution
lanes, crypto/TLS rows, hardening and a real ARM64 full-system seccomp probe.

## Remaining size, pack and fleet work

The installed Linux ELF has **632,848 data/load bytes** and **752,724 executable
load bytes**. It has no section-header symbol table. The Windows PE COFF symbol
table offset and count are both zero. Removing debug symbols cannot provide the
missing reduction. A debug-symbol probe produced an image identical to the
installed compiler; its task-address extents make the host-code cost explicit.
Those extents include alignment or unnamed code and are not exact ELF object
symbol sizes. [Analysis](../../tools/fast/evidence/architecture-completion-2026-11-29/size-analysis.json).

The Linux core emits its host ELF format. Foreign targets are implemented by
separate artifacts and build-source grafts, rather than one large non-host OS
table embedded in this image. A genuine compact core and loadable driver-pack
boundary still need implementation, deterministic bootstrap, safe missing-pack
handling and target execution tests. No host compiler code was hidden in a
foreign pack or replaced with a launcher to make a size row green. These
measurements establish the current gap, not theoretical impossibility.

All 39 registry entries remain, with refreshed source/artifact identities and
zero stale or missing registry pins. The full-language fleet ledger still has
two Linux execution lanes. Eleven passing structural cross facades, historical
certification fields and hash refreshes cannot qualify the remaining targets.

The E4 copy failure remains open. New same-address experiments compare the
original and candidate kernels at four alignments, retain every sample and
verify complete output bytes. An identical-kernel placement control explains
why a faster scratch sample is insufficient. No consistently faster production
replacement was established, so the original kernel remains installed.
[Experiment](../../tools/fast/evidence/architecture-completion-2026-11-29/copy-stream-experiment.json).

Windows-kernel checks on the promoted PE pass hello, quoted/Unicode argv,
entropy, file operations, W^X/CFG and two native self-generations that equal the
input image. [Receipt](../../tools/fast/evidence/architecture-completion-2026-11-29/windows-native-guarded.json).

## Evidence and historical boundary

`master-final.json` is the latest full integrated result. Earlier master,
component, size and timing experiments remain separately named, including
failures. The [machine-readable status](../../tools/fast/evidence/architecture-completion-2026-11-29/architecture-status.json)
keeps `qualification=INCOMPLETE` and `merge_ready=false` while required work is
open. Release and registry hashes are refreshed; exact-byte inventory manifests
identify delivered files and do not convert failed gates into passes.

The [PR #94 prerequisite receipts](../../tools/fast/evidence/architecture-upgrade-2026-11-29/architecture-status.json)
retain the earlier 9/24-home, 13.927036 MB/s baseline and its open checks.
PR #91's 1,703-entry cold sweep and crypto closeout remain historical evidence
for their own images. No new complete cold sweep, independent cryptographic
certification, physical ARM hardware measurement or universal native execution
on all 39 targets is claimed by this continuation.
