# Final verification matrix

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
