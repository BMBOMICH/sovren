#!/usr/bin/env python3
"""Prepare a separate, source-only sovren-libraries publication snapshot.

This command neither publishes a repository nor creates a compiler release.
It refuses uncommitted library bytes and existing nonempty output directories.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def git(*args, **kwargs):
    return subprocess.check_output(["git", *args], cwd=ROOT, **kwargs)


def snapshot(destination, commit, check=False):
    if not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("source commit must be a full Git commit")
    names = sorted(n for n in git("ls-files", "-z", "--", "library").decode().split("\0") if n.endswith(".sov"))
    if set(names) != {p.relative_to(ROOT).as_posix() for p in (ROOT / "library").rglob("*.sov")}:
        raise ValueError("commit all library sources before publication")
    if destination.is_relative_to(ROOT / "library"):
        raise ValueError("publication output must be outside the compiler library tree")
    raw = git("cat-file", "--batch", input=("\n".join(commit + ":" + n for n in names) + "\n").encode())
    files, contents, offset = {}, {}, 0
    for name in names:
        end = raw.index(b"\n", offset)
        header = raw[offset:end].split()
        if len(header) != 3 or header[1] != b"blob":
            raise ValueError("source is absent from pinned commit: " + name)
        size = int(header[2])
        data = raw[end + 1:end + 1 + size]
        offset = end + size + 2
        if data != (ROOT / name).read_bytes().replace(b"\r\n", b"\n"):
            raise ValueError("commit library source changes before publication: " + name)
        files[name] = dict(sha256=hashlib.sha256(data).hexdigest(), bytes=len(data), git_blob=header[0].decode())
        contents[name] = data
    origin = git("remote", "get-url", "origin").decode().strip()
    if not re.fullmatch(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?", origin):
        raise ValueError("source origin must be credential-free HTTPS")
    metadata = dict(schema=1, origin_repository=origin, origin_commit=commit, files=files)
    if check:
        actual = json.loads((destination / "LIBRARY_SOURCES.json").read_bytes())
        if actual != metadata:
            raise ValueError("publication source metadata is stale")
        actual_paths = {p.relative_to(destination).as_posix() for p in (destination / "library").rglob("*.sov")}
        if actual_paths != set(files):
            raise ValueError("publication source inventory differs")
        for name, data in contents.items():
            if (destination / name).read_bytes() != data:
                raise ValueError("publication source bytes differ: " + name)
    else:
        if destination.exists() and any(destination.iterdir()):
            raise ValueError("publication output directory must be empty")
        destination.mkdir(parents=True, exist_ok=True)
        for name, data in contents.items():
            path = destination / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        (destination / "LICENSE").write_bytes((ROOT / "LICENSE").read_bytes())
        (destination / "LIBRARY_SOURCES.json").write_text(json.dumps(metadata, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
        roots = sum(n.count("/") == 1 for n in files)
        facades = sum(n.startswith("library/nonportable/") and n.count("/") == 2 for n in files)
        (destination / "README.md").write_text(
            "# sovren-libraries\n\nSeparate, commit-pinned source publication for Sovren.\n\n"
            + f"This snapshot contains {len(files)} recursive sources, {roots} root modules and {facades} nonportable facades. "
            + "Identity, import qualification, public-body materialization and actual API behavior are separate claims.\n\n"
            + "LIBRARY_SOURCES.json binds every path to its SHA-256, byte count, Git blob and original compiler commit. "
            + "Install using the compiler's library/registry.json and library/stdlib.lock.\n\n"
            + "This Git source publication is not a compiler release. Public compiler release artifacts require integrated acceptance.\n",
            encoding="utf-8", newline="\n")
        (destination / ".gitattributes").write_text("* text=auto eol=lf\n*.sov text eol=lf\n", encoding="utf-8", newline="\n")
    print(f"{len(files)} byte-identical Git/SHA-256 source records at {commit}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--commit", default=git("rev-parse", "HEAD").decode().strip())
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    snapshot(args.output.resolve(), args.commit, args.check)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        raise SystemExit("library snapshot: " + str(error))
