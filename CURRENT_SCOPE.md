# Current Verified Scope

Updated 2026-11-28.

## Claims supported by this checkout

The only observed language corpus scope recorded here is the executable
`compilers/linux/compiler` on a Linux x86-64 host. Fourteen reference cases in
`tests/conformance/corpus` match their maintained expected output. The two
remaining cases are excluded because their output differs reproducibly. The
scoped gate also runs a prebuilt ARM64 hello fixture under QEMU; that is an
execution smoke only and does not test a compiler. The gate records results,
source hashes, compiler hashes, host details, and pinned timing evidence in
[`tools/fast/evidence/L1-2026-11-28.json`](tools/fast/evidence/L1-2026-11-28.json).

The excluded cases are `c08_text.sov` (text output) and `c15_float.sov`
(floating-point output); neither is claimed as verified behavior.

This is artifact-only evidence. The executable and `compilers/linux/compiler.sov`
do not match the compiler registry hashes in this checkout, so the observed
behavior is not bound to the checked-in compiler source. No release or
source-integrity claim follows from that run.

## Explicitly unverified

No P5 language feature is certified by this evidence. The reference corpus
does not establish generics, traits, async state machines, borrow checking,
debug information, LSP operations, formatter or test-runner behavior, native
`f16`/`f32` lowering, or warning spans. The Linux ARM64 compiler executable is
absent, its source directory carries a build-failure marker, and the current
Linux x86-64 artifact does not build it successfully. QEMU can run the checked
in ARM64 hello binary, but that binary is prebuilt and not bound to compiler
source. ARM64 P5 features and all non-Linux backend language features therefore
remain unverified.

The full backend integrity check currently reports stale entrypoint paths,
and `tests/conformance/language_conformance.py` cannot start because it
expects a removed `backends/registry.json`. `tools/fast/fast_verify.py` now
runs the scoped gate available in this checkout; it does not replace the
missing broader verifier or widen these claims.
