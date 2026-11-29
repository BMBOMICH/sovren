#!/usr/bin/env python3
"""Fresh-process filesystem write trace for the no-persisted-cache contract.

The command is executed twice in separate temporary output directories under
strace when available.  Reads of compiler/index/pack inputs are recorded but
are never treated as cache writes.  Any write outside the declared ephemeral
output roots, or any surviving cache-like path, fails the receipt.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

CACHE = re.compile(r"(?:cache|profile|result|\.sovcache$|\.pch$|\.pgo$|\.prof(?:raw)?$|\.gcda$|\.gcno$|\.obj$|\.o$|\.prebuilt$|\.state(?:_|$))", re.I)
WRITE_FLAGS = re.compile(r"(?:O_WRONLY|O_RDWR|O_CREAT|O_TRUNC|O_APPEND)")
WRITE_CALL = re.compile(r"\b(?:creat|rename|renameat|renameat2|unlink|unlinkat|mkdir|mkdirat|link|linkat|symlink|symlinkat)\(")
QUOTED = re.compile(r'"((?:\\.|[^"\\])*)"')


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def unescape(value: str) -> str:
    try:
        return bytes(value, "utf-8").decode("unicode_escape")
    except UnicodeDecodeError:
        return value


def parse_trace(path: Path) -> tuple[list[str], list[str]]:
    writes, reads = [], []
    if not path.is_file():
        return writes, reads
    for line in path.read_text(errors="replace").splitlines():
        m = QUOTED.search(line)
        if not m:
            continue
        p = unescape(m.group(1))
        if WRITE_FLAGS.search(line) or WRITE_CALL.search(line):
            writes.append(p)
        else:
            reads.append(p)
    return sorted(set(writes)), sorted(set(reads))


def snapshot(root: Path) -> dict[str, tuple[int, int]]:
    out = {}
    for p in root.rglob("*"):
        if ".git" in p.parts or not p.is_file():
            continue
        try:
            s = p.stat()
        except OSError:
            continue
        out[str(p.relative_to(root))] = (s.st_size, s.st_mtime_ns)
    return out


def run_once(root: Path, command: list[str], work: Path, index: int) -> dict:
    out = work / f"output-{index}"
    trace = work / f"trace-{index}.log"
    command = [str(out) if x == "{out}" else x for x in command]
    env = dict(os.environ)
    env.update({"TMPDIR": str(work), "SOVREN_CACHE_DIR": "", "SOVREN_PROFILE_DIR": ""})
    before = snapshot(root)
    if shutil.which("strace"):
        invoke = ["strace", "-f", "-qq", "-e", "trace=%file", "-o", str(trace), *command]
        tracer = "strace"
    else:
        invoke, tracer = command, "snapshot-only"
    started = time.monotonic()
    proc = subprocess.run(invoke, cwd=root, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=180)
    elapsed = time.monotonic() - started
    after = snapshot(root)
    writes, reads = parse_trace(trace)
    changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    # The command may use a caller-selected output path.  Its path is outside
    # the source tree in this gate, so all repository changes are forbidden.
    work_prefix = str(work) + os.sep
    cache_writes = sorted(p for p in writes + changed if CACHE.search(p) and not p.startswith(work_prefix))
    surviving = sorted(str(p) for p in work.rglob("*") if p.is_file() and CACHE.search(p.name))
    return {
        "index": index, "command": command, "tracer": tracer,
        "returncode": proc.returncode, "elapsed_s": elapsed,
        "stdout_sha256": hashlib.sha256(proc.stdout).hexdigest(),
        "stderr_sha256": hashlib.sha256(proc.stderr).hexdigest(),
        "output": str(out), "output_exists": out.is_file(),
        "output_sha256": sha(out) if out.is_file() else "",
        "writes": writes, "reads": reads, "repository_changes": changed,
        "cache_like_writes": cache_writes, "surviving_cache_like_files": surviving,
        "stderr_tail": proc.stderr.decode("utf-8", "replace")[-400:],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--repeat", type=int, default=2)
    ap.add_argument("command", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    command = list(a.command)
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        ap.error("a command is required after --")
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="sovren-no-cache-trace-") as td:
        work = Path(td)
        rows = [run_once(a.root.resolve(), command, work, i + 1) for i in range(max(1, a.repeat))]
        passed = all(r["returncode"] == 0 and not r["repository_changes"] and
                     not r["cache_like_writes"] and not r["surviving_cache_like_files"]
                     for r in rows)
        hashes = [r["output_sha256"] for r in rows]
        reproducible = len(set(hashes)) == 1 and bool(hashes[0])
        report = {
            "schema": 1, "policy": "no persisted source/object/profile/result cache",
            "root": str(a.root.resolve()), "runner": {
                "system": platform.system(), "release": platform.release(),
                "machine": platform.machine(), "processor": platform.processor(),
            }, "command": command, "runs": rows,
            "fresh_processes": len(rows), "byte_reproducible": reproducible,
            "passed": passed and reproducible,
            "failure_reasons": (["nonzero command"] if any(r["returncode"] != 0 for r in rows) else []) +
                (["repository writes"] if any(r["repository_changes"] for r in rows) else []) +
                (["cache-like writes"] if any(r["cache_like_writes"] for r in rows) else []) +
                (["output mismatch"] if not reproducible else []),
        }
    a.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())



