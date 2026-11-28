# Local SovrenOS execution gate

tools/verification/sovrenos.py builds a real kernel and boots a newly emitted
SXE in its ring-3 native-package loader, process, VMA and INT 0x80 paths.
inputs.json pins the external source and archived compiler bytes. The gate
works in temporary copies and never modifies the user's SovrenOS source tree.
The IDE boot disk is primary master; the native package volume is primary slave,
matching the pinned ATA implementation.

The compatibility patch is part of the measured input. It removes duplicate
memory helper definitions, supplies a fail-closed unreachable hosted-thread
intrinsic, and omits SSE control-register setup because the archived compiler
cannot emit read_cr4. Consequently this is scalar system-emulation evidence.
It does not qualify an unmodified kernel, SIMD, native hardware, or hosted
threads.

SXE does not supply Linux's initial stack/auxv. Protected frames therefore use
a target-specific RDRAND seed after checking CPUID support, with at most ten
attempts. Missing support or exhausted retries traps before entering main.
The emulated CPU explicitly exposes RDRAND. No deterministic entropy fallback
is accepted. This does not constitute a hardware entropy quality measurement.

The scalar and protected-frame fixtures have exact stdout and process-exit
oracles. The extended fixture additionally requires argv, anonymous mapping,
loads/stores, unmapping, and the native ENOSYS result. It is intentionally a
strict failing gate until the hosted runtime has a supported native TLS and
sandbox initialization path. Exit 78 is a failure, not a successful ABI test.
All three cases remain in the complete verification inventory.
