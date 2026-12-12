"""Architectural x86 CET qualification in a pinned full-system emulator.

This monitor exercises the CPU's actual CR4.CET/MSR state, shadow-stack page
permissions and #CP vector. Bochs owns instruction enforcement. It neither
instruments guest branch instructions nor substitutes software predicates.
The result is explicitly emulated CPL0 execution, not native Linux IBT.
"""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
REVISION = "6433960d02bedd9717c6db8fbf008ca92b1915b8"
FIXTURE = ROOT / "tests/gates/fixtures/security/cet_emulated.asm"
CASES = ("ibt-valid", "ibt-missing-pad", "shstk-valid", "shstk-corrupt-return")


def command(arguments, timeout=8):
    return subprocess.run(list(map(str, arguments)), capture_output=True,
                          text=True, timeout=timeout)


def qualify():
    prefix = Path(os.environ.get("SOVREN_CET_PREFIX", "/tmp/sovren-cet-tools")) / "bin"
    bochs = os.environ.get("SOVREN_CET_BOCHS") or shutil.which("bochs") or str(prefix / "bochs")
    nasm = os.environ.get("SOVREN_CET_NASM") or shutil.which("nasm")
    result = dict(mode="emulated", emulator="Bochs", source_revision=REVISION,
                  scope="x86-64 full-system architectural IBT and SHSTK at CPL0",
                  fixture_sha256=hashlib.sha256(FIXTURE.read_bytes()).hexdigest(),
                  hardware_ibt_enforced=False, emulated_ibt_enforced=False,
                  emulated_shstk_enforced=False, passed=False, checks=[])
    if not Path(bochs).is_file() or not nasm:
        result["error"] = "Run tools/verification/bootstrap_cet_emulator.sh and install nasm."
        return result
    try:
        installed_revision = Path(bochs).resolve().parent.parent / "revision"
        if installed_revision.read_text().strip() != REVISION:
            raise ValueError("CET emulator source revision does not match the pinned build")
        version = command([bochs, "-help"])
        result.update(emulator_path=bochs, emulator_sha256=hashlib.sha256(Path(bochs).read_bytes()).hexdigest(),
                      version=(version.stdout + version.stderr).splitlines()[:8],
                      assembler=command([nasm, "-v"]).stdout.strip())
        with tempfile.TemporaryDirectory(prefix="sov-cet-emulated-") as td:
            directory = Path(td)
            # The monitor never calls VGA firmware. A checksum-correct empty
            # option ROM satisfies the emulator's platform initialization.
            vga = bytearray(32768)
            vga[:4] = bytes((0x55, 0xaa, 64, 0xcb))
            vga[-1] = (-sum(vga)) & 255
            (directory / "vga.bin").write_bytes(vga)
            for enforce in (False, True):
                for case, name in enumerate(CASES):
                    rom, config, log = (directory / suffix for suffix in ("monitor.bin", "bochs.cfg", "bochs.log"))
                    built = command([nasm, "-f", "bin", "-DCASE=" + str(case),
                                     "-DENFORCE=" + str(int(enforce)), FIXTURE, "-o", rom])
                    if built.returncode:
                        raise ValueError("CET monitor assembly failed: " + built.stderr)
                    config.write_text(f'''megs: 16
romimage: file="{rom}", address=0xffff0000
vgaromimage: file="{directory}/vga.bin"
cpu: model=corei7_sandy_bridge_2600k, add_features=cet, ips=10000000
display_library: nogui
clock: sync=none
boot: disk
log: {log}
panic: action=fatal
error: action=report
info: action=report
port_e9_hack: enabled=1
''')
                    executed = command([bochs, "-q", "-f", config])
                    values = {}
                    for line in executed.stdout.splitlines():
                        key, separator, value = line.partition("=")
                        if separator and value.isdigit():
                            if key in values:
                                raise ValueError("duplicate monitor observation: " + key)
                            values[key] = int(value)
                    expected = {"cet_cpuid": 1}
                    if case % 2 == 0:
                        expected["valid_return"] = 1
                    elif enforce:
                        expected.update(control_protection_fault=1, fault_vector=21,
                                        fault_error=3 if case == 1 else 1)
                    else:
                        expected["violation_returned"] = 1
                    # The emulator deliberately exits through its documented
                    # shutdown port with status 1. No other panic can pass.
                    shutdown = "[UNMAP ] Shutdown port: shutdown requested"
                    passed = executed.returncode == 1 and values == expected and shutdown in executed.stderr
                    result["checks"].append(dict(name=name, enforcement_enabled=enforce,
                        passed=passed, observation=values, expected=expected,
                        exit_status=executed.returncode, stdout=executed.stdout,
                        stderr=executed.stderr, monitor_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),
                        emulator_log_sha256=hashlib.sha256(log.read_bytes()).hexdigest()))
        passed = len(result["checks"]) == 8 and all(row["passed"] for row in result["checks"])
        result.update(passed=passed, emulated_ibt_enforced=passed, emulated_shstk_enforced=passed)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        result["error"] = str(error)
    return result
