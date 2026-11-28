#!/usr/bin/env python3
"""Verify Linux-emitted Mach-O under the macOS kernel on its matching ISA."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import shutil
import struct
import tempfile
from native_fleet import invoke, native_image

def signed_size(path):
    """Read the LC_CODE_SIGNATURE allocation after the signing tool."""
    b=path.read_bytes()
    assert b[:4]==b"\xcf\xfa\xed\xfe"
    count=struct.unpack_from("<I",b,16)[0];at=32
    for _ in range(count):
        kind,length=struct.unpack_from("<II",b,at)
        assert length>=8 and at+length<=len(b)
        if kind==29:
            offset,size=struct.unpack_from("<II",b,at+8)
            assert 0<offset<len(b) and offset+size<=len(b)
            return dict(total_signed_bytes=len(b),signature_offset=offset,
                signature_allocation_bytes=size,bytes_outside_signature=len(b)-size)
        at+=length
    raise AssertionError("signed Mach-O has no LC_CODE_SIGNATURE")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arch", choices=("x86_64", "arm64"), required=True)
    p.add_argument("--artifact", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    digest = hashlib.sha256(a.artifact.read_bytes()).hexdigest()
    expected = a.artifact.with_suffix(".sha256").read_text().strip()
    native = platform.system() == "Darwin" and platform.machine() == a.arch
    container, detail = native_image(a.artifact, "Darwin", a.arch == "arm64")
    report = dict(host=platform.platform(), architecture=platform.machine(), input_sha256=digest,
                  input_matches=digest == expected, native_host=native, container=detail, emitted_signed_size=signed_size(a.artifact) if container else None, passed=False)
    if native and container and digest == expected:
        with tempfile.TemporaryDirectory(prefix="sov-macos-") as td:
            binary = Path(td) / "hello"
            shutil.copyfile(a.artifact, binary)
            binary.chmod(0o755)
            from security_desktop import macho
            report["structural_hardening"] = macho(binary, a.arch)
            display = invoke(["codesign", "-d", "--verbose=4", binary])
            report["hardened_runtime"] = display["rc"] == 0 and "runtime" in display["stderr"]
            sign = invoke(["codesign", "--verify", "--strict", binary])
            verify = invoke(["codesign", "--verify", "--strict", binary]) if sign["rc"] == 0 else None
            execute = invoke([binary]) if verify and verify["rc"] == 0 else None
            report.update(sign=sign, verify=verify, execute=execute,
                          signed_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                          apple_signed_size=signed_size(binary) if sign["rc"]==0 else None,
                          passed=bool(report["hardened_runtime"] and hashlib.sha256(binary.read_bytes()).hexdigest() == digest and execute and (execute["rc"], execute["stdout"], execute["stderr"]) == (0, "42\n", "")))
    a.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))
    return 0 if report["passed"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
