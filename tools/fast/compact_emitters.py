#!/usr/bin/env python3
"""Pack constant instruction writes without caching any compilation result.

The strings are exactly the instruction templates previously expressed as
poke_i32/poke_i64 calls. The compiler decodes them into its private output
buffer; source programs still take the complete parser and optimizer path.
"""
import re

PAIR = re.compile(r"  poke_(i64|i32|byte)\(code,clen,(\d+)\)\n  clen: clen ?\+ ?(8|4|1)\n")
GROUP = re.compile("(?:" + PAIR.pattern + ")+")
WIDTH = {"i64": 8, "i32": 4, "byte": 1}


def compact(source):
    def pack(match):
        result, pending = [], []
        def flush():
            if not pending:
                return
            data = b"".join(int(p[2]).to_bytes(WIDTH[p[1]], "little") for p in pending)
            if len(data) < 32:
                result.extend(p.group() for p in pending)
            else:
                result.extend(f'  dummy: emit_hex("{data[i:i+256].hex()}",{len(data[i:i+256])})\n'
                              for i in range(0, len(data), 256))
            pending.clear()
        for pair in PAIR.finditer(match.group()):
            if WIDTH[pair[1]] != int(pair[3]):
                # A wider write can intentionally overlap the following bytes.
                # Preserve that store/increment exactly and pack only its
                # independent neighboring runs.
                flush()
                result.append(pair.group())
            else:
                pending.append(pair)
        flush()
        return "".join(result)
    return GROUP.sub(pack, source)


def instruction_bytes(source):
    """Read either spelling in source order for independent assembly checks."""
    pattern = re.compile(r'poke_(i64|i32|byte)\(code,clen,(\d+)\)|emit_hex\("([0-9a-f]+)",(\d+)\)')
    out = bytearray()
    for match in pattern.finditer(source):
        if match[1]:
            out.extend(int(match[2]).to_bytes(WIDTH[match[1]], "little"))
        else:
            data = bytes.fromhex(match[3])
            assert len(data) == int(match[4])
            out.extend(data)
    return bytes(out)
