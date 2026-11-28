#!/usr/bin/env python3
"""Fetch immutable guest inputs into the runner's temporary directory."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
from urllib.parse import urlsplit

from common import ROOT

def sha_file(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()

def unpack_sovrenos(archive, dest):
    pins = json.loads((ROOT / "tools/verification/fixtures/sovrenos/inputs.json").read_bytes())["files"]
    with tarfile.open(archive, "r:*") as tar:
        members = tar.getmembers()
        if len(members) != len(pins) or {m.name for m in members} != set(pins):
            raise ValueError("archive must contain exactly the pinned inputs, with no directory entries")
        dest.mkdir()
        for member in members:
            if not member.isfile() or member.size > 16 * 1024**2:
                raise ValueError("input must be a bounded ordinary file: " + member.name)
            data = tar.extractfile(member).read()
            if hashlib.sha256(data).hexdigest() != pins[member.name]:
                raise ValueError("SovrenOS input hash mismatch: " + member.name)
            path = dest / member.name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        (dest / "toolchain/compiler").chmod(0o755)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("profile", choices=("serenity", "sovrenos"))
    ap.add_argument("destination", type=Path)
    a = ap.parse_args()
    url, digest = os.environ.get("IMAGE_URL", ""), os.environ.get("IMAGE_SHA256", "")
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or not re.fullmatch(r"[a-f0-9]{64}", digest):
        ap.error("configure an HTTPS artifact URL and its lowercase SHA-256")
    if a.destination.exists():
        ap.error("destination already exists")
    limit = 4 * 1024**3 if a.profile == "serenity" else 32 * 1024**2
    with tempfile.TemporaryDirectory(prefix="sov-guest-input-", dir=a.destination.parent) as td:
        archive = Path(td) / "download"
        subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                        "--proto", "=https", "--proto-redir", "=https", "--max-time", "300",
                        "--max-filesize", str(limit), "--output", archive, "--", url], check=True, timeout=305)
        if sha_file(archive) != digest:
            raise SystemExit("download did not match the configured SHA-256")
        if a.profile == "sovrenos":
            unpack_sovrenos(archive, a.destination)
        else:
            with archive.open("rb") as src:
                if src.read(4) != b"QFI\xfb":
                    raise SystemExit("SerenityOS input must be a QCOW2 disk")
            info = subprocess.check_output(["qemu-img", "info", "-f", "qcow2", "--output=json",
                                            archive], timeout=15)
            header = json.loads(info)
            specific = header.get("format-specific", {}).get("data", {})
            if "backing-filename" in header or "full-backing-filename" in header or specific.get("data-file"):
                raise SystemExit("a standalone QCOW2 without backing or external data is required")
            archive.rename(a.destination)

if __name__ == "__main__":
    main()
