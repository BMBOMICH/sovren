#!/usr/bin/env python3
"""Generate exact native pass templates with ordinary audited ELF fixups.

The C file is a maintained implementation of the algorithms, not a source/result
cache. Every translation still parses, optimizes, allocates and emits every
reachable program task. Native and retained source entries have independent
state oracles. Developer-only GCC switches never enter the production CLI.
"""
import argparse
from pathlib import Path
from native_pack import packed
from gen_compiler_algorithms import ATOMIC_NAMES, NAMES as AUTO_NAMES, generate_with_dependencies
import re
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
BEGIN = "# BEGIN generated native compiler passes\n"
END = "# END generated native compiler passes\n"
NAMES = dict(sforward="lir_x_sforward", bforward="lir_x_bforward",
             sr="lir_x_sr", alloc="lir_x_alloc",
             movimm="mov_imm", consti="ir_const_i",
             constf="ir_const_f", ldlod="ld_lod")

NAMES.update({"auto_" + name: name for name in AUTO_NAMES if name not in ATOMIC_NAMES})
NAMES["bodyok"] = "native_bodyok"
NAMES["installedinit"] = "native_init"
# Preserve the established template order and append the atomic helpers.
NAMES.update({"auto_" + name: name for name in ATOMIC_NAMES})


def run(*command):
    return subprocess.check_output(["timeout", "-k", "2s", "120s", *map(str, command)])


def sections(data):
    offset = struct.unpack_from("<Q", data, 40)[0]
    width, count, strings = struct.unpack_from("<HHH", data, 58)
    rows = [struct.unpack_from("<IIQQQQIIQQ", data, offset + i * width)
            for i in range(count)]
    names = data[rows[strings][4]:rows[strings][4] + rows[strings][5]]
    def cstr(buf, at):
        return buf[at:buf.index(0, at)].decode()
    result = []
    for i, row in enumerate(rows):
        result.append(dict(index=i, name=cstr(names,row[0]), type=row[1],
                           data=data[row[4]:row[4]+row[5]], link=row[6],
                           info=row[7], alignment=row[8], entsize=row[9]))
    for sec in result:
        if sec["type"] == 2:
            strings = result[sec["link"]]["data"]
            sec["symbols"] = []
            for off in range(0,len(sec["data"]),sec["entsize"]):
                name,info,other,ndx,value,size=struct.unpack_from("<IBBHQQ",sec["data"],off)
                sec["symbols"].append(dict(name=cstr(strings,name),section=ndx,
                                           value=value,size=size))
    return result


def compile_kernels():
    source = (ROOT / "kernels_compiler_native.c").read_text() + (ROOT / "kernels_compiler_algorithms.inc").read_text()
    arities = {name: len(args.split(",")) if args.strip() not in ("","void") else 0
               for name,args in re.findall(r"extern I sov_(\w+)\(([^)]*)\);",source)}
    with tempfile.TemporaryDirectory(prefix="sov-compiler-native-") as td:
        obj=Path(td)/"native.o"
        # Keep independent entry sections and PC-relative data references.
        # Size optimization saves both executable bytes and the embedded copy
        # of each maintained template; ICF would create untracked local calls.
        run("gcc","-c","-O2","-fPIE","-fno-ipa-icf","-fno-semantic-interposition",
            "-fvisibility=hidden","-fno-strict-aliasing","-fwrapv","-fno-builtin",
            "-fno-jump-tables","-fno-tree-switch-conversion",
            "-fno-asynchronous-unwind-tables","-fno-unwind-tables",
            "-ffunction-sections","-fdata-sections",
            "-fstack-protector-all","-mstack-protector-guard=global",
            "-fcf-protection=branch","-o",obj,ROOT/"kernels_compiler_native.c")
        # Audit decoded executable instructions. Constant strings appended to
        # an entry may legitimately contain f3 a4 / f3 ab as inert data.
        decoded=run("objdump","-d","--no-show-raw-insn",obj).decode()
        forbidden=re.search(r"(?m)^\s*[0-9a-f]+:\s+rep(?:z|nz|e|ne)?\s+(?:rex\.\w+\s+)?(?:movs|stos|lods|scas|cmps)\w*\b",decoded)
        assert forbidden is None, "REP memory instruction in native compiler: "+str(forbidden)
        ss=sections(obj.read_bytes())
        result={}
        for key in NAMES:
            section=next(s for s in ss if s["name"]==".text.k_compiler_"+key)
            data=bytearray(section["data"]);relocs=[];constants={}
            for rel in ss:
                if rel["type"]!=4 or rel["info"]!=section["index"]:
                    continue
                symbols=ss[rel["link"]]["symbols"]
                for off in range(0,len(rel["data"]),24):
                    at,info,addend=struct.unpack_from("<QQq",rel["data"],off)
                    typ=info&0xffffffff;sym=symbols[info>>32]
                    if sym["section"] != 0:
                        constant = ss[sym["section"]]
                        assert typ == 2 and constant["name"].startswith(".rodata"), (key, typ, sym)
                        assert constant["alignment"] <= 16, (key, constant["alignment"])
                        assert 0 <= sym["value"] + addend + 4 <= len(constant["data"]), (key, at, addend, sym)
                        if constant["index"] not in constants:
                            data += bytes((-len(data)) % 16)
                            constants[constant["index"]] = len(data)
                            data += constant["data"]
                        target = constants[constant["index"]] + sym["value"]
                        struct.pack_into("<i", data, at, target + addend - at)
                        continue
                    assert -8 <= addend <= 3,(key,at,addend,sym)
                    name=sym["name"]
                    if name.startswith("sov_"):
                        assert typ==4 and addend == -4,(key,name,typ,addend)
                        kind,value="call",(name[4:],arities[name[4:]])
                    elif name=="__stack_chk_fail":
                        assert typ==4
                        kind,value="trap",None
                    else:
                        assert typ==2,(key,name,typ)
                        kind,value=("cookie",addend+4) if name=="__stack_chk_guard" else ("data",(name,addend+4))
                    data[at:at+4]=bytes(4)
                    relocs.append((at,kind,value))
            assert data[:4]==b"\xf3\x0f\x1e\xfa",key
            result[key]=(bytes(data),relocs)
    return result


def guard_record(tag, body, name="", symbols=None):
    """A body guard uses exact u32 length and u64 fingerprint fields."""
    if tag == "B":
        return b"B" + struct.pack("<HH", symbols[name], 0)
    return (tag.encode() + (bytes([len(name)]) + name.encode() if name else b"")
            + struct.pack("<IQH", len(body), fingerprint(body), 0))


def metadata(relocs, symbols):
    """Bounded binary relocation groups; names remain exact source bytes."""
    groups = {}
    for at, kind, value in relocs:
        key = (kind, value[0] if kind == "data" else value if kind == "call" else None)
        groups.setdefault(key, []).append((at, value[1] if kind == "data" else value if kind == "cookie" else 0))
    result = bytearray()
    for (kind, symbol), sites in groups.items():
        result += dict(data=b"D", call=b"C", cookie=b"K", trap=b"T")[kind]
        if kind in ("data", "call"):
            name, argc = (symbol, 0) if kind == "data" else symbol
            assert len(name) < 256 and 0 <= argc < 256
            result += struct.pack("<H", symbols[name])
            if kind == "call": result += bytes([argc])
        result += struct.pack("<H", len(sites))
        for at, delta in sites:
            assert 0 <= at < 65536 and -4 <= delta <= 7
            result += struct.pack("<H", at)
            if kind in ("data", "cookie"): result += bytes([(-delta) & 255])
    return bytes(result)


def body_bytes(source, name):
    rows = source.splitlines(keepends=True)
    start = next(i + 1 for i, line in enumerate(rows) if re.fullmatch(re.escape(name) + r"(?: [A-Za-z_0-9 ]+)?:\n", line))
    end = start
    while end < len(rows):
        line = rows[end]
        if line.strip() and not line[0].isspace() and not line.startswith("#"): break
        end += 1
    return "".join(rows[start:end]).encode()


def all_body_bytes(source):
    """Index exact retained bodies in one source walk, including trailing comments."""
    result = {}
    current = None
    pieces = []
    header = re.compile(r"^([A-Za-z_]\w*)(?: [A-Za-z_0-9 ]+)?:\n$")
    for line in source.splitlines(keepends=True):
        if line.strip() and not line[0].isspace() and not line.startswith("#"):
            if current is not None:
                result[current] = "".join(pieces).encode()
            match = header.fullmatch(line)
            current = match[1] if match else None
            pieces = []
        elif current is not None:
            pieces.append(line)
    if current is not None:
        result[current] = "".join(pieces).encode()
    return result


def fingerprint(data):
    h = 5381
    mask = (1 << 64) - 1
    for i in range(0, len(data), 8):
        h = ((h ^ int.from_bytes(data[i:i+8], "little")) * 1099511628211) & mask
    return h


def generate(kernels):
    # One bounded metadata walker replaces thousands of repeated symbol lookups
    # and emitter statements. Each distinct symbol is resolved once per kernel.
    core = (ROOT / "native_core.sov").read_text()
    _, dependencies = generate_with_dependencies()
    bodies = all_body_bytes(core)
    from gen_compiler_scanners import PASS_NAMES, PASS_FIELDS, PASS_HELPER_GUARDS
    names = set(NAMES.values()) | set(PASS_NAMES.values()) | set(PASS_FIELDS)
    guard_names = set().union(*dependencies.values())
    guard_names.update(set().union(*PASS_HELPER_GUARDS.values()))
    guard_names.update(("native_installed", "native_init_installed"))
    guard_names.update(set(NAMES.values()) - {"native_init"})
    names.update(guard_names)
    for key, (_, relocs) in kernels.items():
        names.update(dependencies.get(NAMES[key], ()))
        for _, kind, value in relocs:
            if kind == "data": names.add(value[0])
            if kind == "call": names.add(value[0])
    symbols = {name: i for i, name in enumerate(sorted(names))}
    assert len(symbols) * 64 <= 1048576 - 880640, "bounded private identifier pool"
    rows = [BEGIN.rstrip(), """native_ready: 0
native_count: 0
native_version: 0
native_rows: 0
native_hash: 0
native_print value:
  print value
  return 0
native_print_text value:
  np_n: 0
  as long as np_n < 32768
    if peek_byte(value,np_n) is 0
      leave
    np_n: np_n + 1
  np_at: 0
  as long as np_at < np_n
    np_wrote: syscall(1,1,value + np_at,np_n - np_at,0,0,0)
    if np_wrote is not 0 - 4
      if np_wrote <= 0
        return 0 - 1
      np_at: np_at + np_wrote
  syscall(1,1,"\\n",1,0,0,0)
  return 0
native_graphref p n:
  ng_s: p3_dce_findat(p3_dce_slot(p,n),p,n)
  if ng_s < 0
    return 0
  ng_b: arena + DCE_HASH + ng_s * 32
  return peek_byte(ng_b,25) is 1 and peek_byte(ng_b,27) is 0 and peek_byte(ng_b,16) is 1
native_graphdata p n:
  ng_s: p3_dce_findat(p3_dce_slot(p,n),p,n)
  if ng_s < 0
    return 0
  ng_b: arena + DCE_HASH + ng_s * 32
  return peek_byte(ng_b,25) is 1 and peek_byte(ng_b,27) is 1 and peek_byte(ng_b,16) is 1
native_body q nn:
  if band(psc,8) is 0 or native_ready < 0
    return 0
  if native_ready is 0
    if native_graphref("core_init",9) is 0 or native_graphref("compile_src",11) is 0 or native_graphref("is_wordc",8) is 0 or native_graphref("skip_space",10) is 0 or native_graphref("word_len",8) is 0 or native_graphref("kw_is",5) is 0
      native_ready: 0 - 1
      return 0
    if native_graphdata("src",3) is 0 or native_graphdata("cls",3) is 0 or native_graphdata("source_avx",10) is 0 or native_graphdata("slen",4) is 0
      native_ready: 0 - 1
      return 0
    dummy: native_init()
    if native_ready is not 1
      return 0
  # The exact-name index is private to this translation. Records and slots
  # use independent bounded mappings owned by this process.
  nb_h: band(p3_id_hash(src + q,nn),4095)
  nb_guard: 0
  as long as nb_guard < 4096
    nb_i: peek_i32(native_hash,nb_h * 4)
    if nb_i is 0
      return 0
    nb_row: native_rows + (nb_i - 1) * 64
    if peek_i64(nb_row,8) is nn
      if str_eq(peek_i64(nb_row,0),src + q,nn) is 1
        if nn is 13 and str_eq(src + q,"native_bodyok",13) is 1
          return 0
        if nn is 11 and str_eq(src + q,"native_init",11) is 1
          if native_install_ok() is not 1
            return 0
        return native_reloc(peek_i64(nb_row,32),peek_i64(nb_row,40),0,task_id,2)
    nb_h: band(nb_h + 1,4095)
    nb_guard: nb_guard + 1
  return 0
native_add name nn hex hn meta mn:
  na_row: native_rows + native_count * 64
  poke_i64(na_row,0,name)
  poke_i64(na_row,8,nn)
  poke_i64(na_row,16,hex)
  poke_i64(na_row,24,hn)
  poke_i64(na_row,32,meta)
  poke_i64(na_row,40,mn)
  poke_i64(na_row,48,0)
  poke_i64(na_row,56,0)
  native_count: native_count + 1
  na_h: band(p3_id_hash(name,nn),4095)
  as long as peek_i32(native_hash,na_h * 4) is not 0
    na_h: band(na_h + 1,4095)
  poke_i32(native_hash,na_h * 4,native_count)
  return 0
native_bodyok id count expected:
  nb_ln: peek_i32(n_dpos,id * 4)
  if nb_ln < 1 or nb_ln >= LINE_MAX
    return 0
  nb_p: peek_i32(arena + LINE_AT,(nb_ln - 1) * 4) + 1
  return native_spanok(nb_p,count,expected)
native_span_reset:
  ni_i: 0
  as long as ni_i < 1024
    poke_i64(arena + 856064,ni_i * 24,0)
    ni_i: ni_i + 1
  return 0
native_spanok start count expected:
  # Source is immutable after expansion. A private direct-mapped span table
  # shares the exact body verdict across dependency and emission walks.
  # It is cleared by native_init, never retained across translations.
  nb_slot: arena + 856064 + band(bxor(start,bshr(start,12)),1023) * 24
  if peek_i64(nb_slot,0) is start + 1
    return peek_i64(nb_slot,8) is count and peek_i64(nb_slot,16) is expected
  nb_p: start
  nb_start: nb_p
  as long as nb_p < slen
    nb_c: peek_byte(src,nb_p)
    if nb_c is not 10 and nb_c is not 13 and nb_c is not 35 and nb_c is not 32 and nb_c is not 9
      leave
    nb_p: line_end(nb_p,slen) + 1
  if nb_p - nb_start is not count
    return 0
  nb_h: 5381
  nb_i: 0
  as long as nb_i + 8 <= count
    nb_h: wrap_mul(bxor(nb_h,peek_i64(src + nb_start,nb_i)),1099511628211)
    nb_i: nb_i + 8
  if nb_i < count
    nb_last: 0
    nb_shift: 0
    as long as nb_i < count
      nb_last: bor(nb_last,bshl(peek_byte(src + nb_start,nb_i),nb_shift))
      nb_shift: nb_shift + 8
      nb_i: nb_i + 1
    nb_h: wrap_mul(bxor(nb_h,nb_last),1099511628211)
  poke_i64(nb_slot,8,count)
  poke_i64(nb_slot,16,nb_h)
  poke_i64(nb_slot,0,start + 1)
  return nb_h is expected
native_hex p n:
  nh_v: 0
  nh_i: 0
  as long as nh_i < n
    nh_b: peek_byte(p,nh_i)
    nh_b: band(nh_b,15) + bshr(band(nh_b,64),6) * 9
    nh_v: nh_v * 16 + nh_b
    nh_i: nh_i + 1
  return nh_v
native_callfix pos id owner argc:
  p3_calls_room()
  if cf_n < P3_CALLCAP
    poke_i64(cf_pos,cf_n * 8,pos)
    poke_i64(cf_id,cf_n * 8,id)
    poke_i64(cf_argc,cf_n * 8,argc)
    poke_i64(cf_from,cf_n * 8,owner)
    poke_i64(cf_src,cf_n * 8,0)
    cf_n: cf_n + 1
  if not
    bad: 31
  return 0
native_ref index:
  nr_pool: arena + 880640 + index * 64
  nr_id: peek_i64(nr_pool,32)
  if nr_id > 0
    return nr_id
  nr_id: sym_find(peek_i64(nr_pool,0),peek_i64(nr_pool,8))
  if nr_id > 0
    poke_i64(nr_pool,32,nr_id)
  return nr_id
native_gslot index:
  ng_pool: arena + 880640 + index * 64
  ng_slot: peek_i64(ng_pool,40)
  if ng_slot is 0 - 2
    ng_slot: p3_dce_findat(p3_dce_slot(peek_i64(ng_pool,0),peek_i64(ng_pool,8)),peek_i64(ng_pool,0),peek_i64(ng_pool,8))
    poke_i64(ng_pool,40,ng_slot)
  return ng_slot
native_dependency index dry:
  nd_pool: arena + 880640 + index * 64
  nd_lane: 56
  if dry is 2
    nd_lane: 48
  nd_ok: peek_i64(nd_pool,nd_lane)
  if nd_ok >= 0
    return nd_ok
  nd_ok: 0
  if dry is 2
    nd_slot: native_gslot(index)
    if nd_slot >= 0
      nd_row: arena + DCE_HASH + nd_slot * 32
      if peek_byte(nd_row,25) is 1 and peek_byte(nd_row,27) is 0
        # The graph row's +28 field is an adjacency head. Declaration lines
        # remain stable even when the DCE walk replaces p3_decl_pos with ends.
        nd_ln: peek_i32(p3_symnames,nd_slot * 16 + 12)
        if nd_ln > 0 and nd_ln < LINE_MAX
          nd_start: peek_i32(arena + LINE_AT,(nd_ln - 1) * 4) + 1
          nd_ok: native_spanok(nd_start,peek_i64(nd_pool,16),peek_i64(nd_pool,24))
  if not
    nd_id: native_ref(index)
    if nd_id > 0
      if kind_of(nd_id) is 1
        nd_ok: native_bodyok(nd_id,peek_i64(nd_pool,16),peek_i64(nd_pool,24))
  poke_i64(nd_pool,nd_lane,nd_ok)
  return nd_ok
native_entryid p n:
  return sym_find(p,n)
native_reloc m n start owner dry:
  nr_i: 0
  as long as nr_i < n
    nr_tag: peek_byte(m,nr_i)
    nr_i: nr_i + 1
    if nr_tag is 71
      nr_len: peek_i32(m,nr_i)
      nr_hash: peek_i64(m,nr_i + 4)
      nr_i: nr_i + 12
      if dry is not 0
        if native_bodyok(owner,nr_len,nr_hash) is 0
          return 0
    if nr_tag is 66
      nr_sym: peek_byte(m,nr_i) + peek_byte(m,nr_i + 1) * 256
      nr_i: nr_i + 2
      if dry is not 0
        if native_dependency(nr_sym,dry) is 0
          return 0
    nr_ref: 0
    nr_argc: 0
    if nr_tag is 68 or nr_tag is 67
      nr_sym: peek_byte(m,nr_i) + peek_byte(m,nr_i + 1) * 256
      nr_i: nr_i + 2
      if dry is 2
        nr_slot: native_gslot(nr_sym)
        if nr_slot < 0
          return 0
        nr_row: arena + DCE_HASH + nr_slot * 32
        if peek_byte(nr_row,25) is not 1 or peek_byte(nr_row,16) is not 1
          return 0
        if nr_tag is 68
          if peek_byte(nr_row,27) is not 1
            return 0
        if not
          if peek_byte(nr_row,27) is not 0
            return 0
      if not
        nr_ref: native_ref(nr_sym)
        if nr_ref < 1
          return 0
        if nr_tag is 68
          if kind_of(nr_ref) is not 3
            return 0
          nr_ref: val_of(nr_ref)
        if not
          if kind_of(nr_ref) is not 1
            return 0
      if nr_tag is 67
        nr_argc: peek_byte(m,nr_i)
        nr_i: nr_i + 1
    if nr_tag is 75
      if dry is 0
        nr_ref: canary_data()
    nr_count: peek_byte(m,nr_i) + peek_byte(m,nr_i + 1) * 256
    nr_i: nr_i + 2
    # Dry runs validate group dependencies and symbol kinds. Location records
    # have no effects until application, so advance over their fixed width.
    if dry is not 0
      nr_width: 2
      if nr_tag is 68 or nr_tag is 75
        nr_width: 3
      nr_i: nr_i + nr_count * nr_width
      nr_count: 0
    as long as nr_count > 0
      nr_at: peek_byte(m,nr_i) + peek_byte(m,nr_i + 1) * 256
      nr_i: nr_i + 2
      if nr_tag is 68 or nr_tag is 75
        nr_delta: peek_byte(m,nr_i)
        if nr_delta > 127
          nr_delta: nr_delta - 256
        nr_i: nr_i + 1
        if dry is 0
          dummy: rf_at(start + nr_at,nr_ref - nr_delta)
      if nr_tag is 67
        if dry is 0
          dummy: native_callfix(start + nr_at,nr_ref,owner,nr_argc)
      if nr_tag is 84
        if dry is 0
          poke_i32(code,start + nr_at,0 - nr_at - 6)
      nr_count: nr_count - 1
  return 1
native_one name nn hex hn meta mn retain:
  no_id: native_entryid(name,nn)
  no_live: 0
  if no_id > 0
    if kind_of(no_id) is 1
      no_live: native_reloc(meta,mn,0,no_id,1)
  if nn is 11 and str_eq(name,"native_init",11) is 1
    if retain is not 1
      no_live: 0
  if no_live is not 1 and retain is not 1
    return 0
  as long as band(clen + 2,15) is not 0
    poke_byte(code,clen,144)
    clen: clen + 1
  dummy: emit_hex("0f0b",2)
  no_start: clen
  if no_live is 1
    dummy: set_val(no_id,no_start)
  dummy: native_copy(hex,hn)
  if no_live is 1
    dummy: native_reloc(meta,mn,no_start,no_id,0)
  return no_start
emit_compiler_native:
  # Ordinary programs have no compiler-core graph. Avoid decoding the
  # embedded native pass inventory unless both core roots are reachable.
  if native_graphref("core_init",9) is 0 or native_graphref("compile_src",11) is 0
    return 0
  if native_ready is not 1
    dummy: native_init()
  if native_ready is not 1
    return 0
  ne_retain: native_install_ok()
  ne_i: 0
  as long as ne_i < native_count
    ne_row: native_rows + ne_i * 64
    if peek_i64(ne_row,24) > 0
      ne_start: native_one(peek_i64(ne_row,0),peek_i64(ne_row,8),peek_i64(ne_row,16),peek_i64(ne_row,24),peek_i64(ne_row,32),peek_i64(ne_row,40),ne_retain)
      poke_i64(ne_row,48,ne_start)
    ne_i: ne_i + 1
  return native_install_emit()
# This retained leaf is overridden only when its exact body still matches.
# Its installed table shares immutable native text; every external operand
# is applied again from metadata when emitting a new image.
native_installed:
  # The seed reports no installed table. Keep an ordinary effectful call so
  # source constant propagation cannot erase this late-bound entry.
  return syscall(3,0 - 1,0,0,0,0,0)
native_init:
  if native_ready is 1
    return 0
  ni_installed: native_installed()
  if ni_installed > 0
    if peek_i64(ni_installed,32) is NATIVE_TEMPLATE_ID
      return native_init_installed(ni_installed)
  native_count: 0
  native_version: NATIVE_TEMPLATE_ID
  native_ready: 1
  if native_rows is 0
    native_rows: p3_initial(NATIVE_ROW_BYTES)
    native_hash: p3_initial(16384)
  ni_i: 0
  as long as ni_i < 16384
    poke_i64(native_hash,ni_i,0)
    ni_i: ni_i + 8
  dummy: native_span_reset()
  if 0
    dummy: native_print(0)"""]
    entries = []
    for key, (data, relocs) in kernels.items():
        name = NAMES[key]
        meta = metadata(relocs, symbols)
        if key != "bodyok":
            body = bodies[name]
            if key == "installedinit":
                # Its seed literal includes this metadata. Leave the seed
                # guard ineligible, then install the exact complete source
                # guard from the emitter outside that literal. This avoids
                # a recursive fingerprint without blessing altered source.
                meta = (b"G" + struct.pack("<IQH", 0, 0, 0) +
                        b"".join(guard_record("B", bodies[dependency], dependency, symbols)
                                 for dependency in ("native_installed", "native_init_installed")) + meta)
            else:
                meta = guard_record("G", body) + meta
            if key.startswith("auto_"):
                for dependency in sorted(dependencies.get(name,set())):
                    body = bodies[dependency]
                    meta = guard_record("B", body, dependency, symbols) + meta
        entries.append((name, data.hex(), len(data), meta))
    # Existing assembly implementations are still emitted by their audited
    # dispatcher. Exact source bodies can skip redundant source optimization;
    # zero code length marks a validation-only descriptor, never a new body.
    from gen_compiler_scanners import PASS_NAMES, PASS_FIELDS, PASS_HELPER_GUARDS
    from compact_emitters import instruction_bytes
    from keyword_ids import function
    for key, name in PASS_NAMES.items():
        data = instruction_bytes(function(core, "emit_compiler_" + key))
        fields = [field for i, field in enumerate(PASS_FIELDS, 1)
                  if (0x7f060000 + i).to_bytes(4, "little") in data]
        body = bodies[name]
        meta = guard_record("G", body)
        meta += b"".join(guard_record("B", bodies[helper], helper, symbols)
                         for helper in PASS_HELPER_GUARDS.get(key, ()))
        meta += b"".join(b"D" + struct.pack("<HH", symbols[field], 0) for field in fields)
        entries.append((name, "", 0, meta))
    # Linkable implementation bytes and relocation records remain source data.
    # One literal plus one ordinary loop avoids compiling hundreds of copies
    # of the same six-argument initialization call during every bootstrap.
    pool = b"".join(bytes([len(name)]) + name.encode() +
                    struct.pack("<IQ", len(bodies[name]) if name in guard_names else 0,
                                fingerprint(bodies[name]) if name in guard_names else 0)
                    for name in symbols)
    blob = pool + b"".join(struct.pack("<HII", symbols[name], size, len(meta)) +
                          bytes.fromhex(code) + meta
                          for name, code, size, meta in entries)
    # Derive row storage from the generated inventory. Keep the private hash
    # below its established 70% load ceiling rather than truncating at 1024.
    assert len(entries) * 10 < 4096 * 7, "bounded native implementation index"
    rows = [row.replace("NATIVE_ROW_BYTES", str(max(1, len(entries)) * 64)) for row in rows]
    encoded = packed(blob)
    assert len(blob) <= 1048576, "bounded decoded native template slab"
    rows += [f'  ni_bytes: native_unpack("{encoded}",{len(encoded)},arena + 2097152,1048576)',
             f"  if ni_bytes is not {len(blob)}", "    native_ready: 0 - 1", "    return 0",
             "  ni_blob: arena + 2097152", "  ni_at: 0", "  ni_i: 0",
             f"  as long as ni_i < {len(symbols)}",
             "    ni_row: arena + 880640 + ni_i * 64",
             "    ni_nn: peek_byte(ni_blob,ni_at)",
             "    ni_at: ni_at + 1",
             "    poke_i64(ni_row,0,ni_blob + ni_at)",
             "    poke_i64(ni_row,8,ni_nn)",
             "    ni_at: ni_at + ni_nn",
             "    poke_i64(ni_row,16,peek_i32(ni_blob,ni_at))",
             "    poke_i64(ni_row,24,peek_i64(ni_blob,ni_at + 4))",
             "    poke_i64(ni_row,32,0)",
             "    poke_i64(ni_row,40,0 - 2)",
             "    poke_i64(ni_row,48,0 - 1)",
             "    poke_i64(ni_row,56,0 - 1)",
             "    ni_at: ni_at + 12", "    ni_i: ni_i + 1",
             f"  as long as ni_at < {len(blob)}",
             "    ni_index: peek_byte(ni_blob,ni_at) + peek_byte(ni_blob,ni_at + 1) * 256",
             "    ni_row: arena + 880640 + ni_index * 64",
             "    ni_name: peek_i64(ni_row,0)", "    ni_nn: peek_i64(ni_row,8)",
             "    ni_hn: peek_i32(ni_blob,ni_at + 2)",
             "    ni_mn: peek_i32(ni_blob,ni_at + 6)",
             "    ni_at: ni_at + 10", "    ni_hex: ni_blob + ni_at",
             "    ni_at: ni_at + ni_hn", "    ni_meta: ni_blob + ni_at",
             "    ni_at: ni_at + ni_mn",
             "    dummy: native_add(ni_name,ni_nn,ni_hex,ni_hn,ni_meta,ni_mn)",
             "  return 0"]
    rows += [f"""native_init_installed table:
  native_ready: 0 - 1
  if table <= 0
    return 0
  if peek_i64(table,0) is not 3555676654224297806
    return 0
  if peek_i64(table,8) is not {len(symbols)} or peek_i64(table,16) is not {len(entries)}
    return 0
  ni_limit: peek_i64(table,24)
  if ni_limit < 40 or ni_limit > 1048576
    return 0
  native_count: 0
  native_version: peek_i64(table,32)
  if native_rows is 0
    native_rows: p3_initial({max(1, len(entries)) * 64})
    native_hash: p3_initial(16384)
  ni_i: 0
  as long as ni_i < 16384
    poke_i64(native_hash,ni_i,0)
    ni_i: ni_i + 8
  dummy: native_span_reset()
  ni_at: 40
  ni_i: 0
  as long as ni_i < {len(symbols)}
    if ni_at >= ni_limit
      return 0
    ni_nn: peek_byte(table,ni_at)
    ni_at: ni_at + 1
    if ni_nn > ni_limit - ni_at or ni_limit - ni_at - ni_nn < 12
      return 0
    ni_row: arena + 880640 + ni_i * 64
    poke_i64(ni_row,0,table + ni_at)
    poke_i64(ni_row,8,ni_nn)
    ni_at: ni_at + ni_nn
    poke_i64(ni_row,16,peek_i32(table,ni_at))
    poke_i64(ni_row,24,peek_i64(table,ni_at + 4))
    poke_i64(ni_row,32,0)
    poke_i64(ni_row,40,0 - 2)
    poke_i64(ni_row,48,0 - 1)
    poke_i64(ni_row,56,0 - 1)
    ni_at: ni_at + 12
    ni_i: ni_i + 1
  ni_i: 0
  as long as ni_i < {len(entries)}
    if ni_limit - ni_at < 32
      return 0
    ni_code: peek_i64(table,ni_at)
    ni_hn: peek_i64(table,ni_at + 8)
    ni_mn: peek_i64(table,ni_at + 16)
    ni_nn: peek_i64(table,ni_at + 24)
    ni_at: ni_at + 32
    if ni_nn < 1 or ni_nn > 255 or ni_nn > ni_limit - ni_at
      return 0
    ni_name: table + ni_at
    ni_at: ni_at + ni_nn
    if ni_mn < 0 or ni_mn > ni_limit - ni_at or ni_hn < 0 or ni_hn > 65536
      return 0
    if ni_hn > 0
      if ni_code >= 0 or ni_code + ni_hn > 0
        return 0
    ni_hex: table + ni_code
    ni_meta: table + ni_at
    ni_at: ni_at + ni_mn
    dummy: native_add(ni_name,ni_nn,ni_hex,ni_hn,ni_meta,ni_mn)
    ni_i: ni_i + 1
  if ni_at is not ni_limit
    return 0
  native_ready: 1
  return 0
native_install_ok:
  if native_ready is not 1 or native_rows <= 0
    return 0
  ni_complete: peek_i64(native_rows,56)
  if ni_complete is not 0
    return ni_complete is 1
  poke_i64(native_rows,56,0 - 1)
  ni_id: sym_find("native_installed",16)
  if ni_id < 1
    return 0
  if kind_of(ni_id) is not 1
    return 0
  if native_bodyok(ni_id,INSTALLED_BODY_LENGTH,INSTALLED_BODY_HASH) is 0
    return 0
  # Share a complete installation only while every retained implementation
  # has its exact source body. A partial or edited compiler keeps its seed
  # and emits only the implementations that pass their individual guards.
  ni_i: 0
  as long as ni_i < {len(symbols)}
    ni_row: arena + 880640 + ni_i * 64
    ni_skip: 0
    if peek_i64(ni_row,8) is 11
      ni_skip: str_eq(peek_i64(ni_row,0),"native_init",11)
    if peek_i64(ni_row,16) > 0 and ni_skip is 0
      if native_dependency(ni_i,2) is 0
        return 0
    ni_i: ni_i + 1
  poke_i64(native_rows,56,1)
  return 1
native_install_emit:
  if native_install_ok() is not 1
    return 0
  ni_id: sym_find("native_installed",16)
  as long as band(clen,15) is not 0
    poke_byte(code,clen,144)
    clen: clen + 1
  dummy: set_val(ni_id,clen)
  dummy: emit_hex("f30f1efa488d0505000000c30f0b9090",16)
  ni_table: clen
  p3_code_room(1048576)
  poke_i64(code,clen,3555676654224297806)
  poke_i64(code,clen + 8,{len(symbols)})
  poke_i64(code,clen + 16,native_count)
  poke_i64(code,clen + 24,0)
  poke_i64(code,clen + 32,native_version)
  clen: clen + 40
  ni_i: 0
  as long as ni_i < {len(symbols)}
    ni_row: arena + 880640 + ni_i * 64
    ni_nn: peek_i64(ni_row,8)
    poke_byte(code,clen,ni_nn)
    clen: clen + 1
    dummy: native_copy(peek_i64(ni_row,0),ni_nn)
    poke_i32(code,clen,peek_i64(ni_row,16))
    poke_i64(code,clen + 4,peek_i64(ni_row,24))
    clen: clen + 12
    ni_i: ni_i + 1
  ni_i: 0
  as long as ni_i < native_count
    ni_row: native_rows + ni_i * 64
    poke_i64(code,clen,peek_i64(ni_row,48) - ni_table)
    poke_i64(code,clen + 8,peek_i64(ni_row,24))
    poke_i64(code,clen + 16,peek_i64(ni_row,40))
    poke_i64(code,clen + 24,peek_i64(ni_row,8))
    clen: clen + 32
    dummy: native_copy(peek_i64(ni_row,0),peek_i64(ni_row,8))
    ni_meta_out: clen
    dummy: native_copy(peek_i64(ni_row,32),peek_i64(ni_row,40))
    if peek_i64(ni_row,8) is 11
      if str_eq(peek_i64(ni_row,0),"native_init",11) is 1
        poke_i32(code,ni_meta_out + 1,INIT_BODY_LENGTH)
        poke_i64(code,ni_meta_out + 5,INIT_BODY_HASH)
    ni_i: ni_i + 1
  poke_i64(code,ni_table + 24,clen - ni_table)
  return 0"""]
    rows = [row.replace("INSTALLED_BODY_LENGTH", str(len(bodies["native_installed"])))
                .replace("INSTALLED_BODY_HASH", str(fingerprint(bodies["native_installed"]))) for row in rows]
    rows = [row.replace("NATIVE_TEMPLATE_ID", str(fingerprint(blob))) for row in rows]
    init_body = all_body_bytes("\n".join(rows))["native_init"]
    rows = [row.replace("INIT_BODY_LENGTH", str(len(init_body)))
                .replace("INIT_BODY_HASH", str(fingerprint(init_body))) for row in rows]
    rows += [END.rstrip(), ""]
    return "\n".join(rows)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write",action="store_true")
    a=ap.parse_args()
    kernels=compile_kernels();text=generate(kernels)
    path=ROOT/"native_core.sov";source=path.read_text()
    if BEGIN in source:
        lo=source.index(BEGIN);hi=source.index(END,lo)+len(END)
    else:
        assert a.write,"missing generated native passes"
        lo=hi=source.index("# BEGIN generated compiler scanners\n")
    if a.write:
        path.write_text(source[:lo]+text+source[hi:])
    else:
        assert source[lo:hi]==text,"stale generated native compiler passes"
    print(sum(len(d) for d,_ in kernels.values()),"native pass bytes, all external relocations audited")

if __name__=="__main__":
    main()
