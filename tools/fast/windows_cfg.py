"""Derive Windows x64 CFG instrumentation and load configuration from source.

The Windows loader replaces the guard dispatch slot on CFG systems. The default
stub preserves execution on older kernels. Source task targets are sorted RVAs;
every VA in the load configuration and guard slots has a DIR64 relocation.
"""
import re
from build_shared import replace_task

STUBS='''pe_cfg_check: 0
pe_cfg_dispatch: 0
pe_cfg_veh: 0
pe_cfg_thread: 0
emit_pe_cfg_stubs:
  pe_cfg_check: clen
  dummy: emit_hex("f30f1efac3",5)
  pe_cfg_dispatch: clen
  dummy: emit_hex("f30f1efaffe0",6)
  return 0
emit_pe_cfg_call:
  dummy: emit_hex("ff15",2)
  dummy: rf_add(0 - 3001)
  return 0
'''

def instrument(core):
    def cfunc(body):
        old='    poke_i32(code,clen,53487)\n    clen: clen+2\n'
        assert body.count(old)==1
        body=body.replace(old,'    dummy: emit_pe_cfg_call()\n')
        old='      poke_byte(code,clen,255)\n      poke_byte(code,clen+1,208)\n      clen: clen+2\n'
        assert body.count(old)==1
        return body.replace(old,'      dummy: emit_pe_cfg_call()\n')
    core=replace_task(core,'cfunc_intr',cfunc)
    def invoke(body):
        old='  poke_byte(code,clen,255)\n  poke_byte(code,clen + 1,208)\n  clen: clen + 2\n'
        assert body.count(old)==1
        return body.replace(old,'  dummy: emit_pe_cfg_call()\n')
    core=replace_task(core,'tx_invoke',invoke)
    def bridge(body):
        # Both production bridge variants end at the TLS shim wrapper.
        old='sec_at: tls_start\n'
        assert body.count(old)==2
        return re.sub(r"(?m)^([ ]*)sec_at: tls_start\n",
            lambda match: match.group(0) + match.group(1) + "dummy: emit_pe_cfg_stubs()\n", body)
    return replace_task(core,'emit_target_bridge',bridge)+'\n'+STUBS

def writer(body,size):
    # Guard slots, load config and the sorted target table stay read-only.
    # The loader patches guard slots before applying final page protections.
    old='  ds: mb + PE_META_SIZE\n'
    assert body.count(old)==1
    body=body.replace(old,'''  cfg_reloc: mb + PE_META_SIZE
  ds: cfg_reloc + 60
''')
    body=body.replace('  # Metadata and all imports',f'  dummy: p3_code_room(176 + (nsym + 2) * 4 + 512)\n  dummy: p3_data_room({size + 1024})\n  # Metadata and all imports',1)
    old='  cp: band(csz + 511,0 - 512)\n  cv: band(4096 + ds + 4095,0 - 4096)\n'
    assert body.count(old)==1
    body=body.replace(old,'''  cv: band(4096 + ds + 4095,0 - 4096)
  cfg_slots: band(csz + 7,0 - 8)
  cfg_at: cfg_slots + 16
  cfg_table: cfg_at + 152
  cfg_count: 1
  poke_i32(code,cfg_table,cv)
  cfg_prev: 0
  cfg_next: 0
  as long as cfg_next >= 0
    cfg_next: 2147483647
    cfg_i: 1
    as long as cfg_i <= nsym
      if kind_of(cfg_i) is 1
        cfg_v: val_of(cfg_i)
        if cfg_v > cfg_prev and cfg_v > 0 and cfg_v < csz and cfg_v < cfg_next
          cfg_next: cfg_v
      cfg_i: cfg_i + 1
    if pe_cfg_veh > cfg_prev and pe_cfg_veh < cfg_next
      cfg_next: pe_cfg_veh
    if pe_cfg_thread > cfg_prev and pe_cfg_thread < cfg_next
      cfg_next: pe_cfg_thread
    if cfg_next is 2147483647
      cfg_next: 0 - 1
    if not
      poke_i32(code,cfg_table + cfg_count * 4,cv + cfg_next)
      cfg_count: cfg_count + 1
      cfg_prev: cfg_next
  if cfg_count is 0 or cfg_table + cfg_count * 4 > CODE_CAP
    return 1
  cfg_i: csz
  as long as cfg_i < cfg_table
    poke_byte(code,cfg_i,0)
    cfg_i: cfg_i + 1
  poke_i32(code,cfg_at,148)
  poke_i64(code,cfg_at + 112,5368709120 + cv + cfg_slots)
  poke_i64(code,cfg_at + 120,5368709120 + cv + cfg_slots + 8)
  poke_i64(code,cfg_at + 128,5368709120 + cv + cfg_table)
  poke_i64(code,cfg_at + 136,cfg_count)
  poke_i32(code,cfg_at + 144,1280)
  poke_i64(code,cfg_slots,5368709120 + cv + pe_cfg_check)
  poke_i64(code,cfg_slots + 8,5368709120 + cv + pe_cfg_dispatch)
  cfg_i: 0
  cfg_bytes: 0
  cfg_block: cfg_reloc
  cfg_page: 0 - 1
  as long as cfg_i < 5
    cfg_rva: cv + cfg_slots + cfg_i * 8
    if cfg_i >= 2
      cfg_rva: cv + cfg_at + 112 + (cfg_i - 2) * 8
    if band(cfg_rva,0 - 4096) is not cfg_page
      if cfg_page >= 0
        cfg_bytes: band(cfg_bytes + 3,0 - 4)
        poke_i32(dbuf,cfg_block + 4,cfg_reloc + cfg_bytes - cfg_block)
      cfg_block: cfg_reloc + cfg_bytes
      cfg_page: band(cfg_rva,0 - 4096)
      poke_i32(dbuf,cfg_block,cfg_page)
      cfg_bytes: cfg_bytes + 8
    poke_i32(dbuf,cfg_reloc + cfg_bytes,40960 + band(cfg_rva,4095))
    cfg_bytes: cfg_bytes + 2
    cfg_i: cfg_i + 1
  cfg_bytes: band(cfg_bytes + 3,0 - 4)
  poke_i32(dbuf,cfg_block + 4,cfg_reloc + cfg_bytes - cfg_block)
  csz: cfg_table + cfg_count * 4
  cp: band(csz + 511,0 - 512)
''')
    old='    PE_IAT_FIXUPS\n'
    assert body.count(old)==1
    body=body.replace(old,old+'''    if off is 0 - 3001
      off: cv + cfg_slots + 8 - 4096
''')
    body=body.replace('poke_i32(hdr,156,23068675)','poke_i32(hdr,156,1096810499)')
    body=body.replace('  poke_i32(hdr,88,523)','  poke_i32(hdr,88,918027)')
    body=body.replace('poke_i32(hdr,240,4096 + mb + PE_RELOC_AT)','poke_i32(hdr,240,4096 + cfg_reloc)').replace('poke_i32(hdr,244,12)','poke_i32(hdr,244,cfg_bytes)')
    body=body.replace('  poke_i32(hdr,296,','  poke_i32(hdr,280,cv + cfg_at)\n  poke_i32(hdr,284,148)\n  poke_i32(hdr,296,')
    return body
