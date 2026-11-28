#!/usr/bin/env python3
"""Run the exact foreign gate in the digest-pinned Redox kernel image."""
from pathlib import Path
import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request

from foreign_guest import assess, checked, digest, monitor, payload, redox, telnet

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/gates"))
from driver_repair_gate import FIXTURES

URL = "https://github.com/anyvm-org/redox-builder/releases/download/v2.0.1/redox-0.9.0.qcow2.zst"
BASE_SHA = "df96142daf5a0267035a4bcac9f91851c6fa7eb6c470bfd33d533d2f5aab918b"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="reuse a local archive; both pinned SHA256 checks still apply")
    args = parser.parse_args()
    folder = ROOT / "guest-ci"
    started = time.time()
    with tempfile.TemporaryDirectory(prefix="r18-redox-ci-") as td:
        work = Path(td)
        archive, base, image = work / "image.qcow2.zst", work / "base.qcow2", work / "run.qcow2"
        if args.archive is not None:
            shutil.copyfile(args.archive, archive)
        else:
            with urllib.request.urlopen(URL, timeout=60) as response, archive.open("wb") as out:
                shutil.copyfileobj(response, out)
        if digest(archive) != "cc9e2e64ef3cfc850e9de352738a5770995e3cf2c24523203ea1f65828880ef9":
            raise ValueError("pinned Redox archive digest mismatch")
        checked(["zstd", "-q", "-d", archive, "-o", base])
        if digest(base) != BASE_SHA:
            raise ValueError("pinned Redox base image digest mismatch")
        checked(["qemu-img", "create", "-f", "qcow2", "-F", "qcow2", "-b", base, image])
        console, sock, pidfile = work / "console.log", work / "qemu.monitor", work / "qemu.pid"
        accel = "kvm" if os.access("/dev/kvm", os.R_OK | os.W_OK) else "tcg"
        qemu = ["qemu-system-x86_64", "-accel", accel, "-cpu", "Haswell-noTSX",
                "-machine", "pc,hpet=off,smm=off,vmport=off,usb=on", "-m", "1024", "-smp", "1",
                "-device", "ahci,id=ahci", "-drive", "file="+str(image)+",format=qcow2,if=none,id=disk",
                "-device", "ide-hd,drive=disk,bus=ahci.0",
                "-netdev", "user,id=n,net=192.168.122.0/24,host=192.168.122.1,dhcpstart=192.168.122.254,ipv6=off,hostfwd=tcp:127.0.0.1:18933-192.168.122.254:23",
                "-device", "e1000,netdev=n", "-display", "none", "-serial", "file:"+str(console),
                "-monitor", "unix:"+str(sock)+",server,nowait", "-pidfile", str(pidfile), "-daemonize"]
        config = dict(port=18933, http_port=18934, host_ip="192.168.122.1", kernel_contains="Redox",
                      transcript_path=str(folder/"redox-telnet-failure.bin"), command_settle_seconds=1,
                      provenance=dict(url=URL, base_sha256=BASE_SHA, archive_sha256=digest(archive),
                                      cpu="Haswell-noTSX", acceleration=accel, qemu_command=qemu,
                                      ci_run_id=os.environ.get("GITHUB_RUN_ID", "local")))
        checked(qemu)
        try:
            deadline = time.monotonic() + 300
            next_enter = time.monotonic() + 15
            while time.monotonic() < deadline:
                try:
                    telnet(config, "true", timeout=3)
                    break
                except (OSError, TimeoutError):
                    if time.monotonic() >= next_enter:
                        monitor(str(sock), "sendkey ret")
                        next_enter = time.monotonic() + 15
                    time.sleep(2)
            else:
                raise TimeoutError("pinned Redox kernel did not reach anyvmd")
            time.sleep(2)
            source = ROOT / "compilers/operating-systems/redox/compiler.sov"
            bundle = payload(ROOT, "redox", folder/"driver-a", source, folder, FIXTURES, "/r18-ci")
            results = redox(config, bundle, folder, "/r18-ci")
            report = assess(ROOT, "redox", folder/"driver-a", source, folder, FIXTURES, results, config, started)
            (folder/"qualification.json").write_text(json.dumps(report, indent=2)+"\n")
            if not (report["output_correct"] and report["self_correct"]):
                raise ValueError("Redox native qualification failed")
            print(json.dumps(dict(target="redox", kernel=report["kernel"],
                                  output_correct=True, self_correct=True, generations=report["generations"])))
        finally:
            if console.exists():
                shutil.copyfile(console, folder/"redox-console.txt")
            try:
                monitor(str(sock), "quit")
            except (OSError, TimeoutError):
                if pidfile.exists():
                    pid = int(pidfile.read_text())
                    command = Path("/proc/"+str(pid)+"/cmdline")
                    if command.exists() and str(image).encode() in command.read_bytes():
                        os.kill(pid, signal.SIGTERM)


if __name__ == "__main__":
    main()
