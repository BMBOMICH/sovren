# Threat model and verification boundary

Generated from one matching source receipt. **CANDIDATE — release qualification incomplete.**
Source commit: `4aee8bfe396644d892cee7a6ba6fde29239638c8`.
Working tree at capture: modified candidate inputs.
Source/engine/package identity: `b558ce9347b5e06f182611daba9000e6f2cd757cb4216da68daad4151e35702f`.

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
| arena-arm64-qemu | 1/1 | PASS |
| arena-x64 | 1/1 | PASS |
| debugger | 8/9 | OPEN / FAIL |
| developer-tools-linux | 73/73 | PASS |
| developer-tools-windows | 73/73 | PASS |
| library-apis-arm64-qemu | 7/7 | PASS |
| library-apis-x64 | 7/7 | PASS |
| library-publication | 494/494 | PASS |
| library-roots | 248/248 | PASS |
| library-surface-x64 | 230/230 | PASS |
| lsp-modules-linux | 24/24 | PASS |
| lsp-modules-windows | 24/24 | PASS |
| native-windows | 6/6 | PASS |
| posix-installers | 19/19 | PASS |
| release-metadata | 28/28 | PASS |
| tls | 1/1 | PASS |
| tooling | 8/8 | PASS |

Receipt: [qualification.json](../tools/fast/evidence/developer-tools-2026-11-30/qualification.json).
