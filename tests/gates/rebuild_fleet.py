#!/usr/bin/env python3
"""Rebuild legacy experimental Linux emitters and sample fresh output sizes.

Install only if every discovered emitter was reproduced and generated both
samples. The registered modular fleet uses its own target-specific builders.
"""
import argparse
from contextlib import ExitStack
import os
from pathlib import Path
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from rebuild_fleet import (BuildFailure, DEFAULT_TIMEOUT, handle_termination,
                           local_path, positive_timeout, read_output,
                           repeated_binary, run_step, stage_binary)


def qualify(install, timeout):
    compiler = local_path(ROOT, "compilers/linux/compiler")
    suite_only = {"arm64", "arm64-shared-object"}
    base = ROOT / "compilers/linux"
    targets = sorted(path for path in base.iterdir()
                     if path.name not in suite_only and (path / "compiler.sov").is_file())
    if not targets:
        raise BuildFailure("empty experimental Linux emitter suite")
    with ExitStack() as cleanup:
        tmp = Path(cleanup.enter_context(tempfile.TemporaryDirectory(prefix="fleet-emitters-")))
        (tmp / "empty.sov").write_bytes(b"main:\n    return 0\n")
        (tmp / "hello.sov").write_bytes(b'main:\n    print "hello"\n')
        failures, staged = 0, []
        for i, path in enumerate(targets):
            try:
                source = local_path(ROOT, (path / "compiler.sov").relative_to(ROOT).as_posix())
                target = local_path(ROOT, (path / "compiler").relative_to(ROOT).as_posix())
                work = tmp / str(i)
                work.mkdir()
                emitter = repeated_binary(compiler, source, work, cwd=ROOT, timeout=timeout)
                candidate = work / "verified"
                candidate.write_bytes(emitter)
                candidate.chmod(0o755)
                sizes = {}
                for fixture in ("empty", "hello"):
                    output = work / fixture
                    run_step([str(candidate), str(tmp / f"{fixture}.sov"), "-o", str(output)],
                             cwd=ROOT, timeout=timeout)
                    sizes[fixture] = len(read_output(output))
                if install:
                    staged.append((stage_binary(target, emitter, cleanup), target))
                print(f"{path.name}: stable, empty={sizes['empty']}, hello={sizes['hello']}")
            except (BuildFailure, OSError) as exc:
                print(f"FAIL {path.name}: {exc}")
                failures += 1
        if failures:
            print(f"{len(targets) - failures} built, {failures} failed; no files promoted")
            return 1
        for candidate, target in staged:
            os.replace(candidate, target)
        print(f"{len(targets)} built, 0 failed, {len(staged)} installed")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--timeout", type=positive_timeout, default=DEFAULT_TIMEOUT)
    args = parser.parse_args()
    handle_termination()
    try:
        return qualify(args.install, args.timeout)
    except (BuildFailure, OSError) as exc:
        print(f"FAIL: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
