# Reproducible security audit bundle

This is the P7 security engineering review and verification bundle for the
Sovren master plan on 2026-11-28. It is not an independent third-party audit or
a blanket security certification. Start with [SCOPE.md](SCOPE.md), then follow
[REPRODUCE.md](REPRODUCE.md). [corpus/index.json](corpus/index.json) enumerates
snapshot fixtures and generated corpora. [manifest.json](manifest.json) pins
the verification sources, corpus, compilers, libraries and historical receipts.

P1 (#4), P2 (#20), and Action SHA pinning (#21) were already merged before this
work and are included by reference. The assigned follow-ups merged as P3 #34,
P4 #41, P5 #49 and P6 #56. Their dated receipts live under tools/fast/evidence.
The P7 receipt records fresh results from the current checkout; historical
results are never silently promoted to qualification of changed bytes.

The bundle includes reproducible positive and negative controls for frames,
canary entropy, CET and BTI notes, ELF/PE/Mach-O protection structure, Windows
CFG and entropy, secret erasure, and bounded crypto timing screens. Hardware
CFI, native kernel behavior, and Apple loader execution require their own
successful native run. CI queued over sixty seconds is recorded as unqualified
and was admin-merged under the user's explicit policy.

Security review questions, untested trust boundaries, and required future
qualification are tracked in [SCOPE.md](SCOPE.md). Maintain the manifest when
audited inputs change; a stale manifest fails verification by design.
