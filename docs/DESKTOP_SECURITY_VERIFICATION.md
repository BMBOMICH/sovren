# Desktop binary hardening verification

`tools/verification/security_desktop.py` builds each corpus case three times
under `/tmp` and pins one Linux CPU. It checks the maintained macOS x86-64 and
ARM64 program writers and Windows x86-64 PE writer. `--artifacts DIR` retains
exact images and a SHA-256 manifest for native qualification. Run `--mode
windows` on Windows x64 or `--mode macos --arch arm64|x86_64` on matching macOS
with that directory. The native CI jobs consume those exact artifacts.

Mach-O checks include LC_MAIN, PIE, NX, W^X including shared page aliases,
read-only text, every SHA-256 CodeDirectory page hash, and CS_ADHOC|CS_RUNTIME.
Native macOS verifies the original signature with Apple's strict codesign
verifier, displays the runtime flag and executes both fresh cases three times.
The fleet and guest gates no longer replace the emitted signature. Ad-hoc
runtime signing is not Developer ID signing or notarization. Native Apple
loader verification remains pending until its CI lanes execute successfully.

Windows DllCharacteristics 0x160 means HIGH_ENTROPY_VA|DYNAMIC_BASE|NX_COMPAT.
That value does not enable CFG. The maintained writer now preserves those bits
and adds GUARD_CF, yielding **0x4160**. It emits a load configuration with
CF_INSTRUMENTED and CF_FUNCTION_TABLE_PRESENT, an address-sorted target table,
read-only guard slots, and canonical page-grouped DIR64 relocations. The table
includes the loader entry, all retained source task starts, and the native
vectored-exception callback. Each target begins with ENDBR64. The source cfunc
and typed callable paths call through the loader-patched guard dispatch slot.
The old ABI guard defaults support older loaders; the native gate requires
actual CFG enforcement on a current Windows kernel.

The native Windows gate executes hello, mutable state, and a valid indirect
call three times. A call to an aligned unlisted target must die with Windows
fast-fail status 0xC0000409. Clearing DEP or CFG is rejected structurally. The
CSPRNG case imports and exercises ADVAPI32!SystemFunction036, rejects invalid
entropy flags and W+X requests, and requires three distinct random samples.
Fresh byte-identical copies must receive varying ASLR addresses. Windows may
reuse an image section's randomized base for subsequent processes, so repeatedly
launching a single file is not an independent image-ASLR experiment. Three
native self-compilation generations must also match the distributed compiler.

The CFG trust boundary excludes hand-written ABI bridges, generated compiler
native-pass kernels, and calls through the fixed imported API table. CFG is
Windows' coarse target mechanism, not a type-safe call proof. Supplemental
Windows ARM64 and Store legacy writers are outside this maintained x64 writer
qualification; their functional fleet results do not establish these security
properties. macOS results cover the two emitted program writers, not Apple
mobile device loaders. These boundaries are carried into the audit scope.

Adding actual CFG metadata increases some PE images by one 512-byte file block;
security metadata must be counted in image-size measurements. No mitigation
is removed to retain the earlier byte count.
