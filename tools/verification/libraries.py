#!/usr/bin/env python3
"""Qualify all direct library modules, and explicitly classify retained facades.

The historical 240-module population has grown. Every current root module
and nonportable facade is required; extra modules are never silently sampled.
Transitive .sov sources are separately pinned in the library lockfile.
"""
import argparse
import json
from pathlib import Path
import shlex
import tempfile
from common import ROOT, constrain, pins, report, run, sha
from library_classification import classification, INTEGRATIONS
from library_surface import public_surface

FACADE_REASONS = {
    "a64run": "standalone emulator entry point; not an importable library",
    "x86run": "standalone emulator entry point; not an importable library",
    "game": "unavailable winx11 platform provider",
    "ui": "unavailable winx11 platform provider",
    "mmio": "privileged per-OS raw-memory facade",
    "discord": "retained application integration, not standard library",
    "suite": "legacy self-test checks split into source files within 64 KiB; complete archived behavior unqualified",
    "testrun": "legacy self-test harness; lazy source-list initialization and selected APIs qualified separately",
}
def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--compiler", type=Path, default=ROOT / "compilers/linux/compiler")
    p.add_argument("--runner", default="")
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--shard", default="1/1")
    a = p.parse_args()
    constrain()
    modules = sorted((ROOT / "library").glob("*.sov"))
    facades = sorted((ROOT / "library/nonportable").glob("*.sov"))
    files = modules + facades
    if len(files) < 240:
        raise SystemExit(f"library inventory shrank below 240: {len(files)}")
    part, total = map(int, a.shard.split("/"))
    if not 1 <= part <= total <= len(files):
        p.error("invalid PART/TOTAL shard")
    selected = files[len(files)*(part-1)//total:len(files)*part//total]
    before = pins()
    rows = []
    with tempfile.TemporaryDirectory(prefix="sov-library-qualification-") as td:
        d = Path(td)
        for f in selected:
            facade = f.parent.name == "nonportable"
            module = "nonportable/" + f.stem if facade else f.stem
            (d / "input.sov").write_text(f"use {module}\nmain:\n    print 1\n")
            image = d / "program"
            image.unlink(missing_ok=True)
            build = run([*shlex.split(a.runner), a.compiler, d/"input.sov", "-o", image])
            execution = run([*shlex.split(a.runner), image]) if build["rc"] == 0 and image.is_file() else None
            # Facade classification is structural and reviewed, never a pretend compile pass.
            reason = FACADE_REASONS.get(f.stem)
            if facade and not reason and ("carm" in f.stem or "cx86" in f.stem or f.stem in {"ccore", "cx86"}):
                reason = "retired compiler backend facade; not standard library"
            qualified = bool(execution and (execution["rc"], execution["stdout"], execution["stderr"]) == (0, "1\n", ""))
            category=None
            if not facade:
                _,closure=public_surface(f)
                category=classification(f.stem,"\n".join((ROOT/name).read_text() for name in closure))
            passed = bool(reason) if facade else qualified and (category is None or category["valid"])
            row = dict(path=f.relative_to(ROOT).as_posix(), source_sha256=sha(f.read_bytes()),
                       classification="non-stdlib facade" if facade else category["category"] if category else "standard library",
                       provider_classification=category,
                       classification_reason=reason or (category["reason"] if category else None), qualified_import=qualified,
                       build=build, execute=execution, passed=passed)
            rows.append(row)
            if not passed:
                print(f"FAIL {module}: {(execution or build)}", flush=True)
    return report("library-qualification", rows, a.output, before, shard=a.shard,
                  inventory_total=len(files), minimum_required=240, runner=a.runner,
                  compiler_sha256=sha(a.compiler.read_bytes()), standard_library=sum(f.stem not in INTEGRATIONS for f in modules),
                  provider_integrations=sum(f.stem in INTEGRATIONS for f in modules),
                  non_stdlib_facades=len(facades),
                  qualified_imports=sum(r["qualified_import"] for r in rows),
                  classified_facades=sum(r["classification"] == "non-stdlib facade" and r["passed"] for r in rows))

if __name__ == "__main__":
    raise SystemExit(main())
