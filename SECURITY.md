# Security floor

The Linux x86-64 native backend installs fatal-signal cleanup for generated
programs that use `private` or `wipe`. The handler covers `SIGSEGV`, `SIGABRT`,
`SIGTERM`, and `SIGINT` (and the backend's existing `SIGILL`, `SIGBUS`, and
`SIGFPE` cases). It wipes the active stack and registered heap/scratch regions,
clears the general-purpose and SSE registers, clears YMM state when the CPU and
OS enable AVX, and terminates without returning to the interrupted code.

Memory clearing is emitted as machine instructions by the backend, including
the `rep stosq` stack wipe. The compiler has no later machine-code optimizer
that can remove these stores. The fatal-path register scrub is emitted after
memory cleanup and before the exit syscall.

Run the cache-free regression gate from the repository root with:

```sh
taskset -c 0 python3 tools/fast/fast_verify.py
```

The focused signal gate rebuilds the Linux compiler from source, checks the
emitted register-scrub instructions, then sends each covered signal to a
generated private program and checks its cleanup exit status. These statements
cover only the Linux x86-64 backend; platform-specific guarantees require their
native verification lanes. `SIGKILL` and `SIGSTOP` cannot be handled by a
process.
