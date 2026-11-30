# Release preparation and acceptance

The lead freezes one integration commit after all required dependencies and
wave/phase gates pass. Worker subsets and candidate documentation do not
authorize a compiler release. Keep the original failed and historical receipts.

Prepare a separate library snapshot with `python3 -B
tools/release/library_snapshot.py --output <empty-directory> --commit <frozen-commit>`.
The command verifies each source against its Git blob before writing the
source-only snapshot. Commit the reviewed snapshot to the separate public
`BMBOMICH/sovren-libraries` repository. Verify its immutable commit over
unauthenticated HTTPS, then fetch that commit into the compiler's object
database without changing the checked-out branch:

```sh
git fetch --no-write-fetch-head https://github.com/BMBOMICH/sovren-libraries.git <library-commit>
python3 -B tools/release/registry.py --repository https://github.com/BMBOMICH/sovren-libraries.git --commit <library-commit>
python3 -B tools/release_pins.py
python3 -B tools/release/registry.py --check
python3 -B tools/release_pins.py --check
```

Public source identity does not establish runtime API qualification or a
public compiler release. The library publication and compiler release are
independent deliverables.

Run the complete native Windows installer verifier, POSIX installer verifier,
native developer-tools protocol/rollback verifier, full tooling transport
suite, library roots/public bodies/API tests and actual debugger qualification.
`tools/verification/debugger.py` checks optimized statement and local locations
from the installed compiler as well as the independent encoder oracle. The
current ELF64 x86-64 receipt passes 9/9; other target debug formats remain
separate qualifications.
Agent 10 supplies the complete cold sweep; Agent 09 supplies separately pinned
emission/load/execution/native target receipts.

`tools/release/qualification_report.py --capture --evidence NAME=PATH` collects
evidence into a portable source receipt and generates public documentation.
It rejects changed source/engine/package identities, preserves prior documents
as historical, and cannot label an ordinary worker candidate as accepted.
The lead's integrated receipt must include a complete passing frozen sweep,
clean inputs, no open workstreams and all required target/security/performance
evidence. `--check` verifies generated documentation without replacing it.

Generate the deterministic profile ZIPs with `tools/release/archive.py` and
the multi-profile upgrade fixture with `tools/package_release.py`. Compression
changes may change archive SHA-256; installed member bytes remain pinned.
Verify every outer archive digest and member pin. Test wrong digests, inner
tampering, hostile ZIP paths, unmanaged aliases, second-alias commit failure,
TLS trust/downgrade rejection, `--check`, and `SOVREN_NO_UPDATE=1`.

Only after integrated acceptance may the lead create the public compiler tag
and upload release assets and their authenticated digest index. Verify the
actual public HTTPS downloads and clean one-line installations after upload.
Local archives and loopback TLS fixtures cannot close that public-install gate.
Retain old installed release directories for rollback and rerun matching
acceptance after any source, engine, library, installer or derived-input change.
