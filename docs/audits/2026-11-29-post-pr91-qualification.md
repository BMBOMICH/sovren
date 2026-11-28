# Post-PR #91 qualification — November 29, 2026

Baseline: `79178b3abf5ebdf89c8892c4dc25f170534827fb` (admin squash merge of PR #91).
Linux compiler SHA-256: `ee1d0a387a99936b4761ae52e795a1a533a8a2ed83ab556b7a5359c3db324e10`.
This report records new local execution on the PR #91 compiler. It does not replace
the [November 28 independent audit](2026-11-28-independent-master-plan.md) or rewrite its historical measurements.

**Release qualification remains open.** All 1,703 inventory entries were attempted in
one uncancelled cold sweep: 1,548 passed and 155 failed, with
`complete_sweep=true`, `pass_all=false`, and `input_drift=false`.
Completion records execution of the full inventory; failed and timed-out child gates
remain failures. No budget, comparison baseline, memory bound or watchdog was relaxed.

## Remaining requested budgets

| Row | Fresh finding | Requirement | Result |
| --- | --- | --- | --- |
| Z2 | Linux compiler 1,479,860 B | ≤100,000 B | FAIL |
| Z3 | Windows hosted driver 1,177,972 B; native PE 1,227,264 B | ≤100,000 B each | FAIL |
| T1 | 165.140479 ms; 9.655222 MB/s | ≥30 MB/s | FAIL |
| sa-parity | Immutable assembler rejects `native_core.sov` at line 1 | Same source, identical self-build output, ratio ≤1 | FAIL |
| E4 | 8 MiB ×32: 36.368265 ms; 64 MiB ×1: 9.863517 ms | ≤30 ms for each retained fixture | FAIL |
| R1 | 1,703/1,703 inventory entries attempted, 155 failed | Complete passing qualification | OPEN |

The timing row named `translation` is an existing regression guard; its PASS does
not mean T1 or assembler parity passes. Its separate-tool own-source timing is
also not the same-input parity test. The assembler executable and source remain
byte-pinned; the measured refusal has not been reclassified as a speed success.

Receipts: [roadmap-targets.json](../../tools/fast/evidence/agent2-2026-11-29/roadmap-targets.json), [e4-pr91.json](../../tools/fast/evidence/agent2-2026-11-29/e4-pr91.json).
The E4 copy correctness control reports: **540818 page-boundary and forward-overlap cases passed**.
The 8 MiB and 64 MiB fixtures remain separately named; neither is claimed to
recover the absent historical 40.6 ms fixture.

Additional scratch experiments compared the production AVX2 copy leaf with
legacy SSE2 and VEX-encoded 128-bit stores. Both narrower alternatives missed
30 ms on the 8 MiB fixture. No experimental kernel was promoted. See
[copy-width-trial.json](../../tools/fast/evidence/agent2-2026-11-29/copy-width-trial.json) for every sample, hashes and the reproduction harness.

## Preserved PR #91 fixes

New runs reproduce the minimal **282-byte ELF**, with PIE, NX,
W^X, no dynamic loader, and its IBT property check. Array sum is **9.238094 ms**,
below the 15 ms ceiling, over the existing 100-source-level-reduction fixture.
That fixture permits loop-invariant code motion; this is not a claim of 100
separate physical memory traversals. Both compiler bootstrap chains pass twice.
Canonical conformance is 233/233 x86
and 233/233 ARM64 under QEMU.

Receipts: [z1-pr91.json](../../tools/fast/evidence/agent2-2026-11-29/z1-pr91.json), [e1-pr91.json](../../tools/fast/evidence/agent2-2026-11-29/e1-pr91.json), and the bootstrap/conformance
entries in [cold-suite.json](../../tools/fast/evidence/agent2-2026-11-29/cold-suite.json).

The full sweep includes exactly the 367 jobs from
`tests/gates/crypto_acceptance_gate.py`: **367/367** passed. These are the
`crypto-closeout-*` entries, a subset of the 647 crypto
inventory entries, not an additional population added to the full-sweep count.
Native ARM64 timing and independent cryptographic certification remain outside
this WSL/QEMU run.

Fresh Wasm execution passes all ten profiles, including Component Model,
plus the separate atomic-add, SIMD-equality and guest-policy controls. The six
Node WASI fixtures also match native stdout and exit behavior. These are engine
execution results, distinct from native target hardware certification.
Receipts: [wasm-capabilities-pr91.json](../../tools/fast/evidence/agent2-2026-11-29/wasm-capabilities-pr91.json) and [wasi-execution-pr91.json](../../tools/fast/evidence/agent2-2026-11-29/wasi-execution-pr91.json).

## Verification-tool repairs

- `tools/verification/master_check.py` now adds `tools/fast` to its module search
  path before loading the owner gate. This removes the `source_dependencies`
  import failure that otherwise prevents all owner checks from executing.
- `tools/fast/profile_sampled.py` uses the current CLI seam, stages relative
  compiler includes, and dumps stable-ID task names/addresses from
  `p3_symnames`. It rejects an empty or out-of-image symbol map. The private
  dump compiler must still emit the byte-identical production compiler.

The repaired profiler attributed 9,519 production-compiler samples
to 1,082 symbols. The leading functions were
`p3_sym_probe` (9.92%),
`source_parens` (6.12%) and
`p3_mod_refs` (4.56%).
The earlier empty map incorrectly attributed samples to the prelude. This repair
provides attribution; it does not itself improve compiler throughput.
See [self-profile.json](../../tools/fast/evidence/agent2-2026-11-29/self-profile.json).

## Full inventory and unresolved failures

The complete per-check commands, exit codes, timings, output tails and available
child JSON are retained in [cold-suite.json](../../tools/fast/evidence/agent2-2026-11-29/cold-suite.json); the console log is
[cold-suite.log](../../tools/fast/evidence/agent2-2026-11-29/cold-suite.log). The compact [qualification-summary.json](../../tools/fast/evidence/agent2-2026-11-29/qualification-summary.json) includes
every failed check ID and diagnostic tail.
Only trailing spaces/tabs were removed from the readable console log.
The [original console byte stream](../../tools/fast/evidence/agent2-2026-11-29/cold-suite.raw.log.gz)
is preserved verbatim in gzip, with stream/archive hashes in the summary.

| Inventory prefix | Attempted | Passed | Failed |
| --- | ---: | ---: | ---: |
| acceptance | 23 | 4 | 19 |
| autores | 1 | 1 | 0 |
| backend | 15 | 2 | 13 |
| bootstrap | 2 | 2 | 0 |
| checked | 1 | 1 | 0 |
| compiler | 1 | 1 | 0 |
| conformance233 | 32 | 32 | 0 |
| cross | 1 | 0 | 1 |
| crypto | 647 | 647 | 0 |
| domain | 4 | 4 | 0 |
| dynamic | 1 | 1 | 0 |
| emitted | 2 | 2 | 0 |
| environment | 1 | 1 | 0 |
| fast | 272 | 173 | 99 |
| fleet | 39 | 39 | 0 |
| fuzz | 4 | 4 | 0 |
| goose | 32 | 32 | 0 |
| hardware | 1 | 1 | 0 |
| libraries | 248 | 248 | 0 |
| library | 32 | 32 | 0 |
| native | 4 | 4 | 0 |
| output | 2 | 2 | 0 |
| p5 | 56 | 48 | 8 |
| performance | 6 | 4 | 2 |
| pkix | 10 | 10 | 0 |
| privacy | 1 | 1 | 0 |
| public | 4 | 4 | 0 |
| registry | 1 | 0 | 1 |
| release | 3 | 2 | 1 |
| sanitizers | 1 | 1 | 0 |
| scale | 33 | 31 | 2 |
| security | 117 | 116 | 1 |
| sovrenos | 3 | 3 | 0 |
| strcat | 1 | 1 | 0 |
| tco | 1 | 1 | 0 |
| tooling | 6 | 6 | 0 |
| translation | 1 | 1 | 0 |
| unresolved | 1 | 1 | 0 |
| verification | 1 | 1 | 0 |
| web | 3 | 3 | 0 |
| wipe | 1 | 1 | 0 |
| workflow | 1 | 0 | 1 |
| workloads | 87 | 80 | 7 |

The failed original rows have not been dropped or overwritten. They include
retained historical fixtures with unavailable original fragment/provider sources,
speed limits, stale internal compiler probes/generators, watchdog expirations,
and host prerequisites. Read the exact diagnostic rather than treating all
failures as one compiler defect.

The initial shallow checkout lacked two required Git commits. After fetching
those exact objects, the library registry check and all 8 release-policy checks
pass in separate, fresh runs. Both original sweep failures remain in its count.
Supplemental receipts: [registry-history-recheck.json](../../tools/fast/evidence/agent2-2026-11-29/registry-history-recheck.json) and
[release-policy-history-recheck.json](../../tools/fast/evidence/agent2-2026-11-29/release-policy-history-recheck.json). The
[supplemental-runs.json](../../tools/fast/evidence/agent2-2026-11-29/supplemental-runs.json) index records their invocation metadata and
explains the owner tools' historical date labels.

The separate `registry-pins` check still reports canonical library source-commit
metadata as stale; this is distinct from verifying the 494 pinned Git blobs.
The library pins have not been rewritten to suppress that failure.

The scale group passed 31/33 entries. Both `jobs` and `jobs8` expired with exit
124, so this run does not establish either speedup target. The fresh `openat`
trace passed for 1/2/4-worker builds: images were byte-identical, only the requested
output and its atomic temporary file were written, and no Python cache files were
created. Output isolation does not establish parallel speedup.

The workflow assertion expects `windows-2025`, while the current workflow names
`windows-2022`. Full-system ARM64 seccomp qualification needs
`qemu-system-aarch64` and a pinned `SOVREN_ARM64_KERNEL`; neither was configured
for this sweep. A user-mode QEMU seccomp refusal is not promoted to successful
kernel enforcement. Physical ARM64, Apple loader execution, physical CET/BTI and
eight-physical-core scaling remain unqualified here. Foreign-kernel receipts from
the previous audit remain historical unless a current entry records execution.

## Reproduction and final inventory

Run from the repository on Linux with the recorded compiler/source hashes:

```sh
export TMPDIR="$PWD/work/tmp/agent2"
export PYTHONDONTWRITEBYTECODE=1
python3 -B tools/verification/full_sweep.py --output tools/fast/evidence/agent2-2026-11-29/cold-suite.json
flock -w 55 /tmp/sovren_wsl.lock taskset -c 0 python3 -B tools/fast/e4_gate.py --output tools/fast/evidence/agent2-2026-11-29/e4-pr91.json
python3 -B tools/final_manifest.py --check
```

The checkout and default TMPDIR were on the 2 GiB tmpfs mounted
at `/tmp/sovren-agent2-sec`. The whole sweep retains all eight logical CPUs so
scale gates can execute; the standalone budget measurements and their child
processes were pinned to CPU 0. The sweep retains the 1 GiB address-space bound,
15-second child watchdog, shared lock, fresh processes and no build-result cache.
OS page caches were not flushed.

The exact-byte inventory and security audit manifest are refreshed after staging
the new receipts and documents. Hash identity records the delivered bytes and
does not certify passing performance or correctness. No Git tag or GitHub
Release was created. Queued CI is not a passing result.
