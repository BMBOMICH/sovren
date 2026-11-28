# Audit scope and trust boundaries

## Threat model

The reviewed protections target accidental or malicious memory corruption in
emitted programs, secret copies escaping software-managed lifetimes, writable
executable mappings, predictable process canary keys, unsafe default filesystem
or network access, and data-dependent crypto behavior. The operating system,
kernel, CPU, initial compiler seed, build tools, and explicitly unsafe foreign
code are trusted. Hostile kernels, physical access, speculative/transient
execution attacks, SIGKILL/power loss, external unsafe secret copies, and total
erasure of transient CPU registers are outside software cleanup guarantees.

## Reviewed components

| Item | Reviewed scope and evidence | Qualification boundary |
| --- | --- | --- |
| P1 / P2 | Existing secret owner/span tracking, explicit wipe, lockdown, safe failure, exit/fault cleanup and flow rejection; p1-2026-11-28.json and security-p2-2026-11-28.json | Software-owned live storage; unsafe/external copies and uncatchable termination excluded |
| P3 | Maintained x86-64 and ARM64 parser and optimized source task emitters; 0–9/16/64 local slots, recursion, seven arguments, secrets; frame cookie or decoded leaf policy | id_sov handwritten runtime replacements, vector/ABI/native-pass kernels excluded from ordinary source task proof |
| P3 entropy | Exact AT_RANDOM comparison in 16 processes per ISA, missing/null seed traps; 4,101 independent x86 encodings, 594 corrupt/valid cookie probes, six mutations | ARM dynamic checker faults are a separate four-shard command; a seed test is not a frame overwrite test |
| P4 | All nine retained x86-64 ELF writer drivers, distributed Linux compiler and flat maintenance image; IBT+SHSTK PT_GNU_PROPERTY and ENDBR64 entry | Foreign OS execution and actual CET enforcement require matching kernels/hardware |
| P5 | ARM64 BTI note/entry, decoded BTI c, PIE/NX/W^X, capability flags, raw syscall probes, explicit erasure, lock/unlock return values, dudect circuit screen | QEMU does not qualify kernel seccomp, locked pages, ASLR or hardware BTI |
| P6 Mach-O | Maintained macOS x86-64/ARM64 program writers: LC_MAIN, PIE/NX/W^X/page aliases, SHA-256 signature pages and CS_RUNTIME | Ad-hoc signature only; original signature + execution on matching Apple host required; no mobile loader/notarization claim |
| P6 Windows | Maintained x64 PE writer and native compiler: DEP/ASLR/high entropy baseline 0x160 plus CFG bit = 0x4160, guard table/slots/relocations, source indirect call instrumentation, SystemFunction036 | Handwritten bridges/native-pass kernels and fixed imported API table are trusted; supplemental Windows ARM64/Store legacy writers outside this security qualification |
| Crypto | Emitted AES Boolean circuit KAT and 160,000 bounded fixed/random dudect measurements; C5 separate AES/P256 timing/variance suite | Statistical screening is not a constant-time proof, exhaustive crypto review or all-library coverage |

## Open qualification and review work

1. Actual Intel CET IBT/SHSTK enforcement requires the registered `cet` runner.
   Local WSL lacks both hardware features. Hardware workflow 46159233283 was
   dispatched on P4 main and remained queued at publication; it is unqualified.
2. Native ARM64 mode requires seccomp=2, no_new_privs=1, lock success, opt-in and
   denied-default syscall probes, full ASLR and a guarded-page BTI fault control.
   Neither QEMU timing nor a note establishes these properties. Native queued
   jobs do not satisfy this requirement. The current ARM runtime startup ignores
   a failed seccomp install; the native verifier detects this failure explicitly.
3. macOS native original-signature verification and loader execution remain
   pending while the Apple lanes are queued. Re-signing a binary cannot qualify
   its original emitted signature. Hardened runtime is not notarization.
4. Handwritten runtime/native-pass/vector/foreign ABI kernels need separate
   frame/CFI audits. P3 source task receipts do not establish canaries on every
   handwritten frame. The documented leaf exception is only accepted for a
   decoded frame-free entry satisfying the static leaf gate.
5. CET/BTI currently prove required properties and tested landing pads, not an
   exhaustive control-flow proof of every indirect branch destination in every
   handwritten kernel. Windows CFG covers source cfunc and typed callables and
   is coarse Windows target validation, not type-level CFI.
6. Windows native P6 local checks passed on the actual Windows kernel, including
   the unlisted-target fast fail 0xC0000409 and three identical self builds. They
   qualify those exact hashes, not every legacy Windows target or language mode.
7. Production x86 compiler packaging is flat ELF after T4 (#38), with no runtime
   decompression. Historical packing entry/envelope is retained as source only
   and is outside the ordinary source task canary guarantee.
8. ASLR samples and all timing thresholds are bounded observations. Timing noise
   failures require investigation; no threshold relaxation or selective retry
   is allowed to manufacture a pass. A future audit must inspect the full
   cryptographic primitive, caller, allocation and platform instruction path.

## Evidence integrity

The manifest is SHA-256 over exact bytes, with a recorded Git base in the P7
receipt. It is an integrity inventory, not an authenticated signature. Rebuild
the receipt when dependencies or compilers change. Every reproduction command
builds fresh outputs under /tmp; saved receipts are references only. The runner
records child return codes, output tails, CPU pin, fresh result hashes and input
drift. CI actions remain pinned to full commit SHA. Native profiles reject a
wrong host or unavailable hardware. Admin merge of queued CI is a delivery
decision and does not change any qualification boundary above.
