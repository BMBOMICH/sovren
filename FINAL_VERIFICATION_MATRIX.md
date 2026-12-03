# Final verification matrix

Updated December 3, 2026, for the final completion pass on branch
`agent/full-completion` at revision `23f8425b8a5a26792e8558ecfda5dae23ca62bd0`
(`dirty=[]`). **The final master is 57/57 PASS; global qualification remains
incomplete because the complete cold sweep is 1,570/1,629 with 59 open rows
(`complete_sweep=true`, `pass_all=false`).** See the
[final master receipt](evidence/final-completion/master-final2.json) and
[summary](evidence/final-completion/README.md).

| Check | Candidate result | Evidence / boundary |
| --- | --- | --- |
| Linux core / Z2 | **PASS: 87,426 B** | Unchanged 100,000 B core ceiling; external full engine required |
| ARM64 core / Z2 | **PASS: 99,216 B** | Same ceiling; native engine exercised with QEMU |
| Windows PE core / Z3 | **PASS: 76,288 B** | Same ceiling; native Windows engine required |
| Packs and target dispatch | **41 packs; 39/39 Linux-x64 target dispatches PASS** | [Pack/CLI/negative controls](tools/fast/evidence/driver-split-2026-11-29/driver-packs.json); total installation exceeds 100 KB; full frontend and emitters are external |
| Bootstrap | **PASS: separate exact core AND full-backend chains** | Shipped = gen1 = gen2 = gen3 on x64 and ARM64 QEMU; [Windows kernel proves both chains too](tools/fast/evidence/driver-split-2026-11-29/windows-native.json) |
| P2.4 allocation | **PASS: 14 x86 / 27 ARM64 GPR homes, XMM and 14 YMM homes** | [Allocation/vector proofs](tools/fast/evidence/driver-split-2026-11-29/register-vector-allocation.json); ABI banks, coalescing, spills and extended call chains retained |
| Canonical conformance | **233/233 x64; 233/233 ARM64 QEMU** | [Detailed proof](tools/fast/evidence/driver-split-2026-11-29/conformance-233.json); 210 executions, 11 traps, 12 rejections per lane |
| T1 default full self-build | **PASS: 33.902 MB/s; 54.342 ms** | [11 live fresh processes](tools/fast/evidence/T1-2026-11-29.json) and [final master](evidence/final-completion/master-final2.json); 30 MB/s floor, full backend equality, default passes, no drift |
| E1 array sum | **PASS: 4.270 ms <=5.15 ms** | [Final master](evidence/final-completion/master-final2.json), [4,240 integer-range cases](tools/fast/evidence/driver-split-2026-11-29/unsigned-division.json); prior failures retained |
| Z1 minimal executable | **PASS: 282 B** | [Image security proof](tools/fast/evidence/driver-split-2026-11-29/Z1.json) |
| Loader security | **PASS** | [Ordinary and loader BPF oracles; unprivileged 1 MiB installation; refusal/exit controls](tools/fast/evidence/driver-split-2026-11-29/driver-runtime.json) |
| ARM64 kernel seccomp | **PASS in full-system QEMU** | [Current kernel receipt](tools/fast/evidence/driver-split-2026-11-29/arm64-seccomp-vm.json); no physical hardware claim |
| Crypto/TLS closeout | **367/367 PASS; no drift** | [Exact subset](tools/fast/evidence/driver-split-2026-11-29/crypto-367.json); global full-sweep flags stay false because `--only` selected this subset |
| Compiler components | **34/34 PASS** | [Individual results](tools/fast/evidence/driver-split-2026-11-29/components.json) |
| Installation and packaging | **19/19 installers PASS; flat packaging PASS** | [Installers](tools/fast/evidence/driver-split-2026-11-29/installers.json), [core/backend flat proof](tools/fast/evidence/driver-split-2026-11-29/flat-packaging.json) |
| Windows kernel | **PASS: three core/backend generations, argv, Unicode, entropy, files, PE protections** | [Native receipt](tools/fast/evidence/driver-split-2026-11-29/windows-native.json); separate 2 KiB hello goal stays unmet |
| Full master | **57 PASS / 0 FAIL / 0 UNVERIFIED; exit 0** | [Full execution](evidence/final-completion/master-final2.json), 195.55 seconds at `23f8425`; no row waived |
| E4 exact copy | **PASS: 29.795 ms <=30 ms** | [Final master](evidence/final-completion/master-final2.json); all 540,818 guarded cases pass; earlier clean runs failed at 30.478-31.082 ms and standalone passes were 29.878/29.886 ms, so pass/fail is load-dependent at the host bandwidth wall |
| Native fleet certification | **FAIL: 2/39 qualified lanes** | All 39 target dispatches do not establish 39 native-kernel certificates |
| Exact-byte manifests | Regenerated and checked for the staged inventory | Includes cores, engines, sources and current receipts; matching hashes do not close the remaining master failures |

## Historical PR #91 qualification

Everything from this heading down retains the earlier PR #91/#95 baseline. Its
fresh receipts and failures stay as measured; they are not reused as current
results for `cdb59c5`.

Updated November 29, 2026, on `79178b3abf5ebdf89c8892c4dc25f170534827fb` (PR #91).
Release qualification remains **UNVERIFIED**. The full inventory has now been
attempted, and its failures remain open. The
[qualification report](docs/audits/2026-11-29-post-pr91-qualification.md) links every
fresh receipt; the [November 28 audit](docs/audits/2026-11-28-independent-master-plan.md)
remains historical evidence for its own baseline.

| Check | Current finding | Evidence / boundary |
| --- | --- | --- |
| Full cold sweep / R1 | 1,629/1,629 attempted; 1,570 PASS / 59 FAIL | `complete_sweep=true`, `pass_all=false`, `input_drift=false`; [full JSON](evidence/final-completion/cold-final2.json) at `23f8425` |
| Canonical conformance | 233/233 x86; 233/233 ARM64 QEMU | 32 cold-sweep shards; no native ARM hardware claim |
| Bootstrap | Both architecture chains pass twice | `bootstrap-1` and `bootstrap-2`; shipped = gen1 = gen2 = gen3 |
| Crypto/TLS closeout | 367/367 | Exact `crypto-closeout-*` subset of the current sweep; independent cryptographic certification open |
| Library inventory | 248/248 entries | Separate public-surface and provider checks retain their own rows |
| Zero-return ELF / Z1 | **282 B, VERIFIED** | [Fresh receipt](tools/fast/evidence/agent2-2026-11-29/z1-pr91.json); PIE, NX, W^X and IBT property checks |
| Array sum / E1 | **4.270 ms ≤15 ms** | [Final master](evidence/final-completion/master-final2.json); loop-invariant motion permitted |
| Memory copy / E4 | **PASS: 29.795 ms ≤30 ms** | Final master; 8 MiB ×32; 540,818 page-boundary and forward-overlap cases pass; load-dependent at the bandwidth wall |
| Self-build / T1 | **PASS: 54.342 ms; 33.902 MB/s** | [Final master](evidence/final-completion/master-final2.json); floor 30 MB/s |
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
