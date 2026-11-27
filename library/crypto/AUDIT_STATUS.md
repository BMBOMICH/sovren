# Crypto and TLS hardening — Agent 5

This change is **not a release certification**. It improves the implementations
and adds reproducible gates. Open acceptance items are listed explicitly below.
The base is commit `43018ab` on the isolated `wt-5` branch. No compiler, runtime,
other worktree, or root documentation is changed.

## Implementation

* AES software SubBytes and InvSubBytes use a 16-lane Boyar–Peralta bitslice
  circuit. The key schedule uses constant-time byte arithmetic. The BearSSL
  source attribution, source hash, and original MIT notice accompany the code.
  Native AES dispatch and 128/192/256-bit keys remain available.
* GCM has a private per-operation context and fixed-work, table-free GHASH.
  Counter encryption batches at most 256 blocks. `gm_open` authenticates the
  complete tag before publishing plaintext, including in-place calls.
* ChaCha20-Poly1305 uses `(16 - n % 16) % 16`, owns each tag and scratch buffer,
  and authenticates before decryption. The Poly1305 partial-block sentinel has
  its own seventeenth byte. Both AEADs bound AAD and text to 16 MiB per call.
* P-256 uses arithmetic comparisons, masks, fixed scalar/exponent loops, and
  complete point-operation selection. Signature inputs require canonical DER,
  in-range nonzero scalars, and a bounded, on-curve public point.
* X25519 uses canonical branchless reduction and encoding, the correct `2p`
  subtraction bias, and a length-fixed ladder. `x19_shared` rejects all-zero
  results. Ed25519 rejects noncanonical encodings, noncanonical scalars,
  small-order and non-prime-subgroup points. Key-dependent point selection and
  encoding use masks. Public-key/signature decoding may branch on public data.
* Owned values crossing helper returns use `_sov_heap_alloc`, rather than
  task-local `_sov_alloc` arenas. Scratch allocations have explicit cleanup;
  secret scalar, key, plaintext, and keystream scratch is wiped before release.
  SHA-256 constants, CRC fallback tables, curve constants, tags, TLS cursors,
  record state, and trust additions have no shared mutable module state.
* RSA now has an actual `use rsa` forwarding module and matching
  `library/rsa.README.md`. Only public 2048–4096-bit SHA-256 signature verification
  is supported: strict PKCS1 v1.5 and PSS/MGF1 with a 32-byte salt. Bigint remains
  variable time and must never be used for private RSA.
* TLS 1.3 requires EncryptedExtensions, Certificate, CertificateVerify, then
  Finished. It accepts only the implemented X25519/AES-128-GCM/SHA-256/RSA-PSS
  handshake profile. Bad sequence, duplicate ServerHello extensions, bad
  authentication, unsupported algorithms, and oversized/truncated messages
  fail closed. TLS 1.0/1.1 entry points fail closed and default helpers use 1.3.
* TLS 1.2's PRF uses the 32-byte X25519 secret; ClientHello includes bounded
  SNI. SHA-256 users consume digest bytes directly. ServerKeyExchange validates
  its exact supported shape and uses strict RSA verification. TLS 1.2 is not the
  default and its full network interoperability is not certified by these gates.
* DER is length/depth bounded. Certificates have bounded registries and lists,
  exact signed TBSCertificate slices, signature AlgorithmIdentifier agreement,
  strict SPKI parameters, issuer/subject links, calendar-valid second-resolution
  validity windows, basicConstraints/pathLen, keyUsage, serverAuth EKU, critical
  extension checks, explicit trust, SAN DNS/IP matching, and restricted wildcards.
  DNS SANs cannot authenticate IP reference identities. Native IPv4 and compressed
  IPv6 SAN matching are supported; embedded IPv4-in-IPv6 text fails closed.
* `web_socket_limits` adds bounded socket send/receive timeouts. TLS adds a
  15-second connection deadline, record/message/transcript/response limits, and
  complete short-write handling. `web.sov`'s DNS/HTTP entry points remain explicit
  placeholders; this change does not turn them into a functional HTTP client.

## API ownership and migration

`gm_enc`, `gm_enc_k`, `gm_tag_of`, `gm_tag_of_k`, and `cp_seal` return an owned
16-byte tag. Callers must free it. Former mutable `gm_tag`/`cp_tag` globals are
removed. `gm_enc_k` takes a pointer to two i64 lengths `[aad_n, text_n]` to stay
within the language's seven-parameter limit. `gm_open` and `cp_open` take
ciphertext with a complete 16-byte tag appended. Destination bytes are untouched
on authentication failure. Input pointer extents remain the caller's contract.

`p2_init()` and `ed_init()` return owned curve contexts. Internal routines take
their context first; `p2_check`, `ed_pub`, `ed_sign`, and `ed_verify` preserve their
public wrapper signatures. `ed_verify_n` adds a signature-length boundary.

Use `tc = tl_context_new()`, `tl_trust_add(tc, der, der_n)`, and
`tl13_client_ctx(tc, fd, host, request, out, out_max)` for explicit trust. Finish
with `tl_context_free(tc)`. Trust certificate slices are borrowed and must stay
alive until context disposal. Certificate slices registered by parsing must
also stay alive during verification. The context owns its internal buffers.
Public convenience wrappers allocate fresh contexts. There is no global trust
mutation or global TLS-1.3-only toggle; `tl13_only_set` takes a context.

`secret_open_n(box, total_box_bytes, key)` is the preferred untrusted serialized
boundary. `secret_open` retains its plaintext-length contract. Authentication
failure returns zero. `vault` and `auth` retain the 100000-iteration minimum and
private file permissions.

## Reproducible validation

Every WSL compile/test run must be wrapped as follows. Each child also has its
own timeout, temporary directory, and fresh compiler execution. No result or
binary cache is read. Fixtures are immutable source inputs with checked hashes.

```sh
flock -w 300 /tmp/sovren_wsl.lock bash -lc '
  cd /root/wt_5
  ulimit -v 1048576
  ulimit -c 0
  export PYTHONDONTWRITEBYTECODE=1
  timeout -k 2s 15s python3 tests/gates/crypto_tls_gate.py interop
'
```

Profiles: `aes`, `gcm`, `chacha`, `sha`, `x25519`, `ed25519`, `p256`,
`p256vectors`, `rsa`, `tls`, `handshake`, `interop`, `integration`, `vaultfile`,
`authfile`, `tls12`, `timing`, `aeadtiming`, `dudect`, `dudectfull`, `assembly`, `state`,
and `throughput`. Add `--arm64` for QEMU correctness/assembly lanes. Vector
profiles accept `--start N --count N`; P-256 valid-heavy slices require small
batches to obey the 15-second ceiling. An outer timeout is a failure, never a
pass or waiver. Do not use `master_gate.py --quick`.

Fresh executions completed during this work:

* FIPS-197 portable and dispatched AES-128/192/256 encrypt/decrypt, CTR carry,
  and invalid lengths on x86-64 and ARM64/QEMU.
* 197 supported Wycheproof AES-GCM cases and 316 ChaCha20-Poly1305 cases;
  supported nonce/tag profile is 96/128 bits. Invalid cases check atomic output.
* RFC 7748 X25519 and RFC 8032 Ed25519 sign/public/verify; pinned Wycheproof
  curve vectors: all **518 X25519**, **150 Ed25519**, and **474 P-256** cases
  on x86-64; all 518 X25519 and 150 Ed25519 cases under ARM64/QEMU. ARM64
  P-256 coverage is the scalar-one/DER gate, not the complete ECDSA corpus.
* Twelve SHA-256 padding/endian boundary messages against Python hashlib.
* OpenSSL-generated RSA PKCS1/PSS signatures plus corrupt, out-of-range, and
  wrong-length signature rejection.
* TLS 1.2 32-byte-premaster PRF and key-block outputs against Python HMAC,
  plus bounded ClientHello SNI wire encoding on both targets.
* Live OpenSSL 1.3 GET with a fresh RSA root/leaf, wrong-host and untrusted-root
  negatives; DNS wildcard, IPv4, IPv6, malformed host, and SAN mismatch checks.
* DER/certificate-list/short-record/ServerHello boundaries; authenticated
  Finished or CV without Certificate and empty certificate-list rejection.
* `secret` tamper rejection; PBKDF2 integration; actual vault/auth file
  roundtrips at work factor 100000 and file-mode verification.
* Upstream dudect (vendored, pinned original header) invokes the freshly emitted
  AES code in a test-only C loader. 160000 S-box measurements and 32000
  key-expansion plus portable-encryption measurements completed without leakage
  evidence. Dudect's initial batch is warm-up. This is bounded evidence, not a
  proof, and ARM64/QEMU is never used as a hardware timing certificate.
* AEAD first-versus-last bad-tag-byte timing smoke: 2000 samples each,
  Welch t=0.065 (GCM), 0.531 (ChaCha20-Poly1305) in the final run. Fixed/random AES smoke also
  passed. These smoke statistics do not replace the upstream dudect run.
* Emitted branch inventories resolve 73 curve task ranges on each ISA, inspect
  selector mask instructions and scalar-loop branches, and report divisions.
  x86 selector/scalar entry ranges had no divides. ARM scalar index arithmetic
  retained public-index divides. Full call-graph machine taint proof is open.

## Open acceptance items

1. The <=2x OpenSSL throughput target is **failed**. A fresh 16x64KiB AES-GCM
   run measured Sovren 54613500 ns versus OpenSSL EVP 1436600 ns: **38.02x**.
   The `throughput` gate intentionally fails above 2x. Portable fixed-work GHASH
   and scalar copying need further optimization; no faster insecure table path
   is substituted. Other algorithm throughput targets remain unverified.
2. ARM64 lacks the compiler's `hw_avx2_have`/`hw_chacha20` intrinsics. The
   shared module therefore uses the portable ChaCha core on both targets.
   Restoring automatic x86 acceleration requires a coherent cross-target
   intrinsic interface outside this task's allowed compiler scope.
3. Whole-program constant-time certification is incomplete: the branch
   inventory is not a machine taint proof, and no native ARM64 timing machine
   was available. Dudect currently covers AES, not every curve or protocol path.
4. This is a strict PKIX subset, not complete RFC 5280/RFC 9525 conformance:
   nameConstraints fail closed; policy-tree processing, revocation, broader
   signature algorithms, and a full external pathological-chain corpus remain.
   Built-in anchors are the existing public-key pins with validity metadata,
   not a newly audited OS trust-store integration. Explicit certificate trust
   is the path exercised by live gates.
5. TLS 1.3 currently rejects handshake messages fragmented across records.
   It has no resumption/PSK, HelloRetryRequest, client authentication, or general
   certificate-signature negotiation. Application KeyUpdate is unsupported.
   The observed OpenSSL profile succeeds; complete RFC 9846 coverage remains open.
6. `web_get`, `web_post`, and DNS are still placeholders. The socket bounds are
   implemented, but a complete HTTP/DNS client requires separate work.
