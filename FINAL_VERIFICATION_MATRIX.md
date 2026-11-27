# Final verification matrix

Final closeout: 2026-11-27. Release qualification: **UNVERIFIED**.

| Final closeout check | Result | Scope |
| --- | --- | --- |
| x86-64 bootstrap | PASS | Three exact generations, repeat seed determinism, launcher |
| Native Windows package and PE hello | See matching native-windows.json | Archive, PowerShell install, aliases, compiler.exe build and hello execution |
| Complete full_sweep.py | NOT RERUN | Earlier evidence does not requalify final fixes |
| QEMU ARM64 suites | NOT RERUN | No new ARM hardware certification |

Evidence: `tools/fast/evidence/closeout-fast.json` and
`tools/fast/evidence/native-windows.json`. The full list of suites not rerun
is recorded in `VERIFICATION.md`. Native fleet workflow configuration is
CI-ready only; unavailable external hardware remains unverified.
