# Security policy

Sovren is an early public alpha (`v0.1.0`). This document describes the
security boundary of the current tree and how to report a problem. It is not
an audit report or a production-security certification.

## Supported versions

Security fixes are applied to the current `main` development tree and to the
latest `v0.1.x` alpha release. Older snapshots and historical cross-target
material are not supported.

## Reporting a vulnerability

Please report suspected vulnerabilities privately. Use the repository's
private security-advisory / private-contact channel rather than a public
issue. Include:

- the Sovren commit or release;
- the host architecture and operating system;
- a minimal reproducer source file and the exact command used;
- whether the report concerns the compiler, generated code, a library, or
  packaging;
- any crash output, but never passwords, private keys, signing keys, or
  unrelated personal information.

Do not include exploit details in a public issue until a fix and disclosure
plan are agreed. The maintainer will acknowledge a report, investigate it,
and coordinate a fix and disclosure timeline.

## Security boundary

Sovren aims to reduce common native-code failure modes:

- **W^X and PIE:** generated Linux binaries are `ET_DYN` static PIE images
  with non-writable executable segments and a non-executable GNU stack.
- **Checked operations:** integer arithmetic, bounds, null checks, and
  invalid control flow trap instead of silently continuing. `unsafe` blocks
  deliberately opt out and must be reviewed by the program author.
- **Memory hygiene:** reclaimed bump/class allocations are wiped before
  reuse. Runtime secrets can be locked with `mlock` and the process can set
  `PR_SET_DUMPABLE=0` to reduce core-dump exposure.
- **Capability policy:** `CAP_FS`, `CAP_NET`, `CAP_ENV`, and `CAP_PROC`
  checks guard the wrapped system interfaces. `cap_deny` makes the affected
  calls fail closed.
- **Fail-closed linking:** unresolved runtime helpers and unresolved C FFI
  libraries/symbols do not silently become zero stubs.
- **Local package integrity:** the installers check the packaged binaries and
  library sources against SHA-256 pins from the checkout. Normal compilation
  reads `.sov` inputs directly and does not contact a dependency service.

The current Linux x86-64 and emulated ARM64 validation scopes are recorded in
[THREAT_MODEL.md](THREAT_MODEL.md). The separate Windows x64 package smoke test
does not extend those security claims to Windows or to other retained targets.

## Secret-value flow

Declaring a local with `secret` enables a conservative whole-program flow
analysis in the Linux x86-64 and ARM64 compiler cores. It propagates taint
through assignments, aliases, user-task parameters and returns, recursive
calls, and deferred operations. The compiler rejects secret-derived output,
secret-dependent branches and short-circuit expressions, array indices,
top-level returns, and publication through globals, raw stores, syscalls, or
unverified callees. Secret frames are registered for cleanup and wiped on
their handled exits; fatal-signal cleanup is covered separately by the P1
gate.

This is a conservative source-level check, not a formal proof of arbitrary
machine code. `unsafe` code, external native functions, handwritten assembly,
and unsupported target backends remain outside its guarantee. The ARM64 flow
gate currently runs under QEMU on the available host.

## Cryptography and TLS

The built-in cryptographic primitives, X.509/PKIX validation, and TLS 1.3
record/handshake support have **not undergone an independent third-party
audit**. They are included so applications can evaluate an integrated native
stack, not because they are approved for production secrets.

Do not use this alpha to protect long-lived private keys, production TLS
traffic, regulated data, or safety-critical systems. If your application
needs production cryptography, use a separately audited implementation and
treat Sovren's crypto surface as experimental until an audit is published.

Test vectors from RFC/NIST publications are used only for validation and are
attributed in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

## Non-goals

This policy does not promise:

- resistance to a compromised host, kernel, debugger, or physical attacker;
- safety of arbitrary `unsafe` code;
- correctness of historical or modeled platform backends;
- production readiness, formal verification, or a bug bounty.

## License

Sovren is source-visible proprietary software under [`LICENSE`](../LICENSE).
This security policy does not change the license.
