# Modular compiler driver packaging qualification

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

November 29, 2026. Baseline: merged PR #95, `78f29cdcf28cb37338733db90bc1381a2fd19408`.
Branch: `compiler/modular-driver-packs`.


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

Current promoted size inventory: 41 pack files total **50,852,296 bytes**;
39 unique complete images total **49,621,528 bytes**;
XZ preset 6 over those images is **4,084,480 bytes**.
The complete Linux backend is **1,139,976 bytes**; reversible-filter LZMA1
is **343,915 bytes**, plus a nine-byte experimental envelope. Compression is
a measured distribution property and does not change production authentication
or the executable/installed sizes. This supersedes the older table below.

## December 7 optimizer qualification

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

## December 7 native Apple qualification

Native macOS ARM64 and x64 each pass 137/137 current language contracts,
including 25/25 thread/channel cases, and three byte-identical self-build
generations at revision `e13e25d`. The ARM64 pthread bridge now starts on a
4 KiB boundary so local ADRP/ADD function addresses match the linked origin.
[CI run 47804535669](https://github.com/BMBOMICH/sovren/actions/runs/47804535669)
contains both passing execution jobs. An earlier ARM64 attempt was cancelled
before a runner was acquired; it is not counted as executed evidence. Exact
JSON receipts and hashes are in
`evidence/final-completion/current-validation/completion-native-apple-e13.json`
and its adjacent raw-receipt directory. This qualifies the private source
revision; coordinated driver/pin promotion and final qualification are pending.

Loader performance is still open. A private eight-lane SHA-256 kernel takes
0.739 ms just to hash the 1,139,976-byte current backend. A separate private
BLAKE3 loader reduces complete packaged hello compilation from 3.210 ms to
1.333 ms in 21 rotating native-child trials, but exceeds the 0.600 ms limit.
Its relocated kernel matches an independent oracle on 219 input sizes through
CPU-selected and portable paths, including the 64 MiB size bound and capacity
refusals. Neither authentication trial is adopted. The existing full SHA-256,
read lease, sealed snapshot and descriptor execution protections remain in
production sources. See `current-validation/parallel-authentication-rejected.json`.

A later private in-process ELF transfer authenticates a complete anonymous
snapshot before executable permissions, but does not improve startup. Fresh
owner-launcher medians are 1.586 ms with word initialization (118,296 core
bytes) and 1.684 ms with hex initialization (83,632 bytes). The paired private
BLAKE3 exec loader takes 1.518 ms in this batch. Output images and hello
execution match; wider mapper qualification was not attempted after the
failed budget. Both mapper variants are discarded without production edits.
See `current-validation/mapped-loader-rejected.json` and its raw timing JSON.

## December 7 E27 budget decision and exact byte inventory

For E27, the accepted packaging baseline is **100,000 bytes per core
executable**. A core discovers the installation, authenticates a complete
backend, and dispatches it; the backend contains the frontend, optimizers,
emitters and runners. The complete compiler distribution and installed
profiles exceed 100,000 bytes. This explicitly resolves the core-only
rebaseline; it does not claim that splitting files makes a complete compiler
fit the original whole-compiler budget. Complete-backend size remains a
separate reported measurement, and neither compression nor deduplication
changes the executable bytes that must be authenticated before execution.

The reproducible command is `python3 -B tools/verification/size_inventory.py`.
It records each file's SHA-256, exact lengths, compression parameters and
round-trip checks. This snapshot precedes final driver promotion and must be
refreshed with the final artifacts. The raw receipt is
`evidence/final-completion/current-validation/size-inventory.json`.

| Current artifact | Exact bytes |
| --- | ---: |
| `compilers/linux/compiler` | 87,934 |
| `compilers/linux/arm64/compiler.arm64` | 99,976 |
| `compilers/windows/compiler.exe` | 76,800 |
| Complete Linux x64 backend | 1,419,940 |
| All 41 pack files | 49,517,334 |
| 39 unique complete pack images | 48,384,197 |
| Deduplicated pack images compressed with XZ preset 6 | 3,962,072 |
| Full Linux backend compressed with reversible filters and LZMA1 | 598,466 |
| `linux-arm64` selected installed payload (508 files) | 4,901,331 |
| `linux-x64` selected installed payload (571 files) | 53,797,910 |
| `windows-x64` selected installed payload (511 files) | 5,353,137 |

Installed payload totals include all selected core/runtime/pack files, common
metadata/tooling, and every pinned library source. They exclude generated
launcher shims, installation metadata, filesystem allocation and the Python
interpreter. XZ is measured over unique complete images sorted by SHA-256 and
concatenated once, without archive overhead. The LZMA measurement includes the
entire backend image before reversible filtering; its nine-byte experimental
envelope is reported separately. Neither compressed result is the production
package format. These measurements certify byte accounting only.

## Result and scope

All three core executables meet the unchanged 100,000-byte ceiling. The final
master is **55 PASS / 2 FAIL / 0 UNVERIFIED**, exit 1, in 190.72 seconds.
The requested packaging, allocation, conformance, bootstrap, T1, E1, Z1 and
crypto/TLS conditions pass. Global release qualification remains incomplete:
E4 and the native target-fleet ledger are still open. No gate or threshold was
waived or reclassified to obtain this result.

| Core | Bytes | SHA-256 |
| --- | ---: | --- |
| linux-x64 | 87,434 | `ac2eee0d66b599f38ec769b4064dcb0167ac548142136cbddb72dec56dd9a58e` |
| linux-arm64 | 99,216 | `1c313010018e6d714e75943c3c8e880135d6af818fedceb1da9c979006682246` |
| win-x64 | 76,288 | `1067afa4c02eff629f8ce4ce6cd96819ebdca64c37c74a4c561891b3fa88adc4` |

The **41 native-image-v1 executable packs total
49,417,326 B**. They contain the **complete frontend,
optimizers, emitters, OS templates and original runners**, not only foreign OS
tables. The size budget applies to the cores, not the complete installation.
Linux x64 dispatches all 39 retained target engines; native ARM64 and Windows
cores load their matching native engines. This does not certify native kernel
execution on every target. No C compiler, linker or downloaded engine is needed
during ordinary compilation, and packs are not cached translations of sources.

## Maintained implementation

`tools/fast/core_driver.in.sov` is the maintained Sovren loader.
`tools/fast/driver_packs.py` generates the three host sources from it, the pinned
pack index and maintained SHA-256 functions. The core resolves one installation,
selects an engine, preserves arguments and loads that engine on demand. Help
and version work without packs; missing or invalid packs fail closed.

Linux validates the exact opened FD under a read lease and executes the same
FD. Without a lease, it hashes and executes a sealed memfd snapshot. A normal
user cannot lease a root-owned pack; when RLIMIT_FSIZE also prevents a snapshot,
the x64 fallback forks a TRACEME child stopped by the kernel's exec trap before
its first backend instruction. The parent enables EXITKILL, rehashes the FD
under executable write-denial, then detaches. The child sets parent-death
SIGKILL and checks its original parent to close the setup race. Failure kills
and reaps the child; exit status is propagated. No file-size limit is raised
and no persisted extraction file is created.

The generated loader-only runtime adds only TRACEME, SETOPTIONS and DETACH.
ATTACH/PEEK/POKE remain forbidden. The full backend installs ordinary policy
before processing source, and executed user programs still get EPERM for
TRACEME. Rebuilding the x64 loader uses the maintenance flag
`--driver-core --unsafe --allow-fs`, which refuses missing permissions. Normal
compilation and full-backend bootstrap retain the ordinary runtime and default
passes. The public source entry and bootstrap script prove both components.
Ordinary `tools/fast/rt.sov` is unchanged.

ARM64 explicit-QEMU fallback preserves installation discovery outside the repo
and marks the inherited FD CLOEXEC. Windows holds a share-read-only handle
through verification and CreateProcessW, denying pack writes/replacement.
Missing, truncated, modified and wrong-host packs fail closed. Linux also
checks symlinks, FIFOs, directories and the immutable-snapshot path.

Registry checks refresh and verify driver_pack/native_driver_pack digests;
negative controls detect stale pins. Release profiles include the selected
host's engine packs and necessary runtime files. The master lock pins 60 core,
engine, source and runtime artifacts. The no-cache source tripwire covers the
new maintained loader sources. No ordinary optimization default was reduced.

## Executed evidence

- [Full master](../../tools/fast/evidence/driver-split-2026-11-29/master.json): 55 PASS / 2 FAIL, including both size
  gates, P2.4, 233/233 per Linux lane and full-system ARM64 seccomp.
- [Core and backend proof](../../tools/fast/evidence/driver-split-2026-11-29/driver-packs.json): separate exact
  shipped = gen1 = gen2 = gen3 on x64 and ARM64 QEMU, 39 target dispatches,
  CLI behavior and immutable-execution controls. `bootstrap.sh` also passes
  all four Linux core/backend chains.
- [Loader runtime](../../tools/fast/evidence/driver-split-2026-11-29/driver-runtime.json): ordinary independent syscall
  oracle, four exhaustive driver-policy oracles, real UID 65534 with root-owned
  packs and a 1 MiB limit, refusal before detach, ordinary user-policy refusal
  and exit-status propagation.
- [Allocation/vector proof](../../tools/fast/evidence/driver-split-2026-11-29/register-vector-allocation.json): 14 x86 /
  27 ARM64 GPR homes, ABI/call clobber banks, coalescing, spill costs, XMM and
  fourteen YMM homes with pressure spills, alias/CPU guards and scalar fallbacks.
- [Canonical conformance](../../tools/fast/evidence/driver-split-2026-11-29/conformance-233.json): 233/233 x64 and
  233/233 ARM64 QEMU; 210 executions, 11 traps, 12 rejections per lane.
- [T1](../../tools/fast/evidence/T1-2026-11-29.json): **31.773602 decimal MB/s**,
  **57.767200 ms**, 11 fresh processes over 1,835,472 source
  bytes, all default passes, no drift. Every output equals the shipped full
  backend. The command compiles `native_core.sov`, not the loader, with only
  existing `--unsafe --allow-fs` self-host permissions.
- [E1](../../tools/fast/evidence/driver-split-2026-11-29/E1-final.json): **4.966400 ms <=5.15 ms**, seven samples per
  lane and 4,240 independent integer-range cases. Earlier noisy failures and
  the PR #95 identical-output control are retained.
- [Z1](../../tools/fast/evidence/driver-split-2026-11-29/Z1.json): 282-byte executable with regular security controls.
- [Crypto/TLS](../../tools/fast/evidence/driver-split-2026-11-29/crypto-367.json): **367/367** exact `crypto-closeout-*`
  checks, no input drift, runner exit 0. `complete_sweep` and `pass_all` remain
  false because `--only` selected a subset of the full inventory. This is not
  a new complete cold release sweep or independent cryptographic audit.
- [Compiler components](../../tools/fast/evidence/driver-split-2026-11-29/components.json): 34/34, including canonical
  generators, independent source/native helpers, allocation and edited guards.
- [Installers](../../tools/fast/evidence/driver-split-2026-11-29/installers.json): 19/19. [Flat packaging](../../tools/fast/evidence/driver-split-2026-11-29/flat-packaging.json)
  retains separate core/backend generations and W^X/PIE/NX checks.
- [Windows kernel](../../tools/fast/evidence/driver-split-2026-11-29/windows-native.json): three exact generations of
  both core and full engine, quoted/Unicode argv, files, entropy, negative
  controls, W^X, DEP/ASLR/high entropy and CFG. The separate 2 KiB hello goal
  remains unmet and is not claimed by this qualification.

## Remaining failures and reproducibility

E4 remains **33.609200 ms >30 ms**, although all 540,818 guarded copy cases pass.
The native fleet ledger remains **2/39** qualified lanes. Both failures predate
this packaging change and remain FAIL in the master. No allowlist or budget
was changed to merge this bounded work.

Earlier failing timings, incomplete input-drift master runs, aborted crypto
receipts and the initial unprivileged SIGXFSZ regression remain in the same
evidence directory. They do not count as passing final evidence. The final
367-check subset ran after freezing source, binaries, registry, release pins
and timing lock. Scope/report and manifest updates do not change those inputs.
There is no physical ARM64 or universal foreign-kernel certification claim.

Both `FINAL_SHA256_MANIFEST.md` and `security/audit/manifest.json` are regenerated
for the staged inventory and checked before merge:

```sh
python3 -B tools/final_manifest.py --check
python3 -B security/audit/verify.py --profile manifest --output /tmp/manifest-audit.json
```

The audit output stays outside tracked inventory to avoid a hash cycle.
Hash matching establishes input identity, not correctness.


## December 2 completion refresh

The driver packs, corpus pins and language ledger were regenerated from the
modular sources on branch `agent/full-completion`. Two non-semantic defects in
the build tooling were fixed: seven generators relied on
`objcopy -O binary --only-section=.text ... /dev/stdout`, which returns zero
bytes on this host, so they now write a real temporary file and read it back.
Those zero-byte blobs had been silently accepted by stale generated-text
checks. The root `runtime.sov` legacy copy was removed; the source snapshot and
no-cache inventory now hash `tools/fast/rt.sov`, the production runtime.

After regeneration the master is **56 PASS / 1 FAIL**: only E4 remains, at
36.716 ms against the absolute 30 ms ceiling, while all 540,818 guarded copy
cases pass. The accepted run also records **E1 at 5.093 ms** and **T1 at
33.913 MB/s**. E1 is load-sensitive: three separate standalone runs were
5.768-6.029 ms, and two later clean-commit master repeats were 55/2
(E1/E4) and 55/2 (a transient ARM64 QEMU canary trap plus E4). Those repeats
do not invalidate the 56/1 receipt, but they bound its reproducibility on this
four-core WSL host. Conformance is **58/58 x86-64 and 58/58 ARM64 QEMU**, the
retained corpus is **82/82**, and the language fleet ledger is rebuilt.
Twenty fast optimizer-marker checks remain red; the full cold sweep was not
completed, so `complete_sweep` and `pass_all` are false. The previous 55/2
result and its differing failure set (language-fleet/E4) remain historical
evidence; they are not relabeled as this run.

Raw master, T1, E4, conformance and fleet receipts are under
`evidence/final-completion/`. Hash identity is not independent security
certification, and QEMU execution is not a native ARM64 throughput claim.

## December 7 targeted CET enforcement

The host observation remains negative for hardware IBT and SHSTK. The
acceptance gate now permits the explicitly requested emulation scope using a
pinned CET-enabled Bochs build. Its full-system monitor sets CR4.CET and
IA32_S_CET, creates a read-only dirty shadow-stack page, and verifies actual
#CP vector/error delivery for a missing ENDBR64 and a corrupted near return.
The same violations execute with CET disabled; valid calls and returns pass
in both modes. All eight executions pass. This is architectural enforcement
at CPL0 under CPU emulation; native Linux user-mode enforcement is not claimed.
The x86 probe and ARM64 BTI qualification retain separate execution scopes.

The selected sweep receipt is
`evidence/final-completion/current-validation/cet-emulated-selected.json`.
Standard Ubuntu CI provisions the emulator for the dedicated CET check and
the complete cold suite. The hardware lanes remain opt-in.


## December 7 bounded regex qualification

The maintained regex library uses a bounded subset DFA with Thompson fallback
above 64 NFA nodes or 256 subsets. A candidate filter skips only bytes proven
to leave the exact initial subset unchanged and unaccepted. Existing x86 byte
find is guarded by its CPU/OS probe; foreign targets and forced-scalar controls
use integer filtering. The existing feature-probe fallback is shared in mem,
including crypto imports without duplicate library definitions.

The two ISAs each pass 4,485 differential comparisons with guard pages,
absolute anchors, binary bytes, node-boundary and subset-overflow controls.
All six retained glibc timing predicates pass in the local targeted run.
Selected sweep and exact raw measurements are in current-validation under
regex-dfa-*.json. No driver/pin promotion or final-suite qualification is claimed.


## December 7 LZ4 and ARM64 bit-count qualification

LZ4 uses bounded adaptive search, fixed-span common-prefix comparison,
bulk extension bytes, temporal literal copies and disjoint prefix growth for
overlapping matches. The encoder releases its 16 KiB scratch dictionary.
The unchanged nine-sample pack/unpack fixtures measure 0.889x and 0.956x
liblz4. Both ISAs pass 1,213 guard-page checks, covering input/output ends,
extension runs, capacities, match widths and independent cross-decoding.

These checks caught an ARM64 lowering defect in arithmetic around bit-count
intrinsics. Because the current IR has no bit-count opcode, those operations
now mark the emitted result opaque, as the x86 path already does. Separate
ctz/clz/popcount arithmetic controls pass on both ISAs. The exact targeted
receipts are current-validation/lz4-*.json and arm-bitcount-composition.json.
Driver promotion and full qualification have not occurred.


## December 7 transport qualification

The TLS1.2 client now sends its complete client handshake flight together,
avoiding the observed delayed-ACK gap between ClientKeyExchange and Finished.
GCM keeps one context through authentication and decryption, writes plaintext
only after a successful tag check, and releases the operation's native pages.
Public Montgomery setup computes R mod n directly as R-n only when n>=R/2;
leading zero exponent bits require no squaring. All temporary limb arrays
are released. No private RSA operations are supported.

The targeted security sweep passes 10/10; both ISAs pass all 197 applicable
GCM Wycheproof cases and 324 Python modular-power differentials. Executed
GCM secret-taint is clear and throughput is 1.322x OpenSSL. All six retained
HTTP/TLS timing rows pass locally (large TLS1.2 1.80x, TLS1.3 1.92x).
HTTP parity has a narrow margin. Raw current-validation/transport-* receipts
are targeted source evidence; final promoted-driver qualification is pending.


## December 7 Windows secret protection

Private native Windows qualification now covers VirtualLock, WER exclusions,
restricted process handles, alternate-stack execution, terminal fault cleanup
and 600-worker retirement. The shared runtime assigns secret handler state
to TLS fields beyond structured-scope and future state; x86-64 and ARM64 QEMU
both pass concurrent and repeated secret-worker checks. The native Windows
compiler remains a byte-identical fixed point. No shipped driver/pin
promotion or release qualification is claimed by these private receipts.
See evidence/final-completion/current-validation/windows-secrets-checkpoint.json.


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
