# Physical source and compiler contract checks

The physical source ceiling is 33,554,432 bytes per regular source file. The
native Linux x86-64 and AArch64 readers now check the opened file's size before
mapping the physical root or an include/module. At 33,554,433 bytes the compiler
returns its source-size error and produces no image. In the x86-64 resolver,
only a failed file read can fall back to the installed source directory; a
local oversized include fails without trying that fallback. Reopens for
canonical source emission also enforce the same physical-file check.

The limit does not apply to combined expanded input. The x86-64 tests compile a
34 MiB aggregate from two separately admissible includes. AArch64 allocates a
separate input buffer for near-ceiling roots to accommodate the file, sentinel
and runtime tail without extending the neighboring arena region. It retains its
previous expanded-source staging capacity. The exact-ceiling root timed out in
the 15-second AArch64 guest check; the exact-ceiling and aggregate include cases
hit the existing expanded-source limit. These cases remain failing or
unverified.

The test commands accept explicit compiler paths to prevent an installed seed
from being mistaken for a new candidate:

~~~sh
python3 -B tools/verification/hostile_inputs.py --compiler /path/to/x86-backend \
    --artifacts /tmp/hostile-x64 --output /tmp/hostile-x64.json
python3 -B tools/verification/hostile_arm64.py --kernel /path/to/arm64-kernel \
    --compiler /path/to/arm64-backend --evidence /tmp/hostile-arm64
~~~

The x86-64 suite has a seeded expression-tree oracle. The Python reference
implements checked-range arithmetic and C-style signed division and remainder
without invoking a Sovren compiler to compute the expected values. It compares
raw stdout and process outcomes for all 96 generated cases. The accompanying
checks cover malformed source bytes, missing and cyclic imports, a 256-file
include chain, physical byte boundaries, and startup allocation failure.
The output records generator production/branch occurrence counts. It does not
measure native compiler branch coverage.

The separate contract inventory records 498 library paths, explicit workstream
owners and six classes of obligations. It binds source bytes and bounded
historical receipts to each applicable path. The two emitted compiler sources
are indexed by their declared sections and twenty-two correctness obligations;
each registered backend retains a separate ABI/runtime obligation. Matching
historical smoke or public-surface observations do not establish module
semantics. Parsing and other bounded results do not discharge unmeasured
aliasing, failure cleanup, concurrent publication or target-specific conditions.


## ARM64 expansion storage

The maintained ARM64 emitter now reserves payload, newline and module-marker
space before each write to a separate anonymous expansion mapping. Checked
geometric mremap growth handles aggregates larger than one physical input.
Canonical module reordering uses another mapping, sized for the worst case
growth from one-digit to two-digit module ranks, and transfers its ownership
only after successful allocation. Allocation failure propagates to the main
diagnostic path before parsing. The physical input cap remains 32 MiB.

Quote-aware runtime and hardware scans skip comment tails using the existing
bounded line scanner. The DCE lexer uses that scanner only after recognizing
a comment. Strings, physical spans and ordinary code retain their original
handling. The six ARM64 guest frontier cases, including exact-limit root,
exact-limit include, oversize rejection and aggregate expansion, pass under
the original 15-second child deadline. This is guest execution evidence;
native enforcement and per-module hostile-input obligations remain separate.
