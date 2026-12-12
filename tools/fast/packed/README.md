# Compiler executable layout

Installed native compilers contain their complete backends. The kernel loads
and executes each standalone image directly. No `.pack` sidecar, runtime pack
SHA-256 verification, extraction stage, or 100,000-byte compiler cap remains.
Offline SHA-256 release and registry pins identify the entire executable.

`tools/fast/standalone_gate.py` verifies x64 and full-system ARM64 exact
three-generation fixed points, all 39 retained target dispatch paths, direct
startup, bounded output and the existing W^X policy. Full native foreign-target
qualification retains its own explicit execution requirements.

`pack_compiler.py` remains an identity Flat-ELF maintenance transform that
validates load permissions, page aliases, NX, PIE and control-flow notes.
Historical LZMA/BCJ sources and `UPSTREAM.json` are retained for provenance and
legacy unpacking. They do not run at normal compiler startup.
