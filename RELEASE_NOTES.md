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

## December 3, 2026 — completion pass

Recorded clean-commit master: **56 PASS / 1 FAIL / 0 UNVERIFIED** in **201.06 s**
at `cdb59c5a020e7b6e3e88e66eb44f940c14385924` with `dirty=[]`, repeated at
`7df0d83` (documentation/evidence-only delta) with the same 56/1 in 197.6 s.

The only failure is **E4**: 30.478 / 31.030 ms against the absolute 30 ms 8 MiB
x32 copy ceiling, with all **540,818** page-boundary and forward-overlap cases
passing; standalone passes exist at 29.878/29.886 ms. Core sizes are
**87,426 B Linux x64**, **99,216 B Linux ARM64** and **76,288 B Windows PE**;
conformance is **233/233 on both ISAs**; the retained corpus is **82/82**; the
fleet inventory is **39/39 dispatches over 41 packs**; **T1 = 34.048 MB/s** and
**E1 = 4.189 ms**. Twenty fast optimizer-marker checks remain red and the
complete cold sweep was not run, so `complete_sweep`/`pass_all` are false. A
1 KiB-block copy-kernel variant improved the 64 MiB x1 lane to 8.954 ms but not
the failing 8 MiB lane and was reverted. No tag, release, signing, attestation
or publication was performed; PR #100 remains a draft.

