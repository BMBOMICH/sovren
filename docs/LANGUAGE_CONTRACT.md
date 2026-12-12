# Sovren language contract

[SYNTAX.md](SYNTAX.md) is the normative surface grammar. The maintained
native Linux x86-64 compiler and its runtime are the reference implementation
for the language described there. A target's grammar, operating system and
ABI support are recorded separately in [CURRENT_SCOPE.md](../CURRENT_SCOPE.md)
and [compilers/registry.json](../compilers/registry.json).

Sovren implements checked machine-word operations, structured control flow,
left-to-right evaluation, native tasks, typed values and explicit resource
management. Current native parsers accept decimal floating point literals;
the f64 library remains available for operations on binary64 bit patterns.
The literal grammar and executable examples are in
[SYNTAX.md](SYNTAX.md#scalars-and-parameters). Floating point type or hardware
support on one target does not establish the same support elsewhere.

Blocks use indentation and one statement per line. Removed shorthand forms
produce diagnostics. Constructs such as `match`, `scoped`, `defer`, typed
exceptions, generic bodies and async tasks have explicit parser forms. Each
feature's availability, bounds and lifetime rules are stated under its
section in [SYNTAX.md](SYNTAX.md) and [RUNTIME_MODEL.md](RUNTIME_MODEL.md).

## Checks and evidence

- `tests/conformance/full_language_cases.json` defines the 233-case retained
  corpus. It is a distinct population from the 58-case native core corpus.
- `tools/language_gate.py` checks the reference evidence it names. Checking a
  saved receipt does not rerun a target or qualify a different executable.
- `tools/verification/docs_examples.py` inventories the current executable
  examples and checks each declared target against the explicit output or
  diagnostic in `docs/syntax_examples.json`. Record emitted images, execution,
  and native hardware as separate evidence.
- Platform services and FFI are qualified only within the recorded ABI and
  runtime boundaries. There is no translation or result cache in the
  reference compilation. Timing and self-hosting have separate gates.

The [58.x contract and November 26 FMA receipt notes](archive/LANGUAGE_CONTRACT_58_HISTORY.md)
are preserved as historical records. The 58.1 description of 40 compilers,
the old lack of literals, the 58.2 scope and the 58.3 compiler hashes apply to
those revisions. They do not qualify the current population. The current
explicit fused result contract remains round-to-nearest-even with one rounding;
the compiler does not implicitly fuse multiplication and addition. See
[NARROW_FLOATS.md](NARROW_FLOATS.md) and the platform scopes linked above.
