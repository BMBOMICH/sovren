# Final verification matrix

Updated November 29, 2026, for the architecture continuation on merged PR #94
(`d94428463cfe666a2e44f434aec17ded314096aa`). **Architecture qualification remains
INCOMPLETE.** P2.4 and T1 now pass; compact compiler images and loadable foreign
driver packs remain unimplemented. The
[architecture report](docs/audits/2026-11-29-architecture-upgrade.md) and
[status](tools/fast/evidence/architecture-completion-2026-11-29/architecture-status.json)
link the exact current receipts.

| Check | Candidate result | Evidence / boundary |
| --- | --- | --- |
| Full global allocation / P2.4 | **PASS: 14 x86 / 27 ARM64 GPR homes**, ABI/clobber banks, coalescing and spill costs | [Allocation proofs](tools/fast/evidence/architecture-completion-2026-11-29/register-vector-allocation.json); XMM homes and generic YMM SSA pressure spills are exercised |
| Canonical conformance | **233/233 x86; 233/233 ARM64 QEMU** | Fresh full-master executions; [master commands](tools/fast/evidence/architecture-completion-2026-11-29/master-final.json), [x86 detailed proof](tools/fast/evidence/architecture-completion-2026-11-29/native-pass-conformance.json), [same-image ARM64 detailed proof](tools/fast/evidence/architecture-completion-2026-11-29/conformance-arm64.json) |
| Bootstrap | **PASS on both architectures** | [Shipped = gen1 = gen2 = gen3](tools/fast/evidence/architecture-completion-2026-11-29/bootstrap-final.json) |
| Full master gate | **52 PASS / 4 FAIL / 0 UNVERIFIED** | [Full receipt](tools/fast/evidence/architecture-completion-2026-11-29/master-final.json), 164.9 seconds; no failed row waived |
| Selected compiler component suite | **34/34 PASS** | [Individual results](tools/fast/evidence/architecture-completion-2026-11-29/fast-final.json); this is not the full cold sweep |
| Default optimized self-build / T1 | **PASS: 36.293532 MB/s; 50.507292 ms** | [11 fresh processes](tools/fast/evidence/T1-2026-11-29.json); 30 MB/s floor, no input drift, all outputs equal shipped |
| AVX2 array sum / E1 | **PASS: 4.959 ms <=5.15 ms** | [Latest measurement](tools/fast/evidence/architecture-completion-2026-11-29/E1-final.json); [4,240 executed integer-range cases](tools/fast/evidence/architecture-completion-2026-11-29/unsigned-division.json). Earlier failing integrated measurements remain in historical receipts |
| Exact memory copy / E4 | **FAIL: 35.088 ms >30 ms** | [Integrated measurement](tools/fast/evidence/architecture-completion-2026-11-29/E4-final.json); 540,818 guarded cases passed. [Rejected candidate experiment](tools/fast/evidence/architecture-completion-2026-11-29/copy-stream-experiment.json) does not override it |
| Linux compiler / Z2 | **FAIL: 1,387,604 B** | 100,000 B ceiling; complete installed ELF; [image/segment inventory](tools/fast/evidence/architecture-completion-2026-11-29/compiler-images.json) |
| ARM64 compiler / existing Z2 coverage | **FAIL: 940,204 B** | Existing 100,000 B ceiling retained |
| Windows compiler / Z3 | **FAIL: 1,264,640 B native PE**; 850,996 B ELF cross driver | 100,000 B PE ceiling; [current image hashes](tools/fast/evidence/architecture-completion-2026-11-29/compiler-images.json) |
| Driver packs and target fleet | **NOT IMPLEMENTED; 2/39 qualified execution lanes** | All 39 registry entries retained; 11 structural facades pass. This does not qualify universal execution |
| Windows native build | **PASS: hardening, hello, argv, entropy, files and two fixed-point self-generations** | [Windows-kernel receipt](tools/fast/evidence/architecture-completion-2026-11-29/windows-native-guarded.json); PE W^X, DEP/ASLR/high entropy and CFG retained |
| Minimal executable / Z1 | **282 B, PASS** | Latest full master retains executable-security controls |
| Crypto/TLS and security | Recorded full-master rows pass on both Linux execution lanes | [Full receipt](tools/fast/evidence/architecture-completion-2026-11-29/master-final.json); includes ARM64 full-system seccomp receipt. No independent certification or physical hardware claim |
| Exact-byte manifests | Regenerated for the staged candidate inventory | Hash verification establishes inventory identity, not architecture or performance qualification |
| Acceptance admin merge | **NOT READY** | Size/driver-pack requirement, fleet qualification and integrated E4 remain open |

## Historical PR #91 qualification

Updated November 29, 2026, on `79178b3abf5ebdf89c8892c4dc25f170534827fb` (PR #91).
Release qualification remains **UNVERIFIED**. The full inventory has now been
attempted, and its failures remain open. The
[qualification report](docs/audits/2026-11-29-post-pr91-qualification.md) links every
fresh receipt; the [November 28 audit](docs/audits/2026-11-28-independent-master-plan.md)
remains historical evidence for its own baseline.

| Check | Current finding | Evidence / boundary |
| --- | --- | --- |
| Full cold sweep / R1 | 1,703/1,703 attempted; 1,548 PASS / 155 FAIL | `complete_sweep=true`, `pass_all=false`, `input_drift=false`; [full JSON](tools/fast/evidence/agent2-2026-11-29/cold-suite.json) |
| Canonical conformance | 233/233 x86; 233/233 ARM64 QEMU | 32 cold-sweep shards; no native ARM hardware claim |
| Bootstrap | Both architecture chains pass twice | `bootstrap-1` and `bootstrap-2`; shipped = gen1 = gen2 = gen3 |
| Crypto/TLS closeout | 367/367 | Exact `crypto-closeout-*` subset of the current sweep; independent cryptographic certification open |
| Library inventory | 248/248 entries | Separate public-surface and provider checks retain their own rows |
| Zero-return ELF / Z1 | **282 B, VERIFIED** | [Fresh receipt](tools/fast/evidence/agent2-2026-11-29/z1-pr91.json); PIE, NX, W^X and IBT property checks |
| Array sum / E1 | **9.238094 ms ≤15 ms** | [Fresh 7-sample receipt](tools/fast/evidence/agent2-2026-11-29/e1-pr91.json); loop-invariant motion permitted |
| Memory copy / E4 | **MISSED: 36.368265 ms >30 ms** | 8 MiB ×32; separate 64 MiB ×1 is 9.863517 ms; 540818 page-boundary and forward-overlap cases passed |
| Self-build / T1 | **MISSED: 165.140479 ms; 9.655222 MB/s** | [Fresh CPU-0 receipt](tools/fast/evidence/agent2-2026-11-29/roadmap-targets.json); floor 30 MB/s |
| Same-input assembler parity | **FAIL: assembler rejects Sovren input** | Immutable assembler; different own-source programs do not prove same-input parity |
| Linux compiler / Z2 | **MISSED: 1,479,860 B** | Ceiling 100,000 B; complete shipped image |
| Windows compiler / Z3 | **MISSED: 1,177,972 B driver; 1,227,264 B native PE** | Ceiling 100,000 B each |
| Compiler profiling | Fixed address map; 9,519 samples / 1,082 symbols | [Byte-identical private-dump control](tools/fast/evidence/agent2-2026-11-29/self-profile.json) |
| Library Git-object / history policy | Fresh supplemental reruns pass | Specific library-blob check and 8 release-policy checks; initial failures preserved |
| Canonical library registry | **FAIL: source-commit metadata stale** | Separate `registry-pins` result; no rewrite to suppress it |
| Scale / S1–S5/R8 | **31/33 scale entries pass; jobs/jobs8 time out** | 1/2/4-worker openat trace permits only output/atomic temp writes; speedup remains unqualified |
| Wasm | **10/10 profile programs; Component Model, atomic-add, SIMD and guest policy PASS** | [Fresh capability receipt](tools/fast/evidence/agent2-2026-11-29/wasm-capabilities-pr91.json); engine execution |
| WASI execution | **6/6 stdout matches native** | [Fresh owner-check trace](tools/fast/evidence/agent2-2026-11-29/wasi-execution-pr91.json) |
| ARM64 seccomp | Full-system VM prerequisites absent in this run | No promotion of user-mode QEMU refusal to kernel enforcement |
| Foreign kernels / R18 | Earlier real-kernel QEMU receipts retained | No blanket claim of a new 8/8 VM rerun or physical hardware qualification |
| Apple | Earlier 12 profile emission/signature results retained | No new Apple loader/OS execution qualification |
| Native hardware / CI | Unqualified where no current executed proof exists | No queued/skipped/cancelled CI is called passing |
| Final byte inventory | Regenerated for delivered tracked files | Run `python3 -B tools/final_manifest.py --check`; hashes do not certify correctness |

The previous strict-master summary of 42 PASS / 0 FAIL / 2 UNVERIFIED belongs to
the PR #88 audit. It is not reused as a current PR #91 roadmap pass.
