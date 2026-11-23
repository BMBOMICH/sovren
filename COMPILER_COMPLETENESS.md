# Compiler language completeness

The 40 retained compilers now implement the existing documented Sovren language. All 40 pass 233 language, semantic, option and refusal checks (9,320 total), reproducible driver builds and self-compilation with four byte-identical compiler images per target.

All ten WebAssembly variants use the complete frontend and a maintained first-party static backend. Programs contain generated WebAssembly instructions; they do not interpret guest machine instructions. Browser, text, edge, Emscripten and Component Model variants remain available.

The repairs include AArch64 exception frames, memory-write widths, absolute value, byte swap, typed text output and exit lowering; MenuetOS literal classification; and full WebAssembly lowering, runtime services and self-hosting. The x86 validation interpreter also handles double-width unsigned division and LOOP instructions correctly.

“Full language” refers to Sovren's existing syntax and semantics in LANGUAGE_CONTRACT.md. It does not add features from other languages. OS-specific libraries and privileged operations still require their platform interfaces. Some OS/device execution uses emulation or modeled services. The recorded boundaries are in TARGETS.md.

Evidence: work/language/ledger.json. Verify installed files and saved execution evidence with `python3 tools/language_gate.py`. Re-run source fixtures using `tools/qualification/language/run_cases.py`.

No compilation/result cache was introduced. Translation speed and SA parity remain unfinished and paused pending instructions.
