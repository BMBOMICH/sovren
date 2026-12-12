# RSA API

`use rsa` forwards to `crypto/rsa`. This module supports **public signature
verification only**, with 2048–4096-bit, byte-aligned RSA moduli, an odd public
exponent from 3 to 2^32−1, and SHA-256.

* `rsa_pkcs1_sha256(mod, mod_n, exp, exp_n, sig, sig_n, digest)` verifies
  strict PKCS#1 v1.5 DigestInfo and padding.
* `rsa_pss_sha256(mod, mod_n, exp, exp_n, sig, sig_n, digest)` verifies
  PSS with MGF1-SHA256 and an exactly 32-byte salt.

Both return 1 on success, 0 on failure. `digest` points to 32 network-order
bytes. Keys and signatures use unsigned, big-endian bytes. Inputs outside the
profile fail closed; representatives greater than or equal to the modulus
are rejected before modular exponentiation.

The underlying bigint operations are variable time and are suitable for
public inputs only. There is no private RSA, raw encryption, key generation,
or claim of general-purpose RSA support. The repository README's audit
warning continues to apply.
