# Sovren language contract — 58.1

The retained compilers implement the current Sovren language: machine-word integers; functions, recursion and function pointers; structured control flow; short-circuit evaluation; left-to-right effects; text and typed values; argument access; collections; structs; pointer/memory operations; globals; imports and libraries; platform services; floating-point operations through the existing f64 library; and each target's calling convention. Additional checks cover exceptions, immutable assignment refusals, syntax modes, raw memory widths, bit operations, compound assignment and arithmetic checks.

The reference semantics remain the native Linux x86-64 compiler and runtime.sov. Floating-point literals are not part of the current frontend syntax; f64 library operations are supported. Platform services are qualified within the recorded host interfaces, not as a guarantee that every target-specific library operates on every OS.

## Corpus and evidence

`tests/conformance/full_language_cases.json` contains 233 distinct fixtures: 134 language/option/refusal cases, including the c01..c16 feature corpus, plus 99 core-language suite cases. The allocation-size fixture checks both allocations' usable final bytes rather than assuming the same allocator address spacing on every OS.

Every registered target passes every fixture. Each produces four identical compiler images through applicable native, emulated or modeled self-compilation. Native macOS and SovrenOS fixed points are additionally tied to the current images by byte identity with their previously executed native generations.

`compilers/registry.json` is the current inventory. `compilers/capabilities.json` maps contract features to corpus cases. `work/language/ledger.json` binds evidence to compiler binaries, implementation sources, fixtures and maintenance sources. `python3 tools/language_gate.py` fails if these identities or proofs disagree. This command verifies saved evidence; it does not benchmark or rerun compilers.

No translation/result caching is allowed. SA speed parity is a separate task and is not certified by language completeness.

## History

58.0: original c01..c16 contract. 58.1 (2026-11-12): unified 233-case qualification, complete retained WebAssembly frontend/backend, maintained ARM language fixes, and recorded self fixed points for all 40 compilers.

## 58.2 (2026-11-16) — automatic resources

The promoted Linux x86-64 core adds four language/runtime guarantees:

* `defer <stmt>` — LIFO execution before every `return`, at normal block
  exit, at the end of a loop iteration, and on `leave`;
* `scoped` — an indented block whose bump-allocator cursor is restored on
  every exit path;
* `keep(x)` and `arena_alloc(n)` — explicit escape hatches;
* every non-runtime task automatically saves and restores the cursor, and a
  returned or stored pointer raises its owning mark.

This is reclamation by scope, not tracing collection: there is no GC, no
collector thread, no object header, and no per-object free.  Diagnostics 49
and 50 cover invalid `defer` bodies and `scoped` without the runtime.

The 58.1 “every registered target” sentence describes the previous
multi-pass fleet.  For 58.2, the authoritative gate record is
`STATE.md` (which now also holds the merged speed and SA-parity history): the
Linux core closes `gen1 == gen2 == gen3`,
the 82-workload corpus is 82/82 with zero `bad`, and eleven x86-64 OS
containers pass `cross_gate.py`.  ARM64, RISC-V, i386/x32, and WebAssembly
remain on their previous 58.1 compilers until their own emitter and gate
land; they are not relabeled as 58.2.

## 58.3 (2026-11-20) — canonical grammar, no sugar

The surface language is now the same text the parser consumes: there is no
desugaring pass and no shorthand spelling.

* `->` one-line bodies, `;;` statement separators and `use:` blocks are
  **removed and rejected** with a positioned diagnostic (kind 1/2/3 of the
  sugar diagnostic). The earlier `emit:`/`emit4:`/`emit8:` byte-run
  directives, `<value>:` name groups and `name = expr` assignment were already
  absent from the retained front end and are documented as removed.
* Every `.sov` file in the tree (`tools/`, `compilers/`, `library/`,
  `tests/`, root) was migrated to the canonical form before the parser was
  changed, then the shipped compilers were rebuilt and re-verified.
* Both shipped cores rebuild themselves byte-for-byte from the canonical
  sources: x86-64 `c122ecf8…` and ARM64 `bd7aa11b…` (`gen1 == gen2`).
* `tests/conformance/native.py` carries the regression: `sugar-arrow-rejected`
  and `sugar-semisemi-rejected` must fail with the positioned message, while
  `sugar-in-string-ok` proves string literals are untouched.
* The zero-sugar rule is permanent: new syntax must be explicit at the point
  of use; no future form may expand into a different program text.

## Explicit fused binary64 multiply-add (2026-11-26, Linux x86-64)

`use f64` exports `f64_fma(a, b, c)`. Arguments/results are raw binary64 bit
patterns, as for `f64_add`; it rounds the exact product-plus-sum once, using
round-to-nearest-even. Ordinary multiply followed by add retains two rounding
steps. No expression is implicitly contracted into FMA. NaN payload/sign and
floating-point exception flags are outside this library result contract.

The x86-64 library checks CPUID XSAVE/OSXSAVE/AVX/FMA and XCR0 XMM/YMM state
before selecting `vfmadd213sd`. Other CPUs use exact integer-limb arithmetic,
including gradual underflow, overflow rescue, cancellation and signed zeros.
The fallback acquires size-class scratch and releases it before returning.
The internal `hw_fma` primitive requires a successful `hw_fma_have` check;
portable callers use the library task. ARM64 port/qualification is pending
the scheduled ISA sync; this entry does not certify it.

`tools/fast/fma.py` checks 2,402 triples per hardware/forced-software lane
against libm, with 2,241 finite reference results also checked against exact
Python rational arithmetic. It checks explicit versus separate rounding,
argument order and nested repeated calls. The forced lane is a private test
compiler built from a source constant; it adds no public compiler option.
