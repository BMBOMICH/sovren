#!/usr/bin/env python3
"""Install pinned gate dependencies outside the product and repository tree."""
import hashlib
import os
from pathlib import Path
import tarfile
import urllib.request

ASSETS = (
    ('https://github.com/bytecodealliance/wasm-tools/releases/download/v1.263.0/wasm-tools-1.263.0-x86_64-linux.tar.gz', '21c036c1740a0552124c79c6e2170cb61c5b016005671a6d5bc06cf642165431', 'wasm-tools'),
    ('https://github.com/bytecodealliance/wasmtime/releases/download/v51.0.0/wasmtime-v51.0.0-x86_64-linux.tar.xz', 'a18020674fac4107f329bc9ed720ea9c88e4b30a61e8a527787bcce051123d32', 'wasmtime'),
    ('https://nodejs.org/dist/v24.11.0/node-v24.11.0-linux-x64.tar.xz', '46da9a098973ab7ba4fca76945581ecb2eaf468de347173897044382f10e0a0a', 'node'),
)

if __name__ == '__main__':
    import io
    destination = Path(os.environ.get('RUNNER_TEMP', '/tmp')) / 'sovren-verifiers/bin'
    destination.mkdir(parents=True, exist_ok=True)
    for url, expected, name in ASSETS:
        with urllib.request.urlopen(url, timeout=60) as response:
            raw = response.read()
        assert hashlib.sha256(raw).hexdigest() == expected, url
        with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
            member = next(m for m in archive.getmembers() if m.isfile() and Path(m.name).name == name)
            executable = archive.extractfile(member).read()
        target = destination / name
        target.write_bytes(executable)
        target.chmod(0o755)
        print(name, hashlib.sha256(executable).hexdigest())
    if os.environ.get('GITHUB_PATH'):
        with open(os.environ['GITHUB_PATH'], 'a') as stream:
            stream.write(str(destination) + '\n')
