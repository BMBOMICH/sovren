"""Part 1 gate: automatic scoped arenas, defer, keep/arena_alloc.

Runs the dedicated corpus in tests/autores with the promoted engine.  The two
allocation programs would need hundreds of MiB without cursor reclamation, so
their peak RSS is required to stay under 64 MiB.  No build caches are kept.
"""
from pathlib import Path
import json, os, shutil, subprocess, sys, tempfile

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "tests" / "autores"
ENGINE = Path(os.environ.get("ENGINE", ROOT / "compilers/linux/compiler"))

CASES = {
    "defer_lifo": (
        ["enter", "d2", "d1", "7", "enter", "body", "d2", "d1", "9"], 0, None
    ),
    "defer_scope": (
        ["if-body", "if-defer", "after-if", "0", "loop-defer", "1",
         "loop-defer", "after-loop", "0", "leave-defer", "1",
         "leave-defer", "after-leave"], 0, None
    ),
    "scoped_loop": (["3000000"], 0, 65536),
    "task_churn": (["5000"], 0, 65536),
    "keep_escape": (["67"], 0, None),
    "arena_alloc": (["68"], 0, None),
    "return_survives": (["4"], 0, None),
    "global_escape": (["66"], 0, None),
}


def run(cmd, timeout=60):
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=timeout)


def peak_kb(image, timeout=60):
    """Maximum RSS in KiB: GNU time when present, else RUSAGE_CHILDREN."""
    tm = shutil.which("time") or "/usr/bin/time"
    if shutil.which("time") and Path(tm).exists() and tm != "/usr/bin/time":
        p = run([tm, "-f", "%M", str(image)], timeout=timeout)
        if p.returncode != 0:
            raise AssertionError(f"run failed: {p.returncode} {p.stderr}")
        return int([ln for ln in p.stderr.splitlines() if ln.strip().isdigit()][-1])
    # No GNU time on this host (rootless containers, minimal images): measure the
    # child's peak RSS through a fresh interpreter whose only child is the image,
    # so RUSAGE_CHILDREN reports this run and not earlier ones.  Same units (KiB).
    probe = ("import resource,subprocess,sys;"
             "subprocess.run(sys.argv[1:]);"
             "print(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)")
    p = run([sys.executable, "-c", probe, str(image)], timeout=timeout)
    if p.returncode != 0:
        raise AssertionError(f"run failed: {p.returncode} {p.stderr}")
    vals = [ln for ln in p.stdout.splitlines() if ln.strip().isdigit()]
    return int(vals[-1]) if vals else None


def main():
    assert ENGINE.exists(), f"engine missing: {ENGINE}"
    report = []
    with tempfile.TemporaryDirectory(prefix="sov-autores-") as td:
        td = Path(td)
        for name, (want, want_rc, rss_cap) in CASES.items():
            src = SRC / f"{name}.sov"
            image = td / name
            c = run([str(ENGINE), str(src), "-o", str(image)])
            assert c.returncode == 0, (name, "compile", c.stdout, c.stderr)
            r = run([str(image)])
            lines = r.stdout.splitlines()
            assert r.returncode == want_rc, (name, "rc", r.returncode, r.stderr)
            assert lines == want, (name, lines, want)
            row = {"name": name, "stdout": lines, "rc": r.returncode}
            if rss_cap is not None:
                kb = peak_kb(image)
                assert kb is not None or rss_cap is None, name
                assert kb is not None and kb < rss_cap, (name, "rss", kb, rss_cap)
                row["max_rss_kb"] = kb
            report.append(row)
            print("AUTORES PASS", name, row.get("max_rss_kb", ""), flush=True)
    print(json.dumps({"engine": str(ENGINE), "cases": report}, indent=2))


if __name__ == "__main__":
    main()
