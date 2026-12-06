#!/usr/bin/env python3
"""Assemble AT_RANDOM seed stubs and check embedded relocation-free bytes."""
from compact_emitters import compact
import argparse
from pathlib import Path
import re
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def generate(isa):
    arm = isa == "arm64"
    prefix = "aarch64-linux-gnu-" if arm else ""
    source = ROOT / f"tools/fast/kernels/canary_{isa}.S"
    with tempfile.TemporaryDirectory(prefix="sov-canary-asm-") as td:
        obj, raw = Path(td) / "seed.o", Path(td) / "seed.bin"
        subprocess.run(["timeout", "-k", "2s", "15s", prefix + "as", "-o", obj, source], check=True)
        subprocess.run(["timeout", "-k", "2s", "15s", prefix + "objcopy", "-O", "binary",
                        "--only-section=.text", obj, raw], check=True)
        table = subprocess.check_output([prefix + "nm", "-n", obj], text=True)
        slot = int(re.search(r"^([0-9a-f]+) T sov_canary_slot$", table, re.M)[1], 16)
        data = raw.read_bytes()
    lines = ["# BEGIN generated canary seed", "emit_canary_seed:", "  seed_at: clen"]
    if arm:
        for i in range(0, len(data), 4):
            if i == slot:
                lines.append("  dummy: rf_emit(9,canary_data())")
            elif i != slot + 4:
                lines.append(f"  emit4({struct.unpack_from('<I',data,i)[0]})")
    else:
        for i in range(0, len(data), 8):
            chunk = data[i:i+8]
            if len(chunk) == 8:
                lines.extend([f"  poke_i64(code,clen,{int.from_bytes(chunk,'little')})", "  clen: clen + 8"])
            else:
                for byte in chunk:
                    lines.extend([f"  poke_byte(code,clen,{byte})", "  clen: clen + 1"])
        lines.append(f"  dummy: rf_at(seed_at + {slot},canary_data())")
        # Foreign writers replace this whole seed task with their OS entropy ABI.
        seal = int(re.search(r"^([0-9a-f]+) T sov_canary_seal$", table, re.M)[1], 16)
        assert seal == len(data) - 1 and data[seal] == 0xc3
        lines += ["  if elf_seal_data() is 1",
                  "    clen: clen - 1",
                  '    dummy: emit_hex("488d3d00000000",7)',
                  "    dummy: rf_at(clen - 4,canary_data())",
                  "    poke_byte(code,clen,190)",
                  "    poke_i32(code,clen + 1,band(dlen - elf_ro_prefix() + 4095,0 - 4096))",
                  "    clen: clen + 5",
                  '    dummy: emit_hex("ba01000000b80a0000000f054885c079020f0bc3",20)']
    lines += ["  return 0", "# END generated canary seed"]
    return "\n".join(lines) + "\n" if arm else compact("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    for isa, name in [("x86_64", "native_core.sov"), ("arm64", "native_core_arm64.sov")]:
        path = ROOT / "tools/fast" / name
        core = path.read_text()
        generated = generate(isa)
        pattern = r"^# BEGIN generated canary seed\n.*?^# END generated canary seed\n"
        if a.write:
            if re.search(pattern, core, re.M | re.S):
                core = re.sub(pattern, lambda _: generated, core, count=1, flags=re.M | re.S)
            else:
                core = core.replace("emit_prelude:\n", generated + "emit_prelude:\n", 1)
            path.write_text(core)
        else:
            old = re.search(pattern, core, re.M | re.S)
            assert old and old.group() == generated, name
        print("ok", isa, "AT_RANDOM seed bytes")


if __name__ == "__main__":
    main()
