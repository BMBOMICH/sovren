# Independent audit and repository cleanup — November 28, 2026

This is an ordinary commit and pull request. No Git tag or GitHub Release was created.
Baseline: `ffc4c8341910ebeeb134d4893b1e1761e04f4c9a`. The requested R4 #85, R5 #86, S3 #75, R1 #87 and R11 #88
were already merged before the audit; open conflicting PR #1 was left untouched.

The [full report](docs/audits/2026-11-28-independent-master-plan.md) replaces historical success claims with current
measurements. The strict master gate, 233-case canonical corpus on x64 and QEMU
ARM, 367-check crypto/TLS suite and eight tooling sections pass their stated
scope. Array reduction, tiny ELF, compiler sizes, copy speed, translation,
full sweep and native-hardware qualification remain unfinished.

Scratch files `a` and `b` were removed. Internal agent/audit notes moved to
`docs/archive/`; reference documents moved to `docs/`. Modules, registry and
lockfile now live together in `library/`. Installer, archive, verification and
workflow consumers use those paths. Essential CLI/build entrypoints remain.

The Windows ARM64 emission driver now has the correct executable Git mode;
its bytes are unchanged. The tooling gate now checks successful byte-identical
`-j1`/`-j2` builds instead of expecting the implemented parallel option to fail.
One malformed historical JSON terminator was repaired without changing numbers.

`tools/final_manifest.py` provides exact-byte hash/size and tracked-inventory
checks. Earlier manifest mismatches and failed legacy probes remain in the
audit evidence. Historical release notes are preserved in
[the archive](docs/archive/RELEASE_NOTES_PRE_INDEPENDENT_AUDIT.md).
