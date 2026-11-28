# Current project scope

The registry retains 39 output target IDs. The current self-hosting compilers
are Linux x86-64 and Linux ARM64. The x86 lane runs on the WSL2 Linux kernel;
the ARM64 lane runs under QEMU user mode. A separate native Windows x64
package check built and ran hello. These are different validation scopes.

[FINAL_VERIFICATION_MATRIX.md](FINAL_VERIFICATION_MATRIX.md) records the
fresh emit, load, execute, and native results. Older reports and registry
certifications describe their recorded hashes and should not be read as
fresh verification of the current checkout. Cross-target rollout,
translation parity, advanced language coverage, and the full crypto audit
remain open.


The Agent 4 default memory contract now requires lexical unsafe for raw
memory/FFI APIs and their transitive wrappers. core/slice offers initialized
checked handles with owner/view liveness. Whole-program secret flow and
dynamic owned-memory hardening are covered by the final Agent 4 gates.
Binary16/binary32 are library bit-pattern APIs; native scalar float lowering
remains binary64. See AGENT4_RUNTIME_AUDIT.md and the current section of
VERIFICATION.md. Hardware CET/BTI enforcement remains unverified here.

The Linux x86-64 canonical core additionally implements the bounded P5 typed
language, generic/trait specialization, owned closures and iterators, UTF-8,
exceptions, clone/futex threads and typed channels, native async state machines,
and scalar System V C ABI/dynamic linking. The checked grammar and limits are
in [SYNTAX.md](SYNTAX.md) and [tools/fast/P5_NATIVE_VALUES.md](tools/fast/P5_NATIVE_VALUES.md).
Agent 7's fresh semantic suites passed 374/374 cases and retained gates 76/76.
The eight-thread CPU throughput target remains failed/unverified on the
available shared four-core/eight-SMT-CPU WSL2 host; blocking scaling is measured
separately. [VERIFICATION.md](VERIFICATION.md) records the exact evidence and
unavailable hardware qualification. New P5 behavior on other target backends
is not certified by their retained bootstrap/container checks.

## R18 scope — 2026-11-28

The eight historical foreign-kernel ELF crash cases remain unverified and are
not claimed fixed. The pinned `driver_repair_gate.py` run was repeated three
times for FreeBSD, OpenBSD, NetBSD, DragonFly, Haiku, Redox, illumos, and
SerenityOS. All eight current drivers failed to rebuild before an ELF was
emitted: six fail the current lexical-`unsafe` check at `poke_i64`, and two
fail on duplicate `hw_tab` definitions. No foreign kernel was exercised. The
exact commands, per-target source hashes, host, CPU pin, run count, median gate
time, and failure logs are in
[the R18 gate evidence](tools/fast/evidence/R18-2026-11-28.json).

At the time of the R18 gate, the local SovrenOS scalar smoke gate passed under
QEMU using the pinned local kernel inputs and compatibility patch. The later
R9 suite records smoke, protected-frame, and extended-ABI results. Neither
suite establishes execution on an unmodified kernel, SIMD, hosted threads, or
native hardware.
See [the R18 smoke evidence](tools/fast/evidence/R18-sovrenos-smoke-2026-11-28.json).

## R9 scope — 2026-11-28

The local SovrenOS QEMU verification suite passed its smoke, protected-frame,
and extended-ABI fixtures three times each. It exercises the real local
ring-3 loader, process path, and INT 0x80 service path with the explicitly
pinned compatibility patch. This is scalar QEMU evidence; native hardware,
SSE, hosted threads, and the unmodified kernel remain unverified. Commands,
input hashes, CPU pin, run count, medians, and per-run artifact paths are in
[the R9 evidence](tools/fast/evidence/R9-2026-11-28.json).