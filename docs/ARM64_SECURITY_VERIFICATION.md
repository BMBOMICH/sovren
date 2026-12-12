# ARM64 security verification

The Linux ARM64 runtime requires seccomp installation before calling the program.
Failure to set non-dumpability, map the policy buffer, set no_new_privs,
install the filter or release the temporary policy mapping exits with status
79. Failure to initialize the separate TLS mapping keeps status 78. If a
policy error returns to the generated entry point because exit_group failed,
the entry traps without calling main. The filter and its ABI descriptor fit
in a single 4 KiB mapping that the kernel copies before it is released.

## Native Linux AArch64

Run these commands on Linux AArch64 using the exact candidate installed core
and backend, with GCC, binutils and permission to ptrace a child. Use a new
evidence directory for each run:

    python3 -B tools/verification/security_arm64_startup.py --mode native --evidence /tmp/arm64-startup
    python3 -B tools/verification/security_arm64.py --mode native --output /tmp/P5-native.json

Pass --compiler PATH to run against an explicitly identified candidate
backend instead of the installed core. The startup gate compiles a new
fixture. Its tracer suppresses exactly the selected syscall and injects
ENOMEM, EPERM or EINVAL. It checks the exact sequence of startup syscalls,
the child exit and that main did not run. In the successful trace the kernel
blocks getpriority with EPERM, independently of the compiler's filesystem and
network wrappers. A separate untraced run observes no_new_privs=1 and seccomp
mode 2. Compiler, fixture, image, syscall trace, and output hashes are retained.

The P5 gate requires this startup result in addition to three fresh runtime
images. The remaining checks cover ET_DYN, NX stack, disjoint writable and
executable segments, GNU BTI property, decoded BTI entry, capability flags,
default and opt-in socket and openat, page-locking syscalls, non-dumpability,
explicit erasure, ASLR and the guarded-page BTI probe. The BTI probe has its own
execution scope: its emulated fallback does not qualify native hardware.
P5 also rejects mutated BTI notes and entry instructions.

## Full-system ARM64 guest on an x86 Linux host

Install qemu-user, qemu-system-arm, GCC AArch64 and binutils AArch64. The
following commands use the byte-pinned Ubuntu test kernel and retain raw
artifacts without overwriting any installed compiler:

    python3 -B tools/verification/fetch_arm64_test_kernel.py /tmp/arm64-test-kernel
    python3 -B tools/verification/arm64_guest_fixed_point.py --kernel /tmp/arm64-test-kernel --evidence /tmp/arm64-rebuild
    python3 -B tools/verification/security_arm64_startup.py --mode guest --kernel /tmp/arm64-test-kernel --compiler /tmp/arm64-rebuild/compiler.arm64 --evidence /tmp/arm64-guest-startup
    python3 -B tools/verification/security_arm64.py --mode qemu --kernel /tmp/arm64-test-kernel --compiler /tmp/arm64-rebuild/compiler.arm64 --output /tmp/P5-guest.json

The rebuild gate requires three consecutive complete compiler outputs identical
to the installed standalone image. Compiler sizes are recorded without a cap.
It then compiles and runs the startup fixture through the generated compiler. The guest receipts retain the source, tool and kernel hashes
along with exact commands, process statuses, console log and emitted files.
The guest runs Linux's actual seccomp policy under emulation. Its successes
do not qualify native ARM64 hardware or native performance.

QEMU user mode 8.2 does not implement PR_SET_SECCOMP for the guest executable.
P5 now requires that limitation to cause exit 79 before any program output.
Diagnostic opcode checks and the isolated AES timing screen still run with
QEMU user mode. Other functional gates that expect generated Linux ARM64
programs to execute successfully need a Linux ARM64 guest or native runner.

## Timing screen

The pinned dudect header remains unchanged. The runner makes a temporary copy
that replaces the x86 includes and RDTSC/MFENCE counter with the ARM
architectural counter and barriers. It records both hashes. A C harness
maps and seals the exact emitted ELF, clears its instruction cache and
directly calls the emitted AES bitslice Boolean S-box with the Sovren stack
argument ABI. The harness checks a known answer, then makes 160,000 fixed
and random measurements. The gate still requires abs(Welch t) <= 4.5 and
enough accepted samples. This screen excludes startup, allocation and plane
packing, and does not establish constant time for the full crypto stack.
