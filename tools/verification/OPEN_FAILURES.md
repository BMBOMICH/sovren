# Historical baseline defects exposed by the release gates

These describe the initial baseline, not the current integrated artifacts.
Current failures are recorded by fresh exact-input full-sweep evidence and
FINAL_VERIFICATION_MATRIX.md. No item in this historical list grants a waiver.
A prior observation must not be presented as a fresh result.

* fuzz/rejection-5: source "main:\n    print (((1\n" compiles and prints 1.
  The parser must diagnose the missing closing parentheses.
* The retained 233-case corpus includes native exceptions, repeat, function
  pointers, immutable semantics, compound forms, and stop/forever behavior
  not covered by the smaller retained native corpus. Every unsupported case
  remains fatal under the canonical policy. Retired flags and removed sugar
  are separately documented negative tests.
* Any later failure is retained in the complete sweep JSON, including compiler
  hashes, command, status, bounded output and available per-case payload.
