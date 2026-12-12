# Master plan row evidence — 2026-11-28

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


## Post-merge Master Plan — PR #100, December 8

Parallel compiler scaling remains open on the 4-core/8-thread Intel Core
i3-10100 host. The final candidate's observed ceiling is **1.89x** (exactly
1.8918012317194721x), below the unchanged four-worker **3.5x** target.
Three-sample medians are 2,158.901354 ms at `-j 1` and 1,141.188259 ms at
`-j 4`. Correctness, worker isolation and byte-identical images pass.
Profile and improve scaling after merge, then remeasure the retained workload.
This candidate/host measurement does not establish a universal hardware limit.

The exact saved master is **53 PASS / 4 regressions** (`lock`,
`retained-corpus`, `language-fleet`, `translation`) in 333.7 s. The interrupted
sweep's JSON retains **1,477 PASS / 23 FAIL at 1,500/1,663**, without input
drift; its log continues to 1,520 with 20 additional PASS observations only.
Resolve these failures and obtain the missing structured results plus fresh
complete master/sweep and CI receipts. These requirements remain open after
merge. See the [December 8 receipts and exact open-item list](../evidence/final-completion/current-validation/completion-20261208-resumed/README.md).

## Historical November 28 evidence

> Historical snapshot: use the [November 28 independent audit](audits/2026-11-28-independent-master-plan.md) for the refreshed measurements and their limits.

R16 reports a complete capability inventory, not universal execution. Each row records the three local pinned runs and the generated image bytes. None of these rows represents a successful GitHub Actions run or native target certification.

| WebAssembly profile | Emit | Load | Execute | Native Verified | Median build (s) | Proven on | Evidence |
| --- | --- | --- | --- | --- | ---: | --- | --- |
| `webassembly/browser` | yes | yes | no | no | 0.064083 | `wasm-linux-x64` | [profile artifact](../tools/fast/evidence/R16-2026-11-28/artifacts/browser.wasm) / `local-20261128T015432.749621Z-b8f208f4caca`, `local-20261128T015524.170931Z-b8f208f4caca`, `local-20261128T015528.778371Z-b8f208f4caca` |
| `webassembly/component-model` | yes | no | no | no | 0.086253 | `wasm-linux-x64` | [profile artifact](../tools/fast/evidence/R16-2026-11-28/artifacts/component-model.wasm) / `local-20261128T015432.749621Z-b8f208f4caca`, `local-20261128T015524.170931Z-b8f208f4caca`, `local-20261128T015528.778371Z-b8f208f4caca` |
| `webassembly/edge` | yes | yes | no | no | 0.081741 | `wasm-linux-x64` | [profile artifact](../tools/fast/evidence/R16-2026-11-28/artifacts/edge.wasm) / `local-20261128T015432.749621Z-b8f208f4caca`, `local-20261128T015524.170931Z-b8f208f4caca`, `local-20261128T015528.778371Z-b8f208f4caca` |
| `webassembly/emscripten` | yes | yes | no | no | 0.085052 | `wasm-linux-x64` | [profile artifact](../tools/fast/evidence/R16-2026-11-28/artifacts/emscripten.wasm) / `local-20261128T015432.749621Z-b8f208f4caca`, `local-20261128T015524.170931Z-b8f208f4caca`, `local-20261128T015528.778371Z-b8f208f4caca` |
| `webassembly/wasm32-single-instruction-multiple-data` | yes | yes | no | no | 0.066509 | `wasm-linux-x64` | [profile artifact](../tools/fast/evidence/R16-2026-11-28/artifacts/wasm32-single-instruction-multiple-data.wasm) / `local-20261128T015432.749621Z-b8f208f4caca`, `local-20261128T015524.170931Z-b8f208f4caca`, `local-20261128T015528.778371Z-b8f208f4caca` |
| `webassembly/wasm32-threads-atomics` | yes | yes | no | no | 0.066106 | `wasm-linux-x64` | [profile artifact](../tools/fast/evidence/R16-2026-11-28/artifacts/wasm32-threads-atomics.wasm) / `local-20261128T015432.749621Z-b8f208f4caca`, `local-20261128T015524.170931Z-b8f208f4caca`, `local-20261128T015528.778371Z-b8f208f4caca` |
| `webassembly/wasm32-unknown-unknown` | yes | yes | no | no | 0.076822 | `wasm-linux-x64` | [profile artifact](../tools/fast/evidence/R16-2026-11-28/artifacts/wasm32-unknown-unknown.wasm) / `local-20261128T015432.749621Z-b8f208f4caca`, `local-20261128T015524.170931Z-b8f208f4caca`, `local-20261128T015528.778371Z-b8f208f4caca` |
| `webassembly/wasm64-memory64` | yes | yes | no | no | 0.053687 | `wasm-linux-x64` | [profile artifact](../tools/fast/evidence/R16-2026-11-28/artifacts/wasm64-memory64.wasm) / `local-20261128T015432.749621Z-b8f208f4caca`, `local-20261128T015524.170931Z-b8f208f4caca`, `local-20261128T015528.778371Z-b8f208f4caca` |
| `webassembly/webassembly-system-interface` | yes | yes | no | no | 0.071333 | `wasm-linux-x64` | [profile artifact](../tools/fast/evidence/R16-2026-11-28/artifacts/webassembly-system-interface.wasm) / `local-20261128T015432.749621Z-b8f208f4caca`, `local-20261128T015524.170931Z-b8f208f4caca`, `local-20261128T015528.778371Z-b8f208f4caca` |
| `webassembly/webassembly-text` | yes | yes | no | no | 0.083795 | `wasm-linux-x64` | [profile artifact](../tools/fast/evidence/R16-2026-11-28/artifacts/webassembly-text.wat) / `local-20261128T015432.749621Z-b8f208f4caca`, `local-20261128T015524.170931Z-b8f208f4caca`, `local-20261128T015528.778371Z-b8f208f4caca` |

Totals: emit 10/10, load 9/10, execute 0/10, native verified 0/10. `all_profiles_execute` is `false`.

The three reports are local run identifiers, not GitHub Actions run IDs. Expected `42\n` execution failed in all ten probes (exit code 79 for nine profiles); the Component Model probe did not load. See the per-run JSON and tool output for exact errors and commands.

## R17 Apple profile inventory - 2026-11-28

Three pinned runs per profile; all four fixtures must emit and pass custom signature-page hashes before either profile count is yes. Apple OS columns require Apple evidence.

| Apple registry ID | Emit | Custom signature hashes | Apple codesign executed | Apple loader load | Apple OS execute | Native Verified | Linux harness | Median gate (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | ---: |
| apple/arm64_32 | yes | yes | no | no | no | no | fail | 3.944184 |
| apple/arm64e | yes | yes | no | no | no | no | fail | 4.638038 |
| apple/ios | yes | yes | no | no | no | no | fail | 3.402255 |
| apple/ios-simulator | yes | yes | no | no | no | no | fail | 4.524342 |
| apple/macos | yes | yes | no | no | no | no | pass | 1.378017 |
| apple/macos-arm64 | yes | yes | no | no | no | no | fail | 3.207571 |
| apple/tvos | yes | yes | no | no | no | no | fail | 3.149861 |
| apple/tvos-simulator | yes | yes | no | no | no | no | fail | 3.165055 |
| apple/visionos | yes | yes | no | no | no | no | fail | 2.656669 |
| apple/visionos-simulator | yes | yes | no | no | no | no | fail | 3.251146 |
| apple/watchos | yes | yes | no | no | no | no | fail | 4.058901 |
| apple/watchos-simulator | yes | yes | no | no | no | no | fail | 2.461287 |

Totals: emit 12/12; custom signature hashes verified 12/12; Apple codesign executed 0/12; Apple loader load 0/12; Apple OS execute 0/12; native verified 0/12. Linux differential harness 1/12. See [R17 dated evidence](../tools/fast/evidence/R17-2026-11-28.json) for local run ID, fixture artifacts, commands, hashes and failures.

## R12 requested lane inventory - 2026-11-28

| Lane | CI run ID | Job status at observation | Pinned local evidence scope |
| --- | --- | --- | --- |
| linux-arm64 | 46158267136 | queued:not_completed | qemu-aarch64 user-mode hello prints 42; native ARM64 hardware remains unverified |
| macos-x64 | 46158267136 | queued:not_completed | Mach-O emitted on Linux; no Apple loader or kernel executed locally |
| macos-arm64 | 46158267136 | queued:not_completed | Mach-O emitted on Linux; no Apple loader or kernel executed locally |
| freebsd | 46158267136 | queued:not_completed | Foreign container emission only; no matching guest kernel executed locally |
| openbsd | 46158267136 | queued:not_completed | Foreign container emission only; no matching guest kernel executed locally |
| netbsd | 46158267136 | queued:not_completed | Foreign container emission only; no matching guest kernel executed locally |
| dragonfly | 46158267136 | queued:not_completed | Foreign container emission only; no matching guest kernel executed locally |
| haiku | 46158267136 | queued:not_completed | Foreign container emission only; no matching guest kernel executed locally |
| redox | 46158267136 | queued:not_completed | Foreign container emission only; no matching guest kernel executed locally |
| illumos | 46158267136 | queued:not_completed | Foreign container emission only; no matching guest kernel executed locally |
| serenityos | 46158267136 | completed:skipped | Configured-image lane skipped: image URL/SHA256 repository variables are absent |
| sovrenos | 46158267136 | completed:skipped | Configured-input lane skipped: input URL/SHA256 repository variables are absent; historical patched R18 smoke is separate evidence |
| android | 46158267136 | queued:not_completed | Three fresh QEMU ARM64 executions print 42 with host sysroot; no Android/Bionic device certification |
| 8-core | 46158278233 | queued:not_completed | Local host exposes four distinct cores; no registered 8-core self-hosted runner |
| cet | 46158278233 | queued:not_completed | Local strict hardware gate fails; no registered CET self-hosted runner |

[Full run log and evidence hashes](../tools/fast/evidence/R12-2026-11-28.json). Queued/skipped lanes do not certify native execution.

## R18 real foreign-kernel repair - 2026-11-28

Three complete `taskset -c 0` runs: **8/8 built, reproducible, correct output and native self-host checks in every run**. Each native compiler A runs four fixtures, compiles B, B compiles C, and C recompiles and executes all four fixtures. A, B and C match byte for byte. All emitted ELF program-header checks completed without stderr.

| Target | ELF build | Real-kernel load / execute | Native A=B=C | Native compiler SHA256 prefix |
| --- | --- | --- | --- | --- |
| freebsd | yes (3/3) | yes (3/3) | yes (3/3) | `a4889a844cdc1921` |
| openbsd | yes (3/3) | yes (3/3) | yes (3/3) | `45b7ce8f4c51631a` |
| netbsd | yes (3/3) | yes (3/3) | yes (3/3) | `a1abe1935d7ee15b` |
| dragonfly | yes (3/3) | yes (3/3) | yes (3/3) | `da2e7a779bf2fc11` |
| haiku | yes (3/3) | yes (3/3) | yes (3/3) | `b6e30b1516700b28` |
| redox | yes (3/3) | yes (3/3) | yes (3/3) | `69f40e388054c86a` |
| illumos | yes (3/3) | yes (3/3) | yes (3/3) | `9acb3be753f844ae` |
| serenityos | yes (3/3) | yes (3/3) | yes (3/3) | `f32e2f9250470bf4` |

Local run IDs: `local-r18-20261128-1795888228-1`, `local-r18-20261128-1795888810-2`, `local-r18-20261128-1795889082-3`.

[Full R18 evidence](../tools/fast/evidence/R18-2026-11-28.json) retains the pinned kernels/base images, QEMU/CPU commands, hashes, exact outputs/statuses, three full reports and the failed Redox disk-exhaustion attempt. These are real target-kernel/native-ABI results under full-system QEMU, with physical hardware qualification separate. SovrenOS historical smoke and unrelated matrix rows are retained. CI run observations are recorded separately; queued CI is not a pass. The Redox and SerenityOS CI adapters also passed locally from fresh digest-pinned images; those local checks are not GitHub Actions successes.

R18 workflow observations at `2026-11-28T18:25:48.687288+00:00`: `ci.yml` run `46175684500` was `queued` / `not_completed`; `verify-guest-os.yml` run `46175687207` was `queued` / `not_completed`. Both dispatches target code commit `4540a6e9bda9a2dc56de4798ee7df98b2a6dc441`; these statuses add no CI passing claim.

## R21 complete registry capability matrix - 2026-11-28

The table contains every one of the 39 registry IDs, with zero blank capability, proving-lane or run-ID cells. Base inventory snapshot: `67f302ed2355a47e324e5ac704339c0364945b9d`. R18 refreshes only the eight foreign ELF rows against source base `a6d49b1c4b6177d7a71c575577abdf236c0a6ec1` and exact source/runtime/driver/native-image hashes; other rows retain their earlier measured snapshots.

Load/Execute yes means the operation occurred in the stated environment. QEMU rows identify either Linux user mode/glibc or real target kernels under full-system virtualization. The eight R18 rows include native target-kernel compiler A=B=C; physical native hardware is unverified. Linux/QEMU ARM64 rows do not certify native ARM64 hardware or Android/Bionic. Store-profile PE execution is desktop Windows smoke, with Store sandbox qualification unverified. Native Verified is limited to the named kernel/ISA/profile context.

| Registry ID | Emit | Load | Execute | Native Verified | Proving lane | Run ID |
| --- | --- | --- | --- | --- | --- | --- |
| android | yes | yes (QEMU/Linux) | yes (QEMU/Linux) | no (not_verified) | linux-x64-wsl2-qemu-arm64 | local-r12-20261128T150834Z |
| android/shared-object | yes | yes (QEMU/Linux) | yes (QEMU/Linux) | no (not_verified) | linux-x64-wsl2-qemu-arm64-glibc-dlopen | local-r21-shared-20261128T151759Z |
| apple/arm64_32 | yes | no (not_verified) | no (not_run) | no (not_verified) | linux-x64-wsl2 | local-r10-20261128-2c65e2ca8541 |
| apple/arm64e | yes | no (not_verified) | no (not_run) | no (not_verified) | linux-x64-wsl2 | local-r10-20261128-2c65e2ca8541 |
| apple/ios | yes | no (not_verified) | no (not_run) | no (not_verified) | linux-x64-wsl2 | local-r10-20261128-2c65e2ca8541 |
| apple/ios-simulator | yes | no (not_verified) | no (not_run) | no (not_verified) | linux-x64-wsl2 | local-r10-20261128-2c65e2ca8541 |
| apple/macos | yes | no (not_verified) | no (not_run) | no (not_verified) | linux-x64-wsl2 | local-r10-20261128-2c65e2ca8541 |
| apple/macos-arm64 | yes | no (not_verified) | no (not_run) | no (not_verified) | linux-x64-wsl2 | local-r10-20261128-2c65e2ca8541 |
| apple/tvos | yes | no (not_verified) | no (not_run) | no (not_verified) | linux-x64-wsl2 | local-r10-20261128-2c65e2ca8541 |
| apple/tvos-simulator | yes | no (not_verified) | no (not_run) | no (not_verified) | linux-x64-wsl2 | local-r10-20261128-2c65e2ca8541 |
| apple/visionos | yes | no (not_verified) | no (not_run) | no (not_verified) | linux-x64-wsl2 | local-r10-20261128-2c65e2ca8541 |
| apple/visionos-simulator | yes | no (not_verified) | no (not_run) | no (not_verified) | linux-x64-wsl2 | local-r10-20261128-2c65e2ca8541 |
| apple/watchos | yes | no (not_verified) | no (not_run) | no (not_verified) | linux-x64-wsl2 | local-r10-20261128-2c65e2ca8541 |
| apple/watchos-simulator | yes | no (not_verified) | no (not_run) | no (not_verified) | linux-x64-wsl2 | local-r10-20261128-2c65e2ca8541 |
| linux/arm64 | yes | yes (QEMU/Linux) | yes (QEMU/Linux) | no (not_verified) | linux-x64-wsl2-qemu-arm64 | local-r10-20261128-2c65e2ca8541 |
| linux/arm64-shared-object | yes | yes (QEMU/Linux) | yes (QEMU/Linux) | no (not_verified) | linux-x64-wsl2-qemu-arm64-glibc-dlopen | local-r21-shared-20261128T151759Z |
| linux | yes | yes | yes | yes | linux-x64-wsl2 | local-r21-20261128T151639Z-delta |
| operating-systems/dragonfly | yes | yes (QEMU target kernel) | yes (QEMU target kernel) | yes (QEMU target kernel) | qemu-full-system-dragonfly-x86_64-kvm | local-r18-20261128-1795888228-1; local-r18-20261128-1795888810-2; local-r18-20261128-1795889082-3 |
| operating-systems/freebsd | yes | yes (QEMU target kernel) | yes (QEMU target kernel) | yes (QEMU target kernel) | qemu-full-system-freebsd-x86_64-kvm | local-r18-20261128-1795888228-1; local-r18-20261128-1795888810-2; local-r18-20261128-1795889082-3 |
| operating-systems/haiku | yes | yes (QEMU target kernel) | yes (QEMU target kernel) | yes (QEMU target kernel) | qemu-full-system-haiku-x86_64-kvm | local-r18-20261128-1795888228-1; local-r18-20261128-1795888810-2; local-r18-20261128-1795889082-3 |
| operating-systems/illumos | yes | yes (QEMU target kernel) | yes (QEMU target kernel) | yes (QEMU target kernel) | qemu-full-system-illumos-x86_64-kvm | local-r18-20261128-1795888228-1; local-r18-20261128-1795888810-2; local-r18-20261128-1795889082-3 |
| operating-systems/menuetos | yes | no (not_verified) | no (not_run) | no (not_verified) | linux-x64-wsl2 | local-r10-20261128-2c65e2ca8541 |
| operating-systems/netbsd | yes | yes (QEMU target kernel) | yes (QEMU target kernel) | yes (QEMU target kernel) | qemu-full-system-netbsd-x86_64-kvm | local-r18-20261128-1795888228-1; local-r18-20261128-1795888810-2; local-r18-20261128-1795889082-3 |
| operating-systems/openbsd | yes | yes (QEMU target kernel) | yes (QEMU target kernel) | yes (QEMU target kernel) | qemu-full-system-openbsd-x86_64-kvm | local-r18-20261128-1795888228-1; local-r18-20261128-1795888810-2; local-r18-20261128-1795889082-3 |
| operating-systems/redox | yes | yes (QEMU target kernel) | yes (QEMU target kernel) | yes (QEMU target kernel) | qemu-full-system-redox-x86_64-kvm | local-r18-20261128-1795888228-1; local-r18-20261128-1795888810-2; local-r18-20261128-1795889082-3 |
| operating-systems/serenityos | yes | yes (QEMU target kernel) | yes (QEMU target kernel) | yes (QEMU target kernel) | qemu-full-system-serenityos-x86_64-kvm | local-r18-20261128-1795888228-1; local-r18-20261128-1795888810-2; local-r18-20261128-1795889082-3 |
| operating-systems/sovrenos | yes | no (not_verified) | no (not_run) | no (not_verified) | linux-x64-wsl2 | local-r10-20261128-2c65e2ca8541 |
| webassembly/browser | yes | yes (Wasm engine) | no (failed) | no (not_verified) | wasm-linux-x64 | local-20261128T015432.749621Z-b8f208f4caca; local-20261128T015524.170931Z-b8f208f4caca; local-20261128T015528.778371Z-b8f208f4caca |
| webassembly/component-model | yes | no (failed) | no (failed) | no (not_verified) | wasm-linux-x64 | local-20261128T015432.749621Z-b8f208f4caca; local-20261128T015524.170931Z-b8f208f4caca; local-20261128T015528.778371Z-b8f208f4caca |
| webassembly/edge | yes | yes (Wasm engine) | no (failed) | no (not_verified) | wasm-linux-x64 | local-20261128T015432.749621Z-b8f208f4caca; local-20261128T015524.170931Z-b8f208f4caca; local-20261128T015528.778371Z-b8f208f4caca |
| webassembly/emscripten | yes | yes (Wasm engine) | no (failed) | no (not_verified) | wasm-linux-x64 | local-20261128T015432.749621Z-b8f208f4caca; local-20261128T015524.170931Z-b8f208f4caca; local-20261128T015528.778371Z-b8f208f4caca |
| webassembly/wasm32-single-instruction-multiple-data | yes | yes (Wasm engine) | no (failed) | no (not_verified) | wasm-linux-x64 | local-20261128T015432.749621Z-b8f208f4caca; local-20261128T015524.170931Z-b8f208f4caca; local-20261128T015528.778371Z-b8f208f4caca |
| webassembly/wasm32-threads-atomics | yes | yes (Wasm engine) | no (failed) | no (not_verified) | wasm-linux-x64 | local-20261128T015432.749621Z-b8f208f4caca; local-20261128T015524.170931Z-b8f208f4caca; local-20261128T015528.778371Z-b8f208f4caca |
| webassembly/wasm32-unknown-unknown | yes | yes (Wasm engine) | no (failed) | no (not_verified) | wasm-linux-x64 | local-20261128T015432.749621Z-b8f208f4caca; local-20261128T015524.170931Z-b8f208f4caca; local-20261128T015528.778371Z-b8f208f4caca |
| webassembly/wasm64-memory64 | yes | yes (Wasm engine) | no (failed) | no (not_verified) | wasm-linux-x64 | local-20261128T015432.749621Z-b8f208f4caca; local-20261128T015524.170931Z-b8f208f4caca; local-20261128T015528.778371Z-b8f208f4caca |
| webassembly/webassembly-system-interface | yes | yes (Wasm engine) | no (failed) | no (not_verified) | wasm-linux-x64 | local-20261128T015432.749621Z-b8f208f4caca; local-20261128T015524.170931Z-b8f208f4caca; local-20261128T015528.778371Z-b8f208f4caca |
| webassembly/webassembly-text | yes | yes (Wasm engine) | no (failed) | no (not_verified) | wasm-linux-x64 | local-20261128T015432.749621Z-b8f208f4caca; local-20261128T015524.170931Z-b8f208f4caca; local-20261128T015528.778371Z-b8f208f4caca |
| windows | yes | yes | yes | yes | windows-amd64-native-PE-smoke | local-r21-20261128T151639Z |
| windows/store | yes | yes (desktop Windows) | yes (desktop Windows) | no (not_verified) | windows-amd64-native-PE-smoke | local-r21-20261128T151639Z |

Totals across registry IDs: emit 39/39; load 24/39; execute 15/39; native verified 10/39. These counts retain the environment boundaries above.

Supplemental requested profile (outside the 39-ID registry):

| Profile | Emit | Load | Execute | Native Verified | Proving lane | Run ID |
| --- | --- | --- | --- | --- | --- | --- |
| windows-arm64 | no (CLI PermissionError) | no (not reached) | no (not reached) | no | linux-x64-wsl2-public-CLI-build-attempt | local-r21-20261128T151639Z |

The registry has ten OS IDs, including MenuetOS. All ten are present above. The extra Windows ARM64 row records three actual CLI failures caused by its retained non-executable driver; no Windows ARM64 host success is inferred.

[Full R21 evidence, per-operation run IDs, environment scopes and input/image hashes](../tools/fast/evidence/R21-2026-11-28.json). CI run `46158935856` is recorded as `pending` / `not_completed`; it supplies no completed CI certification.
