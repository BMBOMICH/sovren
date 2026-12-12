# Crypto and TLS audit — Agent 5, 2026-11-27

This ledger records the bounded implementation and fresh gate results on
`wt-5`, based on `43018ab`, following the first hardening commit `6cd2aa5`.
It supersedes the earlier open-item snapshot in this file. It is not a claim
of universal RFC conformance, formal constant-time proof, or certification.

## Crypto implementation

* AES software SubBytes and InvSubBytes use a 16-lane Boyar–Peralta Boolean
  bitslice circuit. SubWord packs four key bytes through that same circuit.
  The source attribution, pinned source hash, and original BearSSL MIT notice
  accompany the code. AES-128/192/256 encryption/decryption and public hardware
  dispatch remain supported; no key/state-indexed substitution table remains.
* GCM owns its AES schedule, GHASH accumulator, tag and scratch. GHASH uses
  PCLMUL/PMULL only after a public feature check, with a table-free fixed-work
  fallback. `gm_open` verifies the complete tag before any destination write,
  including in-place opens. ChaCha20-Poly1305 uses `(16 - n % 16) % 16` padding
  and the same authenticate-before-publication rule. Poly1305 has a separate
  seventeenth sentinel byte for partial blocks. Both AEADs cap AAD and text at
  16 MiB per call, with 96-bit nonces and complete 128-bit tags.
* P-256 uses fixed scalar/exponent loops, arithmetic carries/borrows and
  mask selection for equal/opposite/infinite point cases. The native and
  Sovren implementations retain the same 8x32-in-i64 projective interface.
  Public verification rejects malformed/noncanonical DER, zero/out-of-range
  signature scalars, and invalid public points. Private arithmetic has no
  branch or memory index selected by scalar bits.
* X25519 has a fixed Montgomery ladder, canonical encoding/reduction and
  all-zero shared-secret rejection. The x86 kernel uses BMI2 after a public
  CPUID check; older CPUs use the Sovren fallback. Ed25519 sign/key generation
  use mask-selected scalar multiplication. Verification rejects noncanonical
  point/scalar encodings, small-order points and points outside the prime
  subgroup. Public signature/point decoding may branch on public inputs.
* Secret arithmetic uses explicit wrapping intrinsics where arithmetic is
  modular. Lengths and public indices retain checked arithmetic. SHA-256
  returns digest bytes in network order; SHA-512 and Poly1305 use explicit
  modular arithmetic as well. Returned owned allocations survive task-local
  arena cleanup. Sensitive scratch is wiped and freed.
* The native GHASH/P-256 and X25519 instruction images are immutable library
  distribution data generated from `native_kernel.c`, not build/result caches.
  Their complete bytes reproduce from fresh x86/ARM64 C builds. Every operation
  owns one 36,864-byte mapping: decoder page and kernel pages transition from
  RW to RX separately and are unmapped on return. No mapping is reused between
  operations and no page is writable and executable simultaneously.
* RSA has an actual `use rsa` forwarding module and matching
  `library/rsa.README.md`: public 2048–4096-bit, byte-aligned, SHA-256 signature
  verification only; strict PKCS#1 v1.5 or PSS/MGF1 with a 32-byte salt. The
  variable-time bigint implementation must not be used for private RSA.
* No crypto, TLS or web module declares module-level value cells. Keys, tags,
  curve contexts, constants, trust anchors, parse cursors and sequence numbers
  belong to an operation or explicit context. The source gate covers every
  `library/crypto/*.sov`, `library/net/tls*.sov`, web and the RSA forwarding module.

## Storage integration and ownership

PBKDF2-HMAC-SHA256 prepares private inner/outer prefix states once per
derivation and reuses bounded private scratch. Hardware dispatch depends only
on public CPU features. The vault/auth minimum remains 100,000 iterations,
with a 10,000,000 upper policy bound and a 16,384-byte password bound. Auth names
are bounded and reject delimiters/control characters. Serialized iteration
counts cannot overflow during parsing. No reduced-work test or product mode
was introduced to pass the ARM64 deadline.

`secret_file.sov` centralizes bounded private-file I/O. Reads verify exact
regular-file size, 0600 mode, single-link count and no-follow semantics, and
detect growth after `fstat`. Writes pin the parent directory, use relative
`openat`/`renameat`/`unlinkat`, O_EXCL random sibling temporaries, complete
writes, file fsync, atomic rename and directory fsync. The final parent
component cannot be a symlink. Ancestor directories remain the caller's trusted
path contract. Linux x86/ARM64 O_DIRECTORY/O_NOFOLLOW flag differences are
handled explicitly. Vault deletion wipes decrypted plaintext before removal.

`gm_enc`, `gm_enc_k`, `gm_tag_of`, `gm_tag_of_k` and `cp_seal` return owned
16-byte tags; callers free them. `gm_enc_k` takes `[aad_n, text_n]` through a
two-i64 pointer to honor the language's seven-argument limit. `gm_open` and
`cp_open` accept ciphertext with the full tag appended. Authentication failure
leaves all destination bytes untouched. Pointer extents remain the caller's
contract. `secret_open_n(box, total_bytes, key)` is the serialized boundary;
`secret_open` retains its existing plaintext-length contract.

`p2_init()` and `ed_init()` return owned curve contexts. Internal helpers take
the context first; `p2_check`, `ed_pub`, `ed_sign` and `ed_verify` retain their
public wrapper signatures. `ed_verify_n` supplies an explicit signature length.

## TLS and PKIX implementation

TLS 1.3 enforces the implemented RFC 9846 certificate-authenticated profile:
EncryptedExtensions, Certificate, CertificateVerify, then Finished. Missing,
duplicate or reordered authentication messages fail closed. The negotiated
profile is X25519 / AES-128-GCM / SHA-256 / RSA-PSS. TLS 1.2 uses the exact
32-byte X25519 premaster, EMS and fallback SCSV, and verifies the authenticated
ECDHE parameters. TLS 1.0/1.1 entry points fail closed; convenience defaults
select TLS 1.3.

Both ClientHellos validate the reference identity before emission. DNS SNI has
correct wire lengths up to the 253-byte DNS maximum. IPv4/IPv6 references omit
SNI. IPv6 SAN matching includes compressed and dotted-IPv4 forms; ambiguous
IPv4, malformed IPv6, zone identifiers and bracketed references are rejected.
DNS SANs cannot authenticate IP references. Wildcards match one complete
leftmost label; Common Name is not a fallback identity.

Handshake streaming handles headers/bodies fragmented across records and
coalesced messages. Record authentication is atomic; raw/truncated EOF cannot
stand in for authenticated close_notify. Bounded post-handshake ticket parsing
and KeyUpdate handle request values 0/1, read/write traffic-secret updates and
sequence resets. Stale keys, malformed updates and interleaving fail closed.

ASN.1/DER is canonical and bounded by depth, lengths and registered spans.
`tl_cert_signed` uses the actual signature pointer and exact signed
TBSCertificate slice. Certificate parsing checks matching AlgorithmIdentifiers,
SPKI parameters, validity, basicConstraints/pathLen, keyUsage/EKU and critical
extensions. Paths use explicit certificate anchors, normalized issuer/subject
links, signature verification and bounded alternative-path search. Historical
key-only root pins have been removed. There is no ambient OS trust-store load.

`pkix.sov` processes DNS/IP/mail/URI/directoryName constraints, permitted-set
intersections, excluded names and self-issued exceptions; certificate policies,
anyPolicy, policy mapping, explicit-policy and inhibit controls; and alternate
intermediate bags. DirectoryString comparison performs RFC 4518 / Unicode 3.2
normalization, including case folding, canonical composition, Hangul, spaces,
mapping and prohibited code points. The Unicode tables and both normalization
instruction images reproduce from the checked-in C source and Python's pinned
`ucd_3_2_0` tables. Their private mappings are released after each comparison.

Limits include 16 KiB certificates, depth-16 DER, eight peer/intermediate
certificates plus an anchor, a 16-certificate registry, 64 path candidates,
bounded records/messages/transcripts, 16 MiB application output and a
15-second TLS handshake/application deadline for already connected sockets. PKIX work participates in that deadline.
`web_socket_limits` sets bounded send/receive socket timeouts and rejects setup
failure. Tests measure both blocking timeouts and immediate expired-deadline
failure. Existing high-level web/DNS placeholder APIs return failure; the
implemented TLS request APIs and socket limits are the tested network surface.

Use `tc = tl_context_new()`, `tl_trust_add(tc, der, der_n)` and
`tl13_client_ctx(tc, fd, host, request, out, out_max)` for explicit trust, then
`tl_context_free(tc)`. Anchor and parsed certificate slices are borrowed and
must stay alive during verification/context use. `tl_chain_check_at` accepts a
scoped validation time; `tl_path_check_at` also accepts the validation purpose.
Certificate signatures support RSA/SHA-256, ECDSA-P256/SHA-256 and Ed25519.
Unsupported algorithms, critical extensions and protocol profiles fail closed.
Resumption/PSK, HelloRetryRequest and client-auth negotiation are not advertised
by this client profile. CRL/OCSP fetching and an OS trust-store loader are not
part of its API. These limits are explicit API scope, not hardware blockers.

## Fresh verification

Host: WSL2 Linux x86-64, GCC/cross-GCC 13.3.0, OpenSSL 3.0.13 and QEMU 8.2.2.
The unchanged shipped compiler hashes are:

```
x86-64 294853ffa4aaa01385e32c84334bd4a76c4e95654de4c4161b96354fcb2e0bdd
ARM64  34d9ceff8d9ca577175b6b2dfcecddca59aa8ad5be422cc4c7521e7f21f0c992
```

`tests/gates/crypto_acceptance_gate.py` defines 367 bounded gates. All current
manifest entries completed successfully in fresh gate processes; the final
identity changes were followed by all 138 TLS/PKIX gates again. Interrupted
work and expired locks were not counted as results. Source/storage/performance,
vectors, portable fallbacks, PKIX, TLS and constant-time checks cover:

* FIPS AES-128/192/256 encrypt/decrypt on portable/dispatched lanes; all 197
  supported Wycheproof GCM and 316 ChaCha20-Poly1305 cases on both ISAs; GCM
  Wycheproof rerun with hardware AES and native GHASH dispatch forced off only
  in the test translation, preserving the production arithmetic bodies.
* All 518 X25519, 150 Ed25519 and 474 P-256 Wycheproof cases on x86 and ARM64
  under QEMU, plus RFC 7748/8032 answers. Portable X25519 passes all 518 cases
  on each ISA. Native/portable P-256 projective limbs agree for 16 scalar
  boundary/deterministic cases on each ISA. Portable GHASH passes all 197 tags.
* AEAD in-place and destination-atomic rejection at 13 sizes, including zero,
  block and partial-block boundaries, every corrupted tag byte, key/nonce/AAD/
  ciphertext mutation and invalid lengths, on both ISAs.
* Twelve SHA-256 padding/endian boundaries; OpenSSL-generated strict RSA
  PKCS#1/PSS positives and malformed/out-of-range/length negatives on both ISAs.
* Nineteen independent hashlib PBKDF2 answers, including 100,000 iterations,
  NUL bytes, long passwords/salts, multiblock and padding boundaries; two alias
  cases and nine invalid bounds, portable and dispatched on both ISAs. Vault,
  auth and secret integration, persisted roundtrips, tamper/wrong-credential
  rejection and private storage symlink/hardlink/mode/atomic-replace checks.
* Forty-three generated PKIX path cases, twelve Unicode normalization cases,
  and every one of 64 pinned external x509-limbo cases on each ISA. The selected
  upstream corpus covers all 56 name-constraint/policy-control cases and eight
  applicable path-length cases, without result-based skips. This is a selected
  corpus, not a claim that every upstream x509-limbo case was executed.
* Live OpenSSL TLS 1.2 and 1.3 GET exchanges with fresh root/leaf certificates,
  512-byte record fragmentation, wrong-host/untrusted-root negatives, clear
  handshake fragmentation/coalescing, strict authentication ordering, SNI/IP
  wire checks, authenticated closure, KeyUpdate and resource limits, both ISAs.
* Fresh emitted-assembly inventories resolve 75 Sovren curve helper ranges on
  each ISA; native C inventories include every linked function and reject
  division instructions. Selector/scalar arithmetic was reviewed for public
  loop/index/feature branches. Ed25519 decode branches consume public signature
  data and `ed_pow` branches on a fixed public exponent.
* Valgrind secret-taint checks execute exact emitted x86 call graphs with two
  independent secret inputs for AES encrypt/decrypt, native/portable X25519,
  Ed25519 sign/key generation, native P-256 scalar multiplication, portable
  P-256 point arithmetic/exponentiation, GCM, ChaCha-Poly1305 and PBKDF2
  portable/dispatched: no tainted branch or address reported in 12 profiles.
* Pinned upstream dudect: 160,000 AES bitslice S-box invocation attempts and
  32,000 key-expansion plus portable-encryption attempts, first batch warm-up;
  no leakage evidence in the bounded runs. Final AES fixed/random smoke
  t=1.593; 2,000-sample first/last bad-tag smoke t=0.671 (GCM), -0.471 (ChaCha).
  Statistics and dynamic taint are bounded evidence, not proofs for all inputs.
* Fresh native/Unicode source-image reproduction, strace/QEMU-strace RW→RX
  lifecycle checks, no shared module values, canonical-source tripwires and
  `tools/no_cache_policy.py` all pass. No compiler/runtime source was changed.

Fixtures are pinned source inputs with original licenses and hashes, never
persisted execution caches. `.github/workflows/crypto-tls.yml` invokes the full
acceptance runner, including Wycheproof and dudect, without a quick mode.
Hosted CI execution itself is not represented as having run locally.

## Throughput evidence and historical misses

`crypto_performance_gate.py` compiles both lanes fresh, pins them to one allowed
CPU, interleaves seven independent process samples, uses CLOCK_MONOTONIC and
compares complete output bytes with the independent OpenSSL C lane. Each
run prints compiler/source/image hashes, exact compiler commands, sample counts
and CPU affinity alongside its timings and complete-output digest. Product
compilation uses its default path. No optimization mode, binary cache, result
reuse or gate threshold change was added. The strict repeated-work medians
below are totals for the stated number of complete public operations:

| Profile | Timed work | Sovren ns | OpenSSL ns | Ratio | <=2x |
| --- | --- | ---: | ---: | ---: | --- |
| SHA-256 | 8 × 1 MiB | 25,336,281 | 15,626,682 | 1.621 | PASS |
| AES-128 ECB | 8 × 1,600,000 B | 2,787,686 | 1,956,160 | 1.425 | PASS |
| ChaCha20 | 8 × 1 MiB | 3,347,603 | 2,440,875 | 1.371 | PASS |
| X25519 | 128 derivations | 6,760,508 | 3,718,415 | 1.818 | PASS |
| AES-GCM | 16 × 64 KiB | 2,380,273 | 1,476,845 | 1.612 | PASS |

Single-operation cold ratios, including public first-call setup, were 1.087,
0.370, 0.320 and 0.065 respectively for SHA/AES/ChaCha/X25519. These are kept
separate from repeated throughput. The repeated OpenSSL lanes reuse key/context
setup. Sovren X25519/GCM still include private executable-page setup and teardown
in every timed public operation. Test-only repeated inputs/nonces must not be
copied into encryption application usage.

Complete output SHA-256 values in the final timed run:

```
sha256     599d71033d700ac892a0e48fa61b125d2f59941bb45da1909444d43c6ee0bab2
aes128ecb  c0f1af47364c761c27122c520beaa044991d2eda0f43aca4dbcf350213a0a658
chacha20   149532feb4de46b1cbc84f245db2d286fccdcb74a2926cbdd89f0c9562b1b53f
x25519     300c9c9603b92a4b39ed3958bf9240114804db4fd373012c0ca47432d63425ae
gcm        43c4dbd5ecc0144c4a9e4ca57df9e8e65e67b609e298f363e8d59208303fb8d3
```

The earlier **38.02x GCM miss** (54,613,500 / 1,436,600 ns), later **9.98x GCM
miss**, and X25519 **2.704x, 2.127x, 2.005x and 2.281x misses** remain historical
failures. In particular, the fully inlined X25519 version measured 2.281x and
was replaced by the compact inversion implementation. The table above records
the measured final implementation; it does not retroactively mark misses as
passes. A future over-2x run remains a gate failure.

## Reproduction and the remaining environment limit

Run the complete suite with:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -B tests/gates/crypto_acceptance_gate.py
```

The runner takes `/tmp/sovren_wsl.lock` separately for each gate, waits 300
seconds, retries lock expiration, applies `ulimit -v 1048576`, disables core
dumps and Python bytecode, and runs each gate through `timeout -k 2s 15s`.
Each gate compiles fresh and removes its owned temporary directory. A timeout
after obtaining the lock is a failed execution. Never use `master_gate.py
--quick`. Individual profiles can be reproduced through the same envelope.

**UNVERIFIED — native ARM64 timing/throughput.** This environment's kernel and
physical CPU are x86-64. Its ARM64 execution facility is QEMU user emulation,
which can verify bytes and expose emitted assembly but cannot measure native
ARM64 timing leakage, instruction latency or the <=2x hardware throughput
target. Native ARM64 dudect/timing and throughput qualification therefore need
an actual ARM64 host. No QEMU time is reported as hardware performance. This
is the remaining environmental verification blocker for this assignment.
