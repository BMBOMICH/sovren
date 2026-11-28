# Sovren final independent master-plan audit — November 28, 2026

Audited origin/main: `ffc4c8341910ebeeb134d4893b1e1761e04f4c9a` (R11 merge PR #88). Cleanup changes paths, metadata and verification tooling; it does not replace compiler/runtime source or executable bytes.

## Result

**28/70 verified within stated scope (40.0% strict completion); 33/70 partially passed or scope bounded; 9/70 missed.**

Optional progress accounting is **63.6%** using Verified=1, Partial=0.5, Missed=0. This is a transparent audit convention, not a scientific product-completeness or security score. The duplicate phase and N01–N50 ledgers below do not inflate the denominator. Physical platform/security qualification is not implied by an emulated passing fixture.

The full strict master gate passed **42 checks, zero failures, two UNVERIFIED** in **279.82 seconds**. Fresh canonical conformance is **233/233 x64 and 233/233 QEMU ARM**. Fresh crypto/TLS is **367/367**. Those gates do not enforce every speed/size goal: array reduction, tiny ELF size, compiler sizes, translation and other ceilings remain open.

## Provenance and method

- Fetched origin/main, inspected actual files/git history, parsed JSON receipts, compared 1,829 directly resolvable hash references across 85 dated receipts, and ran fresh processes. Older hashes are historical even when an old receipt says VERIFIED.
- Both plan bodies are present in the tracked combined `docs/archive/04_MASTER_PLAN.md`; origin/main has no separate `MASTER_PLAN.md`. The supplied pasted reference was compared as the original planning contract. Revised Phase 3 numbering and original versus revised format-floor goals are identified separately below.
- Requested final work was already merged: R4 #85, R5 #86, S3 #75, R1 #87 and R11 #88. R2 #83 and R3 #84 are also present. Open conflicting PR #1 was not merged: no passing complete-native evidence justified doing so.
- Saved dirty tracked patches and all ten untracked files outside the repository before reset. Main was reserved by another worktree, so the audit started detached at origin/main and used a dedicated cleanup branch.
- Another process committed shared-checkout cleanup as 462da498cc9ccaf9670ef27cacd8f98afab9b249 while this report was being prepared and removed untracked audit output. The report/receipts were preserved outside that checkout and completed in an isolated worktree. Its compiler/runtime hashes remain the audited baseline identities.
- Cleanup PR #89 is merged as 67480ae77289f912c3a109deadad8dff534b8a3d. This report and its raw receipts are delivered in a separate follow-up PR. The final delivery receipt records that merge and the final origin/main inventory check.
- Benchmarks use the exact audited compiler in a temporary Linux-filesystem checkout, explicit input/output hashes and pinned fresh processes. Results from different inputs or old compilers are not relabeled comparable. One orchestration wall-clock duration went negative after a clock adjustment; kernel/process timings use CLOCK_MONOTONIC. The initial E2 summary log survives, but its full JSON was not copied because of that adjustment; a second run recovers a complete raw receipt and both outcomes are disclosed.
- Evidence directory: `tools/fast/evidence/independent-audit-2026-11-28/`. Failed first attempts, stale harness failures, and passing repaired reruns are all retained. No subagents, Git release tag or GitHub Release were used.

## Live measurements versus supplied numbers

| Workload/profile | Supplied or retained older claim | Fresh audited result | Decision |
| --- | --- | --- | --- |
| array_sum, 1M x100 | 6.183 ms | 161.967103 ms, seven samples | Misses 15 ms; original fixture requires --unsafe with the current safety checker |
| bintrees18 / GCC | 1.111x | 0.966523x | <=1.2x gate passes; stronger <=1.0x is a separate target |
| dict100k / GCC | 0.812x | 0.995993x | <=1.2x gate passes; stronger <=1.0x is a separate target |
| io / GCC | 0.537x | 1.009784x | <=1.2x gate passes; stronger <=1.0x is a separate target |
| Initial E2 summary (separate run) | Same baseline compiler/fixtures | trees 0.998962x; dict 1.094482x; I/O 1.083239x | Summary log retained; complete raw samples unavailable for this initial run |
| 1000 chained sqrt/sin/exp steps / GCC | 0.914x | 0.898x (30.9 vs 34.4 us kernel) | Six-decimal observation precision, not bit-exact IEEE outputs |
| Warm aes128ecb / OpenSSL | 1.08–1.14x | 1.022878x | Complete-message public API, 64 messages/sample, three samples |
| Warm chacha20 / OpenSSL | 1.08–1.14x | 1.189311x | Complete-message public API, 64 messages/sample, three samples |
| Warm sha256 / OpenSSL | 1.08–1.14x | 1.143401x | Complete-message public API, 64 messages/sample, three samples |
| T3: hello compilation | <=0.6 ms | 0.490700 ms, 21 samples | All three batch medians pass |
| T4: compiler --version | <=0.3 ms | 0.116300 ms, 21 samples | All three batch medians pass |
| Self-build | ~100 ms, target <=3.3 ms and >=30 MB/s | 152.312702 ms, 1,594,247 input bytes, 10.467 MB/s | Translation targets missed |
| sa self-assembly | ~3.3 ms | 3.948300 ms, 298,714 input bytes | Different workload; no same-input parity proof |
| Copy 8 MiB x32 | 42.23 ms vs 30 ms | 62.966401 ms | Missed; 540,804 boundary/forward-overlap controls pass |
| Symbol lookup, 1M names | 18.77 / 7.60 ns | 16.423100 / 7.595290 ns | Sequential/hot loop scopes explicitly differ |
| Zero-return default ELF | 282 B | 4,499 B | Old 282-B artifact exists, current default and original Z1 gate do not reproduce it |
| Linux compiler | ~1.5 MB vs 100 KB | 1,479,924 B | Missed; W^X/PIE retained |
| Windows compiler | ~1.22 MB vs 100 KB | 1,227,264 B | Missed; 0x4160 hardening retained |

The strict gate in the Windows-mounted checkout separately measured self-build at **185.65 ms before cleanup** and **194.70 ms after cleanup**; those runs are not mixed with the Linux-filesystem C-launcher measurement above. ARM64 performance remains emulator evidence; older scanner and NEON-copy timings do not prove a native speedup.

## Scale, targets, language and assurance boundaries

- Current scale gate passes eleven selected checks: imports, source200, symbols, qualification, params, blocks, defers, argchains, typedargs, structfields and irrows. Source200 is a 200,000,000-byte structural source test, not the different 200 MiB materialized literal claim. One million symbol metadata entries are checked; sequential probes visit every name and hot probes repeat one name.
- A separate fresh 70,000-local case compiles in 163.032203 ms and executes the expected checksum 13163. The large-local hang boundary is exercised directly; the overall source-plus-target build-id requirement remains separately unqualified.
- Current Wasm profile **programs** emit/load/execute **10/10**. The separate atomic-add control fails; SIMD equality passes, so `all_profiles_execute` is **false**. Old R16 evidence had 10/9/0 and is retained as history. Passing six master-gate WASI programs is also a different population.
- The R18 JSONs retain three real-target-kernel QEMU runs across FreeBSD, OpenBSD, NetBSD, DragonFly, Haiku, Redox, illumos and SerenityOS, with four fixtures and A=B=C compiler generations. Actual source/driver/native-image hashes were checked; the workflow file subsequently changed. VM-kernel/native-ABI execution is distinct from physical hardware, complete ABI and broad language coverage.
- Apple evidence is exactly 12/12 emission and custom signature hashing, 0/12 Apple codesign/loader/OS execution, and 1/12 Linux differential harness success. Ad hoc signature-page hashes are not notarization or a native Apple execution result.
- SovrenOS boot evidence remains its retained three-case/three-sample QEMU suite and historical patched-input scope. Windows x64 was independently recompiled/executed during this audit: compiler SHA f071939d54ddc80e..., stdout 42, exit 0. Windows ARM64 has a Linux-hosted emission driver; executing that driver does not certify Windows ARM hardware.
- Current registry enumeration is 39 unique IDs. Older R21 39 emit /24 load /15 execute /10 native totals span dated snapshots; changed compilers and the refreshed Wasm probe mean those are not a fresh universal capability census. The complete registry IDs are preserved in scoreboard.json.
- Fresh runtime memory/flow/privacy/contract/IEEE/I/O sections pass on x64 and QEMU ARM. Fresh f16/f32 passes 65,536 half encodings and 801 native results. Borrow checks pass 28 controls/26 rejections; shadowing 14 cases; diagnostics 19 cases; missing-close diagnostics 3/3.
- Post-cleanup tooling sections all pass: LSP, fmt, test, project, debug, local upgrade, local TLS upgrade and registry. Debug scope is Linux task-entry DWARF/GDB, without statement stepping/local locations or other-format debug emission. UTF-8/scalar ABI tests do not establish every native ARM ABI.
- The legacy p0 harness printed 26 PASS and 52 FAIL lines before aborting on the missing root sovren executable. Failures include removed-flag cases and default-invocation cases; they are retained as unresolved legacy-harness results, not all dismissed as stale flags. The active canonical and runtime gates are separate populations.
- Crypto/TLS 367/367 includes 64 selected limbo cases and 55 PKIX edge vectors per ISA, not all 9,807 upstream cases. Constant-time source/timing screens and fatal-signal software cleanup are bounded; transient register erasure, native ARM seccomp/mlock/BTI, physical CET and independent cryptographic assurance remain open.

## Fresh cold parallel results

The exact raw current-compiler report is `parallel-jobs8.json`. These measurements are distinct from PR #75's older 5.461x -j8 and failed 3.226x -j4 receipt.

```json
{
  "median_compile_ns": {
    "1": 32350578108,
    "2": 16139982265,
    "4": 9649540099,
    "8": 6528702407
  },
  "median_speedup_over_j1": {
    "2": 2.0043750715980106,
    "4": 3.352551290123407,
    "8": 4.955131370869973
  },
  "physical_cores_available": 4,
  "speedup_target_workers": 8,
  "speedup_target_met": true,
  "measurement_scope": "native compiler fresh processes; wrapper startup is included; no compiler caches are populated; OS page cache is not flushed",
  "status": "pass",
  "case": "jobs8",
  "identical_image_hash_count": 1,
  "only_output_and_its_atomic_temp_file_written": true
}
```
Fresh -j8 is 4.955131x and meets 3.5x; -j4 is 3.352551x and misses the four-worker 3.5x target. All thirteen executed artifacts have one identical image hash. The trace finds only the output atomic temporary file, with no disk cache/intermediate reads. There are four physical cores/eight logical CPUs; OS page cache was not flushed.
Inspect the complete report for every raw sample, worker-count result and traced mutation; successful inventory accounting is not substituted for a missed speedup.

## Every nonduplicated workstream

| ID | Assessment | Workstream | Finding | PRs |
| --- | --- | --- | --- | --- |
| P1 | Partial | Fatal-signal secret cleanup | Bounded software cleanup passes; transient register erasure, SIGKILL and hostile kernels are outside the guarantee. | #4 |
| P2 | Verified | Secret-derived addressing rejection | Current canonical conformance, secret output refusal and crypto negative controls pass; unsafe copies remain an explicit boundary. | #20 |
| P3 | Partial | Stack canaries | Per ISA the master gate checks 16 exact AT_RANDOM matches and two seed traps, but reports zero actual canary-checker corruption probes; blanket coverage/cost is not certified. | #34 |
| P4 | Partial | x64 CET | Landing pads and GNU property notes are structural evidence; hardware IBT/SHSTK enforcement is not certified. | #41 |
| P5 | Partial | ARM64 security | BTI instruction checks and memory contracts run in QEMU; native seccomp, locked pages and hardware BTI remain unverified. | #49 |
| P6 | Partial | Desktop hardening | PE 0x4160 and native Windows hello pass; Apple loader enforcement and notarization are not established. | #56 |
| P7 | Partial | Security audit package | A source-pinned review corpus exists; its own receipt says independent_audit=false. This engineering audit is not cryptographic certification. | #81 |
| C1 | Verified | Advanced TLS 1.3 | Fresh 367-check sweep passes the retained TLS, PSK/resumption, HRR and client-authentication gates. | #17 |
| C2 | Partial | Revocation and trust stores | CRL/OCSP helper is bounded; platform discovery adapters use mocks and are not full certificate path validation. | #26 |
| C3 | Verified | Bounded HTTP/DNS/HTTPS | Fresh web-profile checks cover parser, loopback, authenticated HTTPS and deadline failures; IPv6, DNSSEC and redirects are excluded. | #43 |
| C4 | Verified | Selected X.509 corpus | Fresh crypto sweep includes selected 64-case limbo and 55-vector PKIX profiles per ISA; not the entire 9,807-case upstream corpus. | #54, #64 |
| C5 | Partial | ARM64 timing screens | Bounded QEMU mean/variance screens are not proof of constant time or native hardware leakage resistance. | #51 |
| T1 | Missed | Translation parity | Fresh self-build is far above 3.3 ms and the 30 MB/s floor; assembler and compiler inputs differ. | #8 |
| T2 | Partial | Fast front end | Scanner, mmap, symbol-table and noopt paths exist, but the 90–150 MB/s front-end goal is not demonstrated on the current compiler. | #11 |
| T3 | Verified | Hello compilation | Fresh three-batch startup gate meets the 0.6 ms compile budget on the pinned Linux filesystem checkout. | #13, #38 |
| T4 | Verified | Compiler startup | Fresh compiler --version gate meets 0.3 ms; this measures compiler startup, not every generated application. | #38 |
| T5 | Partial | ARM64 scanner acceleration | QEMU correctness is recorded, but older after/before timings regress and native ARM throughput remains unverified. | #61 |
| T6 | Partial | ARM64 execution acceleration | Allocation/callee-save and NEON work exists; the retained NEON-copy comparison is slower, and physical ARM64 is not measured. | #74 |
| E1 | Missed | 100-million-element array reduction | Current exact retained fixture takes 161.967103 ms, versus the historical 6.183 ms receipt; seven samples all miss 15 ms. | #7 |
| E2 | Partial | Trees/dictionary/I/O parity | The repeated current 1.2x gate passes; initial dictionary/I/O ratios exceed 1.0x, and repeated I/O remains above the stronger <=1.0x ceiling. Both runs are retained. | #57 |
| E3 | Verified | Canonical scalar math | Fresh complete 1000-step canonical kernel is byte-equal at its documented six-decimal observation precision and meets 1.2x. | #65 |
| E4 | Missed | Memory-copy ceiling | The retained 8 MiB x32 exact-byte fixture takes 62.966401 ms, above 30 ms; boundary/overlap correctness passes. | #55, #79 |
| E5 | Partial | General optimizer breadth | Bounded inlining, GVN, LICM, record and vector idioms exist; they do not establish every general SSA/RA/pass acceptance goal. | #71 |
| E6 | Partial | Concurrency scaling | Four physical cores cannot certify eight-physical-core scaling; retained eight-client TLS 1.2 failures stay unqualified. | #72, #78 |
| E7 | Missed | Broader workload parity | The retained inventory passes correctness while regex is 2.17–215.85x and LZ4 23.66–42.58x its C reference; universal parity is not met. | #73 |
| E8 | Verified | Warm public crypto throughput | Fresh AES/ChaCha20/SHA-256 ratios all meet 1.2x OpenSSL on this host; SHA-NI hardware is not present. | #76 |
| S1 | Verified | Source/import/symbol scale | Current gate passes 200,000,000 source bytes, 5,000 files/depth 256 and one million symbols; source200 is structural coverage. | #5 |
| S2 | Verified | Million-symbol lookup | Fresh sequential and hot lookup measurements meet 20 ns in the documented call/checksum loop scope. | #12 |
| S3 | Partial | Cold parallel compilation | Fresh retained -j 1/2/4/8 runs and output-write tracing are retained; the exact worker-count acceptance is reported separately below. | #75 |
| S4 | Verified | Multi-hop modules | Current qualification gate passes qualified exports, owner-local names, rejection controls and 256 alias hops. | #59 |
| S5 | Verified | Raised structural caps | Current gate passes wide parameters, blocks, defers, call arguments, typed metadata, 8,193 fields and grown IR storage. | #63 |
| Z1 | Missed | 282-byte zero-return image | Current default compiler emits 4,499 bytes for zero return; the original Z1 gate also fails its 282-byte size assertion. | #9, #31 |
| Z2 | Missed | Linux compiler <=100 KB | Current shipped compiler is 1,479,924 bytes, 14.80x the decimal 100,000-byte ceiling. | #66 |
| Z3 | Missed | Windows compiler <=100 KB | Current PE compiler is 1,227,264 bytes, 12.27x the decimal 100,000-byte ceiling. | #67 |
| Z4 | Partial | Signed Mach-O floor | Retained signed-container and page-hash checks are not Apple codesign/loader execution, and do not establish the unpaged size aspiration. | #44 |
| Z5 | Partial | Store/MenuetOS profiles | Retained MSIX/desktop smoke and MenuetOS QEMU evidence have explicit bounds; desktop PE execution is not Store sandbox qualification. | #52, #70 |
| Z6 | Missed | Single compiler source family | Thirteen retained per-target source forks plus an independent ARM core remain; a legacy desugaring match still exists in compiler.sov. | #68 |
| Z7 | Partial | Minimal and complete Wasm | All ten current profile programs execute, but the separate atomic-add feature control fails; tiny constant-print roots do not prove full-language parity. | #60 |
| L1 | Partial | Complete language certification | Current bounded corpus passes; open conflicting PR #1 supplies no merged full-language or multi-native certification. | open #1 |
| L2 | Partial | Large literals and reproducible source | Current 200 MB structural source gate passes; the older 200 MiB literal receipt reports BLOCKED_SOURCE_REPRODUCIBILITY. | #25 |
| L3 | Partial | DWARF and symbols | Fresh debug tooling gate passes Linux task-entry DWARF/GDB; statement stepping, local locations and PE/Mach-O/Wasm debug remain open. | #27 |
| L4 | Verified | Workspace LSP | Fresh LSP section passes workspace symbols, references and scoped rename checks. | #29 |
| L5 | Verified | sov fmt | Fresh formatter section passes canonical zero-sugar formatting checks. | #30 |
| L6 | Verified | sov test | Fresh test section passes isolated processes, structured assertions, refusal fixtures and failure propagation. | #35 |
| L7 | Verified | Pinned registry and local upgrades | Fresh registry/upgrade/HTTPS-upgrade tooling sections pass after metadata relocation; release publication is outside this task. | #42 |
| L8 | Verified | Explicit borrow research slice | Fresh 28-check byte-array borrow gate passes, including 26 rejections; this is not a general-purpose borrow checker. | #47 |
| L9 | Verified | Native f16/f32 | Fresh gate passes all 65,536 half encodings, 801 native results, double-rounding edges and baseline fallback. | #48 |
| L10 | Verified | Shadowing semantics | Fresh 14-case gate passes, including five native rejection controls. | #50 |
| L11 | Verified | Positioned diagnostics/warnings | Fresh 19-case gate passes physical source maps, UTF-8 byte columns, LSP UTF-16 conversion and warning severity. | #53 |
| L12 | Partial | ARM ABI and UTF-8 parity | Current emulated ARM runtime and scalar FFI tests pass; full ABI/device/native ARM parity remains separate. | #58 |
| R1 | Missed | Complete cold sweep | Merged receipt is explicitly complete_sweep=false and 10/11 at its bounded checkpoint; this audit does not rename it a full sweep. | #87 |
| R2 | Partial | 233-case multi-native conformance | Fresh x64 and QEMU ARM each pass 233/233 canonical cases; Windows/macOS/native ARM complete-corpus lanes remain unqualified. | #83 |
| R3 | Partial | Historical workload recovery | Current retained population is 87 sources; original 82-workload and 131-root-file populations remain unrecovered. | #84 |
| R4 | Partial | Library fleet qualification | Fresh x64 passes 230 direct facade imports and 494 source pins; original inventory and all native-platform APIs are not reconstructed. | #85 |
| R5 | Partial | Goose fleet qualification | Live master gate passes 16/16 on x64 and 16/16 on QEMU ARM; the reference is host C, not native ARM C. | #86 |
| R6 | Verified | 367 crypto/TLS checks | Fresh current-compiler sweep passes all 367 checks; statistical screens and selected profiles retain their limits. | #64 |
| R8 | Partial | Eight physical cores | Local topology exposes four physical cores/eight logical CPUs; queued dedicated hardware runs do not count as certification. | #69 |
| R9 | Partial | SovrenOS boot suite | Retained three-case QEMU boot receipts exist, including historical patched-input scope; no new physical/native general OS qualification is inferred. | #19 |
| R10 | Verified | 39-target inventory | Actual registry has 39 unique IDs. Inventory completeness is independently separated from execution capability. | #40 |
| R11 | Verified | Strict integrated master gate | Fresh full strict run has 42 PASS, zero FAIL and two explicitly UNVERIFIED rows; correctness success does not close roadmap budgets. | #88 |
| R12 | Partial | Native CI lanes | Actual GitHub API observations are queued/cancelled; none is promoted to passing current-main native certification. | #37 |
| R13 | Verified | Honest final documents and hashes | Cleanup adds reproducible exact-byte inventory checking and retains prior mismatches rather than hiding them. | #77, #80, #89 |
| R14b | Verified | Local upgrade end to end | Fresh local archive and TLS-upgrade tooling gates pass; no tag or GitHub Release is created. | #36 |
| R15 | Verified | Missing-parenthesis insertion span | Fresh diagnostic probe passes 3/3 exact insertion-point samples. | #18 |
| R16 | Partial | Ten Wasm profile capabilities | Fresh emit/load/execute is 10/10 for profile programs; atomic-add is false, SIMD equality true, and all_profiles_execute remains false. | #22 |
| R17 | Partial | Twelve Apple profiles | Retained exact-image evidence is 12/12 emission and custom signature hashing, with 0/12 Apple loader/OS execution. | #32 |
| R18 | Partial | Eight foreign kernels | Actual driver/native-image receipts match retained real-kernel QEMU evidence with A=B=C; physical hardware/full ABI coverage is not established. | #82 |
| R19 | Verified | Historical-claim provenance | November 17 fixture identities/timings are labeled unrecovered historical evidence, not current measurements. | #24 |
| R20 | Verified | Path-independent artifact hashes | After correcting the driver execute bit, three fresh runs pass exact bytes across ELF, PE-ARM64, Mach-O and Wasm path/name pairs. | #2, cleanup |
| R21 | Partial | Complete capability census | All 39 IDs are inventoried; older 39/24/15/10 emit/load/execute/native totals are dated snapshots and are not current universal capability counts. | #45, #82 |

## Original/revised phase acceptance crosswalk

Phase 3 and format-floor rows were renumbered or replaced in the combined plan. Both meanings are retained here. Superseded rows are excluded from completion accounting.

| ID | Assessment | Item | Acceptance finding |
| --- | --- | --- | --- |
| P0.1 | Verified | Large locals | Fresh 70,000-local fixture compiles in 163.032203 ms, executes exact checksum 13163 and terminates; this exceeds the 4,096-local failure boundary. |
| P0.2 | Verified | Sound free | Fresh memory contracts exercise invalid/interior/double-free controls and wiped reuse on both ISAs. |
| P0.3 | Verified | Fail-closed OOM | Fresh memory contracts retain deterministic allocation-failure handling; no successful pointer is inferred from failed mapping. |
| P0.4 | Verified | f64 SIGILL | Fresh canonical math, IEEE/runtime gates and retained scalar kernels execute successfully. |
| P0.5 | Partial | Source/data bounds | 200 MB structural sources now pass after dynamic growth; the old 32 MiB refusal ceiling is superseded, not a current promised cap. |
| P0.6 | Partial | CRC table and 150 ms | CRC implementation/vector evidence exists; this audit does not invent a new exact 16 MiB performance receipt. |
| P0.7 | Partial | Memory operations | Fresh exact-byte memset 8 MiB x32 is 24.772501 ms, below 30 ms; memcpy is 62.966401 ms and misses that ceiling. Original historical inputs remain unrecovered. |
| P0.8 | Partial | Allocator churn | Size classes/reuse and one-MiB string RSS pass bounded checks; the exact one-million-pair <=8 ms budget is not newly certified. |
| P0.9 | Partial | Library inventory | 230 current direct facades and 494 recursive sources are distinct populations; historical 240/240 is not silently substituted. |
| P0.10 | Verified | Duplicate names/private | Fresh module visibility, collision, private export and shadowing controls pass. |
| P0.11 | Verified | pure_engine removal | tools/fast/pure_engine.sov is absent from actual origin/main. |
| P0.12 | Partial | Root source repair | launcher.sov, bootstrap.sov and repl.sov compile; a complete bootstrap/reinstallation is not executed. Standalone runtime.sov reports duplicate heap_ptr. |
| P0.13 | Missed | One compiler source | Current root-generated/per-target sources remain; Z6 does not meet the single-source-family objective. |
| P0.14 | Partial | Build identity/fixed point | Fresh x64/QEMU ARM fixed points and path pairs pass; the separate source-plus-target PT_NOTE build-id acceptance is not independently established here. |
| P0.15 | Partial | CI integrity | Local failures propagate; actual current GitHub workflows remain queued/cancelled rather than completed passing certification. |
| P0.16 | Missed | Delete legacy sources | Thirteen forks remain, and actual compiler.sov still contains a legacy look(t, arrow) matcher. |
| P1.1 | Partial | mlock/live heap | x64 syscall and wipe checks pass; native ARM kernel locking is unverified under QEMU. |
| P1.2 | Partial | Constant-time AES | Fresh vectors, portable/hardware paths and bounded timing screens pass; a statistical screen is not proof. |
| P1.3 | Partial | Constant-time P-256 | Fresh arithmetic/vector and bounded timing checks pass; full constant-time assurance is not established. |
| P1.4 | Partial | Canary/CET/BTI | Structural and software checks pass; physical enforcement and universal <=3% cost are not certified. |
| P1.5 | Verified | IEEE comparisons/literals | Fresh IEEE sections on both ISAs and narrow-float rounding/fallback gates pass. |
| P1.6 | Partial | Capabilities/seccomp | x64 default-deny/opt-in checks pass; ARM seccomp remains a live master-gate UNVERIFIED row. |
| P1.7 | Verified | secret qualifier | Both backends reject output and pass scoped wipe/lockdown checks; unsafe/external copies remain excluded. |
| P1.8 | Verified | argv and atomic output | Fresh master gate observes no proc/etc opens and verifies O_NOFOLLOW temporary output plus atomic rename. |
| P1.9 | Missed | RSA inventory policy | The plan explicitly says no library/rsa.sov is shipped without a verified constant-time implementation; that file now exists. Import/pin success does not satisfy that policy. |
| P2.1 | Partial | IR emission | IR and lowering paths are present; full exact 24-byte-record round-trip acceptance over all original kernels is not established here. |
| P2.2 | Partial | CFG | Current CFG machinery and semantic regressions pass bounded gates; the complete Python-reference comparison claim is not newly certified. |
| P2.3 | Partial | SSA | SSA-related machinery exists; full original 62-kernel verifier coverage is not reconstructed. |
| P2.4 | Partial | Global allocation | Current allocator/codegen work is real, but the entire register/coalescing/spill-model and original benchmark contract is not closed. |
| P2.5 | Partial | Scalar pipeline | Current GVN/LICM/DCE paths exist; universal execution targets remain missed. |
| P2.6 | Partial | Inlining/unrolling | Bounded transformations pass their retained controls; all original ack/expr targets are not reconstructed. |
| P2.7 | Partial | Vectorization | SIMD and memory implementations exist; E1/E4 and the Wasm atomic control demonstrate remaining gaps. |
| P2.8 | Verified | Whole-program/no cache | Fresh no-cache tripwire, DCE and path/name byte comparisons pass within the measured profiles. |
| P2.9 | Partial | Hardware idioms | Crypto warm throughput is measured; this host has no physical SHA-NI and no new all-idiom ceiling proof is inferred. |
| P2.10 | Partial | Float bitcast | Native float/bitcast instructions and scalar math pass; the complete original matmul/AXPY acceptance matrix is not newly reproduced. |
| P3.1-original | Verified | Streaming files | Fresh 5,000-file/depth-256 case records bounded live mappings and import unmapping. |
| P3.2-original | Verified | Million symbols | Fresh full-name sequential and hot probes are below 20 ns in the documented loop scope. |
| P3.3-original | Verified | Dynamic regions | Fresh 200,000,000-byte structural source case and self-host fixed point pass. |
| P3.4-original | Partial | Cold parallel compilation | Exact fresh worker medians, byte equality and openat mutation audit are retained; worker-count goals are not interchanged. |
| P3.5-original | Verified | Raised caps | Fresh params/blocks/defers/argument chains/typed metadata/fields/IR growth controls pass. |
| P3.6-original | Verified | Modules/namespaces | Fresh qualification and library visibility controls pass. |
| P3.1-revised | Partial | Cold workers | Maps to original P3.4 and S3; the plan renumbered this row in its 2026-11-22 addendum. |
| P3.2-revised | Verified | Circular imports | Fresh qualification includes positioned cycle rejection. |
| P3.3-revised | Verified | Canonical merge | Byte identity across worker counts is checked; dependencies are not promoted from summaries alone. |
| P3.4-revised | Missed | sa-class front end | Current translation remains far from assembler-class wall time/throughput. |
| P3.5-revised | Verified | Scale gate | Current source/import/cap and library cases pass their exact bounded inputs. |
| P3.6-revised | Verified | Module visibility | Maps to original P3.6 and S4. |
| P4.1-original | Partial | Prelude DCE | Unused-code equality passes; the full 8 KiB hello profile must be kept distinct from the failed 282-byte zero-return goal. |
| P4.2-original | Partial | Hardened 4.3 KiB hello | Current zero return is 4,499 B; normal hello in the master gate is 4,791 B, above 4.3 KiB. |
| P4.3-original | Superseded | Unsafe tiny mode | The later zero-flag security floor rejects a non-PIE/W^X-weakening tiny mode as an acceptance shortcut. |
| P4.4-original | Missed | PE hello <=2 KiB | Retained hardened PE smoke is larger than the requested tiny PE floor; hardening is not removed to reduce it. |
| P4.5-original | Partial | Mach-O floor | Custom structure/signature checks do not constitute Apple loader execution. |
| P4.6-original | Partial | Wasm floor | Tiny roots and ten profile programs execute; the atomic feature control still fails. |
| P4.1-revised | Partial | ELF fleet notes | Current x64/ARM hardening plus retained foreign-image checks pass their scope; hardware enforcement remains separate. |
| P4.2-revised | Partial | PE writer | Native Windows smoke passes with CFG; Windows ARM64 driver execution here proves emission only. |
| P4.3-revised | Partial | Mach-O writer | Twelve emitted/signature-hashed profiles; zero Apple OS executions in retained Apple evidence. |
| P4.4-revised | Partial | Wasm writer | Maps to R16/Z7, including the failed atomic feature. |
| P4.5-revised | Partial | Foreign OS floor | Retained eight real-kernel QEMU results are bounded fixtures/native self-hosting, not every ABI/security feature. |
| P4.6-revised | Partial | Target census | 39 IDs are present; complete emit/load/native capability must not be inferred from registration. |
| P5.1 | Verified | Checked slices | Fresh runtime contract covers slices, subranges, lifetime invalidation and rejections. |
| P5.2 | Partial | Fixed-width types | Fresh f16/f32 and typed-value tests pass; universal integer/ABI parity is not inferred. |
| P5.3 | Verified | Structs | Fresh 8,193-field growth and duplicate controls pass; language support is bounded by tested contracts. |
| P5.4 | Verified | Arrays | Fresh checked-array/borrow/value semantics pass, while E1 performance is explicitly missed. |
| P5.5 | Superseded | No for/switch sugar | Canonical grammar deliberately removes this row; direct match is checked in the live master gate. |
| P5.6 | Partial | Result/Option | Bounded tagged/match and exception checks pass; full native-target language certification remains open. |
| P5.7 | Verified | Modules | Maps to S4/P3.6 and current namespace/collision controls. |
| P5.8 | Partial | Generics | Retained bounded monomorphization/traits coverage is not universal full-language certification. |
| P5.9 | Partial | spawn/chan | Fresh atomics/runtime tests pass; eight-physical-core and all TLS contention goals do not. |
| P5.10 | Partial | DWARF/symbol map | Task-entry/GDB works; local locations and statement stepping remain absent. |
| P5.11 | Verified | LSP/formatter | Fresh LSP and formatter sections pass. |
| P5.12 | Verified | Registry/lockfile | Metadata is now inside library/; fresh package verification and local upgrade sections pass. |
| P5.13 | Partial | UTF-8 | Fresh diagnostics and runtime contracts exercise UTF-8; complete cross-platform/native parity remains bounded. |
| P5.1-release | Verified | Unified front door | Fresh tooling exercises the current Python front door and command routing; registered target inventory is separately bounded. |
| P5.2-release | Verified | Canonical formatter | Fresh fmt gate passes the later zero-sugar policy; the old arrow-expansion acceptance is superseded. |
| P5.3-release | Verified | JSON-RPC LSP | Fresh LSP round trip/workspace checks pass; no full-language/native-platform certification is inferred. |
| P5.4-release | Partial | Release CLI artifacts | Current native/Python command paths are not fully certified as interchangeable across all registered target platforms. |
| P5.5-release | Partial | Release freeze | Fresh conformance, crypto and fixed points pass; the complete cold sweep and native hardware lanes remain unfinished. No release is published. |

## Every historical defect ID, N01–N50

The historical ledger reuses some IDs for multiple concerns. This crosswalk follows the defect description as well as the number; historical timing/oracle populations are not treated as current tests.

| ID | Assessment | Defect | Finding |
| --- | --- | --- | --- |
| N01 | Partial | Overprecise/stale measurements | Current hashes and repeated measurements are attached; old performance numbers are not relabeled live. |
| N02 | Verified | RWX/no PIE/NX | Fresh hardening checks verify split permissions, PIE and non-executable stacks on x64 and QEMU ARM images. |
| N03 | Verified | Unchecked allocation/OOM | Fresh memory contracts and fail-closed allocation controls pass. |
| N04 | Verified | keep promotion | Fresh memory/contract checks cover escape lifetime and reclaim behavior. |
| N05 | Partial | Mark-stack overflow | Runtime growth/control evidence exists; every unbounded nesting input is not certified by finite tests. |
| N06 | Partial | Slab lifetime/wiping | Fresh free/reclaim wipes pass; the guarantee remains bounded by tested region and rollover contracts. |
| N07 | Verified | Fake atomics | Fresh 4x100,000 increment gates return 400,000 on both ISAs. |
| N08 | Verified | Unresolved zero stubs | Fresh unresolved-runtime calls fail compilation with positioned diagnostics and no output. |
| N09 | Verified | CLI parsing | Current help/version/build/run and unknown/dangling option refusal checks pass. |
| N10 | Verified | Silent checked overflow | Fresh master gate passes ten traps per ISA plus safe/unsafe positives. |
| N11 | Verified | private | Fresh module visibility and private-export refusal controls pass. |
| N12 | Verified | unsafe boundaries | Fresh conformance/contracts enforce lexical safety; the old array benchmark needs explicit unsafe authorization. |
| N13 | Verified | Include limits | Fresh 5,000-file source gate and 230-facade joint import demonstrate the raised include machinery. |
| N14 | Verified | Large rand_below hang | Fresh crypto/storage/random gate group passes bounded large-domain controls. |
| N15 | Verified | File errors/short I/O | Fresh x64 and ARM I/O contract sections pass. |
| N16 | Partial | File-lock ownership race | Bounded lock/storage and atomicity checks pass; universal adversarial filesystem scheduling is not proved. |
| N17 | Verified | Vault KDF policy | Fresh 367-check suite passes retained storage/KDF negative controls. |
| N18 | Verified | Authentication KDF policy | Fresh crypto/storage policy controls pass; acceptance is the checked profile. |
| N19 | Verified | TLS parser/state bounds | Fresh retained TLS/PKIX groups pass exact positives and negative authentication cases. |
| N20 | Partial | AES secret-index leakage | Fresh vectors and bounded timing/source controls pass; no mathematical constant-time proof or independent crypto audit is claimed. |
| N21 | Verified | TLS state and legacy protocol flaws | Fresh retained TLS 1.2/1.3 groups pass their selected profile; old duplicate-ID descriptions are resolved by defect text. |
| N22 | Verified | Software-only floating point | Fresh native arithmetic/IEEE checks and exhaustive half-encoding gate pass. |
| N23 | Partial | Threads | Real workers/atomics execute; complete eight-physical-core/TLS scaling remains open. |
| N24 | Verified | User-home benchmark leak | Current hygiene/privacy checks pass; user-provided file literals remain explicit program input. |
| N25 | Partial | Stale gate oracle | The project -j oracle is corrected; legacy p0_gate still expects an absent root sovren binary. |
| N26 | Verified | CWD/runtime path dependence | Fresh master CWD equality and post-mode-fix path/name comparisons pass. |
| N27 | Verified | Atomic output/AEAD | Fresh atomic-output and authenticated-storage negative gates pass; the ledger reuses this ID for more than one defect. |
| N28 | Verified | Empty/unpositioned diagnostics | Fresh ten master refusals and nineteen detailed span/warning cases pass. |
| N29 | Partial | Secret lockdown | x64 mlock/dumpable/wipe checks pass; native ARM kernel enforcement remains unverified. |
| N30 | Partial | FFI/dynamic ABI | Fresh scalar Linux/ARM-emulated FFI checks pass; full ABI and all foreign platforms remain separate. |
| N31 | Partial | CLI/shared-state concerns | CLI works and bounded crypto contention exists; broad shared mutable-state and eight-core assurance remains bounded. |
| N32 | Partial | Gate/oracle gaps | Current strict gate passes; historical full-sweep and legacy p0 completeness gaps remain visible. |
| N33 | Partial | Foreign bridges | Eight retained real-kernel QEMU self-hosting receipts are checked against actual images; not universal ABI coverage. |
| N34 | Verified | Large code/source crash | Fresh master 1/5/8 MB cases execute; retained parallel stress additionally checks large generated images. |
| N35 | Verified | Divide SIGFPE | Fresh checked div-zero/overflow traps pass on both ISAs. |
| N36 | Verified | Unused import DCE | Fresh master result is 4,791 B before and after 100 unused tasks/strings, with exact output. |
| N37 | Verified | String allocation blowup | Live strict gate passes its <=1 MiB peak-RSS string cases; unrelated memory kernels retain separate timings. |
| N38 | Verified | Collections crash | Current library/API and exact dictionary workload complete successfully. |
| N39 | Verified | Unhardened PE | Fresh PE inspection reports 0x4160 and required alignment; native Windows hello executes. |
| N40 | Verified | Canonical language mismatches | Fresh 233/233 canonical policy cases pass on x64 and QEMU ARM; acceptance/rejection/trap counts remain in raw reports. |
| N41 | Partial | Library inventory failures | Current 230 facades pass; historical 233-module/240-module populations are not silently reconstructed. |
| N42 | Partial | Missing historical root tests | Current retained population differs from the unrecovered original 131-file population. |
| N43 | Verified | Stale document paths | Cleanup moves internal notes, updates active consumers and retains original measurements as dated evidence. |
| N44 | Verified | Warnings/spans | Fresh nineteen-case diagnostic gate passes physical source maps, UTF-8/UTF-16 positions and warning severity. |
| N45 | Partial | Slow Wasm wrapper/coverage | Ten current profile programs execute, but an atomic feature fails and whole-language parity is not established. |
| N46 | Unverified | Bundled TCC harness | The original external benchmark fixtures/tooling population is not reconstructed; no new TCC portability claim is made. |
| N47 | Partial | SovrenOS/QNX | QNX is removed from the actual 39-ID registry; SovrenOS retains bounded QEMU receipts rather than broad native certification. |
| N48 | Verified | dict100k crash | Fresh exact workload completes; its 1.094x GCC timing misses the stronger speed ceiling but is not a crash. |
| N49 | Verified | SHA-256 digest bytes | Fresh RFC/vector checks and full-output warm comparisons pass. |
| N50 | Verified | AES wrong blocks | Fresh AES vectors and complete-output OpenSSL comparisons pass. |

## Cleanup and verification changes

- Removed scratch a and b. Moved 30 files/metadata entries, including agent/fastlane/audit notes into docs/archive, and canonical references into docs. Root user-facing documents remain concise; essential CLI entrypoints, repl/runtime sources, release-files.json and Git metadata are retained.
- Removed the redundant root sovren-libraries directory and root lockfile. The authoritative modules remain in library; registry.json and stdlib.lock now live alongside them. Installer/archive/gate/workflow consumers use the new paths and all 494 module pins remain checked.
- Prevented metadata-only library commits from changing the module-source commit pin: the registry generator now chooses the last commit touching the actual .sov module paths.
- Corrected the non-executable Git mode of compilers/windows/arm64/compiler without altering its bytes. This resolves the reproducibility PermissionError; it makes no native Windows ARM claim.
- Reviewed the shared cleanup commit, restored four code examples that a broad Markdown-link rewrite had damaged, and made future generated docs use their new relative paths. Moved final-manifest generation after all generated document writes.
- Replaced the obsolete project tooling assertion that -j2 must be rejected with successful, byte-identical -j1/-j2 builds and exact Hello output checks. All eight tooling sections then pass.
- Repaired only the literal trailing backslash-n after T1 JSON; no measurement values were changed. The original malformed-state finding is preserved.
- Added tools/final_manifest.py for exact byte/hash checks AND tracked-inventory coverage. It excludes itself and security/audit/manifest.json, which in turn pins this final manifest, avoiding a hash cycle. Both document generators call the shared checker. The initial 1,925-entry manifest had 45 mismatches; final checks cover both maintained inventories and are recorded with delivery.
- Linux release archive generation and direct package validation pass after relocation. The standalone legacy p0 gate has multiple failures and then aborts on an absent root sovren binary; compiling root runtime.sov separately reports duplicate heap_ptr. Neither is hidden or called a production-runtime pass.

## Recommended next steps

1. Repair the current E1 reduction and Z1 tiny-writer regressions, retaining exact old/new fixture/compiler hashes and negative controls. Add their real thresholds to the strict master gate, which currently passes while these targets are missed.
2. Bring E4 below its unchanged 30 ms target, and address translation throughput, oversized compiler images and the remaining source forks. Do not remove W^X/NX/PIE/CET/CFG to improve size.
3. Fix the Wasm atomic-add feature and distinguish profile-program success from the complete feature/corpus contract. Update the capability census from matching current artifacts rather than mixing snapshots.
4. Complete R1 with a full uncancelled cold sweep, recover or explicitly retire the original 82/131/233/240 historical populations, and retire the stale p0 launcher-binary oracle.
5. Run native Apple, ARM64/Bionic, CET/BTI and dedicated eight-physical-core lanes. Retain VM qualification but do not upgrade it to hardware certification. Obtain an independent cryptographic review before stronger security claims.

## Exact maintained artifact identities

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| compilers/linux/compiler | 1479924 | c7f9bb03daac7fbe37d6ecafd420a1e97cdbde882097ce290ae14ec064081c6c |
| compilers/linux/arm64/compiler.arm64 | 996916 | 9172a9cfd3a19af9b29f29068b319dfbcaa6499e8fe220ff7e51c4f66344c664 |
| compilers/windows/compiler.exe | 1227264 | f071939d54ddc80ebe9a5627d88cae820ebe35cf61e4a9114292716ad42f91e3 |
| tools/fast/native_core.sov | 1594247 | 7ad53f5935865b8dcfbedb5189ba69a3b401879461d7b49921b7130c25279cc6 |
| tools/fast/native_core_arm64.sov | 558574 | 751d4f25acc602f4dd97342baf1160264a15076f507d0c4a1a5623dd012fc5ad |
| tools/fast/rt.sov | 86473 | d7cee3773fc2a0a17a6b6258aa9e5ad82647d0e2cd4b3c87e61553a3e3b8a143 |
| compilers/linux/compiler.old-cport | 320304 | 4a2861c3502b18a10a4dd44f2fa69701a107146a52d7afcfa6603c1b589314e7 |
| compilers/linux/arm64/compiler | 566063 | 25ed6e01234f8365947e718ce36a9d8431a27349b13ff2705fb17ae6252e90ba |
