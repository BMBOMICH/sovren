#!/usr/bin/env python3
"""Generate the loader-only runtime; ordinary program policy stays in rt.sov.

Only TRACEME, SETOPTIONS and DETACH are additionally permitted. Linux restricts
SETOPTIONS/DETACH to an existing tracer relationship; ATTACH/PEEK/POKE remain
forbidden. The backend installs the ordinary policy before handling sources.
"""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
RUNTIME=ROOT/'tools/fast/core_driver_runtime.sov'

def source():
 text=(ROOT/'tools/fast/rt.sov').read_text()
 lo=text.index('_sov_seccomp:\n');hi=text.index('\n_sov_tls_start',lo)
 body=text[lo:hi]
 for old,new in [
  ('bits: 121167','bits: 121199'),
  ('_sov_bpf_ins(f, i, 21, 49, 0, 203)','_sov_bpf_ins(f, i, 21, 59, 0, 203)'),
  ('_sov_bpf_ins(f, i, 21, 48, 0, 204)','_sov_bpf_ins(f, i, 21, 58, 0, 204)'),
  (OLD_VERDICT,DRIVER_VERDICT)]:
  assert body.count(old)==1,old
  body=body.replace(old,new,1)
 return '# Generated loader-only runtime by tools/fast/driver_runtime.py.\n'+text[:lo]+body+text[hi:]

def generate():RUNTIME.write_text(source())

OLD_VERDICT='        i: _sov_bpf_ins(f, i, 21, 0, 1, 1)\n        i: _sov_bpf_ins(f, i, 6, 0, 0, 2147418112)\n        i: _sov_bpf_ins(f, i, 6, 0, 0, 327681)\n'
DRIVER_VERDICT='        i: _sov_bpf_ins(f, i, 21, 1, 0, 1)\n        i: _sov_bpf_ins(f, i, 6, 0, 0, 327681)\n        i: _sov_bpf_ins(f, i, 32, 0, 0, 0)\n        i: _sov_bpf_ins(f, i, 21, 0, 8, 101)\n        i: _sov_bpf_ins(f, i, 32, 0, 0, 20)\n        i: _sov_bpf_ins(f, i, 21, 1, 0, 0)\n        i: _sov_bpf_ins(f, i, 6, 0, 0, 327681)\n        i: _sov_bpf_ins(f, i, 32, 0, 0, 16)\n        i: _sov_bpf_ins(f, i, 21, 3, 0, 0)\n        i: _sov_bpf_ins(f, i, 21, 2, 0, 17)\n        i: _sov_bpf_ins(f, i, 21, 1, 0, 16896)\n        i: _sov_bpf_ins(f, i, 6, 0, 0, 327681)\n        i: _sov_bpf_ins(f, i, 6, 0, 0, 2147418112)\n'
