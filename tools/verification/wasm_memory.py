#!/usr/bin/env python3
"""Exercise statically lowered memory protection using native instruction fixtures.

Every profile must execute permitted memory accesses and reject guard, freed,
read-only and private-runtime addresses. Assembly supplies the stack, REP,
SIMD and atomic instructions independently of frontend optimization.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/fast"))
from build_wasm_direct import PROFILES
from port_wasm import build_driver
from wasm_language import sha


def run(command):
    p = subprocess.run(list(map(str, command)), cwd=ROOT, capture_output=True, timeout=20)
    return dict(rc=p.returncode, stdout=p.stdout.decode(errors="replace"), stderr=p.stderr.decode(errors="replace"))


SETUP = """
.intel_syntax noprefix
.global _start
.text
_start:
    endbr64
    mov eax, 9
    xor edi, edi
    mov esi, 12288
    xor edx, edx
    mov r10d, 34
    mov r8, -1
    xor r9d, r9d
    syscall
    test rax, rax
    js failed
    mov r12, rax
    mov eax, 10
    lea rdi, [r12 + 4096]
    mov esi, 4096
    mov edx, 3
    syscall
    test rax, rax
    jne failed
    mov qword ptr [r12 + 4096], 42
"""
END = """
    mov eax, 60
    xor edi, edi
    syscall
failed:
    mov eax, 60
    mov edi, 99
    syscall
.section .note.GNU-stack,"",@progbits
"""
CASES = {
    "middle-read-write": ("mov rax, [r12 + 4096]\ncmp rax, 42\njne failed", False),
    "low-read": ("mov rax, [r12]", True),
    "high-write": ("mov [r12 + 8192], rax", True),
    "cross-page": ("mov rax, [r12 + 8191]", True),
    "high-alias": ("mov rax, 4294967296\nadd rax, r12\nmov rax, [rax + 4096]", True),
    "metadata-write": ("mov rax, 83886080\nmov byte ptr [rax], 11", True),
    "context-write": ("mov rax, 67108864\nmov [rax], r12", True),
    "dispatch-write": ("mov rax, 33554432\nmov [rax], r12", True),
    "code-write": ("lea rax, [rip + _start]\nmov byte ptr [rax], 0", True),
    "guard-push": ("lea rsp, [r12 + 4096]\npush rax", True),
    "guard-pop": ("lea rsp, [r12 + 8192]\npop rax", True),
    "rep-read": ("lea rsi, [r12 + 8192]\nlea rdi, [r12 + 4104]\nmov ecx, 1\nrep movsq", True),
    "rep-write": ("lea rdi, [r12 + 8192]\nmov ecx, 1\nrep stosq", True),
    "vector-read": ("movdqu xmm0, [r12 + 8184]", True),
    "vector-write": ("pxor xmm0, xmm0\nmovdqu [r12 + 8184], xmm0", True),
    "atomic-write": ("mov eax, 1\nlock xadd [r12 + 8192], rax", True),
    "read-only-read": ("mov eax, 10\nlea rdi, [r12 + 4096]\nmov esi, 4096\nmov edx, 1\nsyscall\ntest rax, rax\njne failed\nmov rax, [r12 + 4096]", False),
    "read-only-write": ("mov eax, 10\nlea rdi, [r12 + 4096]\nmov esi, 4096\nmov edx, 1\nsyscall\nmov qword ptr [r12 + 4096], 7", True),
    "unmapped-read": ("mov eax, 11\nmov rdi, r12\nmov esi, 12287\nsyscall\ntest rax, rax\njne failed\nmov rax, [r12 + 4096]", True),
    "deny-executable": ("mov eax, 10\nlea rdi, [r12 + 4096]\nmov esi, 4096\nmov edx, 7\nsyscall\ntest rax, rax\njns failed", False),
    "deny-table-protection": ("mov eax, 10\nmov edi, 83886080\nmov esi, 4096\nmov edx, 3\nsyscall\ntest rax, rax\njns failed", False),
    "syscall-write-guard": ("mov eax, 0\nxor edi, edi\nlea rsi, [r12 + 8192]\nmov edx, 1\nsyscall\nmov rax, [r12 + 8192]", True),
}


def main():
    output = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "wasm-memory.json"
    rows = []
    with tempfile.TemporaryDirectory(prefix="sov-wasm-memory-") as directory:
        tmp = Path(directory)
        oracle = build_driver(tmp)
        for name, (body, trap) in CASES.items():
            source = tmp / "case.S"
            source.write_text(SETUP + body + "\n" + END)
            for command in (["as", source, "-o", tmp / "case.o"],
                            ["ld", "-pie", "--no-dynamic-linker", "-z", "noexecstack", "-z", "relro", "-z", "now", tmp / "case.o", "-o", tmp / "case.elf"]):
                p = run(command)
                assert p["rc"] == 0, p
            for profile, variant in PROFILES.items():
                image = tmp / "case.wasm"
                built = run([oracle, tmp / "case.elf", image, variant])
                assert built["rc"] == 0, (name, profile, built)
                if profile == "webassembly-text":
                    raw = tmp / "raw.wasm"
                    converted = run(["wat2wasm", "--enable-all", image, "-o", raw])
                    assert converted["rc"] == 0, converted
                else:
                    raw = image
                if profile == "component-model":
                    engine = run(["wasmtime", "run", "-O", "memory-reservation=0", raw])
                    trapped = engine["rc"] != 0 and "wasm trap" in engine["stderr"]
                    passed = trapped if trap else (engine["rc"], engine["stdout"], engine["stderr"]) == (0, "", "")
                else:
                    engine = run(["node", "--no-warnings", ROOT / "tools/verification/wasm_engine_probe.mjs", raw, tmp / "stdout"])
                    observed = json.loads(engine["stdout"]) if engine["rc"] == 0 else {}
                    trapped = observed.get("loaded") is True and "RuntimeError" in observed.get("error", "")
                    passed = trapped if trap else observed.get("executed") is True and (observed["rc"], observed["stdout"], observed["stderr"]) == (0, "", "")
                    engine["observed"] = observed
                rows.append(dict(profile=profile, fixture=name, passed=passed, expected_trap=trap,
                                 source_sha256=sha(source), image_sha256=sha(image), build=built, engine=engine))
                if not passed:
                    print("FAILED", profile, name, str(engine)[:1500], flush=True)
    report = dict(schema=1, scope="Assembly instruction fixtures through maintained C oracle, validated engine memory protection",
                  rows=rows, passed=sum(row["passed"] for row in rows), total=len(rows), pass_all=all(row["passed"] for row in rows))
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: report[key] for key in ("passed", "total", "pass_all")}))
    return 0 if report["pass_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
