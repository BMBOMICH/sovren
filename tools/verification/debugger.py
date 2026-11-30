#!/usr/bin/env python3
"""Real GDB sessions for final-location encoding and the shipped compiler.

The assembler oracle validates the DWARF writer independently. It cannot
certify the compiler's optimized location producer. Missing producer data is
a failing requirement, even when task-entry breakpoints and the writer pass.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import struct
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bin"))
from sov_debug import append_debug


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(command, cwd=ROOT):
    process = subprocess.run(list(map(str, command)), cwd=cwd, capture_output=True, timeout=15,
                             env=dict(os.environ, DEBUGINFOD_URLS="", PYTHONDONTWRITEBYTECODE="1"))
    return dict(command=list(map(str, command)), exit=process.returncode,
                stdout=process.stdout.decode("utf-8", "replace"), stderr=process.stderr.decode("utf-8", "replace"),
                stdout_sha256=sha(process.stdout), stderr_sha256=sha(process.stderr))


def phdrs(data):
    offset = struct.unpack_from("<Q", data, 32)[0]
    size, count = struct.unpack_from("<HH", data, 54)
    return data[offset:offset + size * count]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    rows = []
    with tempfile.TemporaryDirectory(prefix="sov-debugger-") as td:
        d = Path(td)
        source, assembly, obj, executable = d / "fixture.sov", d / "oracle.s", d / "oracle.o", d / "oracle"
        source.write_text("main value:\n    x: 40\n    saved: value\n    answer: 42\n    x: x + 2\n    return x\n")
        assembly.write_text(""".text
.global _start,main,sov_line2,sov_line3,sov_line4,sov_line5,sov_line6,sov_restore,sov_end
_start:
    mov $7,%rdi
    call main
    mov %rax,%rdi
    mov $60,%eax
    syscall
main:
    push %rbp
    mov %rsp,%rbp
    push %r12
    sub $8,%rsp
sov_line2:
    mov $40,%r12
sov_line3:
    mov %rdi,-16(%rbp)
sov_line4:
    nop
sov_line5:
    add $2,%r12
sov_line6:
    mov %r12,%rax
sov_restore:
    add $8,%rsp
    pop %r12
    leave
    ret
sov_end:
.section .note.GNU-stack,"",@progbits
""")
        for command in (["as", "--64", assembly, "-o", obj],
                        ["ld", "-pie", "--no-dynamic-linker", "--build-id=none", "-z", "noexecstack", obj, "-o", executable]):
            result = run(command)
            if result["exit"]:
                raise RuntimeError(result)
        names = {}
        symbols = run(["nm", "-n", executable])
        for line in symbols["stdout"].splitlines():
            bits = line.split()
            if len(bits) == 3:
                names[bits[2]] = int(bits[0], 16)
        original = bytearray(executable.read_bytes())
        # The oracle linker provides an independent native code layout. Remove
        # its symbol sections before asking the Sovren writer to add DWARF.
        struct.pack_into("<Q", original, 40, 0)
        struct.pack_into("<HHH", original, 58, 0, 0, 0)
        executable.write_bytes(original)
        entry = names["_start"]
        off = lambda name: names[name] - entry
        location_map = dict(schema=2, code_size=off("sov_end"), tasks=[
            dict(name="main", offset=off("main"), size=off("sov_end") - off("main"), line=1,
                 frame_register=6,
                 statements=[dict(offset=off(label), line=line, column=1) for label, line in
                             (("main", 1), ("sov_line2", 2), ("sov_line3", 3), ("sov_line4", 4),
                              ("sov_line5", 5), ("sov_line6", 6))],
                 locals=[dict(name="x", type="i64", line=2, ranges=[
                     dict(start=off("sov_line3"), end=off("sov_restore"), location=dict(kind="register", value=12))]),
                     dict(name="saved", type="i64", line=3, ranges=[dict(start=off("sov_line4"), end=off("sov_restore"),
                          location=dict(kind="frame_offset", value=-16))]),
                     dict(name="answer", type="i64", line=4, ranges=[dict(start=off("sov_line5"), end=off("sov_restore"),
                          location=dict(kind="constant", value=42))]),
                     dict(name="value", parameter=True, type="i64", line=1, ranges=[dict(start=off("main"), end=off("sov_restore"),
                          location=dict(kind="register", value=5))])])])
        encoded = b"SOVDBG2\n" + json.dumps(location_map).encode()
        append_debug(executable, source, encoded, ROOT)
        first = executable.read_bytes()
        rows.append(dict(name="oracle-program-headers-preserved", passed=phdrs(first) == phdrs(original)))
        gdb = run(["gdb", "-nx", "-q", "-batch", "-ex", "set debuginfod enabled off",
                   "-ex", "set disable-randomization off", "-ex", "directory " + str(d),
                   "-ex", "break fixture.sov:5", "-ex", "run", "-ex", "print x", "-ex", "next",
                   "-ex", "print x", "-ex", "print saved", "-ex", "print value", "-ex", "print answer",
                   "-ex", "continue", executable])
        rows.append(dict(name="oracle-real-GDB-statement-step-and-register-local",
                         passed="$1 = 40" in gdb["stdout"] and "$2 = 42" in gdb["stdout"], result=gdb,
                         scope="independent assembler oracle; DWARF writer only", metadata_sha256=sha(encoded)))
        rows.append(dict(name="oracle-real-GDB-frame-parameter-and-constant-locations",
                         passed=all(value in gdb["stdout"] for value in ("$3 = 7", "$4 = 7", "$5 = 42")),
                         result=gdb, scope="independent assembler oracle; DWARF writer only"))
        executable.write_bytes(original)
        append_debug(executable, source, encoded, ROOT)
        rows.append(dict(name="oracle-DWARF-determinism", passed=executable.read_bytes() == first, image_sha256=sha(first)))
        bad = json.loads(json.dumps(location_map))
        bad["tasks"][0]["locals"][0]["ranges"][0]["end"] = len(first)
        executable.write_bytes(original)
        try:
            append_debug(executable, source, b"SOVDBG2\n" + json.dumps(bad).encode(), ROOT)
            refused = False
        except ValueError:
            refused = True
        rows.append(dict(name="invalid-final-local-range-refused-atomically",
                         passed=refused and executable.read_bytes() == original))
        source.write_text("answer value:\n    total: value + 2\n    print total\n    return total\nmain argc argv:\n    print answer(argc)\n    return 0\n")
        result = run([sys.executable, "-B", ROOT / "bin/sov.py", "build", source, "-g", "-o", executable])
        rows.append(dict(name="shipped-compiler-debug-build", passed=result["exit"] == 0, result=result))
        if result["exit"] == 0:
            info = run(["readelf", "--debug-dump=info", "--debug-dump=decodedline", executable])
            session = run(["gdb", "-nx", "-q", "-batch", "-ex", "set debuginfod enabled off",
                           "-ex", "set disable-randomization off", "-ex", "directory " + str(d),
                           "-ex", "break answer", "-ex", "run", "-ex", "next", "-ex", "info locals",
                           "-ex", "print total", "-ex", "continue", executable])
            rows.append(dict(name="shipped-compiler-task-breakpoint", passed=bool(re.search(
                r"Breakpoint 1, (?:0x[0-9a-f]+ in )?answer \([^)]*\) at fixture\.sov:2", session["stdout"])), result=session))
            rows.append(dict(name="shipped-compiler-optimized-local-locations",
                             passed="DW_TAG_variable" in info["stdout"] and "No symbol" not in session["stderr"]
                             and "No locals" not in session["stdout"] and "total =" in session["stdout"],
                             result=session, scope="required actual compiler producer; oracle evidence cannot satisfy this row"))
            relocated = d / "relocated"
            relocated.mkdir()
            (relocated / source.name).write_bytes(source.read_bytes())
            built = run([sys.executable, "-B", ROOT / "bin/sov.py", "build", relocated / source.name, "-g", "-o", relocated / "image"])
            rows.append(dict(name="shipped-compiler-debug-relocation-determinism", passed=built["exit"] == 0 and
                             (relocated / "image").read_bytes() == executable.read_bytes(), result=built))
    inputs = {name: sha((ROOT / name).read_bytes()) for name in
              ("bin/sov.py", "bin/sov_debug.py", "tools/verification/debugger.py", "compilers/linux/compiler",
               "compilers/drivers/sovren-backend-linux-x64.pack")}
    receipt = dict(schema=1, kind="debugger-qualification", host=platform.platform(), machine=platform.machine(),
                   commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip(),
                   dirty_state=subprocess.check_output(["git", "status", "--porcelain=v1"], cwd=ROOT).decode(),
                   input_sha256=inputs, rows=rows, pass_all=all(row["passed"] for row in rows),
                   scope="ELF64 x64 with actual GDB; PE/Mach-O/Wasm debug formats remain separately unqualified")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(f"{sum(row['passed'] for row in rows)}/{len(rows)} debugger controls")
    return 0 if receipt["pass_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
