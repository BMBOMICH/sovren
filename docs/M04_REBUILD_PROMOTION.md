# Repeated builds and executable promotion

`tools/rebuild_fleet.py` handles legacy registry entries whose source can be
built by the Linux host compiler. It runs the compiler twice in separate private
directories with fresh output paths. Both processes must exit successfully and
produce nonempty regular files. Promotion compares raw bytes. Missing outputs,
killed or timed out compiler processes, and differences fail the run.

The script stages all verified candidates beside their destinations before it
replaces any executable. Build, comparison, and staging failures leave the
selected installations intact. The same filesystem replacement is atomic for
each executable: readers may see the previous file or the complete verified
replacement. There is no cross-file transaction. If the process is interrupted
during replacement, rerun the builds and compare the installed hashes against
complete candidates before using the installation. `SIGKILL` can leave private
scratch directories; only remove them when the corresponding process is gone.

The current registry uses modular driver packs. Those rows require the target
recipe, pack index update, and launcher build together. The legacy helper refuses
to overwrite these launchers. Raw agreement alone does not prove that the recipe
builds the right target, or that independently repeated malformed bytes are a
valid executable. Target format, ABI, and shipped-pack comparisons remain separate
release obligations.

The legacy `tests/gates/rebuild_fleet.py --install` follows the same promotion
rule and additionally requires both smoke outputs from each emitter. An empty
discovery set exits nonzero. Its current experimental suite is empty; this
does not change the registered target set.

Run the regression controls on Linux:

```sh
python3 -B tests/gates/rebuild_fleet_safety.py \
  --output /tmp/rebuild-fleet-controls.json \
  --artifacts /tmp/rebuild-fleet-controls-raw
```

This gate launches the two production entry points from temporary repositories.
It compares raw destination bytes and file identities before and after, checks
that staging and build scratch are removed, and records each test compiler's
invocations, outputs, and exit status.


## Modular installation rebuilds

`tools/fast/rebuild.py` stages both maintained backend fixed points, every
host core, its generated source and the pack index before replacement.
Two freshly emitted consecutive backend images must be equal; a match with
the retained seed alone is insufficient. Every core is built twice and must
remain within 100,000 bytes. A failed ARM64 or Windows core leaves the
previous x64 pack intact. `driver_packs.py` prepares core source in scratch;
its build path no longer rewrites generated files before the build succeeds.

On an x64 Linux host, pass `--arm64-kernel /absolute/path/to/Image` to use
the explicit full-system Linux guest. The guest retains its original
15-second per-child deadline. A foreign compiler without that guest is a
failed rebuild. Native Linux ARM64 uses its own kernel directly. QEMU user
mode does not stand in for installation of the sandbox.

Publication stages complete files beside their destinations and retains old
bytes and modes for rollback. A caught replacement or termination error
restores the earlier files. If rollback itself fails, the tool reports the
affected paths and retains backups for recovery. Per-file rename remains
atomic; machine death and SIGKILL during a multi-file update require recovery
and are not covered by the live rollback guarantee. Consumers must not use
an installation while an authorized maintenance operation updates it.

Run the modular controls as well as the legacy controls:

```sh
python3 -B tests/gates/modular_rebuild_safety.py \
  --output /tmp/modular-rebuild-controls.json \
  --artifacts /tmp/modular-rebuild-controls-raw
```

The modular controls use an actual GCC-compiled ELF which copies itself to
fresh generation paths. They inject failures, missing and partial outputs,
timeouts, killed or leaked children, wrong ISA, and differing outputs. They
also inject later core/index faults and publication errors. These fixture
results qualify the promotion mechanism; target correctness and package
reproduction retain their independent obligations.
