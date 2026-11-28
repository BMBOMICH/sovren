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

## Z4 - signed Mach-O size policy

The hello fixture is measured as a complete ad-hoc signed file, including
alignment gaps, writable data, load commands and the code signature. The
measured SHA-256 signature is 180 B on x86-64 (two 4 KiB hash slots) and
372 B on ARM64 (eight slots). Its size is 116 + 32 * ceil(codeLimit / 4096);
the signature includes the superblob, CodeDirectory, identifier and every
page hash. The x86-64 writer uses 4 KiB segment alignment; ARM64 uses 16 KiB.
Signature removal, executable stacks and shared writable/executable pages
are disallowed size optimizations.

The z4_gate.py gate rebuilds both cross compilers from their maintained
sources, checks every code-signature page hash and records complete artifact
sizes in tools/fast/evidence/Z4-2026-11-28.json. The signed hello ceilings are
12,288 B for macOS x86-64 and 36,864 B for macOS ARM64, the measured signed
writer sizes rounded up to the next 4 KiB budget. These are application
artifact limits, not compiler payload limits.

The macos-execution CI lane also records the actual signed file size and
signature allocation before and after Apple's codesign, along with the
signed hash and execution result. A Linux Mach-O/signature gate establishes
writer structure and hashes only; it does not certify Apple's loader,
notarization, App Store eligibility or the native signing result.
