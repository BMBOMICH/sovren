"""Structural cross-target gate for the x86-64 OS fleet.

Every target runs on this Linux host and emits its own container.  We verify:
  * compile/refusal parity with the promoted Linux compiler on the retained
    corpus,
  * the Part 1 autores corpus compiles on every target,
  * ELF e_machine/OSABI or Mach-O cputype/filetype,
  * current ELF and SXE foreign containers, including their own ABI bridges.
    Byte deltas are observations; equal image sizes are not an ABI contract.

Non-Linux images are not executed here; that requires the target kernel.
"""
from pathlib import Path
import argparse
from verify_containers import v_sxe
import json, subprocess, tempfile

ROOT = Path(__file__).resolve().parents[2]
LINUX = ROOT / "compilers/linux/compiler"
TARGETS = {
    "freebsd": (ROOT / "compilers/operating-systems/freebsd/compiler", 9, True),
    "openbsd": (ROOT / "compilers/operating-systems/openbsd/compiler", 12, True),
    "netbsd": (ROOT / "compilers/operating-systems/netbsd/compiler", 2, True),
    "dragonfly": (ROOT / "compilers/operating-systems/dragonfly/compiler", 0, True),
    "illumos": (ROOT / "compilers/operating-systems/illumos/compiler", 6, True),
    "sovrenos": (ROOT / "compilers/operating-systems/sovrenos/compiler", 0, True),
    "redox": (ROOT / "compilers/operating-systems/redox/compiler", 0, True),
    "haiku": (ROOT / "compilers/operating-systems/haiku/compiler", 0, False),
    "serenityos": (ROOT / "compilers/operating-systems/serenityos/compiler", 0, False),
    "macos": (ROOT / "compilers/apple/macos/compiler", None, False),
    "windows": (ROOT / "compilers/windows/compiler", None, False),
}


def run(cmd, timeout=60):
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=timeout)


def check_container(path: Path, target: str, osabi):
    b = path.read_bytes()
    if target == "sovrenos":
        valid, notes, _ = v_sxe(b)
        assert valid, notes
        return "SXE"
    if target == "windows":
        assert b[:2] == b"MZ", (target, "MZ")
        pe = int.from_bytes(b[0x3c:0x40], "little")
        assert b[pe:pe+4] == b"PE" + bytes(2), (target, "PE")
        assert int.from_bytes(b[pe+4:pe+6], "little") == 0x8664, (target, "machine")
        assert int.from_bytes(b[pe+24:pe+26], "little") == 0x20b, (target, "PE32+")
        return "PE32+"
    if target == "macos":
        assert b[:4] == b"\xcf\xfa\xed\xfe", (target, "mach magic")
        assert int.from_bytes(b[4:8], "little") == 0x01000007, (target, "cputype")
        assert int.from_bytes(b[12:16], "little") == 2, (target, "filetype")
        return "Mach-O64"
    assert b[:4] == b"\x7fELF", (target, "elf magic")
    assert b[4] == 2, (target, "ELFCLASS64")
    assert int.from_bytes(b[18:20], "little") == 62, (target, "EM_X86_64")
    assert b[7] == osabi, (target, "osabi", b[7], osabi)
    return "ELF64"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path)
    args = ap.parse_args()
    corpus = sorted((ROOT / "tests").glob("*.sov")) + sorted((ROOT / "tests/exec").glob("*.sov"))
    autores = sorted((ROOT / "tests/autores").glob("*.sov"))
    assert corpus, "empty retained corpus"
    report = {"corpus": len(corpus), "autores": len(autores), "targets": {}}
    with tempfile.TemporaryDirectory(prefix="sov-cross-") as td:
        td = Path(td)
        linux_img = td / "linux.bin"
        linux_sizes = {}
        for src in corpus:
            p = run([str(LINUX), str(src), "-o", str(linux_img)])
            linux_sizes[src] = linux_img.stat().st_size if p.returncode == 0 else None
        for name, (exe, osabi, plain) in TARGETS.items():
            assert exe.exists(), exe
            ok = refusal = autores_ok = 0
            delta_max = 0
            for src in corpus:
                lin = run([str(LINUX), str(src), "-o", str(td / "l")])
                tgt = run([str(exe), str(src), "-o", str(td / "t")])
                assert tgt.returncode == lin.returncode, (name, src, lin.returncode, tgt.returncode)
                if lin.returncode == 0:
                    check_container(td / "t", name, osabi)
                    ok += 1
                    if plain:
                        # Current foreign ABI bridges and SXE framing have their
                        # own lengths. Structural validity is checked above.
                        a, b = (td / "l").read_bytes(), (td / "t").read_bytes()
                        delta_max = max(delta_max, sum(x != y for x, y in zip(a, b)))
                else:
                    refusal += 1
            for src in autores:
                p = run([str(exe), str(src), "-o", str(td / "a")])
                assert p.returncode == 0, (name, src, p.stdout, p.stderr)
                check_container(td / "a", name, osabi)
                autores_ok += 1
            report["targets"][name] = {
                "compiled": ok, "refused": refusal, "autores": autores_ok,
                "compared_with_linux": bool(plain), "max_byte_delta": delta_max,
            }
            print("CROSS PASS", name, ok, refusal, autores_ok, delta_max, flush=True)
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
