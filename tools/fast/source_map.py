#!/usr/bin/env python3
"""Exercise mapped and stream input at EOF page boundaries."""
import argparse
import mmap
import json
import re
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / "compilers/linux/compiler"


def run(*cmd, data=None):
    return subprocess.run(["timeout", "-k", "2s", "15s", *map(str, cmd)],
                          cwd=ROOT, input=data, capture_output=True, timeout=18)



def mapped_inputs(trace, paths):
    """Attribute mmap/read using traced descriptor lifetime, including exec.

    PR_SET_DUMPABLE=0 can prevent /proc/<pid>/fd decoration even while a
    tracer can inspect its own child's syscall arguments. openat/close give
    the descriptor identity directly and retain the same mapping assertion.
    """
    wanted = {str(p): [] for p in paths}
    descriptors = {}
    for line in trace:
        match = re.match(r"^(\d+)\s+(.*)$", line)
        if not match:
            continue
        pid, event = match.groups()
        table = descriptors.setdefault(pid, {})
        opened = re.match(r'openat\([^,]+, ("(?:[^"\\]|\\.)*"), .*\) = (\d+)', event)
        if opened:
            name, fd = opened.groups()
            table[int(fd)] = json.loads(name)
            continue
        closed = re.match(r"close\((\d+)", event)
        if closed:
            table.pop(int(closed.group(1)), None)
            continue
        mapped = re.match(r"mmap\([^,]+, [^,]+, [^,]+, ([^,]+), (\d+)", event)
        read = re.match(r"read\((\d+)", event)
        if mapped or read:
            fd = int(mapped.group(2) if mapped else read.group(1))
            path = table.get(fd)
            if path in wanted:
                wanted[path].append(event)
    for path, events in wanted.items():
        assert any("mmap(" in e and "MAP_PRIVATE|MAP_FIXED" in e and re.search(r"\) = 0x[0-9a-f]+(?:\s|$)", e) for e in events), (path, events)
        assert not any(e.startswith("read(") for e in events), (path, events)
    return wanted


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--arm64", action="store_true", help="run the ARM64 compiler under QEMU")
    args = ap.parse_args()
    runner = ["qemu-aarch64"] if args.arm64 else []
    cc = [*runner, ROOT / "compilers/linux/arm64/compiler.arm64"] if args.arm64 else [CC]
    page = mmap.PAGESIZE
    with tempfile.TemporaryDirectory(prefix="sov-source-map-") as td:
        t = Path(td)
        src, img, log = (t / name for name in ("root.sov", "image", "trace"))
        checked = 0
        for n in (page - 1, page, page + 1, page * 2):
            for eol in (b"\n", b"\r\n", b""):
                v = b'main:\n    print "literal -> ;; text"\n# trailing comment -> ;;'
                v += b" " * (n - len(v) - len(eol)) + eol
                src.write_bytes(v)
                p = run(*cc, src, "-o", img)
                assert p.returncode == 0, p.stderr
                assert src.read_bytes() == v
                mapped_image = img.read_bytes()
                p = run(*cc, "/proc/self/fd/0", "-o", img, data=v)
                assert p.returncode == 0, p.stderr
                assert mapped_image == img.read_bytes()
                p = run(*runner, img)
                assert (p.returncode, p.stdout) == (0, b"literal -> ;; text\n")
                checked += 1
        for text, needle, where in [
            (b"main:\n    a: 2;; a: 3           \n", b"';;'", b":2:9:"),
            (b"main:\n    if 1 -> print 3      \n", b"'->'", b":2:10:"),
        ]:
            src.write_bytes(text)
            p = run(*cc, src, "-o", img)
            assert p.returncode == 2 and needle in p.stderr and where in p.stderr, p.stderr
        src.write_text("".join(f"name_{i}: {i}\n" for i in range(4100))
                       + "main:\n    total: 0\n"
                       + "".join(f"    total: total + name_{i}\n" for i in range(4100))
                       + "    print total\n")
        img.unlink(missing_ok=True)
        p = run(*cc, src, "-o", img)
        if args.arm64:
            assert p.returncode == 2 and b"global symbols (limit 4095)" in p.stderr, p.stderr
            assert not img.exists()
        else:
            assert p.returncode == 0, p.stderr
            p = run(img)
            assert (p.returncode, p.stdout) == (0, f"{sum(range(4100))}\n".encode()), p
        if args.arm64:
            src.write_text("main argc argv:\n    a: 0\n"
                           + "    a: a + argc\n" * 28_000 + "    print a\n")
            p = run(*cc, src, "-o", img, "--unsafe")
            assert p.returncode == 0 and img.is_file(), p.stderr
            for count in (1, 2):
                result = run(*runner, img, *(["arg"] * (count - 1)))
                assert (result.returncode, result.stdout, result.stderr) == (0, f"{28000 * count}\n".encode(), b""), result
            print("ARM64: value metadata grows past the former 74000-value ceiling")
        dep = t / "dep.sov"
        data = b"#" + b"x" * 3_300_000 + b"\nanswer:\n    return 42\n"
        dep.write_bytes(data)
        src.write_text("include dep.sov\nmain:\n    print answer()\n")
        p = run(*cc, src, "-o", img)
        assert p.returncode == 0, p.stderr
        p = run(*runner, img)
        assert (p.returncode, p.stdout) == (0, b"42\n")
        assert dep.read_bytes() == data
        if not args.arm64 and shutil.which("strace"):
            # The small-input path intentionally reads into its arena slice.
            # Trace the large-input policy for both root and imported source.
            src.write_bytes(src.read_bytes() + b"#" + b" " * 65536 + b"\n")
            p = run("strace", "-f", "-yy", "-o", log, "-e", "trace=openat,close,mmap,read", CC, src, "-o", img)
            assert p.returncode == 0, p.stderr
            trace = log.read_text().splitlines()
            mapped_inputs(trace, (src, dep))
            print("strace: root and imported file were privately mapped without read copies")
        src.write_text("include /proc/self/fd/0\nmain:\n    print answer()\n")
        p = run(*cc, src, "-o", img, data=b"answer:\n    return 42\n")
        assert p.returncode == 0, p.stderr
        p = run(*runner, img)
        assert (p.returncode, p.stdout) == (0, b"42\n")
        print("3.3 MB mapped module and streamed module both ran")
    print(f"{checked} page/EOF mapped-vs-pipe pairs and both exact sugar diagnostics passed")


if __name__ == "__main__":
    main()
