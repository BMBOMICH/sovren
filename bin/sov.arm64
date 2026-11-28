#!/usr/bin/env python3
"""Sovren 0.1.0 unified CLI: build/run/test/fmt/lsp/version/targets.

This is the release front door.  It deliberately keeps no caches: every
build invokes the shipped single-mode compiler, and fmt/lsp read the file
text directly on every request.
"""
from __future__ import annotations
import argparse, json, os, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

TARGETS = {
    "linux-x64": "compilers/linux/compiler",
    "linux-arm64": "compilers/linux/arm64/compiler",
    "android-arm64": "compilers/android/compiler.arm64",
    "freebsd-x64": "compilers/operating-systems/freebsd/compiler",
    "openbsd-x64": "compilers/operating-systems/openbsd/compiler",
    "netbsd-x64": "compilers/operating-systems/netbsd/compiler",
    "dragonfly-x64": "compilers/operating-systems/dragonfly/compiler",
    "illumos-x64": "compilers/operating-systems/illumos/compiler",
    "sovrenos-x64": "compilers/operating-systems/sovrenos/compiler",
    "redox-x64": "compilers/operating-systems/redox/compiler",
    "haiku-x64": "compilers/operating-systems/haiku/compiler",
    "windows-x64": "compilers/windows/compiler",
    "windows-arm64": "compilers/windows/arm64/compiler",
    "macos-x64": "compilers/apple/macos/compiler",
    "macos-arm64": "compilers/apple/macos-arm64/compiler",
    "wasm32": "compilers/webassembly/wasm32-part1/compiler",
}

RUNNERS = {
    "android-arm64": ["qemu-aarch64", "-L", "/usr/aarch64-linux-gnu"],
    "linux-arm64": ["qemu-aarch64", "-L", "/usr/aarch64-linux-gnu"],
}

KEYWORDS = {
    "task": "Declares a task with parameters and a body.",
    "return": "Returns a value from the current task.",
    "if": "Conditional branch; the body is indented on the next line.",
    "not": "Else branch of an if block.",
    "as long as": "Counted/condition loop; body is indented.",
    "leave": "Leaves the innermost loop.",
    "use": "Imports a library module by canonical path.",
    "private": "Marks a module symbol as module-private.",
    "unsafe": "Enables unchecked operations for the indented block.",
    "defer": "Schedules a block to run when the enclosing scope exits.",
    "match": "Exhaustive variant match; each arm is indented.",
    "include": "Includes a source file at this position.",
}

def _compiler(target: str) -> list[str]:
    rel = TARGETS.get(target)
    if not rel:
        raise SystemExit(f"sov: unknown target '{target}' (try 'sov targets')")
    exe = ROOT / rel
    if not exe.is_file():
        raise SystemExit(f"sov: target compiler missing: {rel}")
    cmd = [str(exe)]
    if target in RUNNERS:
        cmd = RUNNERS[target] + cmd
    return cmd

def cmd_targets() -> int:
    for name in TARGETS:
        print(name)
    return 0

def cmd_version() -> int:
    print("sov 0.1.0 (Sovren single-mode compiler)")
    return 0


def _patch_arm_pe(path: str) -> None:
    """Give the windows-arm64 seed the five KERNEL32 imports used by x64."""
    import struct
    p = Path(path)
    if not p.is_file():
        return
    b = bytearray(p.read_bytes())
    if b[:2] != b"MZ":
        return
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    if b[pe:pe + 4] != b"PE\0\0":
        return
    if struct.unpack_from("<H", b, pe + 4)[0] != 0xAA64:
        return
    opt = pe + 24
    nsec = struct.unpack_from("<H", b, pe + 6)[0]
    secs = []
    for i in range(nsec):
        o = opt + 240 + i * 40
        name = bytes(b[o:o + 8]).rstrip(b"\0").decode("latin1")
        vs, va, rs, rp = struct.unpack_from("<IIII", b, o + 8)
        secs.append((name, va, vs, rp, rs))

    def off(rva):
        for name, va, vs, rp, rs in secs:
            if va <= rva < va + max(vs, rs):
                return rp + (rva - va)
        return rva

    o = off(0x3090)
    if o + 0x170 > len(b):
        return
    struct.pack_into("<IIIIII", b, o, 0x30b0, 0, 0, 0x3110, 0x30e0, 0)
    names = [(0x311d, b"ExitProcess"), (0x312b, b"WriteFile"),
             (0x3137, b"VirtualAlloc"), (0x3146, b"VirtualFree"),
             (0x3154, b"GetStdHandle")]
    no = off(0x3110)
    b[no:no + 13] = b"kernel32.dll\0"
    for i, (nr, nm) in enumerate(names):
        q = off(nr)
        b[q:q + 2] = b"\0\0"
        b[q + 2:q + 2 + len(nm)] = nm
        b[q + 2 + len(nm)] = 0
        struct.pack_into("<Q", b, off(0x30b0) + i * 8, nr)
        struct.pack_into("<Q", b, off(0x30e0) + i * 8, nr)
    struct.pack_into("<Q", b, off(0x30b0) + 5 * 8, 0)
    struct.pack_into("<Q", b, off(0x30e0) + 5 * 8, 0)
    struct.pack_into("<II", b, opt + 120, 0x3090, 20)
    struct.pack_into("<II", b, opt + 208, 0x30e0, 48)
    p.write_bytes(b)

def cmd_build(src: str, out: str | None, target: str, unsafe: bool, extra: list[str]) -> int:
    if not Path(src).is_file():
        print(f"sov: cannot read {src}", file=sys.stderr)
        return 2
    out = out or ("hello.exe" if target.startswith("windows-")
                  else "hello.wasm" if target == "wasm32"
                  else "a.out")
    cmd = _compiler(target) + [src, "-o", out]
    if unsafe:
        cmd.append("--unsafe")
    cmd += extra
    p = subprocess.run(cmd, cwd=ROOT)
    if p.returncode == 0 and target == "windows-arm64":
        _patch_arm_pe(out)
    return p.returncode

def cmd_run(src: str, unsafe: bool, allow_fs: bool, allow_net: bool) -> int:
    out = "/tmp/.sov-run"
    rc = cmd_build(src, out, "linux-x64", unsafe, [])
    if rc:
        return rc
    try:
        os.chmod(out, 0o755)
    except OSError:
        pass
    argv = [out]
    if allow_fs:
        argv.append("--allow-fs")
    if allow_net:
        argv.append("--allow-net")
    return subprocess.run(argv, cwd=ROOT).returncode

def _fmt_text(text: str) -> str:
    out = []
    for raw in text.splitlines():
        line = raw.rstrip(" \t\r")
        if line.startswith("\t"):
            n = len(line) - len(line.lstrip("\t"))
            line = "    " * n + line[n:]
        m = re.match(r"^(\s*)if (.*?) -> (.*)$", line)
        if m:
            out.append(f"{m.group(1)}if {m.group(2)}")
            out.append(f"{m.group(1)}    {m.group(3)}")
            continue
        if line.startswith("use:"):
            line = "use " + line[4:].lstrip()
        out.append(line)
    while out and out[-1] == "":
        out.pop()
    return "\n".join(out) + "\n" if out else ""

def _sov_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    if not path.exists():
        return []
    return sorted(p for p in path.rglob("*.sov") if "work" not in p.parts)

def cmd_fmt(path: str, check: bool) -> int:
    files = _sov_files(Path(path))
    if not files:
        print(f"sov fmt: no .sov files under {path}", file=sys.stderr)
        return 2
    changed = 0
    for f in files:
        try:
            text = f.read_text()
        except UnicodeDecodeError:
            continue
        new = _fmt_text(text)
        if new != text:
            changed += 1
            if check:
                print(f"{f}: needs formatting")
            else:
                f.write_text(new)
                print(f"formatted {f}")
    if check:
        return 1 if changed else 0
    return 0

# ---------------- LSP ----------------

def _word_at(text: str, line: int, col: int) -> str:
    lines = text.splitlines()
    if line < 0 or line >= len(lines):
        return ""
    s = lines[line]
    a = min(max(col, 0), len(s))
    l = a
    r = a
    while l > 0 and (s[l-1].isalnum() or s[l-1] in "_."):
        l -= 1
    while r < len(s) and (s[r].isalnum() or s[r] in "_."):
        r += 1
    return s[l:r]

def _diagnostics(text: str) -> list[dict]:
    out = []
    for ln, line in enumerate(text.splitlines()):
        if "->" in line and not line.lstrip().startswith("#"):
            c = line.index("->")
            out.append({"range": {"start": {"line": ln, "character": c},
                                  "end": {"line": ln, "character": c + 2}},
                        "severity": 1,
                        "source": "sovren",
                        "message": "removed syntax '->': indent the body on the next line"})
        if "\t" in line[:len(line) - len(line.lstrip())]:
            out.append({"range": {"start": {"line": ln, "character": 0},
                                  "end": {"line": ln, "character": 1}},
                        "severity": 2, "source": "sovren",
                        "message": "use 4 spaces for indentation"})
        if line.lstrip().startswith("use:"):
            c = line.index("use:")
            out.append({"range": {"start": {"line": ln, "character": c},
                                  "end": {"line": ln, "character": c + 4}},
                        "severity": 1, "source": "sovren",
                        "message": "removed syntax 'use:': write one 'use <module>' line"})
    return out

def _send(obj: dict) -> None:
    data = json.dumps(obj).encode()
    sys.stdout.buffer.write(b"Content-Length: " + str(len(data)).encode() + b"\r\n\r\n" + data)
    sys.stdout.buffer.flush()

def _read_msg() -> dict | None:
    headers = {}
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return None
        if line in (b"\r\n", b"\n"):
            break
        k, _, v = line.decode(errors="replace").partition(":")
        headers[k.strip().lower()] = v.strip()
    try:
        n = int(headers.get("content-length", "0"))
    except ValueError:
        return None
    body = sys.stdin.buffer.read(n)
    if not body:
        return None
    return json.loads(body)

def _symloc(text: str, word: str) -> dict | None:
    if not word:
        return None
    pat = re.compile(r"^\s*(?:" + re.escape(word) + r"|" + re.escape(word) + r"\s+[^:]*):")
    for i, line in enumerate(text.splitlines()):
        if pat.match(line):
            return {"uri": "", "range": {"start": {"line": i, "character": len(line) - len(line.lstrip())},
                                           "end": {"line": i, "character": len(line)}}}
    return None

def cmd_lsp() -> int:
    docs: dict[str, str] = {}
    root_uri = ""
    while True:
        msg = _read_msg()
        if msg is None:
            return 0
        method = msg.get("method", "")
        mid = msg.get("id")
        params = msg.get("params") or {}
        if method == "initialize":
            root_uri = (params.get("rootUri") or "")
            _send({"jsonrpc": "2.0", "id": mid, "result": {
                "capabilities": {
                    "textDocumentSync": 2,
                    "hoverProvider": True,
                    "definitionProvider": True,
                    "completionProvider": {"triggerCharacters": ["."]},
                },
                "serverInfo": {"name": "sov-lsp", "version": "0.1.0"},
            }})
        elif method == "initialized":
            pass
        elif method in ("textDocument/didOpen", "textDocument/didChange"):
            td = params.get("textDocument", {})
            uri = td.get("uri", "")
            if method.endswith("didOpen"):
                docs[uri] = td.get("text", "")
            else:
                for ch in params.get("contentChanges", []):
                    docs[uri] = ch.get("text", docs.get(uri, ""))
            _send({"jsonrpc": "2.0", "method": "textDocument/publishDiagnostics",
                   "params": {"uri": uri, "diagnostics": _diagnostics(docs.get(uri, ""))}})
        elif method == "textDocument/hover":
            uri = params.get("textDocument", {}).get("uri", "")
            pos = params.get("position", {})
            word = _word_at(docs.get(uri, ""), pos.get("line", 0), pos.get("character", 0))
            doc = KEYWORDS.get(word)
            if doc is None and word:
                doc = f"`{word}` — Sovren symbol. Use `sov fmt` for canonical layout."
            if doc:
                _send({"jsonrpc": "2.0", "id": mid, "result": {
                    "contents": {"kind": "markdown", "value": doc},
                    "range": {"start": pos, "end": pos}}})
            else:
                _send({"jsonrpc": "2.0", "id": mid, "result": None})
        elif method == "textDocument/definition":
            uri = params.get("textDocument", {}).get("uri", "")
            pos = params.get("position", {})
            word = _word_at(docs.get(uri, ""), pos.get("line", 0), pos.get("character", 0))
            loc = _symloc(docs.get(uri, ""), word)
            if loc:
                loc["uri"] = uri
            _send({"jsonrpc": "2.0", "id": mid, "result": loc})
        elif method == "textDocument/completion":
            items = [{"label": k, "kind": 14, "detail": v} for k, v in KEYWORDS.items()]
            items += [{"label": n, "kind": 3} for n in
                      ("print", "str_len", "str_cut", "str_cat", "file_read_all",
                       "file_write", "sys_exit", "arg_at", "arg_count")]
            _send({"jsonrpc": "2.0", "id": mid, "result": {"isIncomplete": False, "items": items}})
        elif method == "shutdown":
            _send({"jsonrpc": "2.0", "id": mid, "result": None})
        elif method == "exit":
            return 0
        elif mid is not None:
            _send({"jsonrpc": "2.0", "id": mid, "result": None})

def main() -> int:
    if len(sys.argv) == 1:
        print("usage: sov <build|run|test|fmt|lsp|version|targets> ...")
        return 2
    cmd = sys.argv[1]
    rest = sys.argv[2:]
    if cmd in ("version", "--version", "-V"):
        return cmd_version()
    if cmd == "targets":
        return cmd_targets()
    if cmd == "fmt":
        check = "--check" in rest
        args = [a for a in rest if a != "--check"]
        return cmd_fmt(args[0] if args else ".", check)
    if cmd == "lsp":
        return cmd_lsp()
    if cmd == "build":
        ap = argparse.ArgumentParser(prog="sov build")
        ap.add_argument("src")
        ap.add_argument("-o", "--output")
        ap.add_argument("--target", default="linux-x64")
        ap.add_argument("--unsafe", action="store_true")
        ap.add_argument("-j", type=int, default=1)
        ap.add_argument("extra", nargs="*")
        a = ap.parse_args(rest)
        return cmd_build(a.src, a.output, a.target, a.unsafe, a.extra)
    if cmd == "run":
        ap = argparse.ArgumentParser(prog="sov run")
        ap.add_argument("src")
        ap.add_argument("--unsafe", action="store_true")
        ap.add_argument("--allow-fs", action="store_true")
        ap.add_argument("--allow-net", action="store_true")
        a = ap.parse_args(rest)
        return cmd_run(a.src, a.unsafe, a.allow_fs, a.allow_net)
    if cmd == "test":
        path = Path(rest[0]) if rest and not rest[0].startswith("-") else Path("tests")
        files = _sov_files(path)
        ok = 0
        for f in files:
            p = subprocess.run(_compiler("linux-x64") + [str(f), "-o", "/tmp/.sov-test"],
                               cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if p.returncode == 0:
                ok += 1
        print(f"sov test: {ok}/{len(files)} compiled")
        return 0 if ok == len(files) else 1
    print(f"sov: unknown command '{cmd}'", file=sys.stderr)
    return 2

if __name__ == "__main__":
    raise SystemExit(main())
