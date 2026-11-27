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


The Agent 4 default memory contract now requires lexical unsafe for raw
memory/FFI APIs and their transitive wrappers. core/slice offers initialized
checked handles with owner/view liveness. Whole-program secret flow and
dynamic owned-memory hardening are covered by the final Agent 4 gates.
Binary16/binary32 are library bit-pattern APIs; native scalar float lowering
remains binary64. See AGENT4_RUNTIME_AUDIT.md and the current section of
VERIFICATION.md. Hardware CET/BTI enforcement remains unverified here.
