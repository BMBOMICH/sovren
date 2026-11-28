# Compiler packaging

The shipped Linux x86-64 compiler is now the complete uncompressed static ELF
PIE. `pack_compiler.py` validates load permissions, page aliases, the NX stack,
and the control-flow property note, then copies the raw self-hosted bytes
unchanged. The kernel maps those segments directly; startup performs no LZMA
decoding, address filtering, anonymous executable mapping, or segment copying.
This deliberately trades the former decimal 100 KB size goal for startup time.
Receipts retain both the actual size and `compiler_100kb_goal_met`; a larger
flat compiler never counts as meeting that size goal.

Fixed-point verification checks shipped == gen1 == gen2 == gen3. The old
LZMA/BCJ loader and public-domain 7-Zip 24.09 sources remain here for provenance
and maintenance decoding of historical artifacts, and are not linked into the
shipped flat ELF. `UPSTREAM.json` retains original and normalized source hashes.
