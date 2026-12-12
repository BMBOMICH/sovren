# Current verification scope

## December 8 PR #101 completed sweep

Candidate e4c6d7e passes strict master 57/57. Its complete local sweep is
**1,653 PASS / 7 FAIL / 3 BLOCKED**, and its complete hosted sweep is
**1,648 PASS / 12 FAIL / 3 BLOCKED**, each across 1,663 rows with no input drift.
A complete sweep does not establish release acceptance: GitHub CI still fails.

The current [audit summary](evidence/final-completion/current-validation/pr101-wrapup-20261208/README.md)
and [target capability matrix](evidence/final-completion/current-validation/pr101-wrapup-20261208/TARGET_CAPABILITY_MATRIX.md)
preserve the measured software/timing failures, missing native CET and eight-core
qualification, absent TCC, local foreign-kernel limits, and retained
MenuetOS/Windows Store builders. Matching remote platform evidence has its
own exact compiler/image hashes and fixture scope.

## December 8 audit remediation: governing scope

This amendment resolves the audit's R-CONFLICT rows. Historical sections below
remain dated evidence; they do not certify this candidate or supersede these rules.

| Requirement | Governing interpretation |
| --- | --- |
| R-CONFLICT-TIMINGS | Keep startup (hello <=0.6 ms), end-to-end throughput (30 MB/s floor and 50 MB/s fleet goal), self-build/assembler parity, and the <=2 ms/1,000-line frontend goal as separate predicates. The historical 5.5 ms/1,000-line report is an observation, not a replacement ceiling. Optimizations and safety checks stay enabled. A missed goal remains failed. |
| R-CONFLICT-ALLOC-WIPE | Reclaimed/scope/task/free storage is wiped under the current allocator contract, including ordinary allocations. Secret storage additionally requires locked/non-dumpable pages, publication restrictions, scope retirement and guaranteed wipe. P0.8's permission to omit ordinary wiping is superseded by the stronger rule; no fast path may bypass secret wiping. |
| R-CONFLICT-INPUT-LIMIT | The 32 MiB limit applies to one physical source file. Expanded aggregate source uses growable bounded regions; the 200 MB scale fixture spans files. The 6.28 MB data figure is a historical fixed arena snapshot, not a source-file limit; there is no 4 MiB aggregate expansion cap. Allocation failure must fail closed with a diagnostic. |
| R-CONFLICT-COUNTS | Canonical conformance 233 and core profile 58 are independent suites. Corpus 82 retains its historical file identities and output/refusal oracles. Historical 131/155 source populations need their own manifests and cannot be claimed from either current suite. Library inventory is 230 direct plus 18 nonportable facades, with 498 transitive source pins; 233/240 are historical revisions. QNX is removed: 39 registered targets remain. |
| R-CONFLICT-TINY | The insecure historical tiny mode is removed. One hardened production mode requires W^X, PIE, DEP/NX and ASLR. The hardened 282-byte Z1 proof and ordinary size goals are separate fixtures, not permission to drop protections. |
| R-CONFLICT-CORE-INSTALL | Each installed compiler core must be <100,000 bytes. Complete backend packs and the full installation have separate sizes. Every loaded pack must still match its exact byte count and SHA-256, host and sealed execution policy. |
| R-CONFLICT-GRAMMAR | Zero sugar is mandatory. Legacy arrow bodies, for/switch sugar and former packed forms are rejected. match is a direct parser construct; its O(1) jump-table requirement remains a distinct obligation. |
| R-CONFLICT-TARGETS | Registration, build/emit, load, execute and native execution are distinct capabilities for each of 39 targets. Cross compilation and QEMU observations never certify a foreign native kernel. |
| R-CONFLICT-ARM-ARTIFACT | Preserve compilers/linux/compiler.old-cport and compilers/linux/arm64/compiler byte-for-byte at the audited baseline. The latter's full SHA-256 is 66bc69cc32b94138cbff6afc895d8c9b1030a46f982f6c1d540e50b8843c6002 (601,040 bytes); the former is 4a2861c3502b18a10a4dd44f2fa69701a107146a52d7afcfa6603c1b589314e7 (320,304 bytes). These identify retained bytes, not recovered proof of the plan's truncated digest. Build maintained ARM64 engines separately. |

The local runner is WSL2/Linux on Intel Core i3-10100, four physical cores
and eight logical CPUs. Native Intel CET/IBT/SHSTK acceptance is **BLOCKED**:
this 10th-generation CPU lacks the required CET hardware. Landing pads and
emulated architectural faults remain separate evidence. Eight-physical-core
3.5x scaling and contention qualification is **BLOCKED** on this runner;
retain correctness and measured performance without changing ceilings or
claiming that logical CPUs are physical cores. Historical local timing misses
remain observations, not hardware certification.

Native macOS, ARM64, Windows and BSD kernel execution is **UNVERIFIED locally**;
a current matching GitHub runner receipt is required for each. TCC comparison
is **BLOCKED locally** because TCC is absent. MenuetOS and windows/store current
source rebuilds are **BLOCKED** because maintained builders are absent: preserve
their existing packs, state their old identities and do not call them rebuilt.
An unavailable runner never counts as PASS. A complete 1,663-row sweep means
every row was observed; it does not mean 1,663 passes or native certification.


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

## December 7 audit checkout integrity correction

CI at `97b0db9` exposed two JSON receipts whose CRLF working-tree bytes had
been pinned although Git stored LF. Only those two files differ across the
complete pre-correction 3,340-input comparison. The repaired manifest passes
against an independent checkout; its generator now refuses noncanonical
checkout bytes, with an actual CRLF rejection control. Raw-byte verification
is unchanged. Native Windows security now passes on CI, as do both Apple
execution lanes. The hosted thread CPU result remains failed at 3.204327x
versus C's 3.252502x on four vCPUs; no timing threshold or workflow is changed.
The current 32-check nonperformance receipt retains all 132 input identities.
Performance and historical-source blockers below remain open. See
`current-validation/audit-checkout-repair-20261207/` for the raw correction,
input-continuity and hosted-run receipts. Final exact-head CI is still due.

## December 7 RC, CLI and native CI follow-through

Clean code commit `a34e05e` reproduces all three packaged cores, all three
backends and both macOS native compiler images exactly. Seven local RC
archives have verified SHA-256 inventories. These are artifact production
receipts, not release acceptance. Apple bundles are raw native compilers;
Windows ARM64 uses the x64 compiler under OS emulation with x64 Python;
the Wasm bundle contains Linux-x64-hosted cross compilers for ten profiles.
No native Windows ARM64 installer or Wasm-hosted compiler is claimed.

Linux and native Windows each pass the same 32-case installed CLI matrix.
Each host also passes three real loopback-HTTPS `sov upgrade` installations
with archive verification, a non-mutating check, and execution through both
aliases. A further clean-commit partial sweep passes 32/32 without input
drift, including installers 19/19, dynamic mark/slab memory controls, build-ID,
5,000-file/depth-256 imports, one million symbols, expanded params/blocks/
defers/calls, worker correctness and output/wipe controls.

CI run `47851175862` at promoted commit `3e6ba0f` qualifies current compiler
bytes on FreeBSD, OpenBSD, NetBSD and both macOS ISAs at 233/233 each.
Both native Apple language lanes also pass 137/137, and both native Apple
original-signature/security lanes pass. This supersedes the older `e13e25d`
receipts for those exact binaries. The two observed CI integration failures
were a retired Windows bootstrap source selection and a stale complete audit
manifest. The verifier now selects the promoted source, and native Windows
passes all 19 security/bootstrap checks; the refreshed portable audit passes
all six sections. Subsequent exact-head CI remains required.

Compiler performance and historical-source blockers remain exactly as listed
below. No new compiler tuning experiment, threshold change or promotion was
made in this follow-through. The final full local master/sweep, green final
CI, merge and Desktop sync are not claimed. Raw receipts and RC scope are in
`evidence/final-completion/current-validation/rc-cli-ci-closeout-20261207/`.

## December 7 coordinated promotion checkpoint

The maintained compiler at `bba4bcf` is now promoted into the registered
fleet. Thirty-seven target engines were rebuilt; `operating-systems/menuetos`
and `windows/store` retain their existing bytes because no maintained builder
is available. They are not represented as rebuilt from current source.
The Linux backend is 1,139,976 bytes, SHA-256
`5fb3ef28ff0aee1079027bba26b7428959c64e123169e017c0ec3abbd6d2699c`.
The Linux x64, ARM64 and Windows core sizes are 90,184 / 99,848 / 86,016 bytes.
The ARM64 limit was repaired by consolidating loader copy loops, removing
compiler-only hash chunk orchestration and sharing digest serialization.
Full pack SHA-256 and both hardware/software paths remain present. All three
cores satisfy the unchanged 100,000-byte ceiling. Driver/registry/library/
release pins and the baseline artifact lock were refreshed together once.

Targeted promoted qualification passes 17/17 checks without input drift,
including installers 19/19, P2.10 (16,640 exact bitcasts, 257 exact AXPY
results and matmul_f64), and all three local SovrenOS checks. Linux x64,
ARM64/QEMU and native Windows each pass 233/233 conformance. The Windows
native package check passes 6/6, its installed CLI gate passes, and its
core/backend each reproduce through three identical generations. All ten
registered Wasm profiles pass 137/137 module/generic/thread/semantic cases.
All twelve Apple profiles pass 137 compile/refusal controls, 83 structural
Mach-O images and four Linux/QEMU instruction controls each; these local
checks do not claim Apple kernel execution. The fresh fleet ledger is 39/39
emit/load with 13/13 available execution rows; 26 rows name other required
runners. BSD 233/233 and native Apple CI receipts at `e13e25d` remain
historical evidence until CI runs the promoted commit.

The current library population is 230 direct imports plus 18 explicitly
classified nonportable facades (248/248); both ISA public-surface audits
pass 230/230. All 498 transitive library sources are pinned, and all registry
checks pass. The suite file ceiling/literal-population checks pass. The
retained workload population is still 80/87: seven missing/retired historical
sources fail. This does not close the historical 131/155 population.
The repository-root runtime.sov is absent; active mirrors use tools/fast/rt.sov,
and stale builders refuse before reaching their historical root reads.
The guarded-page BTI pair passes under explicitly labelled QEMU emulation.

Release acceptance remains open. One fresh same-sweep measurement gives
57/64 domain predicates: HTTP64 passes, while five atomic timings, LZ4 random
and HTTP 1 MiB fail their unchanged ceilings. Packaged hello compilation is
3.310 ms (limit 0.600 ms); self-build is 39.478 ms versus the assembler's
2.948 ms (13.390x), and four-worker speedup is 1.907x (required 3.5x).
No timing threshold, workload or compiler performance experiment was changed.
No final full master/sweep, RC acceptance, exact-head CI success or merge is
claimed. Raw commands, samples, inventories, source-recovery failures and
receipts are in `evidence/final-completion/current-validation/promoted-closeout-20261207/`.

## December 7 completion work in progress

The dead-branch pass now leaves its scratch stream untouched until the first
fold, then materializes the unchanged prefix and applies its existing rewrite.
Private generations 3/4/5 and maintained 1/2 match at 1,139,976 bytes, SHA-256
`5fb3ef28ff0aee1079027bba26b7428959c64e123169e017c0ec3abbd6d2699c`.
The combined maintained verifier passes 736 optimizer cases, 512 bounds-driver
cases and 768 branch-state cases in each applicable source/native lane, with
edit controls and a separately detected missing-prefix mutant. Exact branch
state covers 12,607,488 bytes per lane; 306 cases fold and 462 stay unchanged.
Conformance remains 233/233, libraries 248/248 without drift, and all 21
range/trap/SSA checks pass. The matching owner TCC ratios are
0.317x/0.845x/0.946x. Paired self-build is 34.799 ms and jobs1/jobs4 are
2009.194/1036.582 ms (1.94x); startup, self-build, worker scaling, HTTP64 and
six atomic timing requirements remain open. Literal-delimiter and early-DCE
trials are rejected for negligible benefit and serial-worker regressions.
The active delimiter implementation is already a substituted SIMD kernel;
retained-source-only delimiter timings do not establish a native improvement.
See `current-validation/lazy-branch-checkpoint.json` and raw inventories,
receipts, reproduction scripts and exact retained-function diffs under
`current-validation/lazy-branch-qualification/`. These are pre-promotion
receipts; no full master or sweep qualification is claimed.

The bounds driver now uses the existing conservative backward-edge feature
summary to construct interval/label tables only when loop proofs need them.
Acyclic bodies retain range folding. Private generations 3/4/5 and maintained
generations 1/2 match at 1,139,976 bytes, SHA-256
`e6c630a17bcb97984183a3ab3268828fc3236f41e18c6d5391e70e9aae85fd75`.
The targeted owner TCC gate passes small/medium/large at 0.338x/0.840x/0.995x;
this supersedes the range-only failure below, with a narrow large-case margin.
Paired self-build is 34.592 ms; jobs1/jobs4 are 2024.694/1057.049 ms (1.92x).
Startup, self-build, worker scaling, HTTP64 and six atomic timing requirements
remain open. Correctness receipts cover 233 conformance, 248 library, 736
full-state optimizer cases per source/native lane, 768 range cases per
candidate mutation lane, 21 range/trap/forwarding checks and 512 complete-state
bounds-driver cases per baseline/candidate source/native lane. The latter
checks the real feature summary and identical eager-model loop-proof traces.
The combined verifier initially failed on missing fixture constants; after
fixing them, the new bounds oracle passed separately. No combined successful
run is claimed yet. The lazy row-walk predecessor remains rejected.
See `current-validation/feature-bce-checkpoint.json` and
`current-validation/feature-bce-qualification/`. These are pre-promotion
receipts; no full sweep or release qualification has occurred.

The range-fact pass now reads both operand bounds only for arithmetic
consumers. Literal, comparison, load and control rows retain their previous
state semantics. The maintained fixed point is 1,139,976 bytes, SHA-256
`11383767eacfd86208e2fedd7da0e2e32fecc318a622457b4ed03951241422d0`.
It passes 233 conformance cases, 248 library cases without input drift,
736 maintained full-state pass cases in each source/native lane, and 768
independent range cases in each of eight baseline/candidate/edit-control
lanes. Maintained regeneration reproduces the qualified private image.
Native paired large compilation improves from 7.922 ms to 7.728 ms, but the
separate owner TCC-large gate still fails at about 1.003x. Self-build is
34.801 ms; jobs4 speedup remains below 2x. These requirements stay open.
The companion copy-store branch is rejected after complete scanner
regeneration regresses worker throughput. Its initial inherited timings
used stale scanner guards and are not adopted qualification. Raw receipts
and exact private source diffs are in `current-validation/sparse-ir-qualification/`;
see `current-validation/range-consumers-checkpoint.json`. No promotion or
complete sweep has occurred.

The contention verifier now recognizes complete 64-bit memory XADD encodings
with every REX register bit. GNU assembler supplies 192 independent valid
instructions, including 96 high-register forms; 1,918 truncated or invalid
encodings are refused. The workload, timing rules and 1.0 parity ceilings
are unchanged. A private emitted high-register worker passes all eight owner
correctness rows. Raw receipts: `current-validation/atomic-lowering-private/`.

The expanded private atomic lowering trial remains rejected. It removes about
24% of isolated loop time, retains checked-sum traps and passes 924 exact
counter-at-trap controls, 233 conformance, 248 library and 256 full-state
checks on the recorded pre-bound image. A later bounded image retains a
five-generation fixed point but still regresses compiler throughput; the
201-sample atomic report fails six of eight parity predicates. None of these
compiler changes is adopted. See `current-validation/atomic-direct-lowering-rejected.json`.

A private authenticated anonymous-snapshot ELF transfer also fails startup:
1.586 ms with word stores and 1.684 ms with the smaller hex initializer,
against 0.600 ms. Exact hello images and execution agree, but the word-store
core is 118,296 bytes. Both mapper variants are discarded; maintained loader
authentication and dispatch are unchanged. See `current-validation/mapped-loader-rejected.json`.

Socket address temporaries are now freed after bind/connect on both success
and failure. Two word stores replace byte-by-byte address clearing. Native
x64 and ARM64 QEMU each pass 256 independent byte layouts, allocator reuse
controls, syscall failure paths and CAP_NET denials. The previous source
fails the same reuse control. HTTP64 remains open: this targeted 15-sample
run is 1.00105x GCC, above its unchanged 1.0 ceiling. Receipts are in
`current-validation/socket-address-release/`; no driver/pin promotion occurred.

The current private compiler passes all sixteen Goose workloads against fresh
C, JavaScript and Python implementations on native x64 and ARM64 QEMU, with
three executions per implementation (Goose-48 references on each lane).
Receipt: `current-validation/completion-goose48-current.json`.

The fresh private 64-row domain validator passes 57/64 predicates with no input
drift. Regex, LZ4 and TLS qualify. The HTTP 64-byte row and six atomic
contention parity rows still exceed their unchanged ceilings. These remain
additional performance requirements before promotion; independent correctness
oracles pass in all four domains. Full same-sweep qualification remains due
on the final promoted artifacts. Raw reports are in
`current-validation/completion-domains-current/`.

The current private SovrenOS smoke, protected-program and extended-ABI
checks pass under a real emulated kernel with separately pinned compiler,
legacy runtime and kernel inputs. The repository's retired root runtime stays
absent. The ARM64 BTI control passes with a valid landing pad and raises SIGILL
without it under QEMU `-cpu max`; this is explicitly emulated enforcement.
Receipts: `current-validation/completion-sovrenos-current.json` and
`current-validation/completion-bti-emulated.json`.

Private authentication trials do not close packaged startup. Eight-lane
AVX2 SHA-256 takes 0.739 ms for the 1,139,976-byte current backend. A private
BLAKE3 loader passes 219 independent input sizes through both portable and
CPU-selected paths, but complete packaged hello compilation is 1.333 ms
against the unchanged 0.600 ms limit (paired SHA-256 loader: 3.210 ms).
Both trials are rejected; maintained loader authentication, drivers and pins
retain their existing implementation. See
`current-validation/parallel-authentication-rejected.json`.

The private ARM64 frontend now expands sibling `mod` imports and resolves
qualified public declarations with separate module ownership. The shared
cross-platform language inventory has 137 cases, including nested modules,
public generics, module-local field access and distinct secret-flow owners.
All 137 cases pass natively on Linux x64 and under ARM64 QEMU. Both private
compilers reach a fixed point and pass 233 canonical conformance cases each.
All twelve Apple profiles compile/refuse the same 137 cases and retain four
Mach-O payload controls each. Full driver/pin promotion remains pending.
See current-validation/modules-checkpoint.json and its raw receipts.

The private Apple writer emits dyld bindings for a pthread adapter, with
pthread-specific runtime state, guarded worker stacks and read-only import
storage after initialization. The production adapter passes 640 workers and
6.4 million isolated TLS reads on each of native x64 Linux and ARM64 QEMU.
Native macOS ARM64 and x64 now each pass all 137 shared language contracts
and three identical self-build generations at `e13e25d`. This includes all 25
thread/channel cases on the native macOS kernel and dyld. The ARM64 bridge
starts on a 4 KiB boundary, preserving its linked ADRP/ADD function addresses.
CI run 47804535669 completed both execution jobs successfully; its earlier
ARM64 attempt received no runner. Raw receipts are retained in
`current-validation/completion-native-apple-e13/`.

The private Windows backend now provides real VirtualLock protection, WER
memory exclusions, restricted process access and protected alternate stacks.
Native execution passes secret scalar/aggregate publication, alternate-stack
handler execution, fatal-fault cleanup, 600 sequential secret workers and
13 process-access controls. Independent working-set queries confirm locked
secret pages. The verifier disables its own enabled debug privilege before
testing unprivileged access; trusted existing handles and enabled debug
privilege remain outside this boundary. WER protection uses the documented
exclusion API; no complete Windows dump-equivalence claim is made.

The shared x86-64 and ARM64 runtimes now keep secret handler state in each
worker's TLS, separate from structured-scope/future state, and retire the
worker's action block and alternate stack. Concurrent parent/worker controls
and 600-worker retirement checks pass natively and under ARM64 QEMU.
The private Linux fixed point retains all 1,014 native implementations,
four template recovery controls, 256 complete-state cases per lane,
233 conformance cases, 248 library cases and 25 thread cases.
See current-validation/windows-secrets-checkpoint.json. Promotion, complete
performance qualification, Apple loader scope and final merge remain pending.


The private Wasm fleet now passes all 137 maintained language cases in each
of ten profiles (1,370 total), including modules, generics, threads and
exceptions. A private static memory guard checks scalar, vector, stack, REP
and atomic accesses against protected page permissions. All 220 independent
native-instruction guard controls pass across the ten profiles. Four engine
workers retain all 4,000 atomic updates. The writer also retains dense enum
dispatch targets and f32 arithmetic/conversions, and constructs the current
code-before-data ELF layout without string terminator corruption. Node and
WASI provide cooperative guest threads with TLS and completion-ID wakeups;
this does not claim native OS threads. Component commands expose binary
success/error status. Both maintained generators reproduce their exact
bytes. The CI Wasm lane now executes its program and retains this wider
language/protection coverage. See current-validation/wasm-checkpoint.json.
Final promotion and clean-commit qualification remain pending.

Private fleet regeneration exposed and fixed an absent native-template table
read during derived compiler self-build, plus stale x64 shared-object header
and dynamic-table offsets. The new private compiler reaches the compact fixed
point and passes all four template storage/recovery checks, 233 canonical
conformance cases and 248 library checks. All 35 private target builds pass
their recorded structural/smoke scopes. Real shared-object loading passes on
x64 and ARM64 QEMU; native Windows passes its fixed point, five platform cases,
and 8 module / 41 generic / 25 thread / 42 semantic cases. See
`current-validation/fleet-derived-checkpoint.json` and its raw receipts.
These checks precede promotion; Apple loader and full Wasm language/thread
qualification remain separate requirements.


The private Windows backend now implements native `spawn`/`join`, typed
channels, allocator/exception TLS through Win32 TLS slots, and sibling
`mod` imports with Windows path separators. Native Windows execution passes
8 module cases, 41 generic cases, 25 thread/channel cases and 42 exception/
semantic cases. All emitted images pass the PE hardening inspector; native
self-build generations match. Platform argv/entropy/filesystem controls also
pass. These are private implementation receipts, preceding final promotion.
A subsequent private protection implementation closes the expanded probe's
secret aggregate refusal, as documented above. See
`current-validation/windows-threads-checkpoint.json` and
`current-validation/windows-expanded-values-open.json`.


The targeted `acceptance-cfi-hardware` sweep now passes with explicitly
emulated x86-64 architectural CET enforcement in Bochs. Eight executions
cover valid and invalid IBT and SHSTK control flow with enforcement enabled
and disabled. Invalid enabled flows raise #CP vector 21 with error codes 3
(IBT) and 1 (near return); disabled controls return normally. The native
i3-10100/WSL observation still reports no hardware IBT/SHSTK. This qualifies
the permitted emulation scope, not native Linux user-mode enforcement.
The emulator source is pinned; hosted CI builds it before running the gate.

Receipt: `evidence/final-completion/current-validation/cet-emulated-selected.json`.
The unfinished value-length inlining trial was completed privately, measured,
and rejected without promoting compiler or driver bytes. Startup, self-build,
large TCC parity and four-worker scaling remain open. E27 explicitly budgets
each packaged core at 100,000 bytes; complete backend and installation sizes
are reported separately and exceed that budget. Final driver/pin promotion,
full qualification and PR #100 merge have not occurred.

The byte regex library now uses a bounded DFA for graphs of at most 64
nodes and at most 256 subset states, with the original Thompson matcher
retained for larger graphs or overflow. Its initial-state skip filter passes
4,485 DFA/NFA comparisons per ISA on x86-64 and ARM64 QEMU, including forced
scalar filtering and inaccessible pages immediately after every input.
All six unchanged regex timing rows pass locally against glibc. These are
targeted source measurements; final promoted-artifact qualification is pending.
Receipts: `evidence/final-completion/current-validation/regex-dfa-*.json`.

LZ4 now passes both unchanged local pack/unpack timing rows, at 0.889x
(repetitive) and 0.956x (random) liblz4 in the qualified nine-sample run.
It passes 1,213 guarded span/codec checks per ISA with independent liblz4
cross-decoding, including overlapping match distances and truncated extensions.
These checks exposed an ARM64 bit-count composition defect: the lowering path
could reuse the operand SSA value after emitting ctz/clz/popcount. These
unrepresented operations now preserve the existing emitted path, matching x86.
The new arithmetic-composition controls pass on both ISAs. Exact receipts
are in current-validation/lz4-*.json and arm-bitcount-composition.json.
Final promoted-driver qualification remains pending.

TLS1.2 stages ClientKeyExchange with CCS/Finished in one client flight,
removing a measured delayed-ACK gap. GCM authentication and decryption share
one operation-owned context, and plaintext remains unpublished on tag failure.
Public RSA setup uses the exact R-n shortcut only for full-width moduli and
skips leading zero exponent bits. All six local transport timing rows pass;
1 MiB TLS1.2/TLS1.3 ratios are 1.80x/1.92x. Both ISAs pass 324 independent
public modular-power controls and all 197 applicable GCM Wycheproof cases.
The emitted GCM secret-taint and throughput checks pass. HTTP parity has a
narrow margin and remains subject to final-artifact requalification.

The coalesced TLS1.2 finish helper now reads its stage-owned transcript
length from the existing context, keeping its ordinary ABI within ARM64's
seven-parameter limit. Fresh live OpenSSL TLS1.2 checks pass on x86-64 and
ARM64 QEMU, including 512-byte fragmentation and hostname/trust rejection.
Receipt: current-validation/tls12-finish-abi.json. The atomic CALL-IR and
general accumulator-promotion trial was discarded after its contention
measurements showed no stable gain; its receipts and source identities are
preserved in current-validation/atomic-ir-rejected.json.

## December 3 checkpoint

Updated December 3, 2026 (Asia/Baku), on branch `agent/full-completion` at
revision `23f8425b8a5a26792e8558ecfda5dae23ca62bd0`, provenance `dirty=[]`.
This records the completion pass, not a release qualification.

The final clean-commit master is **57/57 PASS / 0 FAIL / 0 UNVERIFIED** in
**195.55 s**: E1 **4.270 ms** (ceiling 5.15 ms; 4,240 range cases), E4
**29.795 ms** (ceiling 30 ms; all 540,818 page-boundary and forward-overlap
cases pass) and T1 **33.902 MB/s / 54.342 ms** (floor 30 MB/s). E4 is at this
four-core WSL host's memory-bandwidth wall: earlier clean runs failed at
30.478/30.736/31.030/31.082 ms and standalone passes were 29.878/29.886 ms, so
pass/fail is load-dependent. No benchmark was special-cased, no guard skipped,
no speed flag or cache shortcut used.

The complete final cold sweep is **1,570 / 1,629 PASS, 59 FAIL** with
`complete_sweep=true`, `input_drift=false`, `pass_all=false`; every row was
executed and nothing is waived. This pass regenerated the derived generators
(`kernels_compiler_algorithms.inc`, 1000 algorithms; native pass templates,
569,312 B), all driver packs and `compilers/registry.json` (39 entries,
`stale=0`), and `release-files.json` (494 library pins / 68 release files /
3 profiles; `--check` exit 0). The sweep now forwards per-row timeouts instead
of truncating children at 15 s, so cross-fleet completes **11/11 facades**
(22.65 s), and its per-check cap is 300 s.

The self-hosted cores are **87,426 B Linux x64**, **99,216 B Linux ARM64**, and
**76,288 B Windows PE**, each below the unchanged 100,000 B ceiling. The native
conformance oracle passes **233/233 x86-64 and 233/233 ARM64 (QEMU emulated)**,
the retained corpus passes **82/82** (75 executed with pinned image/stdout, 7
retained legacy refusals), the 39-target language certificate inventory passes
**39/39 dispatches** with **41 packs**, the lock passes with **60 artifacts**,
the no-cache source review passes with **51 reviewed constructs unchanged**,
and both exact core AND full-backend bootstrap chains pass on x86-64 and ARM64
QEMU. The root legacy `runtime.sov` is deleted; the production runtime is
`tools/fast/rt.sov`.

Twenty fast optimizer-marker checks remain red and are not counted as passing:
`booljoins` (passes in isolation, fails under the loaded suite), `matrixi64`,
`gemm`, `trigdispatch`, the four `stencil` widths, `loop_unroll`,
`affine_wrap`, `buf_append`, `record_specialization`,
`readonly_call_motion`, `call_sites`, `text_lifetime`, `byte_count`,
`fnv_uniform`, `lowering_barriers`, `printbuffer`, and `keyword_ids`. They
need a dedicated optimizer investigation. The complete final cold sweep ran to
completion: **1,570 PASS / 59 FAIL of 1,629 attempted** with
`complete_sweep=true`, `pass_all=false`; no failing row is waived. The
historical baseline was 1,703/1,703 attempted with 1,548 PASS / 155 FAIL. No
full-suite PASS is claimed.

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


## December 8 verified source adoption

The maintained x64 compiler now uses the qualified dense-buffer huge-page
advice and ordinary effectful IR lowering for inline atomics. The candidate
is 1,152,296 bytes, SHA-256
`f12ae0deb30d9ece7e0e8c66854b2441ed385aa3a539e1325e1b8bd5410d156a`.
The allocator passes 256 complete-state source/native/bootstrap cases. Atomic
ordering and overflow checks pass 2,376 scalar-oracle cases through both native
and source-only compilers, with identical emitted images. The source bootstrap
regenerates the exact native fixed point; 58/58 native conformance cases,
82 full-compiler analysis cases in four lanes, and dependency guard controls pass.
The selected source and templates were regenerated with the maintained generators.

This checkpoint also commits the previously qualified large-copy/cache policy,
list-publication lifetime fix, complete 155-source classification gate
(139 executions and 16 intentional refusals), pinned local SovrenOS inputs,
foreign-backend verifier corrections and CI dependency/tracer fixes. Historical
131-source executions are not reconstructed or claimed. Earlier receipts keep
their original input identities. The 41 red sweep IDs from the exact db8ea0b
CI run are retained for the next promoted-build check; startup, self-build,
scaling and domain acceptance remain open until that fresh run. Driver promotion,
new-commit CI and master results are recorded separately. Raw adoption receipts:
`evidence/final-completion/current-validation/promotion-20261208-atomic/`.


The December 8 adoption is now installed in all 37 maintained target engines
and the three host cores. The x64 backend hash matches the qualified candidate.
Core sizes are 90,184 bytes (Linux x64), 99,848 bytes (Linux ARM64), and 86,528
bytes (Windows x64). The fresh fleet emits and loads 39/39 registered targets,
with 13/13 available executions passing; 26 targets name their required runners.
MenuetOS and Windows Store preserve their prior images because no maintained
builder exists. Registry/library/release pins, the artifact lock and the
changed-input regression timing baseline were refreshed together once.
The absolute performance ceilings remain unchanged. The next measurement is
the 41 red db8ea0b sweep checks and their required fresh aggregate samples,
followed by an unfrozen master gate on this committed build.
