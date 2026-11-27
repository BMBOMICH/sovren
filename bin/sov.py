#!/usr/bin/env python3
"""Sovren 0.1.0 unified CLI: build/run/test/fmt/lsp/version/targets.

This is the release front door.  It deliberately keeps no caches: every
build invokes the shipped single-mode compiler, and fmt/lsp read the file
text directly on every request.
"""
from __future__ import annotations
import argparse, json, os, platform, re, shutil, subprocess, sys, tempfile
sys.dont_write_bytecode = True
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

TARGETS = {
    "linux-x64": "compilers/linux/compiler",
    "linux-arm64": "compilers/linux/arm64/compiler.arm64",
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
    "mod": "Loads a sibling module in its own namespace.",
    "pub": "Exports a module declaration for qualified access.",
    "unsafe": "Enables unchecked operations for the indented block.",
    "defer": "Schedules a block to run when the enclosing scope exits.",
    "match": "Exhaustive variant match; each arm is indented.",
    "include": "Includes a source file at this position.",
}

ALIASES = {"arm64": "linux-arm64", "linux-aarch64": "linux-arm64",
           "linux-x86_64": "linux-x64"}


def _host() -> str:
    machine = platform.machine().lower()
    cpu = {"x86_64": "x64", "amd64": "x64", "aarch64": "arm64", "arm64": "arm64"}.get(machine)
    if cpu and (sys.platform.startswith("linux") or sys.platform == "win32"):
        return ("windows-" if sys.platform == "win32" else "linux-") + cpu
    raise SystemExit(f"sov: no native compiler for {sys.platform}/{machine}")


def _target(target: str | None) -> str:
    return ALIASES.get(target, target) if target else _host()


def _compiler(target: str) -> list[str]:
    rel = TARGETS.get(target)
    if not rel:
        raise SystemExit(f"sov: unknown target '{target}' (try 'sov targets')")
    host = _host()
    runner = []
    if sys.platform == "win32":
        if target != host:
            raise SystemExit(f"sov: no Windows-hosted cross compiler for {target}")
        rel += ".exe"
    elif target in RUNNERS and target != host:
        runner = RUNNERS[target]
    elif host == "linux-arm64" and target not in ("linux-arm64", "android-arm64"):
        runner = ["qemu-x86_64"]
    if runner and not shutil.which(runner[0]):
        raise SystemExit(f"sov: {runner[0]} is needed to build {target} on {host}")
    exe = ROOT / rel
    if not exe.is_file():
        raise SystemExit(f"sov: target compiler missing: {rel}")
    return runner + [str(exe)]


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

def _source(src: str) -> Path:
    p = Path(src).resolve()
    if not p.is_file():
        raise SystemExit(f"sov: cannot read {src}")
    return p


def _flags(unsafe: bool, allow_fs: bool, allow_net: bool) -> list[str]:
    return [k for k, enabled in (("--unsafe", unsafe), ("--allow-fs", allow_fs),
                                ("--allow-net", allow_net)) if enabled]


def cmd_build(src: str, out: str | None, target: str, flags: list[str], jobs: int = 1) -> int:
    source = _source(src)
    default = source.with_suffix(".exe").name if target.startswith("windows-") else "a.out"
    if target == "wasm32":
        default = source.with_suffix(".wasm").name
    output = Path(out or default).resolve()
    worker_flags = ["-j", str(jobs)] if target == "linux-x64" else []
    p = subprocess.run(_compiler(target) + [str(source), "-o", str(output), *flags, *worker_flags],
                       cwd=None if target == _host() and sys.platform != "win32" else ROOT)
    if p.returncode == 0 and target == "windows-arm64" and sys.platform != "win32":
        _patch_arm_pe(str(output))
    return p.returncode


def cmd_run(src: str, target: str, flags: list[str], argv: list[str]) -> int:
    host = _host()
    if target != host:
        raise SystemExit(f"sov: {target} is not the host; build it with --target and use its runner")
    if sys.platform != "win32":
        cmd = _compiler(target) + ["run", str(_source(src)), *flags]
        if argv:
            cmd += ["--", *argv]
        return subprocess.run(cmd).returncode
    with tempfile.TemporaryDirectory(prefix="sov-run-") as d:
        out = Path(d) / "program.exe"
        rc = cmd_build(src, str(out), target, flags)
        return rc or subprocess.run([str(out), *argv]).returncode


def cmd_doctor() -> int:
    host = _host()
    print(f"sovren host: {host}", flush=True)
    compiler = _compiler(host)
    print(f"compiler: {compiler[-1]}", flush=True)
    if sys.platform == "win32":
        with tempfile.TemporaryDirectory(prefix="sov-doctor-") as d:
            src = Path(d) / "probe.sov"
            out = Path(d) / "probe.exe"
            src.write_text("main:\n    return 0\n", encoding="utf-8")
            rc = cmd_build(str(src), str(out), host, [])
            if rc:
                return rc
            if not out.is_file() or not out.read_bytes().startswith(b"MZ"):
                print("sov: compiler did not emit a PE image", file=sys.stderr)
                return 2
            return subprocess.run([str(out)]).returncode
    return subprocess.run([*compiler, "--version"]).returncode


def _fmt_text(text: str) -> str:
    # Whitespace only: the parser diagnoses obsolete syntax.
    lines = [line.rstrip(" \t\r") for line in text.split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines) + "\n" if lines else ""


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

    def add(line, ln, start, width, message, severity=1):
        col = len(line[:start].encode("utf-16-le")) // 2
        out.append({"range": {"start": {"line": ln, "character": col},
                              "end": {"line": ln, "character": col + width}},
                    "severity": severity, "source": "sovren", "message": message})

    for ln, line in enumerate(text.splitlines()):
        indent = len(line) - len(line.lstrip())
        if "\t" in line[:indent]:
            add(line, ln, line.index("\t"), 1, "use spaces for indentation", 2)
        if line[indent:].startswith("use:"):
            add(line, ln, indent, 4, "removed syntax 'use:': write one 'use <module>' line")
        quote, escaped = None, False
        for i, ch in enumerate(line):
            if quote:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == quote:
                    quote = None
                continue
            if ch == "#":
                break
            if ch in ("'", '"'):
                quote = ch
            elif line[i:i + 2] == "->":
                add(line, ln, i, 2, "removed syntax '->': indent the body on the next line")
            elif line[i:i + 2] == ";;":
                add(line, ln, i, 2, "removed syntax ';;': write one statement per line")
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

def _program_options(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("src")
    ap.add_argument("--target")
    ap.add_argument("--unsafe", action="store_true")
    ap.add_argument("--allow-fs", action="store_true")
    ap.add_argument("--allow-net", action="store_true")


def main() -> int:
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help", "help"):
        print("usage: sovren <build|run|check|test|fmt|doctor|lsp|upgrade|targets|version> ...")
        return 0
    cmd, *rest = argv
    if cmd in ("--version", "version"):
        return cmd_version()
    if cmd == "targets":
        return cmd_targets()
    if cmd == "doctor":
        return cmd_doctor()
    if cmd == "upgrade":
        if os.environ.get("SOVREN_NO_UPDATE") == "1":
            print("sovren: updates disabled by SOVREN_NO_UPDATE=1")
            return 0
        print("sovren: no update source configured", file=sys.stderr)
        return 2
    if cmd == "fmt":
        ap = argparse.ArgumentParser(prog="sov fmt")
        ap.add_argument("path", nargs="?", default=".")
        ap.add_argument("--check", action="store_true")
        a = ap.parse_args(rest)
        return cmd_fmt(a.path, a.check)
    if cmd == "lsp":
        return cmd_lsp()
    if cmd in ("build", "check", "run"):
        ap = argparse.ArgumentParser(prog=f"sov {cmd}")
        _program_options(ap)
        if cmd == "build":
            ap.add_argument("-o", "--output")
            ap.add_argument("-j", type=int, default=1)
        guest = []
        if cmd == "run" and "--" in rest:
            stop = rest.index("--")
            guest, rest = rest[stop + 1:], rest[:stop]
        a = ap.parse_args(rest)
        flags = _flags(a.unsafe, a.allow_fs, a.allow_net)
        target = _target(a.target)
        if cmd == "run":
            return cmd_run(a.src, target, flags, guest)
        if cmd == "check":
            with tempfile.TemporaryDirectory(prefix="sov-check-") as d:
                return cmd_build(a.src, str(Path(d) / "image"), target, flags)
        if a.j < 1 or a.j > 2147483647:
            ap.error("-j needs a positive worker count within the 32-bit range")
        if a.j != 1 and target != "linux-x64":
            ap.error("cold parallel builds currently require the linux-x64 compiler")
        return cmd_build(a.src, a.output, target, flags, a.j)
    if cmd == "test":
        ap = argparse.ArgumentParser(prog="sov test")
        ap.add_argument("path", type=Path)
        a = ap.parse_args(rest)
        files = ([a.path] if a.path.is_file() else
                 sorted(set(a.path.glob("test_*.sov")) | set(a.path.glob("*_test.sov"))))
        if not files:
            print("sov test: no test files", file=sys.stderr)
            return 2
        host = _host()
        passed = sum(cmd_run(str(f), host, [], []) == 0 for f in files)
        print(f"sov test: {passed}/{len(files)} passed")
        return 0 if passed == len(files) else 1
    print(f"sov: unknown command '{cmd}'", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
