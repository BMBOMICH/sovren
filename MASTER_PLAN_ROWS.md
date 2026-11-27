# Master-plan row evidence — 2026-11-28

Each row starts with its existing gate. PASS means the gate's stated scope,
never an inferred execution or hardware result. Every new capability report
records explicit booleans, commands, input hashes, lane and run ID.

| Row | Status | Fresh evidence and exact scope |
| --- | --- | --- |
| R16 | VERIFIED (matrix) | `tools/fast/evidence/rows-2026-11-28/r16-existing-gate-{1,2,3}.json`: existing validator 15/15 each. `r16-matrix-{1,2,3}.json`: all ten IDs have measured Emit/Load/Execute/Native Verified cells. All emit, nine load in Node, no hello executes successfully, no native certification. |

The R16 matrix deliberately retains execution failures. The current full
frontend introduces Linux startup policy calls that the retained virtual host
does not support. A complete matrix is not universal Wasm execution parity.
No compiler/runtime change was needed for the already-passing validator gate.

The public repository was connected by a merge preserving both original
histories. GitHub authentication is active. CI uses pinned actions; the seven
existing VM actions were permitted at their exact pinned revisions only.
