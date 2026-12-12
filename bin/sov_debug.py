"""Append deterministic DWARF v4 task locations and ELF symbols.

Final compiler addresses are authoritative. SOVDBG2 supplies parser statement
and stack-home maps for explicit debug builds; SOVDBG1 remains symbol-only.
The added sections have no SHF_ALLOC flag and cannot change load protections.
"""
from pathlib import Path
import os
import re
import struct

def uleb(n):
    out = bytearray()
    while True:
        b = n & 127
        n >>= 7
        out.append(b | (128 if n else 0))
        if not n:
            return bytes(out)

def sleb(n):
    out = bytearray()
    while True:
        b = n & 127
        n >>= 7
        done = (n == 0 and not b & 64) or (n == -1 and b & 64)
        out.append(b | (0 if done else 128))
        if done:
            return bytes(out)

def z(s):
    return os.fsencode(s) + b"\0"

def sources(source, root):
    """Resolve definitions in the explicit source closure, without compilation."""
    result, seen = {}, set()
    pending = [source]
    while pending:
        p = pending.pop().resolve()
        if p in seen or not p.is_file():
            continue
        seen.add(p)
        for line, text in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            m = re.match(r"^(?:(?:pub|private|async)\s+)*([A-Za-z_]\w*)(?:\s+[^:#]+)?:\s*(?:#.*)?$", text)
            if m and m[1] not in ("enum", "unsafe"):
                result.setdefault(m[1], []).append((p, line))
            m = re.match(r"^(use|include)\s+([^\s#]+)", text)
            if not m:
                continue
            if m[1] == "use":
                pending.append(root / "library" / (m[2] + ".sov"))
            else:
                q = Path(m[2])
                options = [p.parent / q, root / q, root / "library" / q]
                pending.extend(next(([q] for q in options if q.is_file()), []))
    return {name: places[0] for name, places in result.items() if len(places) == 1}

def parse_metadata(metadata):
    parts = metadata.decode("utf-8").splitlines()
    if len(parts) < 2 or parts[0] not in ("SOVDBG1", "SOVDBG2"):
        raise ValueError("compiler did not produce a final debug map")
    csz = int(parts[1])
    functions, statements, variables = [], {}, {}
    if parts[0] == "SOVDBG1":
        if (len(parts) - 2) % 3:
            raise ValueError("incomplete final symbol map")
        functions = [tuple(parts[i:i + 3]) for i in range(2, len(parts), 3)]
    else:
        i = 2
        while i < len(parts) and parts[i] != "END":
            tag = parts[i]
            count = {"F": 3, "L": 4, "V": 8}.get(tag)
            if count is None or i + count >= len(parts):
                raise ValueError("incomplete compiler location record")
            record = parts[i + 1:i + count + 1]
            if tag == "F":
                functions.append(tuple(record))
            elif tag == "L":
                name, relative, pc, high = record
                statements.setdefault(name, []).append((int(relative), int(pc), int(high)))
            else:
                name, local, relative, low, high, displacement, dtype, parameter = record
                values = list(map(int, (relative, low, high, displacement, dtype, parameter)))
                if not re.fullmatch(r"[A-Za-z_]\w*", local) or values[4] < 0 or values[5] not in (0, 1):
                    raise ValueError("invalid compiler local record")
                variables.setdefault(name, []).append((local, *values))
            i += count + 1
        if i != len(parts) - 1 or parts[i] != "END":
            raise ValueError("missing compiler location-map terminator")
    symbols = []
    for name, declaration, pc in functions:
        off = int(pc)
        if not re.fullmatch(r"[A-Za-z_]\w*", name) or not 0 <= off < csz:
            raise ValueError("invalid compiler symbol map entry")
        symbols.append((off, name))
    return csz, sorted(set(symbols)), statements, variables


def append_debug(path, source, metadata, root):
    csz, symbols, statements, variables = parse_metadata(metadata)
    data = bytearray(path.read_bytes())
    if data[:6] != b"\x7fELF\x02\x01" or len(data) < 64:
        raise ValueError("DWARF emission currently requires little-endian ELF64")
    if struct.unpack_from("<Q", data, 40)[0]:
        raise ValueError("refusing to overwrite existing ELF debug sections")
    entry = struct.unpack_from("<Q", data, 24)[0]
    phoff = struct.unpack_from("<Q", data, 32)[0]
    phsize, phnum = struct.unpack_from("<HH", data, 54)
    textoff = None
    for i in range(phnum):
        typ, flags, off, va, _, filesz, memsz, align = struct.unpack_from("<IIQQQQQQ", data, phoff + i * phsize)
        if typ == 1 and flags & 1 and va <= entry < va + filesz:
            textoff = off + entry - va
    if textoff is None or textoff + csz > len(data):
        raise ValueError("compiler symbol map does not fit executable segment")
    locations = sources(source, root)
    sized = []
    for i, (off, name) in enumerate(symbols):
        limit = symbols[i + 1][0] if i + 1 < len(symbols) else csz
        ends = {end for _, pc, end in statements.get(name, ()) if off <= pc < end <= limit}
        if len(ends) == 1:
            limit = ends.pop()
        sized.append((off, name, limit - off))
    # DW_TAG_compile_unit: producer/string, language/data2, name/string,
    # comp_dir/string, stmt_list/sec_offset, low_pc/addr, high_pc/data8.
    abbrev = bytearray()
    for code, tag, children, attrs in (
        (1, 0x11, 1, ((0x25, 8), (0x13, 5), (3, 8), (0x1b, 8), (0x10, 0x17), (0x11, 1), (0x55, 0x17))),
        (2, 0x2e, 1, ((3, 8), (0x3a, 0x0f), (0x3b, 0x0f), (0x11, 1), (0x12, 7), (0x3f, 0x19), (0x40, 0x18))),
        (3, 0x24, 0, ((3, 8), (0x0b, 0x0b), (0x3e, 0x0b))),
        (4, 0x34, 0, ((3, 8), (0x49, 0x13), (0x3a, 0x0f), (0x3b, 0x0f), (2, 0x17))),
        (5, 0x05, 0, ((3, 8), (0x49, 0x13), (0x3a, 0x0f), (0x3b, 0x0f), (2, 0x17))),
    ):
        abbrev += uleb(code) + uleb(tag) + bytes([children])
        for attr, form in attrs:
            abbrev += uleb(attr) + uleb(form)
        abbrev += b"\0\0"
    abbrev += b"\0"
    info, lines, locs, ranges = bytearray(), bytearray(), bytearray(), bytearray()
    byfile = {}
    for off, name, size in sized:
        if name in locations:
            p, line = locations[name]
            byfile.setdefault(p, []).append((off, name, size, line))
    if not byfile:
        raise ValueError("no unambiguous source task locations in final symbol map")
    for p in sorted(byfile, key=str):
        funcs = byfile[p]
        line_at = len(lines)
        header = bytes([1, 1, 1, 251, 14, 13]) + bytes([0, 1, 1, 1, 1, 0, 0, 0, 1, 0, 0, 1])
        header += b"\0" + z(p.name) + b"\0\0\0\0"
        prog = bytearray()
        for off, name, size, line in funcs:
            # Every sequence starts at its final task address. Statement rows
            # have already passed through the compiler's branch-relaxation map.
            rows = {off: line}
            for relative, pc, end in statements.get(name, ()):
                if off <= pc < off + size and relative >= 0:
                    rows[pc] = line + relative
            prog += b"\0" + uleb(9) + b"\x02" + struct.pack("<Q", entry + off)
            pc, current_line = off, 1
            for address, source_line in sorted(rows.items()):
                if address > pc:
                    prog += b"\x02" + uleb(address - pc)
                if source_line != current_line:
                    prog += b"\x03" + sleb(source_line - current_line)
                prog += b"\x01"
                pc, current_line = address, source_line
            prog += b"\x02" + uleb(off + size - pc) + b"\0\x01\x01"
        body = struct.pack("<HI", 4, len(header)) + header + prog
        lines += struct.pack("<I", len(body)) + body
        die = uleb(1) + z("Sovren final-location DWARF") + struct.pack("<H", 0x8000)
        # Distinct files own only their actual functions. Whole-image CU
        # ranges overlap imported units and can hide locals from debuggers.
        ranges_at = len(ranges)
        for off, name, size, line in funcs:
            if size:
                ranges += struct.pack("<QQ", off, off + size)
        ranges += bytes(16)
        die += z(p.name) + z(str(p.parent)) + struct.pack("<IQI", line_at, entry, ranges_at)
        # ref4 offsets include the compilation-unit header (11 bytes).
        scalar_types = {}
        # Integer subwords occupy the low bytes of their eight-byte homes.
        # Narrow floating values use the compiler's rounded binary64 home.
        for dtype, (type_name, width, encoding) in enumerate((
            ("i64", 8, 5), ("u8", 1, 7), ("u16", 2, 7), ("u32", 4, 7),
            ("u64", 8, 7), ("i8", 1, 5), ("i16", 2, 5), ("i32", 4, 5),
            ("f16 word", 8, 4), ("f32 word", 8, 4), ("f64", 8, 4),
        )):
            scalar_types[dtype] = 11 + len(die)
            die += uleb(3) + z(type_name) + bytes([width, encoding])
        word_type = 11 + len(die)
        die += uleb(3) + z("Sovren word") + bytes([8, 7])
        for off, name, size, line in funcs:
            die += uleb(2) + z(name) + uleb(1) + uleb(line) + struct.pack("<QQ", entry + off, size)
            # Explicit location builds retain RBP and spill every source local.
            die += uleb(1) + b"\x56"  # DW_OP_reg6: RBP frame base
            for local, relative, low, high, displacement, dtype, parameter in variables.get(name, ()):
                low, high = max(low, off), min(high, off + size)
                if relative < 0 or high <= low:
                    continue  # No location is invented for a replaced helper.
                expression = b"\x91" + sleb(displacement)  # DW_OP_fbreg
                loc_at = len(locs)
                # DWARF v4 list pairs are offsets from this CU's low_pc.
                locs += struct.pack("<QQH", low, high, len(expression)) + expression
                locs += bytes(16)
                die += uleb(5 if parameter else 4) + z(local)
                die += struct.pack("<I", scalar_types.get(dtype, word_type))
                die += uleb(1) + uleb(line + relative) + struct.pack("<I", loc_at)
            die += b"\0"  # End this subprogram's local/parameter children.
        die += b"\0"
        unit = struct.pack("<HIB", 4, 0, 8) + die
        info += struct.pack("<I", len(unit)) + unit
    strings = bytearray(b"\0")
    symtab = bytearray(24)
    for off, name, size in [(0, "_start", symbols[0][0] if symbols else csz), *sized]:
        at = len(strings)
        strings += z(name)
        symtab += struct.pack("<IBBHQQ", at, 0x12, 0, 1, entry + off, size)
    names = bytearray(b"\0")
    specs = [("", 0, 0, 0, 0, 0, 0, 0, 0, 0)]
    def section(name, typ, flags, addr, payload, link=0, extra=0, alignment=1, entsize=0, existing=None):
        name_at = len(names)
        names.extend(z(name))
        if existing is None:
            data.extend(b"\0" * (-len(data) % alignment))
            offset = len(data)
            data.extend(payload)
            size = len(payload)
        else:
            offset, size = existing
        specs.append((name_at, typ, flags, addr, offset, size, link, extra, alignment, entsize))
    section(".text", 1, 6, entry, b"", alignment=16, existing=(textoff, csz))
    section(".debug_abbrev", 1, 0, 0, abbrev)
    section(".debug_info", 1, 0, 0, info)
    section(".debug_line", 1, 0, 0, lines)
    section(".debug_loc", 1, 0, 0, locs)
    section(".debug_ranges", 1, 0, 0, ranges)
    strtab_index = len(specs)
    section(".strtab", 3, 0, 0, strings)
    section(".symtab", 2, 0, 0, symtab, link=strtab_index, extra=1, alignment=8, entsize=24)
    name_at = len(names)
    names.extend(z(".shstrtab"))
    data.extend(names)
    specs.append((name_at, 3, 0, 0, len(data) - len(names), len(names), 0, 0, 1, 0))
    data.extend(b"\0" * (-len(data) % 8))
    shoff = len(data)
    for spec in specs:
        if isinstance(spec[0], str):
            spec = (0,) * 10
        data.extend(struct.pack("<IIQQQQIIQQ", *spec))
    struct.pack_into("<Q", data, 40, shoff)
    struct.pack_into("<HHH", data, 58, 64, len(specs), len(specs) - 1)
    path.write_bytes(data)
    return len(sized)
