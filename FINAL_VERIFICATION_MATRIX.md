# Final verification matrix

Updated November 29, 2026, for the candidate based on PR #93
(`fc85b41ac1f3edc4ffbd61ee9a8572b5ee96fa86`). **Architecture qualification is
INCOMPLETE.** The [architecture report](docs/audits/2026-11-29-architecture-upgrade.md)
links complete current receipts and the remaining implementation work.

| Check | Candidate result | Evidence / boundary |
| --- | --- | --- |
| Full global allocation / P2.4 | **NOT IMPLEMENTED: 9 x86 / 24 ARM64 GPR homes** | Required 14/27 and full vector allocation; [status](tools/fast/evidence/architecture-upgrade-2026-11-29/architecture-status.json) |
| Canonical conformance | **233/233 x86; 233/233 ARM64 QEMU** | [x86](tools/fast/evidence/architecture-upgrade-2026-11-29/conformance-x86.json), [ARM64](tools/fast/evidence/architecture-upgrade-2026-11-29/conformance-arm64.json) |
| Bootstrap | **PASS on both architectures** | [Shipped = gen1 = gen2 = gen3](tools/fast/evidence/architecture-upgrade-2026-11-29/bootstrap.log) |
| Crypto/TLS closeout | **367/367** | [Inventory-checked receipt](tools/fast/evidence/architecture-upgrade-2026-11-29/crypto367.json); no certification claim |
| Minimal executable / Z1 | **282 B, PASS** | [Fresh receipt](tools/fast/evidence/architecture-upgrade-2026-11-29/z1.json) |
| Default optimized self-build / T1 | **FAIL: 13.927036 MB/s; 114.938308 ms** | [11 fresh processes](tools/fast/evidence/T1-2026-11-29.json); floor 30 MB/s |
| AVX2 array sum / E1 | **FAIL: 5.285 ms >5.15 ms** | [Selected master cells](tools/fast/evidence/architecture-upgrade-2026-11-29/master-cells.json); standalone and master ceilings both 5.15 ms |
| Linux compiler / Z2 | **FAIL: 1,550,532 B** | Ceiling 100,000 B; complete image; no driver pack |
| ARM64 compiler / existing Z2 coverage | **FAIL: 996,916 B** | Existing 100,000 B ceiling retained |
| Windows compiler / Z3 | **FAIL: 1,227,264 B native PE; 1,177,972 B ELF cross driver** | Ceiling 100,000 B; [image hashes](tools/fast/evidence/architecture-upgrade-2026-11-29/architecture-status.json) |
| Native feature facts | **5,209/5,209 in each lane** | Explicit masks, comments/quotes/token boundaries and protected EOF |
| Forwarding/allocation state | **256/256, 18 MiB per lane** | [Full-state differential receipt](tools/fast/evidence/architecture-upgrade-2026-11-29/native-state.json) |
| Selected compiler checks | **16/27; eleven failures open** | [Baseline 4/26 comparison](tools/fast/evidence/architecture-upgrade-2026-11-29/compiler-checks-comparison.json); no baseline pass lost |
| Target fleet | **39 registry entries retained** | No new all-target execution or driver-pack qualification |
| Exact-byte manifests | Regenerated for this candidate | Hash verification does not certify correctness or speed |
| Admin merge | **NOT READY** | P2.4, T1, E1, Z2 and Z3 acceptance requirements unmet |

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
