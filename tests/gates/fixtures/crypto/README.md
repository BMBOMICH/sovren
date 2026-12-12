# Crypto vector sources

These unmodified JSON source fixtures come from C2SP/Wycheproof commit
`e0df04e0c033f2d25c5051dd06230336c7822358`, directory `testvectors_v1`. Wycheproof is Apache-2.0 licensed.
They are test inputs, not persisted build or result caches.

The gate reports supported algorithm profiles and rejected inputs separately.
It does not claim coverage of unsupported nonce or tag lengths.

Upstream dudect header: oreparaz/dudect commit `dc269651fb2567e46755cfb2a13d3875592968b5`,
`src/dudect.h`, SHA-256 `3fb3b2bd7f9e17ae34b7c92518c1311c67342c56facc80da925d85f121b649da`.
The adjacent dudect.LICENSE is the original license. These are source fixtures.

P256 JSON SHA-256: `96b1007d5fc3ae7338bd7cb242401f03a919adde95be60864619f0a64e2c3575`.

The selected x509-limbo source corpus is pinned to commit
`b12423782a88abead01141fa6582254e3eb49e74`. `x509_limbo.json` contains all 56
name-constraint and policy-control cases and eight path-length cases that do
not request an application-specific maximum chain depth (64 total). Every
selected case is executed with its upstream expected result, peer identity,
trust certificates, intermediate bag and validation time. The source corpus
SHA-256, selection rule and original descriptions accompany the fixtures;
`X509_LIMBO_LICENSE` is the upstream Apache-2.0 license. This is checked-in
test input, never a persisted network or test-result cache.
