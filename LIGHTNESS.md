# Lightness closeout

This ledger records measured artifact sizes separately from compiler payload
sizes. Every size gate keeps the security floor: W^X, a non-executable stack,
PIE/ASLR, and target-specific hardening remain required.

## Z1 — zero-data Linux ELF

`tools/fast/z1_gate.py` rebuilds a temporary compiler from
`tools/fast/native_core.sov`, then compiles `main: return 0`. The writer uses
the 282-byte form only when its emitted code matches the exact zero-return
shape and has no mutable writes or external fixups. The ELF has one page-aligned RX
`PT_LOAD`, an RW `PT_GNU_STACK`, and a correctly padded GNU IBT property note.
There are no mutable loads, section headers, dynamic loader, or RWX mappings.
The gate also compiles and runs a `return 42` control through the normal writer,
then runs the compact image three times pinned with `taskset -c 0` and records
the compiler and source hashes, samples, and median in
`tools/fast/evidence/z1-2026-11-28.json`.

The binary is retained at
`tools/fast/evidence/artifacts/z1-zero-data`. The 250–350-byte target is
therefore measured, reproducible, and independent of the normal application
image profile.

## Evidence contract

Each subsequent Z row adds a dated JSON receipt containing the exact command,
compiler and source SHA-256 values, host, CPU pin, sample count, median, and
artifact path. A receipt marked `VERIFIED` means the row's gate passed; an
external loader or signing service is never inferred from a structural probe.
