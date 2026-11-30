"""Append deterministic DWARF v4 locations and ELF symbols.

Only the compiler's final symbol addresses are used. Optimized statements and
locals without a location map are deliberately not assigned invented locations.
The added sections have no SHF_ALLOC flag and cannot change load protections.
"""
from pathlib import Path
import os
import json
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
            m = re.match(r"^(?:(?:private|pub)\s+)?([A-Za-z_]\w*)(?:\s+[^:#]+)?:\s*(?:#.*)?$", text)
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

def append_debug(path, source, metadata, root):
    parts = metadata.decode("utf-8").splitlines()
    advanced = None
    if parts and parts[0] == "SOVDBG3":
        # SOVDBG3 is the compiler-owned final-location stream. It is a
        # line-oriented transport so the tiny compiler need not implement a
        # JSON encoder; convert it to the validated SOVDBG2 object here.
        if len(parts) < 2:
            raise ValueError("invalid final-location stream")
        try:
            code_size = int(parts[1])
            source_line_count = len(source.read_text(encoding="utf-8").splitlines())
            i = 2
            tasks = []
            current = None
            while i < len(parts):
                kind = int(parts[i]); i += 1
                if kind == 1:
                    if i + 4 > len(parts): raise ValueError("truncated task record")
                    name = parts[i]; begin = int(parts[i + 1]); size = int(parts[i + 2]); line = int(parts[i + 3]); i += 4
                    current = {"name": name, "offset": begin, "size": size,
                               "line": max(1, line), "frame_register": 6,
                               "statements": [], "locals": []}
                    tasks.append(current)
                elif kind == 2:
                    if i + 3 > len(parts): raise ValueError("truncated statement record")
                    if current is None: raise ValueError("statement before task")
                    statement_line = int(parts[i + 1])
                    if statement_line < 1 or statement_line > source_line_count:
                        statement_line = current["line"]
                    current["statements"].append({"offset": int(parts[i]), "line": statement_line, "column": max(1, int(parts[i + 2]))})
                    i += 3
                elif kind == 3:
                    if i + 4 > len(parts): raise ValueError("truncated local record")
                    if current is None: raise ValueError("local before task")
                    local_line = int(parts[i + 1])
                    if local_line < 1 or local_line > source_line_count:
                        local_line = current["line"]
                    local = {"name": parts[i], "line": local_line, "ranges": [], "parameter": int(parts[i + 3]) == 1}
                    current["locals"].append(local)
                    i += 4
                elif kind == 4:
                    if i + 4 > len(parts): raise ValueError("truncated location record")
                    if current is None or not current["locals"]: raise ValueError("location without local")
                    start, end, form, value = (int(parts[i]), int(parts[i + 1]), int(parts[i + 2]), int(parts[i + 3])); i += 4
                    if end > start:
                        if form == 0:
                            expression = {"kind": "frame_offset", "value": value}
                        elif form == 1:
                            expression = {"kind": "register", "value": value}
                        else:
                            raise ValueError("unsupported final local location form")
                        current["locals"][-1]["ranges"].append({"start": start, "end": end, "location": expression})
                elif kind == 5:
                    current = None
                else:
                    raise ValueError("unknown final-location record")
            for task in tasks:
                # Keep the declaration line as the first row at the task PC;
                # later body rows then step into the first statement naturally.
                if not any(row["offset"] == task["offset"] for row in task["statements"]):
                    task["statements"].insert(0, {"offset": task["offset"], "line": task["line"], "column": 1})
            advanced = {"schema": 2, "code_size": code_size, "tasks": tasks}
            parts = ["SOVDBG1", str(code_size)]
            for task in tasks:
                parts.extend([task["name"], str(task["line"]), str(task["offset"])])
        except (TypeError, ValueError, IndexError) as exc:
            raise ValueError("invalid final-location stream") from exc
    if parts and parts[0] == "SOVDBG2":
        advanced = json.loads("\n".join(parts[1:]))
        if advanced.get("schema") != 2 or not isinstance(advanced.get("tasks"), list):
            raise ValueError("invalid final location map schema")
        if type(advanced.get("code_size")) is not int:
            raise ValueError("invalid final executable code size")
        parts = ["SOVDBG1", str(advanced["code_size"])]
        for task in advanced["tasks"]:
            if any(type(task.get(key)) is not int for key in ("offset", "size")):
                raise ValueError("invalid final task bounds")
            parts.extend([task["name"], str(task.get("line", 1)), str(task["offset"])])
    if not parts or parts[0] != "SOVDBG1" or (len(parts) - 2) % 3:
        raise ValueError("compiler did not produce a complete final symbol map")
    csz = int(parts[1])
    if csz <= 0:
        raise ValueError("invalid executable code size")
    data = bytearray(path.read_bytes())
    if data[:6] != b"\x7fELF\x02\x01" or len(data) < 64:
        raise ValueError("DWARF emission currently requires little-endian ELF64")
    if struct.unpack_from("<Q", data, 40)[0]:
        raise ValueError("refusing to overwrite existing ELF debug sections")
    entry = struct.unpack_from("<Q", data, 24)[0]
    phoff = struct.unpack_from("<Q", data, 32)[0]
    phsize, phnum = struct.unpack_from("<HH", data, 54)
    textoff, textend = None, None
    for i in range(phnum):
        typ, flags, off, va, _, filesz, memsz, align = struct.unpack_from("<IIQQQQQQ", data, phoff + i * phsize)
        if typ == 1 and flags & 1 and va <= entry < va + filesz:
            textoff = off + entry - va
            textend = off + filesz
    if textoff is None or textoff + csz > min(len(data), textend):
        raise ValueError("compiler symbol map does not fit executable segment")
    locations = sources(source, root)
    symbols = []
    for i in range(2, len(parts), 3):
        name, _, off = parts[i:i + 3]
        off = int(off)
        if not re.fullmatch(r"[A-Za-z_]\w*", name) or not 0 <= off < csz:
            raise ValueError("invalid compiler symbol map entry")
        symbols.append((off, name))
    symbols = sorted(set(symbols))
    sized = [(off, name, (symbols[i + 1][0] if i + 1 < len(symbols) else csz) - off)
             for i, (off, name) in enumerate(symbols)]
    maps = {task["name"]: task for task in advanced["tasks"]} if advanced else {}
    if advanced:
        if len(maps) != len(advanced["tasks"]):
            raise ValueError("duplicate task in final location map")
        # The compiler's stream describes source tasks. Keep linker/runtime
        # symbols in .symtab, using their symbol-to-symbol extent, while only
        # source tasks receive final statement/local DIEs.
        sized = [(off, name, int(maps[name]["size"]) if name in maps else size)
                 for off, name, size in sized]
        task_sized = [(off, name, size) for off, name, size in sized if name in maps]
        if any(size <= 0 or off + size > csz for off, _, size in task_sized):
            raise ValueError("task location exceeds executable code")
        if any(off + size > next_off for (off, _, size), (next_off, _, _) in zip(task_sized, task_sized[1:])):
            raise ValueError("overlapping final task bounds")
    # DW_TAG_compile_unit: producer/string, language/data2, name/string,
    # comp_dir/string, stmt_list/sec_offset, low_pc/addr, high_pc/data8.
    abbrev = bytearray()
    for code, tag, children, attrs in (
        (1, 0x11, 1, ((0x25, 8), (0x13, 5), (3, 8), (0x1b, 8), (0x10, 0x17), (0x11, 1), (0x12, 7))),
        (2, 0x2e, 1, ((3, 8), (0x3a, 0x0f), (0x3b, 0x0f), (0x11, 1), (0x12, 7), (0x3f, 0x19), (0x40, 0x18))),
        (3, 0x34, 0, ((3, 8), (0x49, 0x13), (0x3a, 0x0f), (0x3b, 0x0f), (2, 0x17))),
        (4, 0x34, 0, ((3, 8), (0x49, 0x13), (0x3a, 0x0f), (0x3b, 0x0f))),
        (5, 0x24, 0, ((3, 8), (0x3e, 0x0b), (0x0b, 0x0b))),
        (6, 0x05, 0, ((3, 8), (0x49, 0x13), (0x3a, 0x0f), (0x3b, 0x0f), (2, 0x17))),
    ):
        abbrev += uleb(code) + uleb(tag) + bytes([children])
        for attr, form in attrs:
            abbrev += uleb(attr) + uleb(form)
        abbrev += b"\0\0"
    abbrev += b"\0"
    info, lines, loclists = bytearray(), bytearray(), bytearray()
    byfile = {}
    for off, name, size in sized:
        if name in locations:
            p, line = locations[name]
            byfile.setdefault(p, []).append((off, name, size, line))
    if not byfile:
        raise ValueError("no unambiguous source task locations in final symbol map")
    def logical_path(p):
        if p.is_relative_to(root):
            return "@sovren", p.relative_to(root).as_posix()
        return ".", Path(os.path.relpath(p, source.parent)).as_posix()
    for p in sorted(byfile, key=logical_path):
        funcs = byfile[p]
        directory, filename = logical_path(p)
        line_count = len(p.read_text(encoding="utf-8").splitlines())
        line_at = len(lines)
        header = bytes([1, 1, 1, 251, 14, 13]) + bytes([0, 1, 1, 1, 1, 0, 0, 0, 1, 0, 0, 1])
        header += b"\0" + z(filename) + b"\0\0\0\0"
        prog = bytearray()
        for off, name, size, line in funcs:
            statements = maps.get(name, {}).get("statements", [{"offset": off, "line": line, "column": 1}])
            prog += b"\0" + uleb(9) + b"\x02" + struct.pack("<Q", entry + off)
            address, lineno = off, 1
            for statement in sorted(statements, key=lambda row: row["offset"]):
                at, ln, col = statement["offset"], statement["line"], statement.get("column", 1)
                if (type(at) is not int or not off <= at < off + size or
                        type(ln) is not int or not 1 <= ln <= line_count or type(col) is not int or col < 0):
                    raise ValueError("invalid final statement location")
                prog += b"\x02" + uleb(at - address) + b"\x03" + sleb(ln - lineno)
                prog += b"\x05" + uleb(col) + b"\x01"
                address, lineno = at, ln
            prog += b"\x02" + uleb(off + size - address) + b"\0\x01\x01"
        body = struct.pack("<HI", 4, len(header)) + header + prog
        lines += struct.pack("<I", len(body)) + body
        die = uleb(1) + z("Sovren final-location DWARF" if advanced else "Sovren task-entry DWARF") + struct.pack("<H", 0x8000)
        die += z(filename) + z(directory) + struct.pack("<IQQ", line_at, entry, csz)
        types = {}
        for typename, encoding in (("i64", 5), ("u64", 7), ("f64", 4), ("address", 1)):
            types[typename] = 11 + len(die)
            die += uleb(5) + z(typename) + bytes([encoding, 8])
        for off, name, size, line in funcs:
            die += uleb(2) + z(name) + uleb(1) + uleb(line) + struct.pack("<QQ", entry + off, size)
            frame_register = maps.get(name, {}).get("frame_register", 6)
            if type(frame_register) is not int or not 0 <= frame_register <= 255:
                raise ValueError("invalid DWARF frame register")
            frame = b"\x90" + uleb(frame_register)
            die += uleb(len(frame)) + frame
            for local in maps.get(name, {}).get("locals", []):
                if not re.fullmatch(r"[A-Za-z_]\w*", local["name"]):
                    raise ValueError("invalid local name")
                typename = local.get("type", "i64")
                if typename not in types:
                    raise ValueError("unsupported final local type")
                decl_line = local.get("line", line)
                if type(decl_line) is not int or not 1 <= decl_line <= line_count:
                    raise ValueError("invalid local declaration line")
                ranges = local.get("ranges", [])
                loc_at, previous = len(loclists), off
                for location in sorted(ranges, key=lambda row: row["start"]):
                    lo, hi, expression = location["start"], location["end"], location["location"]
                    if type(lo) is not int or type(hi) is not int or not previous <= lo < hi <= off + size:
                        raise ValueError("invalid or overlapping optimized local range")
                    previous = hi
                    kind, value = expression["kind"], expression["value"]
                    if type(value) is not int:
                        raise ValueError("invalid final local location")
                    if kind == "frame_offset":
                        encoded = b"\x91" + sleb(value)
                    elif kind == "register" and 0 <= value <= 255:
                        encoded = b"\x90" + uleb(value)
                    elif kind == "constant":
                        encoded = b"\x11" + sleb(value) + b"\x9f"
                    else:
                        raise ValueError("unsupported optimized local location")
                    # DWARF v4 list entries are relative to the CU low_pc.
                    # Adding entry here would apply the PIE/CU base twice.
                    loclists += struct.pack("<QQH", lo, hi, len(encoded)) + encoded
                if ranges:
                    loclists += b"\0" * 16
                die += uleb(6 if local.get("parameter") and ranges else 3 if ranges else 4)
                die += z(local["name"]) + struct.pack("<I", types[typename]) + uleb(1) + uleb(decl_line)
                if ranges:
                    die += struct.pack("<I", loc_at)
            die += b"\0"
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
    if loclists:
        section(".debug_loc", 1, 0, 0, loclists)
    strings_index = len(specs)
    section(".strtab", 3, 0, 0, strings)
    section(".symtab", 2, 0, 0, symtab, link=strings_index, extra=1, alignment=8, entsize=24)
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
