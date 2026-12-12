#!/usr/bin/env python3
"""Rehost the maintained ARM64 emitter on Linux x86-64.

Only compiler-process system calls and the host stat layout change. The
AArch64 instruction emitter, output ELF layout and target runtime stay intact.
No binary patching, translation cache, or per-target language mode is involved.
"""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile
ROOT = Path(__file__).resolve().parents[2]
NUMBERS = {222: 9, 233: 28, 215: 11, 63: 0, 57: 3, 80: 5,
           66: 20, 52: 91, 279: 319, 25: 72, 281: 322, 64: 1, 221: 59}

def rehost(text):
    result = []
    for line in text.splitlines(keepends=True):
        # All numeric syscall sites in this source are compiler-host calls.
        # Target syscall instructions are emitted as AArch64 instruction words.
        match = re.search(r'\bsyscall\((\d+),', line)
        if not match or line.lstrip().startswith("#"):
            result.append(line)
            continue
        start, depth, quote, escaped, end = match.end(), 1, None, False, None
        for i in range(start, len(line)):
            ch = line[i]
            if quote:
                if escaped: escaped = False
                elif ch == "\\": escaped = True
                elif ch == quote: quote = None
            elif ch in "'\"": quote = ch
            elif ch == "(": depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    end = i
                    break
        if end is None:
            raise ValueError("unclosed host syscall: " + line)
        number = int(match[1])
        # Host operands may contain nested intrinsics such as peek_i64(...).
        # Only top-level commas separate the six syscall arguments.
        args, mark, level, quoted, escaped = [], start, 0, None, False
        for at in range(start, end):
            char = line[at]
            if quoted:
                if escaped: escaped = False
                elif char == chr(92): escaped = True
                elif char == quoted: quoted = None
            elif char in (chr(34), chr(39)): quoted = char
            elif char == "(": level += 1
            elif char == ")": level -= 1
            elif char == "," and level == 0:
                args.append(line[mark:at].strip())
                mark = at + 1
        args.append(line[mark:end].strip())
        if len(args) != 6:
            raise ValueError("unexpected host syscall arguments: " + line)
        if number in (56, 78, 35):
            if args[0] != "0 - 100":
                raise ValueError("non-AT_FDCWD host call: " + line)
            args = args[1:] + ["0"]
            number = {56: 2, 78: 89, 35: 87}[number]
        elif number == 38:
            if args[0] != "0 - 100" or args[2] != "0 - 100":
                raise ValueError("unexpected renameat: " + line)
            args = [args[1], args[3], "0", "0", "0", "0"]
            number = 82
        else:
            number = NUMBERS.get(number, number)
        line = line[:match.start()] + "syscall(" + str(number) + ", " + ", ".join(args) + ")" + line[end + 1:]
        result.append(line)
    text = "".join(result)
    text = text.replace("peek_i32(sb,16)", "peek_i32(sb,24)")
    return text

def build(output):
    source = rehost((ROOT / "tools/fast/native_core_arm64.sov").read_text())
    with tempfile.TemporaryDirectory(prefix="sov-arm-host-") as td:
        src = Path(td) / "compiler.sov"
        src.write_text(source)
        p = subprocess.run(["timeout", "-k", "2s", "15s",
                            ROOT / "compilers/linux/compiler", src, "-o", output, "--unsafe", "--allow-fs"],
                           cwd=ROOT)
        if p.returncode:
            raise SystemExit(p.returncode)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-o", "--output", type=Path, default=ROOT / "compilers/linux/arm64/compiler.hosted")
    a = ap.parse_args()
    build(a.output)

if __name__ == "__main__":
    main()
