# Final verification matrix

Independent audit: November 28, 2026, baseline `ffc4c8341910ebeeb134d4893b1e1761e04f4c9a` (PR #88).
Release qualification remains **UNVERIFIED** because the full cold sweep,
hardware qualification and several speed/size targets remain unfinished.
See [all workstreams, phase rows and N01–N50](docs/audits/2026-11-28-independent-master-plan.md) for exact scope and PRs.

| Check | Current finding | Evidence / boundary |
| --- | --- | --- |
| Full `master_gate.py --strict` | 42 PASS / 0 FAIL / 2 UNVERIFIED | [tools/fast/evidence/independent-audit-2026-11-28/master-gate-after.json](tools/fast/evidence/independent-audit-2026-11-28/master-gate-after.json); not a universal roadmap gate |
| Canonical conformance | 233/233 x64; 233/233 QEMU ARM | Fresh full corpus; PR #83; complete native-platform matrix open |
| Crypto/TLS | 367/367 | Fresh current-compiler suite; PR #64; selected limbo/PKIX and bounded timing scope |
| Libraries | 230 direct facades pass; 494 recursive pins | PR #85; historical 233/240 populations kept distinct |
| Goose | 16/16 x64 + 16/16 QEMU ARM | Strict gate; PR #86; host-C reference |
| ELF/PE hardening | Split W^X, PIE, NX stack; PE 0x4160 | Hardware CET/BTI and native ARM kernel enforcement unqualified |
| Atomics | 400,000 exact increments per ISA | Four threads x100,000; x64 and QEMU ARM |
| Array sum | **MISSED: 161.967103 ms** | Retained 100-million-operation fixture, seven samples; earlier 6.183 ms not reproduced |
| Memory copy | **MISSED: 62.966401 ms >30 ms** | 8 MiB x32 exact-byte fixture; 540,804 correctness controls pass |
| Memory set | 24.772501 ms <30 ms | Distinct 8 MiB x32 exact-byte fixture |
| Self-build | **MISSED: 152.312702 ms; 10.467 MB/s** | Linux filesystem, 1,594,247-byte input; assembler uses a different input |
| Hello/startup | 0.4907 /0.1163 ms | Three batches, 21 fresh samples each; compile/version scopes |
| Cold parallel | -j8 4.955131x; -j4 3.352551x | Eight-worker 3.5x passes; four-worker target misses; four physical cores/eight logical CPUs |
| Parallel writes | Only output atomic temporary file | Fresh strace; no disk cache/intermediate reads; OS page cache not flushed |
| Source/import/symbol scale | 11/11 selected scale checks pass | 200,000,000 structural source bytes; 5,000 files; one million symbols |
| Symbol lookup | 16.423 ns sequential; 7.595 ns hot | Different documented probe-loop working sets |
| Zero-return ELF | **MISSED: 4,499 B >282 B** | Current default and failed original Z1 size assertion; old artifact retained |
| Compiler sizes | **MISSED: 1,479,924 B Linux; 1,227,264 B Windows** | 100,000-byte goal; hardening retained |
| Single source | **MISSED: 13 target forks remain** | Legacy arrow matcher still present |
| Wasm | 10/10 profile programs execute; atomic-add fails | SIMD passes; `all_profiles_execute=false` |
| Foreign kernels | Retained 8/8 real-kernel QEMU self-hosting | PR #82; checked image/driver/source identities; VMs not all rerun |
| Apple | 12/12 emit/signature hash; 0/12 Apple execution | PR #32; no native Apple/loader certification |
| Native Windows x64 | Fresh compiler hello returns 42 | Limited compile/execute smoke |
| Path/name reproducibility | Three runs pass four format/target pairs | PE-ARM64 driver execute bit repaired; bytes unchanged |
| Language/tooling | Eight tooling sections, borrow, float, shadow, diagnostic checks pass | Linux task-entry debug only; full ABI/general language scope remains bounded |
| Full cold sweep | **UNFINISHED** | PR #87 is a bounded checkpoint, `complete_sweep=false` |
| Final byte inventory | Check `python3 tools/final_manifest.py --check` | Initial baseline had 45 mismatches; final delivery records the regenerated result |

Older contradictory close-out tables are retained as historical evidence in
[the archive](docs/archive/FINAL_VERIFICATION_MATRIX_PRE_INDEPENDENT_AUDIT.md).
