#!/usr/bin/env python3
"""Qualify Windows secret allocation, alternate stacks and OS access controls.

Positional arguments select a private compiler and a JSON receipt. New process
handles are checked separately from the trusted handle returned by CreateProcess.
All child sources and images stay beside the receipt.
"""
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/fast"))
from native_windows import memory_job, run
from security_desktop import pe

THREAD = """worker:
    secret a: array(u8,1)
    a[0]: u8(42)
    unsafe:
        p: syscall(9,0,4096,3,34,0 - 1,0)
        syscall(131,0,p,0,0,0,0)
        good: peek_i64(p,16) >= 65536
        syscall(11,p,4096,0,0,0,0)
    return good
main:
    secret a: 42
    total: 0
    repeat 600:
        t: spawn(worker)
        total: total + join(t)
    print total
"""
ALTERNATE = """handler sig:
    secret a: 42
    unsafe:
        print peek_i64(_sov_tls_base(),80) >= peek_i64(_sov_tls_base(),224)
        print peek_i64(_sov_tls_base(),80) < peek_i64(_sov_tls_base(),224) + 65536
        syscall(231,0,0,0,0,0,0)
    return 0
main:
    secret a: 42
    unsafe:
        p: syscall(9,0,4096,3,34,0 - 1,0)
        poke_i64(p,0,addr_of handler)
        syscall(13,11,p,0,8,0,0)
        poke_byte(0,0,1)
"""
HOLD = """main:
    secret a: array(u8,1)
    a[0]: u8(42)
    unsafe:
        print peek_i64(_sov_tls_base(),80)
        print _sov_heap_base()
        p: syscall(9,0,4096,3,34,0 - 1,0)
        syscall(0,0,p,1,0,0,0)
"""


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def disable_debug_privilege():
    """Constrain this verifier to the documented unprivileged boundary."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    advapi.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    class Luid(ctypes.Structure):
        _fields_ = [("low", wintypes.DWORD), ("high", wintypes.LONG)]
    class Privilege(ctypes.Structure):
        _fields_ = [("count", wintypes.DWORD), ("luid", Luid), ("attributes", wintypes.DWORD)]
    advapi.LookupPrivilegeValueW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.POINTER(Luid)]
    advapi.AdjustTokenPrivileges.argtypes = [wintypes.HANDLE, wintypes.BOOL, ctypes.c_void_p,
                                          wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
    token = wintypes.HANDLE()
    if not advapi.OpenProcessToken(kernel.GetCurrentProcess(), 0x28, ctypes.byref(token)):
        raise ctypes.WinError(ctypes.get_last_error())
    value = Privilege()
    value.count = 1
    if not advapi.LookupPrivilegeValueW(None, "SeDebugPrivilege", ctypes.byref(value.luid)):
        raise ctypes.WinError(ctypes.get_last_error())
    previous = Privilege()
    size = wintypes.DWORD()
    if not advapi.AdjustTokenPrivileges(token, False, ctypes.byref(value), ctypes.sizeof(previous),
                                       ctypes.byref(previous), ctypes.byref(size)):
        raise ctypes.WinError(ctypes.get_last_error())
    # This process exits after the check, so the desktop app's token is untouched.
    result = ctypes.get_last_error()
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle(token)
    return dict(requested_enabled=False, previous_enabled=bool(previous.attributes & 2), result=result)


def access_control(image):
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    api.OpenProcess.restype = wintypes.HANDLE
    api.CloseHandle.argtypes = [wintypes.HANDLE]
    api.GetCurrentProcess.restype = wintypes.HANDLE
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    psapi.QueryWorkingSetEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
    psapi.QueryWorkingSetEx.restype = wintypes.BOOL
    process = subprocess.Popen([str(image)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    lines = queue.Queue()

    def read():
        try:
            lines.put([process.stdout.readline(), process.stdout.readline()])
        except BaseException as error:
            lines.put(error)

    threading.Thread(target=read, daemon=True).start()
    try:
        output = lines.get(timeout=10)
        if isinstance(output, BaseException):
            raise output
        addresses = [int(line) for line in output]
        controls = []
        for name, rights, allowed in [
            ("limited-query", 0x1000, True), ("synchronize", 0x100000, True),
            ("create-thread", 2, False), ("vm-operation", 8, False),
            ("vm-read", 16, False), ("vm-write", 32, False), ("duplicate-handle", 64, False),
            ("create-process", 128, False), ("set-quota", 256, False),
            ("set-information", 512, False), ("suspend-resume", 2048, False),
            ("write-dacl-as-owner", 0x40000, False), ("replace-owner", 0x80000, False),
        ]:
            ctypes.set_last_error(0)
            handle = api.OpenProcess(rights, False, process.pid)
            error = ctypes.get_last_error()
            if handle:
                api.CloseHandle(handle)
            controls.append(dict(name=name, rights=rights, opened=bool(handle), error=error,
                                 passed=bool(handle) if allowed else not handle and error == 5))

        class WorkingSet(ctypes.Structure):
            _fields_ = [("address", ctypes.c_void_p), ("attributes", ctypes.c_size_t)]

        pages = (WorkingSet * len(addresses))()
        for page, address in zip(pages, addresses):
            page.address = address
        queried = bool(psapi.QueryWorkingSetEx(int(process._handle), ctypes.byref(pages), ctypes.sizeof(pages)))
        locked = [dict(address=address, attributes=int(page.attributes),
                       valid=bool(page.attributes & 1), locked=bool(page.attributes & (1 << 22)))
                  for address, page in zip(addresses, pages)]
        stdout, stderr = process.communicate(b"x", timeout=10)
        return dict(controls=controls, working_set_queried=queried, pages=locked,
                    rc=process.returncode, stdout=stdout.decode(), stderr=stderr.decode(),
                    passed=all(row["passed"] for row in controls) and queried
                    and all(row["valid"] and row["locked"] for row in locked)
                    and process.returncode == 0 and not stdout and not stderr)
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate(timeout=2)


def main():
    if os.name != "nt":
        raise SystemExit("Native Windows execution required")
    compiler = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "compilers/windows/compiler.exe"
    output = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else ROOT / "native-windows-secrets.json"
    os.chdir(ROOT)
    job = memory_job()
    privilege = disable_debug_privilege()
    rows = []
    with tempfile.TemporaryDirectory(prefix="sov-win-secret-", dir=output.parent) as directory:
        tmp = Path(directory)
        cases = [
            ("aggregate", "main:\n    secret a: array(u8,1)\n    a[0]: u8(42)\n    print 42\n", "42\n", 0),
            ("scalar", "main:\n    secret a: 42\n    print 42\n", "42\n", 0),
            ("fault-cleanup", "main:\n    secret a: 42\n    unsafe:\n        poke_byte(0,0,1)\n", "", 78),
            ("alternate-stack-handler", ALTERNATE, "1\n1\n", 0),
            ("thread-isolation-and-retirement", THREAD, "600\n", 0),
            ("process-access-and-locked-pages", HOLD, "", 0),
        ]
        for name, source, stdout, rc in cases:
            path = tmp / (name + ".sov")
            image = tmp / (name + ".exe")
            path.write_text(source, encoding="utf-8")
            build = run([compiler, path, "-o", image])
            execute = access_control(image) if name == "process-access-and-locked-pages" and build["rc"] == 0 else run([image]) if build["rc"] == 0 else None
            passed = build["rc"] == 0 and execute is not None
            if passed:
                passed = execute["passed"] if "passed" in execute else (execute["rc"], execute["stdout"], execute["stderr"]) == (rc, stdout, "")
            row = dict(name=name, source_sha256=sha(path), build=build, execute=execute,
                       hardening=pe(image) if image.exists() else None, passed=passed)
            rows.append(row)
            print(name, "PASS" if passed else "FAIL", flush=True)
    report = dict(compiler_sha256=sha(compiler), execution="native Windows", debug_privilege=privilege,
                  verifier_sha256=sha(Path(__file__)), cases=rows, pass_all=all(row["passed"] for row in rows),
                  boundary="Denies new unprivileged inspection/injection/DACL handles. Trusted existing handles and enabled debug privilege are outside this boundary. WER excludes locked regions; worker alternate stacks are private and retired.")
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0 if report["pass_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
