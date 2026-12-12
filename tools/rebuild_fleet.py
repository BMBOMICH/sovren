#!/usr/bin/env python3
"""Rebuild legacy registry executables after two identical successful builds.

Modular installations require target-specific promotion recipes and an updated
pack index; this helper must not overwrite their installed launchers.
"""
import argparse
from contextlib import ExitStack
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import stat
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TIMEOUT = 15.0


class BuildFailure(Exception):
    pass


@dataclass(frozen=True)
class Target:
    name: str
    source: Path
    destination: Path


def positive_timeout(text):
    try:
        value = float(text)
    except ValueError:
        value = 0
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError("expected a finite positive timeout in seconds")
    return value


def handle_termination():
    def terminated(sig, _frame):
        raise SystemExit(128 + sig)

    signal.signal(signal.SIGTERM, terminated)


def local_path(root, value):
    if not isinstance(value, str) or not value:
        raise BuildFailure("expected a nonempty repository-relative path")
    relative = Path(value)
    if relative.is_absolute() or ".." in relative.parts:
        raise BuildFailure(f"path outside repository: {value}")
    path = root / relative
    if path.resolve() != path:
        raise BuildFailure(f"refusing symlinked build path: {value}")
    return path


def discover(root):
    registry = json.loads((root / "compilers/registry.json").read_bytes())
    entries = registry.get("entries") if isinstance(registry, dict) else None
    if not isinstance(entries, list) or not entries:
        raise BuildFailure("empty or invalid registry entries")
    targets, blockers = [], []
    names, destinations = set(), set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise BuildFailure("invalid registry entry")
        name = entry.get("id") or entry.get("executable")
        if not isinstance(name, str) or not name or name in names:
            raise BuildFailure(f"missing or duplicate registry identity: {name!r}")
        names.add(name)
        if entry.get("driver_pack") is not None:
            blockers.append(f"{name}: modular driver requires a target-specific pack recipe")
            continue
        if not entry.get("source") or not entry.get("executable"):
            blockers.append(f"{name}: no source/executable recipe")
            continue
        source = local_path(root, entry["source"])
        destination = local_path(root, entry["executable"])
        if destination in destinations:
            raise BuildFailure(f"duplicate destination: {destination}")
        destinations.add(destination)
        if not source.is_file():
            blockers.append(f"{name}: missing source {source}")
        elif not destination.parent.is_dir():
            blockers.append(f"{name}: missing destination directory {destination.parent}")
        elif destination.exists() and not destination.is_file():
            blockers.append(f"{name}: destination is not a regular file: {destination}")
        else:
            targets.append(Target(name, source, destination))
    if blockers:
        raise BuildFailure("rebuild blocked:\n  " + "\n  ".join(blockers))
    return targets


def stop_group(process):
    if os.name == "posix":
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            return False
        return True
    if process.poll() is None:
        process.kill()
        return True
    return False


def run_step(command, *, cwd, timeout):
    # File-backed diagnostics avoid a blocked pipe from an inherited writer.
    with tempfile.TemporaryFile() as log:
        p = subprocess.Popen(command, cwd=cwd, stdin=subprocess.DEVNULL,
                             stdout=log, stderr=log, start_new_session=(os.name == "posix"))
        try:
            rc = p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            stop_group(p)
            p.wait()
            raise BuildFailure(f"TIMEOUT after {timeout:g}s: {command!r}") from None
        except BaseException:
            stop_group(p)
            p.wait()
            raise
        if stop_group(p):
            raise BuildFailure(f"LEAKED-CHILD after exit {rc}: {command!r}")
        if rc:
            log.seek(max(0, log.seek(0, os.SEEK_END) - 4096))
            detail = log.read().decode("utf-8", "replace").strip()
            raise BuildFailure(f"COMPILE-FAIL exit {rc}: {command!r}" + (f"\n{detail}" if detail else ""))


def read_output(path):
    try:
        if not stat.S_ISREG(path.lstat().st_mode):
            raise BuildFailure(f"INVALID-OUTPUT (not a regular file): {path}")
        with os.fdopen(os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
                                              | getattr(os, "O_NONBLOCK", 0)), "rb") as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise BuildFailure(f"INVALID-OUTPUT (not a regular file): {path}")
            data = stream.read()
            after = os.fstat(stream.fileno())
    except FileNotFoundError:
        raise BuildFailure(f"MISSING-OUTPUT: {path}") from None
    if not data:
        raise BuildFailure(f"EMPTY-OUTPUT: {path}")
    if before.st_size != len(data) or before.st_mtime_ns != after.st_mtime_ns or after.st_size != len(data):
        raise BuildFailure(f"PARTIAL-OUTPUT (size or modification changed while reading): {path}")
    return data


def repeated_binary(compiler, source, tmp, *, cwd, timeout):
    def invoke(output_name):
        with tempfile.TemporaryDirectory(prefix="build-", dir=tmp) as step:
            output = Path(step) / output_name
            run_step([str(compiler), str(source), "-o", str(output)], cwd=cwd, timeout=timeout)
            return read_output(output)

    # Allocate each output directory independently, after the preceding process
    # has exited. A stale sidecar created in the first build cannot count as the
    # second build's output. Keep the historical trailing b on the second name.
    before = invoke("candidate")
    after = invoke("candidateb")
    if before != after:
        raise BuildFailure(f"UNSTABLE: first {hashlib.sha256(before).hexdigest()}, "
                           f"second {hashlib.sha256(after).hexdigest()}")
    return before


def stage_binary(destination, data, cleanup):
    # Same directory as the destination: replace never crosses filesystems.
    stage = Path(cleanup.enter_context(tempfile.TemporaryDirectory(
        prefix=".fleet-rebuild-", dir=destination.parent)))
    candidate = stage / "compiler"
    with candidate.open("xb") as stream:
        if stream.write(data) != len(data):
            raise OSError(f"short write staging {destination}")
        stream.flush()
        candidate.chmod(0o755)
        os.fsync(stream.fileno())
    return candidate


def rebuild(root, timeout):
    targets = discover(root)
    compiler = local_path(root, "compilers/linux/compiler")
    if not compiler.is_file():
        raise BuildFailure(f"missing gate compiler: {compiler}")
    failed = 0
    with ExitStack() as cleanup:
        staged = []
        for target in targets:
            try:
                with tempfile.TemporaryDirectory(prefix="fleet-build-") as tmp:
                    candidate = repeated_binary(compiler, target.source, Path(tmp), cwd=root, timeout=timeout)
                staged.append((target, stage_binary(target.destination, candidate, cleanup)))
            except (BuildFailure, OSError) as exc:
                print(f"FAIL {target.name}: {exc}")
                failed += 1
        if failed:
            print(f"rebuilt=0 failed={failed} staged={len(staged)}; no files promoted")
            return 1
        # No executable is touched until every row has passed and been staged.
        for target, artifact in staged:
            os.replace(artifact, target.destination)
        print(f"rebuilt={len(staged)} failed=0")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeout", type=positive_timeout, default=DEFAULT_TIMEOUT,
                        help="maximum seconds per compiler invocation (default: %(default)s)")
    args = parser.parse_args()
    handle_termination()
    try:
        return rebuild(ROOT, args.timeout)
    except (BuildFailure, OSError, ValueError) as exc:
        print(f"FAIL: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
