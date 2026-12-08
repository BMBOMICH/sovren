#!/usr/bin/env python3
"""Independent GNU assembler controls for the contention worker opcode check."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

from agent2_contention import atomic_xadd64_at


def verify():
    registers = ("rax", "rcx", "rdx", "rbx", "rsp", "rbp", "rsi", "rdi",
                 "r8", "r9", "r10", "r11", "r12", "r13", "r14", "r15")
    addresses = ("[rbx]", "[rbp]", "[r13]", "[rsp]", "[r12]", "[rsi+32]",
                 "[rbx+12345678]", "[rsp+rax*8+16]", "[r12+r15*4-128]",
                 "[rip+12]", "[rax*4+4096]", "[r15+r14*2+2147483647]")
    statements = [f"lock xadd QWORD PTR {address},{register}"
                  for register in registers for address in addresses]
    source = ".intel_syntax noprefix\n.text\n"
    for index, statement in enumerate(statements):
        source += f"atomic_case_{index:03d}:\n {statement}\n"
    source += "atomic_end:\n"
    rows = []
    rejected = 0
    with tempfile.TemporaryDirectory(prefix="sov-atomic-opcodes-") as td:
        d = Path(td)
        (d / "controls.s").write_text(source)
        subprocess.run(["as", "--64", d / "controls.s", "-o", d / "controls.o"], check=True)
        subprocess.run(["objcopy", "-O", "binary", "-j", ".text", d / "controls.o", d / "controls.bin"], check=True)
        symbols = subprocess.check_output(["nm", "-n", d / "controls.o"], text=True)
        offsets = {name: int(at, 16) for at, kind, name in (line.split() for line in symbols.splitlines())}
        raw = (d / "controls.bin").read_bytes()
        decoded = subprocess.check_output(["objdump", "-d", "-Mintel", d / "controls.o"], text=True)
        assert len(re.findall(r"\block xadd\b", decoded)) == len(statements)
        high_register_controls = 0
        for index, statement in enumerate(statements):
            start = offsets[f"atomic_case_{index:03d}"]
            end = offsets[f"atomic_case_{index+1:03d}"] if index + 1 < len(statements) else offsets["atomic_end"]
            code = raw[start:end]
            assert atomic_xadd64_at(code, 0) == len(code), (statement, code.hex())
            assert atomic_xadd64_at(b"\x90" + code, 1) == len(code)
            assert atomic_xadd64_at(code, -1) == 0
            for length in range(len(code)):
                assert atomic_xadd64_at(code[:length], 0) == 0, (statement, length)
                rejected += 1
            if code[1] & 4:
                assert bytes.fromhex("f0480fc1") not in code
                high_register_controls += 1
            rows.append(dict(assembly=statement, bytes=code.hex(), decoded_bytes=len(code)))
        for rex in range(0x48, 0x50):
            for modrm in range(0xc0, 0x100):
                assert atomic_xadd64_at(bytes((0xf0, rex, 0x0f, 0xc1, modrm)), 0) == 0
                rejected += 1
        for rex in range(0x40, 0x48):
            assert atomic_xadd64_at(bytes((0xf0, rex, 0x0f, 0xc1, 0x00)), 0) == 0
            rejected += 1
        for prefix in (0, 0xf2, 0xf3):
            assert atomic_xadd64_at(bytes((prefix, 0x48, 0x0f, 0xc1, 0x00)), 0) == 0
            rejected += 1
        for opcode in (0xc0, 0xb1, 0x01):
            assert atomic_xadd64_at(bytes((0xf0, 0x48, 0x0f, opcode, 0x00)), 0) == 0
            rejected += 1
        assert high_register_controls == 96
        versions = {tool: subprocess.check_output([tool, "--version"], text=True).splitlines()[0]
                    for tool in ("as", "objdump", "objcopy")}
    return dict(passed=True, assembled_instructions=len(rows), high_register_controls=high_register_controls,
                rejected_encodings=rejected, source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                tool_versions=versions, rows=rows)


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
