#!/usr/bin/env python3
"""Native Windows install/alias/PE smoke test with bounded child processes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

def sha(data):
    return hashlib.sha256(data).hexdigest()
def input_pins(root):
    # Cover every archive member as well as the verifier itself. Generated
    # documents are real package inputs too; their absence from this identity
    # would silently qualify a different archive after release rendering.
    names = {"release-files.json", "library/stdlib.lock", "install.ps1", "install.sh",
             "tools/install_local.py", "tools/release/archive.py", "tools/release/install.py",
             "tools/verification/native_windows.py", "LICENSE", "README.md", "docs/TARGETS.md",
             "FINAL_VERIFICATION_MATRIX.md", "docs/THREAT_MODEL.md"}
    release = json.loads((root / "release-files.json").read_bytes())
    names.update(release["common"])
    names.update(release["profiles"]["windows-x64"])
    names.update(json.loads((root / "library/stdlib.lock").read_bytes())["files"])
    return {name: sha((root / name).read_bytes()) for name in sorted(names)}

def memory_job():
    import ctypes
    from ctypes import wintypes
    class Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64),
                    ("PerJobUserTimeLimit", ctypes.c_int64), ("LimitFlags", wintypes.DWORD),
                    ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t),
                    ("ActiveProcessLimit", wintypes.DWORD), ("Affinity", ctypes.c_size_t),
                    ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]
    class IO(ctypes.Structure):
        _fields_ = [(name, ctypes.c_uint64) for name in ("ReadOperationCount", "WriteOperationCount",
                    "OtherOperationCount", "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]
    class Extended(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", IO),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    api.CreateJobObjectW.restype = wintypes.HANDLE
    api.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    api.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    api.GetCurrentProcess.restype = wintypes.HANDLE
    handle = api.CreateJobObjectW(None, None)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    limits = Extended()
    limits.BasicLimitInformation.LimitFlags = 0x100 | 0x2000
    limits.ProcessMemoryLimit = 1024 ** 3
    if not api.SetInformationJobObject(handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
        raise ctypes.WinError(ctypes.get_last_error())
    if not api.AssignProcessToJobObject(handle, api.GetCurrentProcess()):
        raise ctypes.WinError(ctypes.get_last_error())
    return handle  # Retain until process exit; children inherit the job.

def run(command):
    process = subprocess.Popen(list(map(str, command)), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
                               creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    try:
        stdout, stderr = process.communicate(timeout=15)
        rc = process.returncode
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2)
        stdout, stderr = process.communicate(timeout=2)
        rc = 124
    return dict(rc=rc, stdout=stdout.decode("utf-8", "replace").replace("\r\n", "\n"),
                stderr=stderr.decode("utf-8", "replace").replace("\r\n", "\n"))

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--powershell", default="powershell.exe")
    a = p.parse_args()
    if os.name != "nt":
        p.error("this verifier must execute natively on Windows")
    job = memory_job()
    root = a.root.resolve(); before = input_pins(root); rows = []
    with tempfile.TemporaryDirectory(prefix="sov-native-windows-") as td:
        d = Path(td); archive = d / "windows.zip"; prefix = d / "install"
        result = run([sys.executable, "-B", root / "tools/release/archive.py",
                      "--profile", "windows-x64", "--output", archive])
        rows.append(dict(name="archive", passed=result["rc"] == 0, result=result))
        archive_sha = sha(archive.read_bytes()) if archive.is_file() else None
        if archive_sha:
            standalone = d / "install.ps1"; standalone.write_bytes((root / "install.ps1").read_bytes())
            result = run([a.powershell, "-NoProfile", "-File", standalone, "-Python", sys.executable,
                          "-Archive", archive, "-Sha256", archive_sha, "-Prefix", prefix])
            rows.append(dict(name="powershell-install", passed=result["rc"] == 0, result=result))
            for alias in ("sov", "sovren"):
                result = run(["cmd.exe", "/d", "/c", prefix / "bin" / (alias + ".cmd"), "--version"])
                rows.append(dict(name=alias, passed=result["rc"] == 0, result=result))
            src = d / "hello.sov"; src.write_text("main:\n    print 42\n    return 0\n")
            image = d / "hello.exe"
            result = run(["cmd.exe", "/d", "/c", prefix / "bin/sov.cmd", "build", src, "-o", image])
            rows.append(dict(name="native-PE-build", passed=result["rc"] == 0 and image.is_file(), result=result))
            if image.is_file():
                result = run([image])
                rows.append(dict(name="native-PE-execute", passed=(
                    result["rc"], result["stdout"], result["stderr"]) == (0, "42\n", ""), result=result))
    after = input_pins(root)
    document = dict(schema=1, kind="native-windows", host=platform.platform(), machine=platform.machine(),
                    commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root).decode().strip(),
                    dirty_state=subprocess.check_output(["git", "status", "--porcelain=v1"], cwd=root).decode(),
                    input_sha256=before, input_drift=before != after, archive_sha256=archive_sha,
                    rows=rows, pass_all=len(rows) == 6 and all(r["passed"] for r in rows) and before == after,
                    memory_limit_bytes=1024 ** 3, memory_enforcement="Windows inherited process job",
                    process_timeout_seconds=15, kill_grace_seconds=2,
                    scope="Native Windows x64 standalone PowerShell ZIP installation, aliases and PE hello")
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")
    print(f"{sum(r['passed'] for r in rows)}/{len(rows)} native Windows checks")
    return 0 if document["pass_all"] else 1
if __name__ == "__main__":
    raise SystemExit(main())
