# Third-party notices

The Sovren toolchain and SovrenOS are original first-party work in the
Sovren language, except for the following public-domain third-party
material incorporated with attribution.

## font8x8 (library/kfont8.sov)

- **Source:** `font8x8_basic` from the `font8x8` project,
  https://github.com/dhepper/font8x8 (`font8x8_basic.h`).
- **Authors / lineage:** Daniel Hepper <daniel@hepper.net>, based on
  Marcel Sondaar's public-domain 8x8 font work, which in turn derives
  from the public-domain IBM VGA 8x8 font.
- **License:** Public domain (the author dedicates the work to the
  public domain; see the repository's README). Alternatively usable
  under the Unlicense where public-domain dedication is not recognized.
- **What was incorporated:** the 8x8 glyph bitmaps for printable ASCII
  32..126 (95 glyphs, eight rows per glyph, one byte per row,
  least-significant-bit = leftmost pixel). The bitmaps were ported into
  native Sovren source as 64-bit packed constants in
  `library/kfont8.sov`; the rasterizer around them is first-party.
- **Upstream upstream-provenance note (from the source file):** the
  font collection is "free to use for any purpose, no attribution
  required" — attribution is given here regardless, as good practice.

Provenance recorded 2026-09-06; verify against the upstream repository
before any redistribution change.

## RFC / NIST test vectors

Every cryptographic constant and expected-output vector in this tree is
transcribed from a published standard and used **only** to validate the
first-party implementation. No reference implementation code is copied.

| Publication | Used for | Consumer |
|---|---|---|
| FIPS 180-4 / RFC 6234 | SHA-1, SHA-256, SHA-384, SHA-512 message schedules, round constants and digest vectors | `library/sha1.sov`, `library/sha256.sov`, `library/sha384.sov`, `library/sha512.sov` |
| RFC 1321 | MD5 round constants and digest vectors | `library/md5.sov` |
| RFC 8439 §2.8 | ChaCha20 block function, Poly1305 and AEAD padding/vector layout | `library/chacha20.sov`, `library/poly1305.sov`, `library/chachapoly.sov` |
| FIPS-197 / NIST SP 800-38A | AES S-box, key schedule and the AES-128/192/256 block vectors | `library/aes.sov` |
| RFC 7748 | X25519 scalar-multiplication and key-agreement vectors | `library/x25519.sov` |
| RFC 8032 | Ed25519 signing/verification vectors (test 1 key pair as the package trust anchor) | `library/ed25519.sov`, `tests/tools/edsign.py` |
| RFC 5246 §5 | TLS 1.2 PRF vector | `library/tls12.sov`, `tests/run.sov` |
| IEEE 802.3 / ITU-T V.42 | CRC-32 (Ethernet) polynomial and check value | `library/crc32.sov` |

The vectors are re-checked on every gate run (`tests/run.sov` and the
`wave5`/`crypto` rows of `tools/fast/master_gate.py`); a mismatch is a
test failure, never a tolerated difference.
