# Current project scope

30 native machine-code compilers and all 10 WebAssembly variants are retained. Outdated/ancient targets, firmware, standalone IR products and non-WebAssembly transpilers remain removed. Internal compiler structures and machine-code helper sources are required parts of compilation.

The language repair stage is complete within the accepted execution boundaries: 40/40 reproducible drivers, 233/233 checks per target, and four-image self fixed points for all 40 targets. See COMPILER_COMPLETENESS.md, TARGETS.md and work/language/ledger.json.

Compiler host support and emitted program targets are distinct: all registered cross drivers run on Linux x86-64, both Windows variants also have native Windows drivers, and self images run through the interfaces recorded in TARGETS.md. Apple device installation/signing and actual foreign OS certification are outside this accepted repair scope.

No compiler/result cache was added. SA translation speed parity is unfinished. Speed work remains paused until the user gives instructions.
