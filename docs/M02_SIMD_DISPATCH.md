# Direct SIMD dispatch

The maintained x86-64 compiler routes `simd_find`, `simd_strlen`, `simd_copy`,
`simd_set`, and `simd_eq` through the same CPU and OS check. The check requires
CPUID leaf 7 and AVX2, as well as XSAVE, OSXSAVE, AVX, and XCR0's XMM and YMM
bits. An unavailable feature selects the corresponding base x86-64 routine.
Explicit `--no-simd` emits those baseline routines and skips the probe.
`simd_memmem` retains its separate bounded, CPU and OS checked substring routine.

The Linux entry point sets the verdict before the canary seed, runtime startup
or any user task. Static ELF images whose only data writes occur at startup
seal that suffix with `mprotect` and retain their GNU_RELRO header. Images with
ordinary writable globals still have a separate nonexecutable data segment.
The verdict assumes that Linux supplies the same usable vector state across
the CPUs to which it schedules the program. The current foreign source
generators keep their own loader ABI and check the feature at the call site.

`simd_find(p, n, byte)` reads at most `n` bytes and returns the first offset
matching the low eight bits of `byte`, or `-1` if absent. For `n <= 0` it
returns `-1` without dereferencing `p`. Direct copy accepts forward-safe
ranges; use `mem_copy` for the runtime's overlap-safe interface. The low-level
memory operations still require valid live storage for any bytes they touch.

Run `python3 -B tools/fast/simd_memory.py --evidence-dir <new-path>` to derive
the maintained fixed point and check the actual emitted images. `--compiler`
selects an explicit artifact. `tools/fast/fast_verify.py --only
simd_memory_maintained` checks maintained source and does not certify the
shipped compiler. The default and scalar images each execute 4,767,744 find
cases on native Linux against Python's independent `bytes.find` oracle.
QEMU runs the original minimal reproducer on qemu64, max and Haswell without
XSAVE. The deliberate illegal opcode and XCR0 controls test the exact emitted
instruction spans. These modified images are confined to the test directory.
QEMU user mode cannot install the full Linux runtime's seccomp filter; the
protected page matrix runs natively and the CPU probes run on the minimal ELF.

Other ISA paths remain distinct: ARM64 uses the portable byte-find wrapper and
uses AArch64 AdvSIMD in its separate `neon_copy` and `neon_set` routines.
ARM64 optional SHA/CRC capabilities use the startup auxiliary vector.
Retained Windows sources and output packs require their own identities and
native checks; the maintained PE source generator uses the shared x86 probe.
The raw `hw_*` crypto, FMA, and matrix entry points have separate feature
and operand contracts; the memory gate does not qualify them, ARM64 native
vector context, or any foreign loader.
