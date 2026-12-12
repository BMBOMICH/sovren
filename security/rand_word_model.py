#!/usr/bin/env python3
"""Recheck the original sampling queries and bounded 64-bit source model."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
PRELUDE = """(set-logic QF_BV)
(define-fun lo32 ((x (_ BitVec 64))) (_ BitVec 64) (bvand x (_ bv4294967295 64)))
(define-fun hi32 ((x (_ BitVec 64))) (_ BitVec 64) (bvlshr x (_ bv32 64)))
(define-fun low-sum ((a (_ BitVec 64)) (b (_ BitVec 64))) (_ BitVec 64)
  (bvadd (lo32 a) (lo32 b)))
(define-fun high-sum ((a (_ BitVec 64)) (b (_ BitVec 64))) (_ BitVec 64)
  (bvadd (bvadd (hi32 a) (hi32 b)) (hi32 (low-sum a b))))
(define-fun wad ((a (_ BitVec 64)) (b (_ BitVec 64))) (_ BitVec 64)
  (bvor (bvshl (high-sum a b) (_ bv32 64)) (lo32 (low-sum a b))))
"""
MASK = """
(declare-const n (_ BitVec 64))
(declare-const x (_ BitVec 64))
(declare-const y (_ BitVec 64))
(define-fun prior () (_ BitVec 64) (wad n (bvnot (_ bv0 64))))
"""
for k in (1, 2, 4, 8, 16, 32):
    prev = "prior" if k == 1 else f"m{k//2}"
    MASK += f"(define-fun m{k} () (_ BitVec 64) (bvor {prev} (bvlshr {prev} (_ bv{k} 64))))\n"
MASK += """
(define-fun m () (_ BitVec 64) m32)
(define-fun v () (_ BitVec 64) (bvand x m))
(define-fun h () (_ BitVec 64) (bvand x (bvnot m)))
"""
MASK_SHAPE = """
(assert (bvuge n (_ bv2 64)))
(assert (or (not (= (bvand m (bvadd m (_ bv1 64))) (_ bv0 64)))
            (bvult m prior)
            (not (bvult (bvlshr m (_ bv1 64)) prior))
            (bvugt v m)))
"""
QUERIES = {
    "checked-half-additions-and-wrap": ("""
(declare-const a (_ BitVec 64))
(declare-const b (_ BitVec 64))
(assert (or (bvugt (low-sum a b) (_ bv8589934590 64))
            (bvugt (high-sum a b) (_ bv8589934591 64))
            (distinct (wad a b) (bvadd a b))))
""", "unsat"),
    "mask-minimal-cover-range": (MASK + MASK_SHAPE, "unsat"),
    "preimage-bijection": (MASK + """
(assert (bvule y m))
(assert (or (not (= (bvor v h) x))
            (not (= (bvand (bvor y h) m) y))
            (not (= (bvand (bvor y h) (bvnot m)) h))))
""", "unsat"),
    "inclusive-signed-range": ("""
(declare-const lo (_ BitVec 64))
(declare-const hi (_ BitVec 64))
(declare-const offset (_ BitVec 64))
(assert (bvslt lo hi))
(define-fun sign () (_ BitVec 64) (_ bv9223372036854775808 64))
(define-fun wide ((v (_ BitVec 64))) (_ BitVec 65) ((_ zero_extend 1) (bvxor v sign)))
(define-fun d () (_ BitVec 65) (bvsub (wide hi) (wide lo)))
(define-fun w () (_ BitVec 65) (bvadd d (_ bv1 65)))
(define-fun span () (_ BitVec 64) (wad (wad hi (bvnot lo)) (_ bv2 64)))
(define-fun sampled () (_ BitVec 64) (wad lo offset))
(assert (bvule ((_ zero_extend 1) offset) d))
(assert (or (distinct span ((_ extract 63 0) w))
            (distinct (= span (_ bv0 64)) (= w (_ bv18446744073709551616 65)))
            (bvslt sampled lo)
            (bvsgt sampled hi)
            (distinct (wide sampled) (bvadd (wide lo) ((_ zero_extend 1) offset)))))
""", "unsat"),
    "deliberately-wrong-wrap-control": ("""
(declare-const a (_ BitVec 64))
(declare-const b (_ BitVec 64))
(assert (distinct (lo32 (low-sum a b)) (bvadd a b)))
""", "sat"),
    "deliberately-broken-mask-control": (MASK.replace("(define-fun m () (_ BitVec 64) m32)",
                                                       "(define-fun m () (_ BitVec 64) m16)")
                                                + MASK_SHAPE, "sat"),
}


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--z3", type=Path, required=True)
    ap.add_argument("--original-proof-dir", type=Path, required=True)
    ap.add_argument("--original-receipt", type=Path, required=True)
    ap.add_argument("--output-dir", type=Path, required=True)
    args = ap.parse_args()
    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=False)
    old = json.loads(args.original_receipt.read_bytes())
    results = []
    for q in old["queries"]:
        source = args.original_proof_dir / f"{q['claim']}.smt2"
        if sha(source) != q["sha256"]:
            raise ValueError(f"original proof identity mismatch: {source}")
        stored = out / source.name
        stored.write_bytes(source.read_bytes())
        results.append((stored, "unsat", "historical query, retained bytes"))
    for name, (query, expect) in QUERIES.items():
        source = out / f"{name}.smt2"
        source.write_text(PRELUDE + query + "\n(check-sat)\n", encoding="utf-8")
        results.append((source, expect, "candidate source model"))
    rows = []
    for source, expected, scope in results:
        cmd = ["timeout", "-k", "2s", "15s", str(args.z3.resolve()), str(source)]
        run = subprocess.run(cmd, capture_output=True, timeout=18)
        stdout = source.with_suffix(".stdout")
        stderr = source.with_suffix(".stderr")
        stdout.write_bytes(run.stdout)
        stderr.write_bytes(run.stderr)
        rows.append({"scope": scope, "command": cmd, "query_sha256": sha(source),
                     "stdout": stdout.name, "stderr": stderr.name, "exit_status": run.returncode,
                     "stdout_sha256": sha(stdout), "stderr_sha256": sha(stderr), "expected": expected,
                     "actual": run.stdout.decode(errors="replace").strip(),
                     "passed": run.returncode == 0 and run.stdout.strip() == expected.encode()})
    counts = []
    for w in range(1, 13):
        reachable = {}
        for n in range(2, (1 << w) + 1):
            k = (n - 1).bit_length()
            if k not in reachable:
                mask = (1 << k) - 1
                reachable[k] = Counter(x & mask for x in range(1 << w))
            each = 1 << (w - k)
            h = reachable[k]
            assert len(h) == 1 << k and set(h.values()) == {each}
            assert 2 * n * each > 1 << w
            counts.append({"word_width": w, "bound": n, "candidate_bits": k,
                           "preimages_per_value": each, "accepted_source_words": n * each})
    assert len(counts) == old["finite_cases"] == 8178
    finite = out / "finite-sampling-counts.json"
    finite.write_text(json.dumps(counts, indent=2) + "\n")
    result = {"z3_sha256": sha(args.z3), "z3_version": subprocess.check_output(
        [args.z3, "--version"], text=True).strip(),
        "matches_original_solver": old["tool_sha256"] == sha(args.z3),
        "source_sha256": sha(ROOT / "library/core/rand.sov"),
        "historical_receipt_sha256": sha(args.original_receipt),
        "finite_cases": len(counts), "finite_counts_sha256": sha(finite),
        "queries": rows, "pass_all": all(row["passed"] for row in rows),
        "uniformity_argument": "For k retained bits, each candidate has 2^(64-k) source words. "
        "For any admitted j, summing (1-n/2^k)^t / 2^k over t>=0 gives 1/n. "
        "n=1 is deterministic and the full-word case uses the source directly.",
        "assumptions": ["Independent uniform 64-bit input words", "i64 two's-complement comparison",
                        "logical bshr and truncating bshl, with shift counts below 64"],
        "remaining": ["OS entropy quality and failure semantics", "universal emitted-code refinement",
                      "constant time and whole-library assurance"]}
    (out / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(f"{sum(row['passed'] for row in rows)}/{len(rows)} queries; {len(counts)} reduced-width preimage cases")
    return 0 if result["pass_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
