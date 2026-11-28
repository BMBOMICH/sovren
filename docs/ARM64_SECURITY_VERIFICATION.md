# ARM64 security verification

Run `python3 -B tools/verification/security_arm64.py --mode qemu --output /tmp/P5.json`
on an x86 Linux host with qemu-user, GCC AArch64, and binutils AArch64 installed.
The gate pins one available CPU and builds fresh fixtures three times in `/tmp`.
It checks ET_DYN, NX stack, disjoint writable/executable segments, the GNU BTI
property, decoded `bti c`, capability flags, default/opt-in socket and openat
results, page-locking syscall results, non-dumpability, and explicit erasure.
It rejects mutated BTI note and entry instructions. P3 separately disassembles
ordinary source task entries in both parser and optimized paths.

Use `--mode native` on Linux AArch64 to qualify kernel behavior. This mode rejects
other architectures, requires mlock/munlock success, seccomp mode 2,
no_new_privs=1, denied socket/openat without opt-in, allowed calls with opt-in,
`randomize_va_space=2`, and varying task addresses across six fresh processes.
It also requires the native guarded-page BTI positive/negative control: the
marked target returns and the unmarked indirect target dies with SIGILL.
Both the security-arm64 CI job and linux-arm64 fleet lane invoke native mode.

The pinned dudect header remains unchanged in the repository. The runner makes
a temporary copy with only the x86 includes and RDTSC/MFENCE counter replaced
by the ARM architectural counter with barriers. It records both header hashes.
The C harness loads fresh emitted ELF segments RW, then seals their declared
RX/RW protections and clears the instruction cache. It preserves the C ABI
around the Sovren stack argument ABI. A known-answer test precedes 160,000
fixed/random measurements of the emitted AES bitslice Boolean S-box circuit.
The final screen requires enough measurements and abs(Welch t) <= 4.5, stricter
than upstream dudect's moderate threshold. No statistical calculation in the
vendor header is modified. Packing, allocation, other AES modes and other
crypto primitives are outside this narrow screen.

QEMU results are diagnostic. QEMU does not install the guest seccomp BPF program
in the host kernel; PR_GET_SECCOMP returns EINVAL. Success from a guest mlock
call does not prove pages were physically locked. Emulated timing, varying guest
addresses, and BTI opcodes do not qualify native timing, kernel ASLR, or hardware
CFI. Native CI must pass its own stronger checks; a queued run is unqualified.
The runtime's existing startup ignores a seccomp installation failure, so the
native gate explicitly detects that condition rather than inferring success
from startup. This is a verification limitation, not a security certification.
