# Threat model and verification boundary

Generated from one matching source receipt. **CANDIDATE — release qualification incomplete.**
Source commit: `c9155c06659c9bc253ef3cd52da0d0074a63659d`.
Working tree at capture: modified candidate inputs.
Source/engine/package identity: `a4528eab79250a886d5093294fbba80d0eefaf78ad002031e494d2acac6add31`.

Untrusted inputs include source/imports, output paths, release archives, TLS peers and concurrent runtime inputs.
Trusted components include the bootstrap compiler, kernel/loader, Python runtime and separately supplied archive digest.

The compiler and installed backend packs are executable trusted code. Package SHA-256 and Git-blob identity prevent accidental/substituted inputs only when the trust anchor is authentic.
Upgrade transport requires HTTPS with certificate validation, refuses credential-bearing URLs and downgrade redirects, and verifies the out-of-band archive SHA-256 before extraction.
Installers reject traversal, archive symlinks, duplicate unsafe paths and member-pin mismatches. Managed alias replacement rolls back earlier changes if a later alias update fails.

W^X/NX/PIE, bounds/trap behavior, secret cleanup, seccomp and cryptographic constant-time properties are separate checks. Metadata, landing pads and an empty security-manifest run cannot prove kernel/hardware enforcement.
QEMU can establish emulated behavior; it cannot prove native ARM kernel policy, BTI/CET enforcement, physical timing or foreign OS loader behavior.
Unsafe/FFI/native assembly, a compromised compiler/kernel, a malicious trust anchor and incomplete target qualification remain limits.
No independent end-to-end security proof or universal target certification is claimed by this candidate.

| Gate | Passing controls | Current matching receipt |
| --- | --- | --- |
| debugger | 9/9 | PASS |
| developer-tools | 73/73 | PASS |
| library-publication | 494/494 | PASS |
| lsp-modules | 24/24 | PASS |
| release-metadata | 28/28 | PASS |
| upgrade-tls | 1/1 | PASS |

Receipt: [qualification.json](../tools/fast/evidence/developer-tools-2026-11-30/qualification.json).
