# PR #101 final audit receipt

Candidate: e4c6d7ee5bd15a2e70f328ecd9563de265fb62e5 on fix/audit-blockers-20261208.

Strict master: **57/57 PASS**. E4 copy: **29.606222 ms < 30.0 ms**, with **542,610** boundary/overlap controls. All 37 maintained target engines were promoted; MenuetOS and Windows Store retain existing packs because builders are absent.
Protected legacy ARM64 SHA-256: 66bc69cc32b94138cbff6afc895d8c9b1030a46f982f6c1d540e50b8843c6002.

Local sweep: **1653/1663 PASS**, complete=True, input_drift=False. Status counts: {"BLOCKED": 3, "FAIL": 7, "PASS": 1653, "UNVERIFIED": 0}.
GitHub sweep: **1648/1663 PASS, 12 FAIL / 3 BLOCKED**, complete=true, input_drift=false. [Run 48091733700](https://github.com/BMBOMICH/sovren/actions/runs/48091733700) is not green.

Every return code, sample, threshold and restriction is preserved in the raw receipts. Complete means all planned rows were observed. This wrap-up changed no threshold, fixture count, watchdog or memory cap. The existing hosted p5_scaling adaptive threshold is retained as raw evidence and does not qualify the dedicated eight-core contract.

## Remediation delivered

The candidate restores strict E4 copy acceptance and regenerates maintained kernel/core/backend, registry, release, corpus and fleet pins. It retains zero-sugar rejection, long_alias visibility, bounded crypto inspection, sealed verified backend loading and verification lock acquisition capped at three attempts. The 57-row strict-master result remains distinct from cold-sweep/release acceptance.

## Remaining failures

- acceptance-domain-inventory
- acceptance-integer-bintrees18
- acceptance-memory-8m
- acceptance-stencil
- fast-compiler_code_reservation
- fast-findkernelgen
- fast-sizes
- performance-hello-compile
- performance-self-compile
- registry-pins
- sovrenos-local-extended-abi
- sovrenos-local-protected
- sovrenos-local-smoke

Generated find kernels, the code-reservation deferred-release contract and library repository-URL reproducibility require remediation. Hosted SovrenOS probes fail before boot because QEMU requests a 1 GiB JIT buffer under the existing 1 GiB process cap. Performance misses retain their original ceilings.

## Environment and target scope

- Candidate fleet ledger: 39/39 emit and structural format validation, 13/13 available executions; 26 target runners unavailable. Structural validation does not certify an OS loader. Driver and emitted image hashes match both final sweep inventories.
- Local i3-10100: four physical cores and eight logical CPUs. Keep -j4/-j8 correctness and raw speedups; eight-physical-core qualification remains BLOCKED and the 3.5x target is unchanged.
- Native Intel CET is BLOCKED locally. Bochs IBT/SHSTK architectural controls passed on GitHub in emulated scope; native CET lane was skipped.
- TCC is absent. Foreign native kernels are UNVERIFIED locally. Matching remote receipts qualify named Linux AArch64, Windows x64, macOS x64 and BSD fixtures. macOS ARM64 has exact hello and 137-case native language/fixed-point evidence; its full native-fleet job remains cancelled.
- Windows ARM64 uses an x64 PE compiler under OS emulation; no native ARM64 compiler is claimed.
- All ten Wasm profiles pass 137/137 engine language controls. Generic fleet load/execute fields retain observed Node import/memory limitations.
- Windows SDK packaging passed with the maintained Windows compiler; this does not rebuild the retained windows/store target or establish Store certification.

## Merge disposition

The requested clean GitHub Actions precondition is unmet. Merge and Desktop synchronization are not recorded as complete. Machine-readable scope and exact hashes are in summary.json, target-capability-matrix.json and ci-platform-receipts.json.
