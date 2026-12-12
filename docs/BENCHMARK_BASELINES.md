# Performance baselines

The Linux x86-64 performance gate runs one fresh compiler or executable per
sample on one selected logical CPU. It records every sample in execution
order, including wall time, child CPU time, maximum individual process RSS,
exit status, stdout and stderr. Each successful build must create a complete
ELF at a new path and pass an independent output check. Failed, killed,
timed-out or incomplete builds get no comparative score.

Each batch records the exact tools and flags, compiler and backend hashes,
affinity, host kernel and CPU. A fresh private home, temporary directory and
tool cache are used for each invocation. The OS page cache is not flushed.
This is a fresh process with a fresh output file; it does not measure cold
filesystem reads. Use --artifacts to retain binaries and original process
streams. Use the shared /tmp/sovren_wsl.lock for local measurements, with an
otherwise idle host.

## Workloads and criteria

- **Hello compile:** compile tests/hello.sov and check its literal output.
  Median latency must be at most 0.6 ms.
- **Self compile:** build the maintained x86-64 backend with default passes and
  its existing capability flags. Each resulting backend must compile hello,
  whose output is checked separately. Median latency must be at most 3.4 ms
  and raw decimal source throughput at least 50 MB/s. The existing T1
  end-to-end 30 MB/s floor and frontend checks retain their own definitions.
- **Assembler translation:** the maintained compiler and the pinned Sovren
  assembler build the existing exit7, sum, and calls programs under
  tests/performance. Their independent expected exits are 7, 92, and 224, with
  empty stdout and stderr. Timing excludes the oracle run. Every case retains
  the original ratio ceiling of 1.0. The suites build the same application
  tasks; emitted ELF layout and hardening differ and are recorded separately.
  These results cannot qualify equal deployment hardening.
- **Startup:** run the fresh empty executable, checking its exit and streams;
  median latency must be at most 0.30 ms. Compiler time is reported separately.
- **Runtime:** run the existing fib, lcg and tak fixtures and their GCC -O3
  equivalents. A separate arithmetic oracle checks all results, including
  the 200-million-step wrapping LCG. Each median ratio ceiling remains 1.0.
  These specific inputs say nothing about the separately scoped two million
  iteration LCG31 workload.
- **TCC:** preserve the original 20, 400 and 2,000 function inventories and call
  graphs from tests/tccbench. Generate C and Sovren twins with a bounded
  accumulator and three identical input states. Both implementations perform
  the same signed 64-bit operations without overflow and print the same exact
  answers from an independent oracle. No historical input file is modified.
  The ratio ceiling per size remains 1.0. The original five self builds and
  raw next-generation comparison are still separate, required checks.

The historical compiler-self to assembler-self ratio of 15.3767 failed the
old predicate. Those are different tasks, so this observation is retained as
historical and never counted as matched parity. Historical TCC arithmetic
used a different wrapping/trapping contract; preserve its samples separately.
The audit also preserved seven failed Zig builds. Neither failed builds nor
unavailable tools receive a timing score. An optional Zig C driver must pass
the same build, ELF and independent output checks.

## Statistics and resource scope

Each comparison uses seven paired rounds, with seed 0x4D3134 selecting the
tool order independently within each round. Report the ratio of medians,
paired raw ratios and MAD. The 95% percentile interval resamples whole
rounds 2,000 times, preserving the within-round pair. These intervals are
descriptive at this sample count. Each required workload keeps its own
ceiling. There is no weighted aggregate or cross-language ranking.

ELF file bytes and segment extents are separate from memory use. Linux
wait4 reports a maximum individual process RSS, which is not the sum of
the process tree. The separate untimed /proc observer samples live group
members and reports a lower bound on peak summed RSS. Because it can observe
shared pages more than once and miss short peaks, it is not a physical
memory measurement. Use tools/fast/translation_cost.py separately for
instrumented pass attribution; inclusive pass time can overlap and must
never be added to production timing samples.

## Example commands

Use an unused artifact directory and results path on each run. CPU 3
matches the local baseline; choose an available CPU on other hosts.

    flock -w 45 -E 75 /tmp/sovren_wsl.lock python3 -B tools/verification/performance.py --case self-compile --cpu 3 --artifacts /tmp/self-raw --output /tmp/self.json
    flock -w 45 -E 75 /tmp/sovren_wsl.lock python3 -B tests/tccbench/bench.py --cpu 3 --tcc /absolute/prefix/usr/bin/tcc --tcc-lib /absolute/prefix/usr/lib/x86_64-linux-gnu/tcc --artifacts /tmp/tcc-raw --output /tmp/tcc.json

On the local Ubuntu 24.04 toolchain use package
tcc_0.9.27+git20200814.62c30a4a-1_amd64.deb, SHA-256
8c8617f69cdbd8a9efb6ff20a1930d577a4348f41c53bbaa02932c2101c8c1f1.
Use dpkg-deb -x to extract this package to a private prefix. These results
cover this Linux x86-64 workload and toolchain, and require fresh
measurements after changes to those inputs.
