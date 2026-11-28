# Agent 2 post-PR #91 receipts — November 29, 2026

Compiler: `ee1d0a387a99936b4761ae52e795a1a533a8a2ed83ab556b7a5359c3db324e10`.
Baseline: `79178b3abf5ebdf89c8892c4dc25f170534827fb`.

The complete cold sweep attempted all 1,703 entries: 1,548 PASS, 155 FAIL,
no input drift. `complete_sweep=true` records inventory completion;
`pass_all=false` records qualification. Z2/Z3, T1, same-input assembler
parity and E4 remain unmet. The crypto/TLS closeout subset is 367/367.

See [the qualification report](../../../../docs/audits/2026-11-29-post-pr91-qualification.md)
and [the compact machine-readable summary](qualification-summary.json).
The original full [JSON](cold-suite.json) and [log](cold-suite.log) preserve every failure.
History-dependent registry/policy rechecks are separate receipts; they do not
rewrite the initial full-sweep results. Standalone E1 and Z1 receipts confirm
9.238094 ms and the 282-byte ELF. No production compiler bytes were changed.

The readable text log has trailing spaces/tabs removed. The
[original console byte stream](cold-suite.raw.log.gz) is retained verbatim in gzip;
the summary records both raw-stream and archive SHA-256 values.
