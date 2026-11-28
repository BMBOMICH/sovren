# Threat model

<!-- LIMITED-CLOSEOUT:BEGIN -->
## Final closeout scope — 2026-11-27

The final closeout reruns only `sh bootstrap.sh --x86-only` and the native
Windows package/`compiler.exe` hello PE check. The x86-64 three-generation
bootstrap, determinism and launcher checks passed. The native Windows check
covers archive creation, PowerShell installation, both aliases, compilation
and execution of hello; its matching report is `tools/fast/evidence/native-windows.json`.

**The complete `full_sweep.py` and slow QEMU ARM64 suites were not rerun for
this final closeout.** Earlier suite results retain their original input
identities and do not establish a complete pass after the final fixes.
Release qualification remains **UNVERIFIED**. See `VERIFICATION.md` for the
exact skipped scope. Earlier measurements below are historical.
<!-- LIMITED-CLOSEOUT:END -->

The current validation boundary is Linux x86-64 on WSL2, Linux ARM64 under
QEMU user mode, and a Windows x64 package smoke test. These results describe
the checked programs and compiler hashes in the verification matrix.

## Protected assets

Program data, filesystem and network access, secret key material, output
integrity, and the identity of compiler and library inputs.

| Boundary | Current mitigation | Coverage limit |
| --- | --- | --- |
| Source and imports | Bounded input windows, private mappings, checked symbol and value limits, positioned diagnostics | Files are expected to stay stable during compilation; large graph and value capacities remain |
| Generated Linux code | W^X ELF mappings, PIE, non-executable stack, resolved endbr64/bti c task entries, process-random stack canaries and checked arithmetic where enabled | Canaries cover frames selected by the existing eight-slot policy; unsafe code and explicitly granted capabilities can exceed the checked policy |
| Run and output | Sealed Linux memory file for default run, explicit-output ELF written via a temporary file and rename | Native ARM64 memory-file execution still needs a host run; QEMU execveat was unsuccessful |
| Secrets and crypto | Conservative secret-flow inference, dynamic heap lockdown, exit/free wiping, per-call AES contexts and table-free portable substitution | Lexical unsafe/provenance checks, fatal-signal/register-copy erasure, crypto timing and independent audits remain incomplete |
| Control-flow entry | ENDBR64/BTI landing pads and checked resolved task entry addresses | Host IBT enforcement was not observed; native ARM BTI is unverified |
| Local package | SHA-256 pins verified before installing the package or reusing an existing release directory | The local manifest is the trust root; no signed remote registry or update channel is provided |
| External targets | Separate emit, load, execute and native columns | Binary format recognition and emulation do not confer native OS or device verification |

Linux canary keys come from the first eight bytes of the kernel-provided
AT_RANDOM entry before any generated task executes. Missing or null seed
entries trap; there is no predictable fallback. The key is shared within the
process and kept in a writable data cell. Arbitrary memory disclosure or
arbitrary writes can defeat this mitigation. The binary file still contains
only a zero initializer; output bytes and build IDs remain deterministic.
The native x86 and ARM64 QEMU tests compare the live key with their actual
auxiliary vectors and corrupt every cookie bit. This does not certify CET/BTI
enforcement on the WSL CPU or any native ARM64 device.

A compromised kernel, compiler, or installer trust root can defeat these
controls. See [SECURITY.md](SECURITY.md) for responsible disclosure and
[VERIFICATION.md](VERIFICATION.md) for the gates and observed failures.

[AGENT4_RUNTIME_AUDIT.md](AGENT4_RUNTIME_AUDIT.md) records the current runtime
evidence and explicit default safe-memory blockers, including initialization,
null/scale checks and lexical unsafe enforcement.
