#!/usr/bin/env python3
"""Boot a pinned SerenityOS image and require byte-exact guest output."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import selectors
import shutil
import signal
import subprocess
import tempfile
import time

from ci_inputs import sha_file
from common import ROOT

# Image setup is documented in CI_HARDWARE.md. It invokes this entry from
# /mnt/sovren when the guest's disk and serial console are ready.
GUEST = """#!/bin/sh
set -eu
test "$(uname -s)" = SerenityOS
test "$(uname -m)" = x86_64
printf 'SOVREN_BOOT_OK_%s\\n' '@NONCE@'
d=$(mktemp -d /tmp/sovren-ci-XXXXXX)
trap 'rm -f "$d/hello" "$d/out" "$d/err"; rmdir "$d"' EXIT
cp /mnt/sovren/HELLO "$d/hello"
chmod +x "$d/hello"
"$d/hello" > "$d/out" 2> "$d/err"
test ! -s "$d/err"
test "$(cat "$d/out"; printf END)" = "$(printf '42\\nEND')"
printf 'SOVREN_EXEC_OK_%s\\n' '@NONCE@'
"""

def capture(cmd, boot, execute):
    timed_out = False
    output = bytearray()
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, start_new_session=True) as proc:
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout, selectors.EVENT_READ)
                deadline = time.monotonic() + 150  # Full-system cold boot, not a compiler deadline.
                seen_boot = False
                while True:
                    ready = sel.select(max(0, deadline - time.monotonic()))
                    if not ready:
                        timed_out = True
                        break
                    data = os.read(proc.stdout.fileno(), 16384)
                    if not data:
                        break
                    output.extend(data)
                    if len(output) > 2 * 1024**2:
                        break
                    if not seen_boot and boot.search(output):
                        seen_boot = True
                        deadline = time.monotonic() + 15
                    if seen_boot and execute.search(output):
                        break
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
    return output, timed_out

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--image", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    disk = args.image.resolve()
    hello = ROOT / "guest-ci/hello"
    summary = dict(guest="SerenityOS x86_64", emulator="QEMU system", native_hardware=False,
                   image_sha256=sha_file(disk), program_sha256=sha_file(hello),
                   passed=False)
    try:
        nonce = secrets.token_hex(12)
        def marker(prefix):
            return re.compile(rb"(?m)^" + prefix + nonce.encode("ascii") + rb"\r?$")
        boot, execution = marker(b"SOVREN_BOOT_OK_"), marker(b"SOVREN_EXEC_OK_")
        with tempfile.TemporaryDirectory(prefix="sov-serenity-") as tmp:
            work = Path(tmp)
            payload = work / "payload"
            payload.mkdir()
            drive = work / "fixture.ext2"
            (payload / "RUN.SH").write_text(GUEST.replace("@NONCE@", nonce))
            shutil.copyfile(hello, payload / "HELLO")
            with drive.open("wb") as file:
                file.truncate(16 * 1024**2)
            subprocess.run(["mke2fs", "-q", "-t", "ext2", "-d", payload, drive],
                           check=True, timeout=15)
            output, timed_out = capture(
                ["qemu-system-x86_64", "-snapshot", "-nodefaults", "-machine", "pc",
                 "-accel", "tcg,thread=single", "-cpu", "max", "-smp", "2", "-m", "1024",
                 "-boot", "c", "-drive", f"file={disk},if=ide,format=qcow2,index=0",
                 "-drive", f"file={drive},if=ide,format=raw,index=1",
                 "-display", "none", "-serial", "stdio", "-monitor", "none", "-nic", "none",
                 "-no-reboot"], boot, execution)
        started, ended = boot.search(output), execution.search(output)
        summary.update(boot=bool(started), execute=bool(ended), timeout=timed_out,
                       passed=bool(started and ended and started.end() < ended.start() and not timed_out),
                       serial_tail=output[-32768:].decode("utf-8", "replace"))
    finally:
        args.output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "serial_tail"}))
    return 0 if summary["passed"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
