# Current project scope

The registry retains 39 output target IDs. The current self-hosting compilers
are Linux x86-64 and Linux ARM64. The x86 lane runs on the WSL2 Linux kernel;
the ARM64 lane runs under QEMU user mode. A separate native Windows x64
package check built and ran hello. These are different validation scopes.

[FINAL_VERIFICATION_MATRIX.md](FINAL_VERIFICATION_MATRIX.md) records the
fresh emit, load, execute, and native results. Older reports and registry
certifications describe their recorded hashes and should not be read as
fresh verification of the current checkout. Cross-target rollout,
translation parity, advanced language coverage, and the full crypto audit
remain open.
