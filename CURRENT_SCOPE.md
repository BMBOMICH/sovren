# Current verification scope

Independent audit date: November 28, 2026. Compiler baseline: `ffc4c8341910ebeeb134d4893b1e1761e04f4c9a` (PR #88).
This scope note, [the verification matrix](FINAL_VERIFICATION_MATRIX.md) and the retained JSON receipts are the current
authority for measured results. Older scope notes are retained in
[the archive](docs/archive/CURRENT_SCOPE_PRE_INDEPENDENT_AUDIT.md).

The full strict master gate has 42 PASS, zero FAIL and two UNVERIFIED rows.
Fresh canonical conformance is 233/233 on x64 and 233/233 on QEMU ARM64;
crypto/TLS is 367/367. Current direct library imports pass 230/230 and the
lockfile pins 494 recursive library sources. All eight post-cleanup tooling
sections pass. Passing these gates does not close all master-plan targets.

Current measurements miss array-sum speed (161.967–213 ms versus 15 ms),
the 282-byte zero-return target (4,499 B), the 100 KB compiler size targets
(Linux 1,479,924 B; Windows 1,227,264 B), copy speed (62.966401 ms versus
30 ms), and assembler-class translation. The E1 and Z1 gate scripts no
longer reproduce their recorded 6.183 ms / 282 B results: the E1 fixtures
use removed syntax and the current zero-return image is 4,499 B. Thirteen
target source forks remain.
The complete cold sweep is unfinished. See [the matrix](FINAL_VERIFICATION_MATRIX.md).

Ten Wasm profile programs emit and load; execution is partial (WASI 6/6) and
the separate atomic-add feature control fails. The registry contains 39 IDs; this is an inventory,
not proof of universal language, ABI, loader or native-hardware support.
The retained eight foreign-kernel results run in full-system QEMU; the twelve
Apple profiles have emitted/signature-hashed images and zero Apple OS executions.
This audit did not rerun all foreign VMs. Native Windows x64 compile/execute smoke passes.

ARM64 runtime/conformance checks on this host use QEMU. Native ARM seccomp,
mlock, BTI enforcement, physical CET/SHSTK and eight-physical-core scaling
remain unqualified. Constant-time source/timing screens are bounded evidence;
the crypto and TLS implementations have not received independent cryptographic
certification. Current queued/cancelled CI runs are not passing certification.

Standard modules and their metadata live in `library/` (`stdlib.lock` and
`registry.json`). The compiler/runtime retains its one production mode, no
persisted build cache and `MADV_NOHUGEPAGE = 15`. No Git release tag or GitHub
Release was created by this audit.
