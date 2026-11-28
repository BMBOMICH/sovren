# Agent 8 status (retired)

This legacy status document was replaced by the single dated [target census](TARGET_CENSUS.md) on 2026-11-28. Do not use this stub as a second status source.

## C1 - TLS 1.3 resumption, HRR, and client certificate authentication (2026-11-28)

The TLS advanced gate passed in three fresh pinned runs. It exercises RFC 8446 HelloRetryRequest parsing, bounded ticket/PSK cache and exporter derivation, and Ed25519 client certificate authentication with CertificateRequest and CertificateVerify ordering. The gate rejects malformed HRR and expired tickets, and rejects a mismatched client signing key.

Evidence: tools/fast/evidence/C1-2026-11-28.json. Median pinned gate time: 1.866918515 seconds across 3 samples on WSL2 x86_64, taskset -c 0, with the repository compiler and source hashes recorded in the artifact.
