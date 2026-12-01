# Agent 01 evidence — gate integration and provenance

Owner: Agent 1 (integration lead, branch `agent/01-gate-integrator`).

This directory carries the raw receipts for the integration closeout: the
master gate bound to a clean commit, the complete cold sweep, the exact-commit
CI run, and the provenance (commit, `dirty=false` status, exact command, tool
versions, input/output hashes, native vs emulated scope).

## Baseline (base commit 0927bb69, before integration merges)

- Command: `PYTHONDONTWRITEBYTECODE=1 taskset -c 0-7 python3 -B tools/fast/master_gate.py --json /root/a1-evidence/master-0927bb6.json`
- Result: **52 PASS / 5 FAIL / 0 UNVERIFIED** over 57 rows.
- Failures: `p16-seccomp` (missing `SOVREN_ARM64_KERNEL` in that shell),
  `language-fleet` (2/39 qualified lanes), and the timing rows `E1`, `E4`, `T1`.
  The shared 8-vCPU WSL2 host was concurrently executing nine peer agent
  workloads, so the timing rows are not a quiet-runner measurement. The
  documented code-level baseline is 55 PASS / 2 FAIL (`language-fleet`, `E4`).
- Raw rows and every child command are in `master-gate-0927bb6.json`; the
  console log is `master-gate-0927bb6.log`; tool versions and hashes are in
  `provenance-0927bb6.json`.

Final receipts are added on the integrated commit after every agent PR is
merged.
