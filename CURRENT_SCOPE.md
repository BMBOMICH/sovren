# Current Verified Scope

Updated 2026-11-28.

## Claims supported by this checkout

The only observed language corpus scope recorded here is the executable
`compilers/linux/compiler` on a Linux x86-64 host. Fourteen reference cases in
`tests/conformance/corpus` match their maintained expected output. The two
remaining cases are excluded because their output differs reproducibly. The
scoped gate records these results, source hashes, the compiler hash, and pinned
timing evidence in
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
`f16`/`f32` lowering, warning spans, or ARM64 behavior. No backend other than
the Linux x86-64 compiler artifact has source-bound language evidence here.
In particular, ARM64 and the non-Linux backends remain unverified.

The full backend integrity check currently reports stale entrypoint paths,
and `tests/conformance/language_conformance.py` cannot start because it
expects a removed `backends/registry.json`. The requested
`tools/fast/fast_verify.py` is also absent from this checkout. These gates
must be restored and pass before the claims can be widened.
