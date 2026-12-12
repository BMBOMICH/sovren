# ARM64 Linux guest case lanes

The 233-case language corpus and the shared P5 values, composites, generics,
effects, threads and async runner accept `--arm64-kernel /path/to/Image`.
This executes the exact compiler and generated programs under a full-system
AArch64 Linux kernel. It retains their original value, rejection and trap
oracles and child deadlines. Every execution requires its own preceding
compiler to exit zero. Failed compilation, including partial output, never
executes a retained binary. Transport failures fail the check.

Use `--artifacts NEW_DIRECTORY` to preserve source, compiler, libraries,
backend, images, raw stdout/stderr, guest transport and kernel identities.
With `--output RESULT.json`, the default guest artifact directory is
`RESULT.artifacts`. The complete sweep uses its raw artifact directory.
There is no image or result cache.

The guest child drops root, installs the existing resource limits, and keeps
its process group within the original deadline. Its parent kills descendants
after completion. Dependency status uses versioned framing; fabricated skip
or success statuses contradicting a failed prerequisite are rejected.

Run `tests/gates/arm64_guest_controls.py --kernel /path/to/Image --output
/path/to/result.json` for independent C controls covering failure with a
valid output, signal, timeout with partial output, status 79, orphan cleanup,
and malformed replies. The lane does not turn QEMU user mode's sandbox
refusal into success. Native hardware, BTI and native enforcement obligations
remain in the target qualification matrix.

The dynamic P5 C FFI lane still requires a matching loader and runtime. Its
existing user-mode check remains visible until that independent lane is
migrated; this document does not qualify it.
