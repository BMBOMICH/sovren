#!/usr/bin/env python3
"""Run a supplied SXE under the pinned SovrenOS guest kernel."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile

from ci_inputs import unpack_sovrenos
from sovrenos import FIXTURES, ROOT, boot_disk, package


def sha(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def step(command, *, cwd, out, name, seconds=15):
    args = ["/usr/bin/timeout", "-k", "2s", f"{seconds}s", *map(str, command)]
    p = subprocess.run(args, cwd=cwd, capture_output=True, timeout=seconds + 3)
    logs = {}
    for suffix, data in (("stdout", p.stdout), ("stderr", p.stderr)):
        path = out / (name + "." + suffix)
        path.write_bytes(data)
        logs[path.name] = sha(path)
    return p, {"command": args, "rc": p.returncode, "logs_sha256": logs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    out = args.artifacts.resolve()
    out.mkdir(parents=True)
    image = args.image.resolve()
    inventory = json.loads((FIXTURES / "inputs.json").read_bytes())
    bundle = FIXTURES / inventory["bundle"]["path"]
    qemu = Path(shutil.which("qemu-system-x86_64")).resolve()
    if sha(bundle) != inventory["bundle"]["sha256"]:
        raise ValueError("SovrenOS fixture bundle mismatch")
    if len(image.read_bytes()) < 32 or struct.unpack_from("<2Q", image.read_bytes()) != (4544595, 1):
        raise ValueError("expected SXE version 1")
    report = {"scope": "real SovrenOS kernel under QEMU system emulation; no native hardware claim",
              "image_sha256": sha(image), "bundle_sha256": sha(bundle), "qemu_sha256": sha(qemu),
              "inputs": inventory["files"], "steps": [], "transport_valid": False}
    with tempfile.TemporaryDirectory(prefix="sovren-m05-guest-") as td:
        scratch = Path(td) / "inputs"
        unpack_sovrenos(bundle, scratch)
        if {name: sha(scratch / name) for name in inventory["files"]} != inventory["files"]:
            raise ValueError("SovrenOS fixture input mismatch")
        (scratch / "library").symlink_to(ROOT / "library", target_is_directory=True)
        patch = FIXTURES / "local-kernel.patch"
        report["kernel_patch_sha256"] = sha(patch)
        p, row = step(["patch", "--batch", "--fuzz=0", "-p1", "-i", patch],
                      cwd=scratch, out=out, name="patch")
        report["steps"].append(row)
        if p.returncode:
            raise ValueError(f"patch failed; see {out}")
        archived = scratch / "toolchain/compiler"
        kernel, boot, volume = (scratch / name for name in ("kernel.img", "boot.dsk", "package.dsk"))
        p, row = step([archived, scratch / "kernel/integrated_kernel.sov", "--kernel", "-o", kernel],
                      cwd=scratch, out=out, name="kernel-build")
        report["steps"].append(row)
        if p.returncode or not kernel.is_file():
            raise ValueError(f"archived kernel build failed; see {out}")
        boot_disk(scratch / "kernel/build_boot.sov", kernel, boot)
        package(image, volume)
        for path in (kernel, boot):
            shutil.copyfile(path, out / path.name)
        report.update(archived_compiler_sha256=sha(archived), kernel_sha256=sha(kernel), boot_sha256=sha(boot))
        p, row = step([qemu, "-machine", "pc", "-accel", "tcg,thread=single", "-cpu", "qemu64,+rdrand",
                       "-m", "64M", "-smp", "1",
                       "-drive", f"file={boot},format=raw,if=ide,index=0",
                       "-drive", f"file={volume},format=raw,if=ide,index=1", "-display", "none",
                       "-serial", "stdio", "-monitor", "none", "-no-reboot", "-no-shutdown",
                       "-device", "isa-debug-exit,iobase=0xf4,iosize=0x04"],
                      cwd=scratch, out=out, name="qemu", seconds=8)
        report["steps"].append(row)
        prefix = b"SOVREN COMMON INTEGRATED KERNEL\n"
        match = re.search(rb"(?m)^([0-9]{1,3}) NATIVE PACKAGE EXIT\n\Z", p.stdout)
        valid = (p.returncode == 99 and not p.stderr and p.stdout.startswith(prefix)
                 and match and int(match[1]) <= 255)
        if valid:
            report.update(transport_valid=True, application_rc=int(match[1]),
                          application_stdout_sha256=hashlib.sha256(p.stdout[len(prefix):match.start()]).hexdigest())
        (out / "guest.json").write_text(json.dumps(report, indent=2) + "\n")
        if not valid:
            print(f"unexpected guest exit or transport; see {out}", file=sys.stderr)
            return 125
        sys.stdout.buffer.write(p.stdout[len(prefix):match.start()])
        return report["application_rc"]


if __name__ == "__main__":
    raise SystemExit(main())
