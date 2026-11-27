#!/usr/bin/env python3
"""Capture concrete host and publication boundaries without simulating hosts."""
import argparse
import json
from pathlib import Path
import platform
import shutil
import subprocess
from common import ROOT,constrain,pins,report

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output",required=True,type=Path)
    args=ap.parse_args();constrain();before=pins()
    system=platform.system();machine=platform.machine()
    registry=json.loads((ROOT/"sovren-libraries/registry.json").read_bytes())
    remotes=subprocess.check_output(["git","remote"],cwd=ROOT,text=True).splitlines()
    observation=dict(system=system,machine=machine,kernel=platform.release(),
        native_linux_x64=system=="Linux" and machine in ("x86_64","AMD64"),
        native_linux_arm64=system=="Linux" and machine in ("aarch64","arm64"),
        native_macos=system=="Darwin",
        native_windows=system=="Windows",
        qemu_aarch64=shutil.which("qemu-aarch64"),
        wasm_validator=shutil.which("wasm-validate"),
        library_release_repository_configured=bool(registry["source"].get("repository")),
        git_remote_names=remotes)
    return report("environment-inventory",[dict(name="concrete-host-observation",passed=True)],
        args.output,before,observation=observation,
        scope="Inventory only. Tool availability and emulation do not certify native foreign hardware or publication.")
if __name__=="__main__":raise SystemExit(main())
