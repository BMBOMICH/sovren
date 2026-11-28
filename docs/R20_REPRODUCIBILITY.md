# R20 reproducible output evidence

`tests/gates/path_independent.py` checks that output bytes do not depend on the
current working directory or output filename for four representative compiler
profiles: x86-64 ELF, ARM64 PE, macOS Mach-O dynamic library, and Wasm32. It
runs each checked-in target compiler directly three times. Each run compiles
the same source bytes three times from separate directories to different
relative output names. The gate checks each format's magic and compares the
full byte sequences and SHA-256 digests. Target builds use no additional flags.

Run it from the repository root on Linux with one CPU pinned:

```sh
taskset -c 0 python3 tests/gates/path_independent.py \
  --evidence tools/fast/evidence/R20-2026-11-28.json \
  --artifact-parent /tmp
```

The JSON evidence records the exact compiler and source digests, host and CPU
pin, commands, sample count, median pair build time, output digests, and artifact
paths. It proves the four tested compiler modes only; it does not establish
native execution or signing for other targets.

`tools/fast/fast_verify.py` runs this gate alongside the repository's quick
private gates and runnable compiler fleet smoke gate. It is a local quick sweep,
not a replacement for the full hosted CI workflow.
