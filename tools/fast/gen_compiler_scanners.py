#!/usr/bin/env python3
"""Regenerate/check bounded compiler leaf scanners from relocation-free assembly."""
from compact_emitters import compact
import argparse
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
PASS_FIELDS = ("arena", "ir_base", "ir_vn", "IR_VMAX", "lir_iv_ok", "IPS_TMP", "IR_ARG_AT", "IR_ARG_PV", "loc_n", "loc_t", "IR_LHOT_AT", "IR_KNOWN_AT", "IPS_FACT", "lir_cnst_gen", "IR_CSE_AT", "lir_cse_gen", "ir_n", "IR_VUSE_AT", "TW_F64", "F_CHK", "src", "ep", "cls", "DCE_HASH", "DCE_IDS", "source_avx", "p3_argcounts")
PASS_NAMES = {"quotespan": "quote_span", "features": "lir_x_features", "deadstores": "lir_x_deadstores", "copies": "lir_x_copies", "dce": "lir_x_dce", "cnst": "lir_x_cnst", "cse": "lir_x_cse", "stmtid": "kw_id", "intrinsicid": "intrinsic_id", "numat": "num_at", "numlen": "num_len", "fnumlen": "fnum_len", "numscan": "num_scan"}
# These assembly entries inline authored helper semantics. Editing a helper
# requires the retained call path rather than an older inlined instruction body.
PASS_HELPER_GUARDS = {
    "copies": ("lir_x_reads", "lir_x_copyval", "p3_argc"),
    "dce": ("lir_x_pure", "lir_x_reads", "p3_argc"),
    "cse": ("lir_x_cse_bar", "lir_x_cse_pure", "lir_x_cse_h", "lir_x_cse_same"),
}
BEGIN = "# BEGIN generated compiler scanners\n"
END = "# END generated compiler scanners\n"

def run(*command):
    return subprocess.check_output(["timeout", "-k", "2s", "15s", *map(str, command)])

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="sov-compiler-scanners-") as td:
        obj = Path(td) / "scanner.o"
        run("as", "--64", "-o", obj, ROOT / "kernels_compiler_scan.S", ROOT / "kernels_compiler_pass.S", ROOT / "kernels_compiler_keywords.S", ROOT / "kernels_compiler_numbers.S", ROOT / "kernels_compiler_reachability.S")
        assert b"There are no relocations" in run("readelf", "-r", obj)
        blob_path = Path(td) / "scanner.text"
        run("objcopy", "-O", "binary", "--only-section=.text", obj, blob_path)
        blob = blob_path.read_bytes()
        emitters = []
        pass_blobs = {}
        for line in run("nm", "-S", "--defined-only", obj).decode().splitlines():
            offset, size, _, name = line.split()
            data = blob[int(offset, 16):int(offset, 16) + int(size, 16)]
            if name.removeprefix("k_compiler_") in PASS_NAMES:
                pass_blobs[name.removeprefix("k_compiler_")] = data
            rows = [name.replace("k_compiler_", "emit_compiler_", 1) + ":"]
            for start in range(0, len(data), 8):
                chunk = data[start:start + 8]
                if len(chunk) == 8:
                    rows += [f"  poke_i64(code,clen,{int.from_bytes(chunk, 'little')})", "  clen: clen + 8"]
                else:
                    for byte in chunk:
                        rows += [f"  poke_byte(code,clen,{byte})", "  clen: clen + 1"]
            relocations = {
                "k_compiler_irrow": (0x7f040000, ("task_id", "ir_n", "IR_MAX", "ir_vn", "IR_VMAX", "ir_cur", "arena", "IR_KNOWN_AT", "ir_base", "ir_over")),
                "k_compiler_fmap": (0x7f050000, ("fx_n", "fx_mono", "fx_e", "fx_p", "fx_k", "fx_s", "fx_z", "fx_u")),
                "k_compiler_locfind": (0x7f030000, ("loc_n", "lmsk", "loc_gen", "lhash")),
                "k_compiler_symprobe": (0x7f010000, ("syms", "nsym", "id_sov", "bad", "epos", "bad_at")),
                "k_compiler_ivforward": (0x7f020000, ("arena", "ir_base", "IR_VDEF_AT", "IR_VLU_AT", "IR_LROW_AT", "ir_lab_base", "cfg_n", "IR_VMAX", "IR_ARG_AT", "IR_ARG_PV", "p3_argcounts")),
            }
            if name.removeprefix("k_compiler_") in PASS_NAMES:
                relocations[name] = (0x7f060000, PASS_FIELDS)
            if name in relocations:
                rows.insert(1, "  ecs_at: clen")
                base, fields = relocations[name]
                for marker, field in enumerate(fields, 1):
                    magic = (base + marker).to_bytes(4, "little")
                    start = 0
                    while (site := data.find(magic, start)) >= 0:
                        rows.append(f'  dummy: rf_at(ecs_at + {site},hot_data("{field}",{len(field)}))')
                        start = site + 4
            if name == "k_compiler_irrow":
                rows[0] = "emit_compiler_irrow old:"
                magic = (0x7f04ffff).to_bytes(4, "little")
                assert data.count(magic) == 1
                site = data.index(magic)
                rows.append(f"  poke_i32(code,ecs_at + {site},old - ecs_at - {site + 4})")
            emitters.append("\n".join([*rows, "  return 0", ""]))
    from gen_compiler_native import body_bytes, fingerprint
    core_source = (ROOT / "native_core.sov").read_text()
    dispatch = ["emit_compiler_passes:"]
    for key, name in PASS_NAMES.items():
        dispatch += [f'  ec_pass: sym_find("{name}",{len(name)})',
                     "  if ec_pass > 0", "    ec_passok: 1"]
        # Every handwritten substitution must prove its authored body. A
        # marker name and matching globals do not authorize replacing edits.
        body = body_bytes(core_source, name)
        dispatch += [f"    if native_bodyok(ec_pass,{len(body)},{fingerprint(body)}) is 0",
                     "      ec_passok: 0"]
        for helper in PASS_HELPER_GUARDS.get(key, ()):
            helper_body = body_bytes(core_source, helper)
            dispatch += [f'    ec_dep: sym_find("{helper}",{len(helper)})',
                         "    if ec_dep < 1", "      ec_passok: 0",
                         "    if ec_dep > 0",
                         f"      if native_bodyok(ec_dep,{len(helper_body)},{fingerprint(helper_body)}) is 0",
                         "        ec_passok: 0"]
        for field in PASS_FIELDS:
            magic = (0x7f060000 + PASS_FIELDS.index(field) + 1).to_bytes(4, "little")
            # Each kernel is independently guarded by exactly its own cells.
            # Assemble-derived field use is also checked by the oracle.
            if magic in pass_blobs[key]:
                dispatch += [f'    if hot_data("{field}",{len(field)}) < 0',
                             "      ec_passok: 0"]
        dispatch += ["    if ec_passok is 1", "      dummy: hot_endbr()",
                     "      dummy: set_val(ec_pass,clen - 4)",
                     f"      dummy: emit_compiler_{key}()"]
    dispatch += ["  return 0", ""]
    emitters.append("\n".join(dispatch))
    core = ROOT / "native_core.sov"
    source = core.read_text()
    lo, hi = source.index(BEGIN), source.index(END) + len(END)
    generated = compact(BEGIN + "".join(emitters) + END)
    if args.write:
        core.write_text(source[:lo] + generated + source[hi:])
    else:
        assert generated == source[lo:hi], "stale generated compiler scanners"
    print(f"{len(blob)} relocation-free compiler scanner bytes match assembly")

if __name__ == "__main__":
    main()
