#!/usr/bin/env python3
"""Sovren 0.1.0 unified CLI: build/run/test/fmt/lsp/version/targets.

This is the release front door.  It deliberately keeps no caches: every
build invokes the shipped single-mode compiler, and fmt/lsp read the file
text directly on every request.
"""
from __future__ import annotations
import argparse, json, os, platform, re, shutil, subprocess, sys, tempfile
from zipfile import BadZipFile
sys.dont_write_bytecode = True
from pathlib import Path

sys.dont_write_bytecode = True
from sov_tooling import cmd_fmt, cmd_lsp, cmd_new, cmd_upgrade, cmd_test, project
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_UPDATE_URL = "https://github.com/BMBOMICH/sovren/releases/download/v0.1.0/sovren-v0.1.0.zip"

TARGETS = {
    "linux-x64": "compilers/linux/compiler",
    "linux-arm64": "compilers/linux/arm64/compiler.arm64",
    "android-arm64": "compilers/android/compiler",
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
    "wasm32": "compilers/webassembly/webassembly-system-interface/compiler",
}

# The native core pins and dispatches installed Linux-hosted engine packs.
# This index supplies names only; it cannot override a core's expected digest.
_PACKS = ROOT / "compilers/drivers/index.json"
PACK_TARGETS = {}
if _PACKS.is_file():
    for _row in json.loads(_PACKS.read_text())["packs"]:
        if _row["host"] == "linux-x64":
            PACK_TARGETS[_row["original_entry"]] = _row["target"]
            TARGETS.setdefault(_row["target"], _row["original_entry"])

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
    os_name = "linux" if sys.platform.startswith("linux") else {"win32": "windows", "darwin": "macos"}.get(sys.platform)
    if cpu and os_name:
        return os_name + "-" + cpu
    raise SystemExit(f"sov: no native compiler for {sys.platform}/{machine}")


def _target(target: str | None) -> str:
    if target == "":
        raise SystemExit("sov: target name must not be empty")
    return ALIASES.get(target, target) if target is not None else _host()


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
    elif host == "linux-x64" and target == "linux-arm64":
        if (ROOT / "compilers/linux/arm64/compiler.hosted").is_file():
            rel = "compilers/linux/arm64/compiler.hosted"
    if host == "linux-x64" and target != host and rel in PACK_TARGETS:
        if not (ROOT / "compilers/linux/compiler").is_file():
            raise SystemExit("sov: target compiler missing: compilers/linux/compiler")
        pack = next(row for row in json.loads(_PACKS.read_text())["packs"]
                    if row["host"] == host and row["original_entry"] == rel)
        pack_path = "compilers/drivers/" + pack["file"]
        if not (ROOT / pack_path).is_file():
            raise SystemExit("sov: target backend missing: " + pack_path)
        return [str(ROOT / "compilers/linux/compiler"), "--target", PACK_TARGETS[rel]]
    if sys.platform != "win32":
        exe = ROOT / rel
        if exe.is_file():
            with exe.open("rb") as stream:
                header = stream.read(20)
            if header.startswith(b"\x7fELF"):
                machine = int.from_bytes(header[18:20], "little")
                if machine == 183 and host != "linux-arm64":
                    runner = ["qemu-aarch64", "-L", "/usr/aarch64-linux-gnu"]
                elif machine == 62 and host == "linux-arm64":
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


def cmd_build(src: str, out: str | None, target: str, flags: list[str], debug: bool = False, jobs: int = 1) -> int:
    source = _source(src)
    default = source.with_suffix(".exe").name if target.startswith("windows-") else "a.out"
    if target == "wasm32":
        default = source.with_suffix(".wasm").name
    output = Path(out or default).resolve()
    worker_flags = ["-j", str(jobs)] if target == "linux-x64" else []
    if debug:
        if target != "linux-x64":
            raise SystemExit("sov: source DWARF currently supports Linux x64 ELF")
        from sov_debug import append_debug
        # Stage the entire image beside the requested destination. A debugger
        # failure cannot replace a previous good executable with a partial file.
        with tempfile.TemporaryDirectory(prefix=".sov-debug-", dir=output.parent) as d:
            stage = Path(d) / "image"
            p = subprocess.run(_compiler(target) + [str(source), "-o", str(stage), *flags, *worker_flags, "--debug-symbols"],
                               cwd=ROOT, capture_output=True)
            if p.returncode:
                sys.stderr.buffer.write(p.stderr)
                sys.stdout.buffer.write(p.stdout)
                return p.returncode
            try:
                append_debug(stage, source, p.stdout, ROOT)
            except (OSError, ValueError) as exc:
                print("sov debug: " + str(exc), file=sys.stderr)
                return 2
            stage.replace(output)
        return 0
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
    from sov_install import validate
    count, profile = validate(ROOT)
    print(f"pinned package: {profile}, {count} library sources", flush=True)
    with tempfile.TemporaryDirectory(prefix="sov-doctor-") as d:
        src = Path(d) / "probe.sov"
        out = Path(d) / ("probe.exe" if sys.platform == "win32" else "probe")
        src.write_text("main:\n    return 0\n", encoding="utf-8")
        rc = cmd_build(str(src), str(out), host, [])
        if rc:
            return rc
        expected = b"MZ" if sys.platform == "win32" else b"\x7fELF" if host.startswith("linux-") else None
        if not out.is_file() or expected is not None and not out.read_bytes().startswith(expected):
            print("sov: compiler did not emit the native image format", file=sys.stderr)
            return 2
        return subprocess.run([str(out)], timeout=15).returncode


def cmd_repl(script: str | None, target: str, flags: list[str]) -> int:
    """Evaluate one expression or statement per line in a fresh native process.

    Imports persist for the session. Program state does not: this is the same
    expression REPL as repl.sov, using the installed host compiler and private
    temporary files on both Windows and POSIX.
    """
    if target != _host():
        raise ValueError("the REPL requires the host target")
    interactive = script is None and sys.stdin.isatty()
    stream = open(script, encoding="utf-8") if script and script != "-" else sys.stdin
    imports, failed = [], False
    try:
        if interactive:
            print("Sovren. One expression or statement per line; use name imports a library; :quit leaves.")
        with tempfile.TemporaryDirectory(prefix="sov-repl-") as directory:
            source = Path(directory) / "input.sov"
            image = Path(directory) / ("program.exe" if sys.platform == "win32" else "program")
            while True:
                if interactive:
                    print("sovren> ", end="", flush=True)
                line = stream.readline()
                if not line:
                    break
                line = line.strip()
                if line in (":quit", "quit", "exit"):
                    break
                if not line or line.startswith("#"):
                    continue
                if line == ":help":
                    print("Enter an expression, a single statement, or use <module>. :quit exits. Imports persist; values do not.")
                    continue
                importing = line.startswith("use ")
                variants = ["return 0"] if importing else ["print " + line, line]
                diagnostics = b""
                for statement in variants:
                    header = imports + ([line] if importing else [])
                    source.write_text("\n".join([*header, "main:", "    " + statement, ""]), encoding="utf-8")
                    image.unlink(missing_ok=True)
                    result = subprocess.run(_compiler(target) + [str(source), "-o", str(image), *flags],
                                            cwd=ROOT, capture_output=True)
                    diagnostics = result.stderr or result.stdout
                    if result.returncode == 0 and image.is_file():
                        break
                else:
                    failed = True
                    sys.stderr.buffer.write(diagnostics or b"sov repl: compilation failed\n")
                    continue
                if importing:
                    imports.append(line)
                    print("ok", flush=True)
                else:
                    result = subprocess.run([str(image)], capture_output=True)
                    sys.stdout.buffer.write(result.stdout)
                    sys.stdout.buffer.flush()
                    sys.stderr.buffer.write(result.stderr)
                    if result.returncode:
                        failed = True
                        print("sov repl: program exited " + str(result.returncode), file=sys.stderr)
        return int(failed and not interactive)
    finally:
        if stream is not sys.stdin:
            stream.close()


def _program_options(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("src", nargs="?")
    ap.add_argument("--target")
    ap.add_argument("-g", "--debug", action="store_true")
    ap.add_argument("--unsafe", action="store_true")
    ap.add_argument("--allow-fs", action="store_true")
    ap.add_argument("--allow-net", action="store_true")


def main() -> int:
    argv = sys.argv[1:]
    if not argv:
        print("usage: sovren <new|init|build|run|check|test|fmt|doctor|repl|lsp|upgrade|targets|version> ...")
        return 0
    cmd, *rest = argv
    if cmd in ("-h", "--help", "help"):
        argparse.ArgumentParser(prog="sovren", add_help=False).parse_args(rest)
        print("usage: sovren <new|init|build|run|check|test|fmt|doctor|repl|lsp|upgrade|targets|version> ...")
        return 0
    if cmd in ("--version", "version", "targets", "doctor", "lsp"):
        argparse.ArgumentParser(prog="sov " + cmd).parse_args(rest)
    if cmd in ("--version", "version"):
        return cmd_version()
    if cmd == "targets":
        return cmd_targets()
    if cmd == "doctor":
        return cmd_doctor()
    if cmd in ("new", "init"):
        ap = argparse.ArgumentParser(prog="sov " + cmd)
        ap.add_argument("path", nargs="?", default=".")
        a = ap.parse_args(rest)
        try:
            return cmd_new(a.path, existing=cmd == "init")
        except (OSError, ValueError) as exc:
            print("sov " + cmd + ": " + str(exc), file=sys.stderr)
            return 2
    if cmd == "upgrade":
        # Opt out before parsing flags, inspecting disk or opening a socket.
        if os.environ.get("SOVREN_NO_UPDATE") == "1":
            print("sovren: updates disabled by SOVREN_NO_UPDATE=1")
            return 0
        ap = argparse.ArgumentParser(prog="sov upgrade")
        ap.add_argument("--bundle", type=Path, help="verify/install a local pinned CI ZIP without network I/O")
        ap.add_argument("--url", default=os.environ.get("SOVREN_UPDATE_URL") or DEFAULT_UPDATE_URL)
        ap.add_argument("--sha256", default=os.environ.get("SOVREN_UPDATE_SHA256"))
        ap.add_argument("--prefix", default=str(Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".local")))) + ("/Sovren" if sys.platform == "win32" else ""))
        ap.add_argument("--check", action="store_true")
        a = ap.parse_args(rest)
        try:
            return cmd_upgrade(a.url, a.sha256, a.prefix, a.check, a.bundle)
        except (OSError, ValueError, KeyError, TypeError, BadZipFile) as exc:
            print("sov upgrade: " + str(exc), file=sys.stderr)
            return 2
    if cmd == "fmt":
        ap = argparse.ArgumentParser(prog="sov fmt")
        ap.add_argument("path", nargs="?", default=".")
        ap.add_argument("--check", action="store_true")
        a = ap.parse_args(rest)
        return cmd_fmt(a.path, a.check)
    if cmd == "lsp":
        return cmd_lsp()
    if cmd == "repl":
        ap = argparse.ArgumentParser(prog="sov repl")
        ap.add_argument("script", nargs="?")
        ap.add_argument("--target")
        ap.add_argument("--unsafe", action="store_true")
        ap.add_argument("--allow-fs", action="store_true")
        ap.add_argument("--allow-net", action="store_true")
        a = ap.parse_args(rest)
        return cmd_repl(a.script, _target(a.target), _flags(a.unsafe, a.allow_fs, a.allow_net))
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
        if a.src is None:
            try:
                base, config, source = project()
            except (OSError, ValueError) as exc:
                ap.error(str(exc))
            a.src = str(source)
            if a.target is None:
                a.target = config.get("target")
        target = _target(a.target)
        if cmd == "run":
            if a.debug:
                ap.error("use sov build -g, then launch gdb/lldb on its output")
            return cmd_run(a.src, target, flags, guest)
        if cmd == "check":
            with tempfile.TemporaryDirectory(prefix="sov-check-") as d:
                return cmd_build(a.src, str(Path(d) / "image"), target, flags, a.debug)
        if a.j < 1 or a.j > 2147483647:
            ap.error("-j needs a positive worker count within the 32-bit range")
        if a.j != 1 and target != "linux-x64":
            ap.error("cold parallel builds currently require the linux-x64 compiler")
        return cmd_build(a.src, a.output, target, flags, a.debug, a.j)
    if cmd == "test":
        ap = argparse.ArgumentParser(prog="sov test")
        ap.add_argument("path", type=Path, nargs="?", default=Path("tests"))
        ap.add_argument("--target")
        ap.add_argument("--json", type=Path)
        ap.add_argument("--timeout", type=float, default=10)
        a = ap.parse_args(rest)
        try:
            target = _target(a.target)
            runner = RUNNERS.get(target, []) if target != _host() else []
            if target != _host() and not runner:
                raise ValueError("no test runner for " + target)
            return cmd_test(a.path, _compiler(target), runner, a.json, a.timeout)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print("sov test: " + str(exc), file=sys.stderr)
            return 2
    print(f"sov: unknown command '{cmd}'", file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print("sov: " + str(exc), file=sys.stderr)
        raise SystemExit(2)
    except KeyboardInterrupt:
        print(file=sys.stderr)
        raise SystemExit(130)
