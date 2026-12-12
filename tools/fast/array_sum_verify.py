#!/usr/bin/env python3
"""Fast native regression checks for the Linux x86-64 backend."""
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SEED = ROOT / "compilers/linux/compiler"
COMPILER_SOURCE = ROOT / "tools/fast/native_core.sov"
ARRAY_TEST = ROOT / "tests/exec/array_sum.sov"
ARRAY_100M_TEST = ROOT / "tests/exec/array_sum_100m.sov"
EXPECTED = "\n".join(
    [str(n * (n + 1) // 2) for n in range(17)]
    + ["-7", "-9223372036854775808"]
)


def run(command):
    return subprocess.run(
        [str(part) for part in command],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
    )


def main():
    if not SEED.is_file():
        raise SystemExit(f"missing Linux compiler seed: {SEED}")
    with tempfile.TemporaryDirectory(prefix="sovren-fast-") as temp:
        compiler = Path(temp) / "compiler"
        binary = Path(temp) / "array_sum"
        perf_binary = Path(temp) / "array_sum_100m"
        run([SEED, COMPILER_SOURCE, "-o", compiler, "--unsafe", "--allow-fs"])
        second = Path(temp) / "compiler2"
        run([compiler, COMPILER_SOURCE, "-o", second, "--unsafe", "--allow-fs"])
        assert second.read_bytes() == compiler.read_bytes(), "compiler is not a self-host fixed point"
        compiler.chmod(0o755)
        run([compiler, ARRAY_TEST, "-o", binary])
        binary.chmod(0o755)
        result = run([binary])
        run([compiler, ARRAY_100M_TEST, "-o", perf_binary])
        perf_binary.chmod(0o755)
        perf_result = run([perf_binary])
    actual = result.stdout.rstrip("\n")
    if actual != EXPECTED:
        raise SystemExit(
            "array_sum mismatch\n"
            f"expected: {EXPECTED!r}\n"
            f"actual:   {actual!r}"
        )
    if perf_result.stdout.strip() != "49950000000":
        raise SystemExit(
            "array_sum_100m mismatch\n"
            f"expected: '49950000000'\nactual: {perf_result.stdout!r}"
        )
    print("fast_verify: PASS (array_sum tails, negatives, i64 wraparound, 100M workload)")


if __name__ == "__main__":
    main()
