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

## Z5 - Windows Store packaging and MenuetOS boot

The native Windows SDK gate builds an unsigned MSIX with a CI-only identity,
checks the archive payload against the layout, runs a freshly compiled hello
from that layout, and refuses a compiler PE with DEP removed. The manifest,
logo inputs, AppxManifest.xml filename and Windows runtime subdirectories are
maintained package inputs. The windows-x64 CI lane repeats this gate and
uploads the unsigned package. Packaging is verified; Partner Center identity
reservation, Store certification and installation are not implied.

The system-QEMU gate boots an independently supplied, hash-pinned MenuetOS
1.64 floppy read-only with networking disabled. The retained desktop
framebuffer and 64-bit CPU register state prove an actual guest boot. The
external OS disk is not redistributed in this repository. This test is
distinct from the older INT 0x60 ABI model and does not certify compilation
or runtime security on MenuetOS. Exact commands, SDK results, image hashes
and the reviewed desktop screenshot are pinned in
tools/fast/evidence/Z5-2026-11-28.json.


## Z7 - compact semantic Wasm roots

Constant integer prints and returns are lowered from verified semantic IR,
without embedding a guest x86 image or matching source text. Calls, loops,
mutable values and unknown effects retain the full translator. The ten
profiles retain their memory, threads, WASI, text and component contracts.
Hello is 173 B on the ordinary binary profiles, 177 B on WASI/shared-memory,
176 B on memory64 and 365 B as WAT. The component retains its established
45,490-byte Preview1 ABI adapter; this signature-independent wrapper overhead
is reported in the complete file size.

The Z7 receipt records all 31 fresh native-process hello samples per profile
on one pinned WSL2 logical CPU. Medians are 0.750-1.789 ms, below the 3-5 ms
upper performance band. Functional timeout-supervisor timings are retained
separately. All ten profiles pass deterministic validation, fallback byte
comparisons against the independent C oracle and 63 engine fixtures; a
four-worker shared-memory run reaches 4,000 atomic increments.

Protected guest frames retain a cryptographically seeded, nonzero cookie,
published atomically to prevent shared-worker races. Refused entropy traps.
Linux auxiliary-vector, prctl and seccomp setup cannot run inside a Wasm
instance; the backend uses engine randomness and memory isolation instead.
The atomic opcode fixture uses a reserved guest page and does not certify
Linux allocator/TLS startup on Wasm. Run tools/fast/z7_gate.py to reproduce
the receipt at tools/fast/evidence/Z7-2026-11-28.json.

## Z2 - current Linux compiler size gate

The compiler_size_gate.py --target linux gate measures the **complete shipped
file**, verifies the production flat-ELF hardening policy, then records pinned
fresh hello compilation and execution. It writes a failed receipt and exits
nonzero when the 100,000 B ceiling is missed. It never counts a compressed scratch
stream, extracted payload, external launcher, or historical binary as the
compiler. The current receipt is FAILED: 1,500,756 B, or 1,400,756 B over budget.
This is a measured open target, not a completed size optimization.

The exploratory native C lowering and bytecode representations remain outside
the shipping tree: neither provides a qualified complete compiler under the
limit. Existing direct kernel mapping, W^X, NX, PIE, stack guards, IBT and shadow
stack metadata are preserved. Restoring an old envelope that omits those guards
is prohibited. The dated Z2-2026-11-28.json receipt identifies canonical
source/include hashes and the complete compiler hash so source growth cannot
be hidden behind the former approximately 481 KB package measurement.

## Z3 - native Windows compiler size accounting

The size gate's Windows target measures compilers/windows/compiler.exe, the
actual native PE, and checks the production PE/CFG inspector. The path without
.exe is a Linux-hosted ELF cross driver; counting it as a PE was incorrect.
The dated Z3-2026-11-28.json receipt also records that driver separately.

The native Windows run compiles hello in eleven fresh compiler processes,
then executes the produced program.
The 1,227,264 B PE passes DEP, ASLR, high entropy, real CFG metadata, relocations
and W^X inspection, but **FAILS** the 100,000 B footprint ceiling by 1,127,264 B.
The current DllCharacteristics are 0x4160: the requested 0x160 baseline plus
the subsequently added CFG bit. Clearing CFG merely to return to 0x160 would
weaken security and is prohibited. Neither a compressed PE stream nor a Linux
cross driver is accepted as a native Windows compiler size result.

## Z6 - canonical target rebuilds and outstanding source forks

The maintained foreign driver pipeline now expands implementation includes
relative to their owning canonical source before relocating the driver into a
temporary build directory. This fixes the source-expansion error introduced
when borrow_check.sov and float_narrow.sov became includes. Include cycles and
paths escaping the repository are rejected. The Windows runtime snapshot is
regenerated from the shared runtime through its existing platform derivation.

The Z6 audit rebuilds all nine maintained foreign targets, macOS x86-64 and
Windows x86-64 from the canonical path. Each rebuilt compiler passes complete
host ELF hardening checks and fresh hello, mutable-global and unknown-task
refusal fixtures. Foreign outputs receive container and available permission
inspection; foreign programs are not executed on the Linux host.

Full Z6 consolidation remains **FAILED**. Thirteen per-target compiler.sov
files still exist, active legacy consumers still depend on them, and the
maintained ARM64 core still contains an independent frontend. Android and
Windows ARM64 have no equivalent qualified single-core adapter in this
pipeline. The experimental ARM graft warns of UDF traps and cannot safely
replace those sources. The audit records exact source hashes, retained fork
counts, missing adapters, each rebuild and each fixture in
tools/fast/evidence/Z6-2026-11-28.json. Rebuilding eleven modern target paths is
not represented as having removed or consolidated thirteen forks.

## Z5 follow-up - preserve stronger Windows package hardening

The Store packager accepts the required DEP/ASLR/high-entropy bits as a
baseline rather than requiring that all other PE characteristics be absent.
This preserves and accepts the shipping compiler's newer CFG flag (0x4160).
The SDK receipt records the actual source DllCharacteristics. The negative
control clears only DEP and preserves the source's other characteristics, so
the same gate proves that accepting CFG does not permit DEP removal.

The refreshed native Windows SDK result in
tools/fast/evidence/Z5-store-cfg-2026-11-28.json records real MSIX creation,
archive/layout byte parity, native hello compilation/execution from the
packaged layout, and rejection of the DEP-cleared compiler. It supplements the
original Z5 MenuetOS system-QEMU boot evidence; Store certification remains
outside the qualification scope.
