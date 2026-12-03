#!/usr/bin/env python3
"""Fetch a byte-pinned Ubuntu arm64 kernel for the isolated seccomp VM."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.request

URL = "https://ports.ubuntu.com/ubuntu-ports/pool/main/l/linux-signed/linux-image-6.8.0-31-generic_6.8.0-31.31_arm64.deb"
# Ubuntu noble InRelease -> main/binary-arm64/Packages.xz -> signed kernel package.
SHA256 = "7d0168a6ea0ebc7263fed3cce3dc45153ddd4e0e4a4b2737f74f0bd72cbaa292"

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output",type=Path)
    args=ap.parse_args()
    with tempfile.TemporaryDirectory() as td:
        d=Path(td); package=d/"kernel.deb"
        # ports.ubuntu.com rejects the default Python user agent from some
        # hosted runners; send the same browser-shaped request a person gets.
        request = urllib.request.Request(URL, headers={
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
            "Accept": "*/*",
        })
        with urllib.request.urlopen(request,timeout=60) as response, package.open("wb") as f:
            shutil.copyfileobj(response,f)
        if hashlib.sha256(package.read_bytes()).hexdigest()!=SHA256:
            raise SystemExit("Ubuntu kernel package digest mismatch")
        subprocess.run(["dpkg-deb","-x",package,d/"contents"],check=True)
        shutil.copyfile(d/"contents/boot/vmlinuz-6.8.0-31-generic",args.output)
    print(hashlib.sha256(args.output.read_bytes()).hexdigest(), args.output)

if __name__=="__main__":
    main()
