# Complete release verification

Run sh tools/verification/verify.sh. The coordinator performs each step
sequentially under flock -w 300 /tmp/sovren_wsl.lock bash -lc, sets the
1 GiB virtual-memory cap and disables core files, and wraps each test in
timeout -k 2s 15s. It deletes each test's temporary subtree after execution.
The coordinator itself does not compile or execute a test outside that wrapper.

There is no quick mode. Use --list and --only exact,check,ids for a targeted
iteration; such evidence is marked incomplete and cannot qualify a release.
A complete run always executes every inventory entry. A missing output,
unknown status, timeout, stale identity, FAIL, or UNVERIFIED never passes.
Historical known defects are fatal in the release checks.

The retained full_language_cases.json contains exactly 233 unique source
cases. It is not silently replaced by the smaller native.py corpus. Canonical
policy changes the expectation only for retired CLI modes and removed syntax;
source bytes are never rewritten. Reports distinguish accepted programs,
expected rejections and checked runtime traps. --policy historical preserves
the earlier oracle and exposes its conflict with the zero-sugar contract.

The historical direct library population has grown from 240 to 243 entries:
225 standard import modules and 18 explicitly named non-stdlib facades in
the starting checkout. Every current entry is checked. Transitive source
files are separately Git-commit and SHA-256 pinned in sovren-libraries.
Facade classification is not import qualification or execution certification.

The 82-workload inventory is compiled completely; only entries with an
existing independent output hash claim execution correctness. Other entries
are explicitly compile/container checks. Goose checks use exact named
independent C twins on x86 and QEMU ARM64. QEMU never counts as native hardware.

The sanitizer gate instruments the retained C expression helper with
UBSan, bounds and object-size sanitizers. It does not claim to instrument
self-hosted compiler machine code. ASan's shadow reservation does not fit
the required virtual-address-space cap and is not claimed.

render.py requires the complete result file and matching current input
identities. It generates all final matrices and raw-byte SHA-256 hashes,
and replaces only marked generated sections in the grammar, README,
threat model and historical verification ledger. --allow-partial exists
for preparing explicitly incomplete drafts, never a release promotion.

Result JSON is an audit deliverable. No test ever reads an earlier result
to skip work or recover a compiled artifact.
