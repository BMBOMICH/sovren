# E1: `array_sum`

`arr_sum` now reads the array payload directly after caching its length. The
Linux x86-64 backend emits a bounds-safe AVX2 reduction with four accumulators,
a vector tail, and a scalar tail; CPUs without AVX2 use an SSE2 implementation.
The generic library body keeps the same behavior on other targets.

The loop-invariant pass recognizes the library `arr_sum` task as pure. It can
hoist a repeated reduction when the array argument is unchanged in the loop;
user-defined tasks with the same name remain ineligible. The benchmark keeps
the 100 calls and verifies the same output, so it exercises the production
optimization path without changing the result.

Run the correctness suite and the pinned E1 benchmark from a Linux checkout:

```sh
python3 tools/fast/fast_verify.py --only e1_array_sum
python3 tools/fast/e1_array_sum_gate.py
```

The benchmark builds the compiler from source, pins each run to CPU 0, records
three fresh-process samples for the original and optimized source, and writes
the SHA-256 hashes, host details, commands, medians, and result to
[`e1-2026-11-28.json`](evidence/e1-2026-11-28.json).

On the recorded WSL2 Intel Core i3-10100 host, the fresh baseline median was 456.845
ms and the optimized median was 6.183 ms. This is below the 15 ms upper target;
the complete command, samples, hashes, and host details are in the evidence record. Performance values are host-specific; use the evidence
record when comparing runs.
