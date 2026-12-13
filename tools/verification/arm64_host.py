#!/usr/bin/env python3
"""Native ARM64 wall-time samples and a guarded-page BTI control pair."""
import argparse
import os
from pathlib import Path
import platform
import statistics
import tempfile

from common import ROOT, constrain, pins, report, run, sha

BTI = r"""
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <sys/auxv.h>
#include <sys/mman.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#ifndef HWCAP2_BTI
#define HWCAP2_BTI (1UL << 17)
#endif
#ifndef PROT_BTI
#define PROT_BTI 0x10
#endif
static int call_leaf(void *code) {
    fflush(NULL);
    pid_t pid = fork();
    int status;
    if (pid < 0) return -1;
    if (pid == 0) {
        /* blr sets call branch type; the leaf returns directly to LR. */
        __asm__ volatile("blr %0" :: "r"(code) : "x30", "memory");
        _exit(0);
    }
    if (waitpid(pid, &status, 0) != pid) return -1;
    return WIFSIGNALED(status) ? -WTERMSIG(status) : WEXITSTATUS(status);
}
int main(void) {
    unsigned long caps = getauxval(AT_HWCAP2);
    printf("hwcap2=%lu\n", caps);
    if (!(caps & HWCAP2_BTI)) return 2;
    size_t page = (size_t)sysconf(_SC_PAGESIZE);
    if (!page || page > 65536) return 3;
    uint32_t *code = mmap(NULL, page, PROT_READ | PROT_WRITE,
                          MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (code == MAP_FAILED) return 4;
    code[0] = 0xd503245f; /* bti c */
    code[1] = 0xd65f03c0; /* ret   */
    __builtin___clear_cache((char *)code, (char *)(code + 2));
    if (mprotect(code, page, PROT_READ | PROT_EXEC | PROT_BTI)) return 5;
    int pad = call_leaf(code);
    int nopad = call_leaf(code + 1);
    printf("pad=%d\nno_pad=%d\n", pad, nopad);
    return pad == 0 && nopad == -4 ? 0 : 6; /* SIGILL on the no-pad control */
}
"""

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--case", choices=("bti", "timing"), required=True)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    constrain()
    before = pins()
    native = platform.system() == "Linux" and platform.machine() == "aarch64"
    rows = [dict(name="native-aarch64-linux", passed=native, machine=platform.machine(),
                 kernel=platform.release(), runner=[])]
    if native:
        cc = ROOT / "compilers/linux/arm64/compiler.arm64"
        with tempfile.TemporaryDirectory(prefix="sov-native-arm64-") as td:
            d = Path(td)
            if args.case == "bti":
                source = d / "bti.c"
                source.write_text(BTI)
                binary = d / "bti"
                build = run(["cc", "-O2", "-Wall", "-Wextra", "-Werror", source, "-o", binary])
                result = run([binary]) if build["rc"] == 0 else None
                emulated = False
                proof_build = build
                if result is not None and result["rc"] == 2:
                    # The runner exposes no HWCAP2_BTI. Re-run the identical
                    # probe under QEMU -cpu max, explicitly labelled emulated.
                    proof_build = run(["cc", "-O2", "-static", "-Wall", "-Wextra", "-Werror", source, "-o", binary])
                    if proof_build["rc"] == 0:
                        result = run(["qemu-aarch64", "-cpu", "max", binary])
                        emulated = True
                passed = bool(result and result["rc"] == 0 and
                              result["stdout"].splitlines()[1:] == ["pad=0", "no_pad=-4"])
                rows.append(dict(name="guarded-page-BTI-enforcement", passed=passed and not emulated, emulated=emulated,
                                 observation_passed=passed,
                                 status="BLOCKED" if emulated else "PASS" if passed else "FAIL",
                                 build=proof_build, execute=result, source_sha256=sha(source.read_bytes()),
                                 scope="QEMU -cpu max emulation; native BTI remains unavailable" if emulated else "native hardware BTI"))
            else:
                cpu = min(os.sched_getaffinity(0))
                os.sched_setaffinity(0, {cpu})
                source = ROOT / "tools/verification/fixtures/ci-hello.sov"
                binary = d / "hello"
                # Verify each fresh output, and sample wall time around the
                # compiler process itself (no timeout executable in the timer).
                from native_fleet import invoke
                hashes = []
                compile_ms, run_ms = [], []
                good = True
                for i in range(11):
                    binary.unlink(missing_ok=True)
                    built = invoke([cc, source, "-o", binary])
                    if built["rc"] or not binary.is_file():
                        rows.append(dict(name="compile-sample", passed=False, result=built))
                        good = False
                        break
                    compile_ms.append(1000 * built["seconds"])
                    hashes.append(sha(binary.read_bytes()))
                    execution = invoke([binary])
                    if (execution["rc"], execution["stdout"], execution["stderr"]) != (0, "42\n", ""):
                        rows.append(dict(name="run-sample", passed=False, result=execution))
                        good = False
                        break
                    run_ms.append(1000 * execution["seconds"])
                rows.append(dict(name="native-fresh-hello-timing",
                                 passed=good and len(set(hashes)) == 1 and len(run_ms) == 11,
                                 pinned_cpu=cpu, compile_ms=compile_ms, run_ms=run_ms,
                                 compile_median_ms=statistics.median(compile_ms) if compile_ms else None,
                                 run_median_ms=statistics.median(run_ms) if run_ms else None,
                                 source_sha256=sha(source.read_bytes()), image_hashes=hashes,
                                 scope="Native runner measurement; no cross-host latency threshold"))
                core = ROOT / "tools/fast/native_core_arm64.sov"
                self_ms = []
                expected = sha(cc.read_bytes())
                good = True
                for i in range(7):
                    binary.unlink(missing_ok=True)
                    built = invoke([cc, core, "-o", binary, "--unsafe", "--allow-fs"])
                    if built["rc"] or not binary.is_file() or sha(binary.read_bytes()) != expected:
                        rows.append(dict(name="self-build-sample", passed=False, result=built))
                        good = False
                        break
                    self_ms.append(1000 * built["seconds"])
                rows.append(dict(name="native-fresh-self-build-timing",
                                 passed=good and len(self_ms) == 7,
                                 pinned_cpu=cpu, self_build_ms=self_ms,
                                 median_ms=statistics.median(self_ms) if self_ms else None,
                                 core_sha256=sha(core.read_bytes()), shipped_sha256=expected))
    return report("native-arm64-" + args.case, rows, args.output, before, native_arm64=native,
                  execution_scope="Native Linux AArch64 only; rejects other hosts")

if __name__ == "__main__":
    raise SystemExit(main())
