#!/usr/bin/env python3
"""Compile fresh loader sources without installing drivers or refreshing pins."""
import argparse
import json
from pathlib import Path
import struct
import subprocess
import tempfile

import driver_packs as dp

ROOT = dp.ROOT


def run(command):
    result = subprocess.run(list(map(str, command)), cwd=ROOT,
                            capture_output=True, timeout=120)
    assert result.returncode == 0, (list(map(str, command)), result.returncode,
                                    result.stdout[-1000:], result.stderr[-2000:])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, default=dp.backend())
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    inputs = {ROOT / "tools/fast/core_driver.in.sov",
              ROOT / "tools/fast/driver_packs.py",
              ROOT / "tools/fast/native_core.sov", dp.CORE_RUNTIME, dp.INDEX}
    for host in dp.HOSTS:
        inputs.update(dp.tracked_inputs(host))
    before = {str(path.relative_to(ROOT)): dp.sha(path) for path in sorted(inputs)}
    inventory = dp.index()["packs"]
    rows = []
    with tempfile.TemporaryDirectory(prefix="sov-driver-source-") as directory:
        directory = Path(directory)
        for host in dp.HOSTS:
            source = directory / (host + ".sov")
            source.write_text(dp.source(host, inventory))
            image = directory / (host + ".core")
            runner = ([args.compiler.resolve()] if host == "linux-x64" else
                      ["qemu-aarch64", dp.backend(host)] if host == "linux-arm64"
                      else [ROOT / "compilers/windows/compiler"])
            run([*runner, source, "-o", image, "--unsafe", "--allow-fs",
                 *dp.core_flags(host)])
            binary = image.read_bytes()
            assert len(binary) <= 100000, (host, len(binary))
            if host == "win-x64":
                assert binary[:2] == b"MZ"
                header = struct.unpack_from("<I", binary, 60)[0]
                assert binary[header:header+4] == b"PE\0\0"
                assert struct.unpack_from("<H", binary, header+4)[0] == 0x8664
            else:
                assert binary[:4] == b"\x7fELF"
                assert struct.unpack_from("<H", binary, 18)[0] == (
                    62 if host == "linux-x64" else 183)
            row = dict(host=host, bytes=len(binary), sha256=dp.sha(image),
                       source_sha256=dp.sha(source),
                       seed_sha256=dp.sha(runner[-1]))
            if host == "linux-x64":
                # Resolve the installed pack from the repository cwd. This is
                # a loader smoke test, not final qualification of a new backend.
                image.chmod(0o755)
                actual, expected = directory / "actual", directory / "expected"
                run([image, ROOT / "tests/hello.sov", "-o", actual])
                run([dp.backend(), ROOT / "tests/hello.sov", "-o", expected])
                assert actual.read_bytes() == expected.read_bytes()
                row["installed_backend_smoke_sha256"] = dp.sha(actual)
            rows.append(row)
    after = {str(path.relative_to(ROOT)): dp.sha(path) for path in sorted(inputs)}
    assert before == after, "source qualification modified managed artifacts"
    report = dict(passed=True, rows=rows, inputs=before,
                  driver_pin_promotion=False, managed_artifacts_unchanged=True,
                  scope="Fresh generated source compilation in three host formats; installed-backend Linux smoke only.")
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    print("3/3 fresh loader sources compile within the unchanged core limit; no installed files or pins changed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
