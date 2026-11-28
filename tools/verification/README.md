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
policy changes retired CLI modes and removed syntax into rejection cases.
Explicit per-fixture canonical oracles reconcile the historical numeric
text-cast and uncaught-exception expectations with the documented pointer
cast and private exception contracts; both historical and canonical results
are reported. The corpus records explicit source migrations, including lexical unsafe blocks
on raw-ABI fixtures and identifier-only updates for reserved constructors. It
retains prior hashes and the exact original output/exit oracles. No compiler or
runtime source rewriting is used. Reports distinguish accepted programs,
expected rejections and checked runtime traps. --policy historical preserves
the earlier oracle and exposes its conflict with the zero-sugar contract.

The historical minimum is 240 direct library entries. The coordinator derives
the entire current root-module and nonportable-facade population from the tree;
new modules are required automatically and are never silently sampled. Every current entry is checked. Transitive source
files are separately Git-commit and SHA-256 pinned in sovren-libraries.
Facade classification is not import qualification or execution certification.

The historical 82-workload inventory and every currently retained addition are compiled completely; only entries with an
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

TLS/PKIX runs as separate parser/capability and individual certificate fixtures
on each ISA. Timing samples also have separate bounded processes. The Welch
screen reads only samples generated earlier in the same invocation; missing
samples fail. That temporary aggregation is audit analysis within one sweep,
not a persisted result cache, and it does not prove constant-time behavior.

On Windows, run python -B tools/verification/native_windows.py --output FILE.
It imposes a 1 GiB inherited process-memory job limit and 15-second child
deadlines, installs a standalone ZIP into a fresh temporary directory, checks
both aliases and natively compiles/runs PE hello. Pass its fresh output to
render.py --windows-evidence FILE to include this narrowly scoped native result.

The many-functions fixture retains 512 tasks and its 512 output oracle, with
identifier-only renaming from fN to corpus_fn_N because f32/f64 are reserved
primitive constructors. Its prior source hash is retained in the corpus.
This is an explicit fixture migration, not a runtime source rewrite.


The added native-semantics gate executes the same inventory-defined fixtures on both ISAs.
It covers primitive precedence and shifts, immutable bindings, forward text
results, pointer calls, invalid low-page text traps, recursive/nested exception
unwinding, deferred effects, catch scope, and canonical syntax refusals. This
extends the retained corpus and does not replace any of its 233 entries.

## Public body and provider scope

The complete module qualification population includes explicit provider
classifications from `library_classification.py`. Shared compiler includes,
privileged kernel test helpers, and generated SovrenOS ABI bindings are not
claimed as runnable host standard-library APIs. Their required provider markers
are checked against their complete import closure. Their import smoke result is
recorded separately.

`library_surface.py` additionally takes the address of every public task in every
host library's closure and reads its ISA landing pad in a fresh process. This
forces bodies and fixups to materialize, including code that an unused import
would discard. It establishes emitted-body coverage, not general API runtime
correctness. `library_regressions.py` and the dedicated security, crypto and
collection gates execute concrete APIs with independent expected results.

The immutable assembler under `sovren-assembler/` is the byte-locked baseline
supplied with this workspace, retained for independent translation-speed checks.


Domain acceptance reads only temporary measurements produced earlier in the
same coordinator invocation. It requires every named regex/LZ4/HTTP/TLS/thread
row, at least three paired fresh samples, independent oracle success and the
original parity ceilings. Historical owner reports cannot qualify a domain.
The authored portion of SYNTAX.md is hashed as an input; only its renderer-owned
evidence block is excluded to avoid circular evidence dependencies.

Every Python gate runs through bounded_python.py. The 15-second watchdog's
SIGTERM unwinds Python finally blocks, including gates that temporarily create
raw ABI fixture modules outside TMPDIR. This does not extend any deadline.

The native Windows identity covers every ZIP member, including LICENSE and the
generated package documents. The independent Windows evidence file retains the
tested archive digest. That digest is not inserted into an archive member,
which would create a circular self-hash. After final rendering, run the Windows
probe, render its results, then repeat the probe and require render --check;
the stable documents and the exact final ZIP are then covered by the same pins.

New constant-address and parallel-AES fixtures declare their raw ABI scopes.
The memory encoder still checks all 15,360 encodings against binutils, and AES
still checks the original scalar ABI, overlaps, guard pages and complete OpenSSL
outputs. Both compact and explicit instruction-template spellings are decoded
in source order for the scalar-byte reference. This is fixture extraction;
no product source transformation or optimization mode is added.

## Retained legacy workload source limits

legacy_sources.json records the identities and recovery provenance of seven
historical standalone programs that retain retired fragment inclusion/sugar or
a nonportable suite provider. The original canonical source/fragment map is not
available in the retained archives or initial Git history. Those entries stay
in the complete workload inventory. A compile refusal remains FAIL; this
source audit neither waives it nor substitutes an invented workload.
