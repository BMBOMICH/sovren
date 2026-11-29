#!/usr/bin/env python3
"""Install the checked local package for this host. Requires Python 3.10+."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path, PurePosixPath
import platform
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PINS = "release-files.json"
OWNER = b"@echo off\r\nrem Sovren managed launcher\r\n"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def lf(data):
    return data.replace(b"\r\n", b"\n")


def below(root, name):
    p = PurePosixPath(name)
    if p.is_absolute() or not p.parts or ".." in p.parts or ":" in name or "\\" in name:
        raise ValueError(f"invalid package path: {name}")
    f = root.joinpath(*p.parts)
    if not f.resolve().is_relative_to(root):
        raise ValueError(f"package path escapes {root}: {name}")
    return f


def checked(root, name, spec):
    raw = below(root, name).read_bytes()
    data = lf(raw) if spec["text_lf"] else raw
    if sha(data) != spec["sha256"]:
        raise ValueError(f"SHA-256 mismatch: {name}")
    return data


def host():
    arch = {"x86_64": "x64", "amd64": "x64", "aarch64": "arm64",
            "arm64": "arm64"}.get(platform.machine().lower())
    os_name = "windows" if sys.platform == "win32" else sys.platform
    return f"{os_name}-{arch}"


def locked_library(root, release):
    library = json.loads(checked(root, "library/stdlib.lock", release["files"]["library/stdlib.lock"]))
    registry_raw = checked(root, "library/registry.json", release["files"]["library/registry.json"])
    if sha(registry_raw) != library.get("registry_sha256"):
        raise ValueError("library registry SHA-256 does not match lockfile")
    registry = json.loads(registry_raw)
    if (library["schema"], library["algorithm"], library["text_eol"]) != (1, "sha256", "lf"):
        raise ValueError("unsupported library lockfile")
    if (registry.get("schema"), registry.get("name"), registry.get("algorithm"), registry.get("text_eol")) != (1, "sovren-libraries", "sha256", "lf"):
        raise ValueError("unsupported library registry")
    source = registry.get("source", {})
    if (source != library.get("source") or source.get("kind") != "git" or
            not re.fullmatch(r"[a-f0-9]{40}", str(source.get("commit", "")))):
        raise ValueError("library source must be the same full Git commit in registry and lockfile")
    if set(registry["files"]) != set(library["files"]):
        raise ValueError("registry and lockfile inventories differ")
    for name, digest in library["files"].items():
        spec = registry["files"][name]
        if (not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest) or
                spec.get("sha256") != digest or type(spec.get("bytes")) is not int or spec["bytes"] < 0 or
                not re.fullmatch(r"[a-f0-9]{40}", str(spec.get("git_blob", "")))):
            raise ValueError("invalid or inconsistent library pin: " + name)
    return library

def validate(root):
    root = root.resolve()
    package = lf((root / PINS).read_bytes())
    release = json.loads(package)
    if release["schema"] != 1 or release["algorithm"] != "sha256":
        raise ValueError("unsupported release manifest")
    profile = host()
    if profile not in release["profiles"]:
        raise ValueError(f"no packaged compiler for {profile}")
    library = locked_library(root, release)
    files = {path: release["files"][path] for path in
             [*release["common"], *release["profiles"][profile]]}
    for name, digest in library["files"].items():
        if not name.startswith("library/") or not name.endswith(".sov"):
            raise ValueError(f"invalid library pin: {name}")
        files[name] = dict(sha256=digest, text_lf=True)

    # Read and verify every selected file before installing anything.
    for name, spec in files.items():
        checked(root, name, spec)
    return len(library["files"]), profile

def install(prefix, root=None):
    root = (root or ROOT).resolve()
    package = lf((root / PINS).read_bytes())
    release = json.loads(package)
    if release["schema"] != 1 or release["algorithm"] != "sha256":
        raise ValueError("unsupported release manifest")
    profile = host()
    if profile not in release["profiles"]:
        raise ValueError(f"no packaged compiler for {profile}")
    library = locked_library(root, release)
    files = {path: release["files"][path] for path in
             [*release["common"], *release["profiles"][profile]]}
    for name, digest in library["files"].items():
        if not name.startswith("library/") or not name.endswith(".sov"):
            raise ValueError(f"invalid library pin: {name}")
        files[name] = dict(sha256=digest, text_lf=True)

    for name, spec in files.items():
        checked(root, name, spec)

    prefix = prefix.expanduser().resolve()
    releases = below(prefix, "lib/sovren")
    bindir = below(prefix, "bin")
    tag = f"{profile}-{sha(package)[:16]}"
    dest = below(prefix, f"lib/sovren/{tag}")
    windows = sys.platform == "win32"
    aliases = [bindir / (name + (".cmd" if windows else "")) for name in ("sovren", "sov")]
    for alias in aliases:
        if alias.exists() or alias.is_symlink():
            managed = (alias.is_file() and not alias.is_symlink()
                       and alias.read_bytes().startswith(OWNER)) if windows else (
                           alias.is_symlink() and alias.resolve().is_relative_to(releases))
            if not managed:
                raise ValueError(f"refusing to replace {alias}")

    releases.mkdir(parents=True, exist_ok=True)
    bindir.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        for name, spec in files.items():
            checked(dest, name, spec)
    else:
        with tempfile.TemporaryDirectory(prefix=".stage-", dir=releases) as d:
            stage = Path(d) / "package"
            stage.mkdir()
            for name, spec in files.items():
                path = below(stage, name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(checked(root, name, spec))
                if name == "bin/sov.py" or not spec["text_lf"]:
                    path.chmod(0o755)
            stage.rename(dest)

    with tempfile.TemporaryDirectory(prefix=".sov-links-", dir=bindir) as d:
        stage = Path(d)
        entry = dest / "bin/sov.py"
        backups = {}
        for alias in aliases:
            backup = stage / (alias.name + ".previous")
            if alias.is_symlink():
                backup.symlink_to(os.readlink(alias))
                backups[alias] = backup
            elif alias.is_file():
                # Retain the original file identity when the filesystem
                # supports links; byte copies remain a portable fallback.
                try:
                    os.link(alias, backup)
                except OSError:
                    backup.write_bytes(alias.read_bytes())
                backups[alias] = backup
            else:
                backups[alias] = None
            link = stage / alias.name
            if windows:
                python = sys.executable.replace("%", "%%")
                relative = os.path.relpath(entry, bindir)
                primary = stage / aliases[0].name
                if link == primary:
                    link.write_bytes(OWNER + f'"{python}" "%~dp0{relative}" %*\r\n'.encode("utf-8"))
                else:
                    try:
                        os.link(primary, link)
                    except OSError:
                        link.write_bytes(primary.read_bytes())
            else:
                link.symlink_to(os.path.relpath(entry, bindir))
        changed = []
        try:
            for alias in aliases:
                (stage / alias.name).replace(alias)
                changed.append(alias)
        except OSError as error:
            failures = []
            for alias in reversed(changed):
                try:
                    backup = backups[alias]
                    if backup is None:
                        alias.unlink()
                    else:
                        backup.replace(alias)
                except OSError as rollback_error:
                    failures.append(str(rollback_error))
            if failures:
                raise OSError("alias update failed; rollback also failed: " + "; ".join(failures)) from error
            raise
    return bindir, len(library["files"]), profile


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    default = (Path(os.environ["LOCALAPPDATA"]) / "Sovren"
               if sys.platform == "win32" and "LOCALAPPDATA" in os.environ else Path.home() / ".local")
    ap.add_argument("--prefix", type=Path, default=default)
    args = ap.parse_args()
    try:
        bindir, count, profile = install(args.prefix)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"install: {exc}", file=sys.stderr)
        return 2
    print(f"Installed {profile} with {count} pinned library sources: {bindir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
