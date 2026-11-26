# Threat model

The current validation boundary is Linux x86-64 on WSL2, Linux ARM64 under
QEMU user mode, and a Windows x64 package smoke test. These results describe
the checked programs and compiler hashes in the verification matrix.

## Protected assets

Program data, filesystem and network access, secret key material, output
integrity, and the identity of compiler and library inputs.

| Boundary | Current mitigation | Coverage limit |
| --- | --- | --- |
| Source and imports | Bounded input windows, private mappings, checked symbol and value limits, positioned diagnostics | Files are expected to stay stable during compilation; large graph and value capacities remain |
| Generated Linux code | W^X ELF mappings, PIE, non-executable stack, stack canaries and checked arithmetic where enabled | Unsafe code and explicitly granted capabilities can exceed the checked policy |
| Run and output | Sealed Linux memory file for default run, explicit-output ELF written via a temporary file and rename | Native ARM64 memory-file execution still needs a host run; QEMU execveat was unsuccessful |
| Secrets and crypto | Runtime wipe primitive, lockdown support, per-call AES contexts and table-free portable substitution | Heap and whole-program secret-flow rules are partial; crypto timing and independent audits are incomplete |
| Local package | SHA-256 pins verified before installing the package or reusing an existing release directory | The local manifest is the trust root; no signed remote registry or update channel is provided |
| External targets | Separate emit, load, execute and native columns | Binary format recognition and emulation do not confer native OS or device verification |

A compromised kernel, compiler, or installer trust root can defeat these
controls. See [SECURITY.md](SECURITY.md) for responsible disclosure and
[VERIFICATION.md](VERIFICATION.md) for the gates and observed failures.
