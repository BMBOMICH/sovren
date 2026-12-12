#!/usr/bin/env python3
"""Canonical execution gate: one workload per row, pinned source/output, native
versus C twin on the same host, fresh process, zero persisted cache.

The manifest (tools/fast/targets/bench_manifest.json) is the only source of
truth for what a row is: source path, exact input size, compiler command,
expected exit status, expected stdout hash, and the twin it is compared with.
A row that has no twin, no pinned hash, or no source is reported UNVERIFIED and
never contributes a number to the summary.

  python3 tools/fast/exec_gate.py            # all verified rows
  python3 tools/fast/exec_gate.py --quick    # tier "core" only
  python3 tools/fast/exec_gate.py --pin      # record stdout hashes for new rows
"""
from __future__ import annotations
import argparse, hashlib, json, shutil, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAN = ROOT / "tools/fast/targets/bench_manifest.json"
TMPROOT = Path("/tmp")
RUNS = 3


def sh(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def exec_once(cmd: list[str], cwd: Path) -> tuple[int, bytes, float]:
    t0 = time.perf_counter()
    p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, timeout=1200)
    return p.returncode, p.stdout, (time.perf_counter() - t0) * 1000


def best(cmd: list[str], cwd: Path) -> tuple[int, bytes, float]:
    rc, out, ms = exec_once(cmd, cwd)
    for _ in range(RUNS - 1):
        rc2, out2, ms2 = exec_once(cmd, cwd)
        if rc2 != rc or out2 != out:
            return rc2, out2, ms2
        ms = min(ms, ms2)
    return rc, out, ms


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--pin", action="store_true")
    ap.add_argument("--json", default="")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    man = json.loads(MAN.read_text())
    rows = man["rows"]
    if a.only:
        rows = [r for r in rows if r["name"] == a.only]
    elif a.quick:
        rows = [r for r in rows if r.get("tier") == "core"]

    tmp = Path(tempfile.mkdtemp(prefix="eg-", dir=str(TMPROOT)))
    results, failures, verified = [], 0, 0
    try:
        for r in rows:
            name = r["name"]
            if r.get("status") != "verified":
                print(f"{name:14s} UNVERIFIED   {r.get('reason', 'not pinned')}")
                results.append({"name": name, "status": "unverified"})
                continue
            src = ROOT / r["source"]
            cc = ROOT / r.get("compiler", "compilers/linux/compiler")
            img = tmp / f"{name}.bin"
            rc, _, err = (0, b"", b"")
            t = subprocess.run([str(cc), str(src), "-o", str(img), *r.get("flags", [])], cwd=str(ROOT),
                               capture_output=True, timeout=600)
            if t.returncode != 0 or not img.is_file():
                print(f"{name:14s} FAIL         compile rc={t.returncode} "
                      f"{t.stderr.decode('utf-8', 'replace').strip()[:60]}")
                failures += 1
                results.append({"name": name, "status": "fail", "why": "compile"})
                continue
            img.chmod(img.stat().st_mode | 0o100)
            crc, cout, cms = best([str(img), *r.get("args", [])], ROOT / r.get("cwd", "."))
            got = sh(cout)
            ok = crc == r.get("expect_rc", 0)
            if r.get("stdout_sha256") and got != r["stdout_sha256"]:
                ok = False
            if a.pin and not r.get("stdout_sha256"):
                r["stdout_sha256"] = got
            twin = r.get("twin", "")
            tms = ratio = None
            twin_status = "n/a"
            if twin and (ROOT / twin).is_file() and shutil.which("gcc"):
                exe = tmp / f"{name}.twin"
                b = subprocess.run(["gcc", "-O3", "-march=native", "-o", str(exe), str(ROOT / twin)],
                                   capture_output=True, timeout=300)
                if b.returncode != 0:
                    twin_status = "build-failed"
                    ok = False
                else:
                    trc, tout, tms = best([str(exe)], ROOT)
                    if trc != 0 or tout != cout:
                        twin_status = "output-mismatch"
                        ok = False
                    else:
                        twin_status = "match"
                        ratio = cms / tms if tms else None
            elif twin:
                twin_status = "missing"
                ok = False
            state = "PASS" if ok else "FAIL"
            if not ok:
                failures += 1
            verified += 1
            rt = f"{ratio:.2f}x gcc" if ratio else "—"
            print(f"{name:14s} {state:12s} sov {cms:8.2f} ms  gcc {(tms if tms else float('nan')):8.2f} ms  "
                  f"{rt:>10s}  twin={twin_status}  out={got[:12]}")
            results.append({"name": name, "status": state.lower(), "sov_ms": round(cms, 3),
                            "gcc_ms": round(tms, 3) if tms else None,
                            "ratio": round(ratio, 3) if ratio else None,
                            "twin": twin_status, "stdout_sha256": got})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if a.pin:
        MAN.write_text(json.dumps(man, indent=2, sort_keys=False) + "\n")
        print(f"pinned stdout hashes into {MAN.relative_to(ROOT)}")
    total = len([r for r in results if r["status"] in ("pass", "fail")])
    print(f"\nROWS {verified} verified / {failures} failing / "
          f"{len([r for r in results if r['status'] == 'unverified'])} unverified "
          f"({total} measured)")
    print("EXEC-GATE " + ("PASS" if failures == 0 else "FAIL"))
    if a.json:
        Path(a.json).write_text(json.dumps(results, indent=2) + "\n")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
