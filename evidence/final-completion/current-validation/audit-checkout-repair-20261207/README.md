# December 7 audit checkout correction

The security audit failed on CI run 47854721297 at 97b0db9 because two JSON
receipts were pinned using CRLF working-tree bytes while Git stored LF blobs.
The receipt content already committed in Git is unchanged. The complete
3,340-input inventory was compared to Git blobs: these were the only two byte
differences. Both local files now match their committed bytes, and the audit
manifest is regenerated. The maintained generator now refuses checkout bytes
that differ from Git's clean-filtered bytes. An actual CRLF negative control
was rejected; the repaired inventory passed from an independently materialized
HEAD checkout plus the two audit edits. The archived receipt identifies that
scope and the base commit; it is not a final-commit full-audit claim.

No compiler, runtime, driver, benchmark, threshold or workflow was changed.
The audit verifier still checks raw file SHA-256 without newline normalization.
The earlier portable six-section audit remains a separate receipt. A current
nonperformance 32-check receipt has all 132 input identities unchanged; older
promoted receipts retain 131 matching identities and the documented aggregate
verifier-source change from a34e05e.

The hosted scaling receipt is retained as a failure: the runner exposes four
vCPUs (two cores with two threads each). At eight workers, CPU speedup is
3.204327x versus the simultaneous C reference's 3.252502x; blocking speedup is
7.789536x. Correctness passes, the CPU performance predicate fails, and no
threshold or outcome is altered. The eight-physical-core lane remains opt-in.

Release acceptance remains open: domain 57/64; packaged startup 3.310126 ms;
self-build 39.477520 ms versus assembler 2.948224 ms; throughput 49.3695 MB/s;
four-worker compilation 1.907296x; retained sources 80/87 with seven missing
canonical historical workloads. No final local master/sweep, merge or Desktop
sync is authorized by these results.
