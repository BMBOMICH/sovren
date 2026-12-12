# Milestone 7 — working bootstrap; speed qualification remains open

## Verified on 2026-11-14

- The Milestone 6 files were selectively extracted from the supplied ZIP. The Desktop project was preserved.
- The installed compiler remains unchanged: 2,003,048 bytes, SHA-256 `b526b37b9db3d9994a322373c3c888a39ec590a4a0d8f1a39cd65ffcdd32ddda`.
- The fast engine builds a running `gen1`, which compiles and runs `tests/q0.sov` and builds the full compiler.
- `gen2` and `gen3` are byte-identical, with the same size and SHA-256 as the installed oracle.
- The published M6 workload manifest (`tests/*.sov` plus up to 40 `work/**/*.sov` files) contains 51 files here. All 51 compilation/output/refusal comparisons pass for the bootstrapped `gen2`.
- The fast engine has 20 exact executable-behavior matches and two matches with explicitly identified ASLR-dependent address lines, out of 22 control-runnable tests. No fallbacks or crashes. Two runs of each affected oracle executable establish its varying address lines; all other output, exit status and stderr match.
- All 682 compiler-source fingerprints agree between `gen1` and the oracle. Source guards were preserved.

This fixed point builds the existing multi-pass Sovren compiler. The pure-Sovren single-pass engine remains to be implemented and qualified.

## Bootstrap repairs

1. Keep functions referenced through `addr_of` alive; use the proper `_sov_print` callback signature.
2. Bind `if not` to an `if` at the same indentation level.
3. Match the runtime's contiguous byte-buffer layout, append return value, and path-based `_sov_write_n` contract.
4. Represent `blank` as empty text and match null handling in string helpers.
5. Lower `emit:` numeric blocks as calls to the named emitter.
6. Evaluate global constant expressions, including `nat_gate: 0 - 1`.
7. Use a fresh process heap with aligned allocations and no allocation reuse. The embedded assembly runtime has no relocations.

The reproduced M6 indentation error came from the ordinary parser. `c0_h_print` was never called in that failing run.

## Structural changes accepted so far

- Hashed symbol lookup and direct function indices replace full symbol/function searches.
- Arena growth retains earlier slabs and keeps their pointers valid, eliminating copies of unused reserved capacity.
- Removed text-classification work whose result was discarded.
- Deduplicate module dependencies before repeated path probes, reuse the successful open stream, and fix the module-name trimming read of uninitialized memory.
- Each accepted change emits the same `gen1` image as the repaired checkpoint.
- Source ingestion now lexes ordered spans into freshly read module buffers. Normal builds no longer construct the expanded source string; diagnostic modes retain it.
- Lexing produces declaration, call/address reference, local-candidate and literal-return records. Reachability and local hoisting consume stable integer IDs instead of rescanning function bodies.
- Identifier tables grow at 75% occupancy; 4,095, 4,096 and 131,073-local executable checks match the oracle. Hoist scratch lives outside the per-function stack.
- Byte-offset loads/stores, frame-slot ModRM encoding, entry selection, text printing and unsupported arity handling were repaired. The native-blob guards remain intact.

## Measurements

WSL2 Ubuntu-24.04, fresh serial processes, alternating order, 21 runs. Kernel file caching was uncontrolled. These self-builds have different source sizes and language work.

| Work | Minimum | Median |
| --- | ---: | ---: |
| SA self-assembly, Linux filesystem | 3.150 ms | 3.422 ms |
| Fast engine, full module tree on Linux filesystem | 16.127 ms | 18.178 ms |
| Fast engine, full module tree on Desktop filesystem | 122.812 ms | 142.391 ms |

The engine's loaded-input lexing-through-relocation benchmark is 9.063 ms, averaged over 21 iterations. This excludes input loading/splicing and ELF writing; it is not the full self-build time.

A later instrumented three-process snapshot recorded phase medians of 3.438 ms for ingestion, 11.529 ms for lexing/records, 0.165 ms for types/reachability, 5.274 ms for lowering/emission, 0.157 ms for relocation and 2.209 ms for image writing. It was measured under different host load; these values are not a decomposition of the 18.178 ms median above. Current receipts and source/binary hashes are in `tools/fast/evidence/`.

SA input: 331,035 bytes. Sovren root input: 427,634 bytes; expanded compiler text: 1,466,465 bytes before the fast prelude. A temporary Linux dependency snapshot produces byte-identical output to Desktop input.

## Reproduction

Project: the repository root (this directory).
Keep the WSL session alive so `/tmp` artifacts remain available.

```sh
cd "$(git rev-parse --show-toplevel)"
python3 tools/fast/build_runtime.py
python3 tools/fast/m7_gate.py setup
python3 tools/fast/m7_gate.py probe
/tmp/gen1 compilers/linux/compiler.sov -o /tmp/gen2
/tmp/gen2 compilers/linux/compiler.sov -o /tmp/gen3
cmp /tmp/gen2 /tmp/gen3
sha256sum /tmp/control_compiler /tmp/gen2 /tmp/gen3
python3 tools/fast/m7_gate.py sweep
python3 tools/fast/m7_gate.py addresses
python3 tools/fast/m7_limits.py
python3 tools/fast/m7_gate.py workload51
python3 tools/fast/m7_bench.py
FAST_PROFILE=1 /tmp/fsp-m7 compilers/linux/compiler.sov -o /tmp/m7/profile-image
```

Receipts and scratch images live in `/tmp/m7`; no compiler results are cached. The benchmark's Linux snapshot contains source dependencies, not cached translations. `FAST_MAP` and `tools/fast/m7_trace.py` provide GDB diagnostics.

## Remaining

1. Reduce full compilation to the requested 3–5 ms and rerun local interleaved timing.
2. Complete language qualification beyond the current executable sweep.
   Ordinary expression comparisons and floats still fall back; string-return/parameter propagation needs further checks. The 51-case comparison above qualifies the existing bootstrapped compiler, not 51 executed fast-engine cases.
3. Port the engine into pure `.sov`, retain the required multi-target fallback, and repeat fixed points and behavior checks on that implementation.

Milestone 7 and overall SA translation-speed parity are unfinished.
