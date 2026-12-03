# Independent audit and repository cleanup — November 28, 2026

This is an ordinary commit and pull request. No Git tag or GitHub Release was created.
Baseline: `ffc4c8341910ebeeb134d4893b1e1761e04f4c9a`. The requested R4 #85, R5 #86, S3 #75, R1 #87 and R11 #88
were already merged before the audit; open conflicting PR #1 was left untouched.

The [full report](docs/audits/2026-11-28-independent-master-plan.md) replaces historical success claims with current
measurements. The strict master gate, 233-case canonical corpus on x64 and QEMU
ARM, 367-check crypto/TLS suite and eight tooling sections pass their stated
scope. Array reduction, tiny ELF, compiler sizes, copy speed, translation,
full sweep and native-hardware qualification remain unfinished.

Scratch files `a` and `b` were removed. Internal agent/audit notes moved to
`docs/archive/`; reference documents moved to `docs/`. Modules, registry and
lockfile now live together in `library/`. Installer, archive, verification and
workflow consumers use those paths. Essential CLI/build entrypoints remain.

The Windows ARM64 emission driver now has the correct executable Git mode;
its bytes are unchanged. The tooling gate now checks successful byte-identical
`-j1`/`-j2` builds instead of expecting the implemented parallel option to fail.
One malformed historical JSON terminator was repaired without changing numbers.

`tools/final_manifest.py` provides exact-byte hash/size and tracked-inventory
checks. Earlier manifest mismatches and failed legacy probes remain in the
audit evidence. Historical release notes are preserved in
[the archive](docs/archive/RELEASE_NOTES_PRE_INDEPENDENT_AUDIT.md).

## December 3, 2026 — final completion pass

Final clean-commit master at `23f8425b8a5a26792e8558ecfda5dae23ca62bd0`
(`dirty=[]`): **57 PASS / 0 FAIL / 0 UNVERIFIED** in **195.55 s**, exit 0
([receipt](evidence/final-completion/master-final2.json)). E1 **4.270 ms**,
E4 **29.795 ms** (all 540,818 page-boundary and forward-overlap cases pass) and
T1 **33.902 MB/s / 54.342 ms**. E4 is at this four-core WSL host's
memory-bandwidth wall: earlier clean runs failed at 30.478-31.082 ms and
standalone passes were 29.878/29.886 ms, so pass/fail is load-dependent; no
benchmark was special-cased and no guard was skipped.

The complete final cold sweep is **1,570 PASS / 59 FAIL of 1,629** with
`complete_sweep=true`, `input_drift=false`, `pass_all=false`
([JSON](evidence/final-completion/cold-final2.json)); every row was executed
and nothing is waived. This pass regenerated the derived generators
(`kernels_compiler_algorithms.inc`, 1000 algorithms; native pass templates,
569,312 B), all driver packs and `compilers/registry.json` (39 entries,
`stale=0`), and `release-files.json` (494 library pins / 68 release files /
3 profiles; `--check` exit 0). The sweep now forwards per-row timeouts instead
of truncating children at 15 s, so cross-fleet completes **11/11 facades**
(22.65 s); its per-check cap is 300 s.

Open red rows include hello-compile (3.96 ms vs 0.6), self-compile
(33.52 MB/s vs 50), `fast-sizes` 0/3 (hello 4.8 KB vs 4.3; 2 PT_LOADs vs 1;
self output mismatch), twenty fast optimizer markers, `backend-*` stale
authored drivers, the acceptance wrappers (gemm, stencil, loop-array_sum,
matmul256, domain-inventory 47/64, hardware IBT unverified),
`output-failure-paths` injected-short (11/12), `security-runtime-x86-privacy`,
ARM64 seccomp EINVAL under QEMU, and `scale-phase3` jobs/jobs8 (stale
disk-read oracle). Core sizes are **87,426 B Linux x64**, **99,216 B Linux
ARM64** and **76,288 B Windows PE**; conformance is **233/233 on both ISAs**;
the retained corpus is **82/82**; the fleet inventory is **39/39 dispatches
over 41 packs**. No tag, release, signing, attestation or publication was
performed; `main` remains at 0927bb6 and PR #100 remains a draft.
