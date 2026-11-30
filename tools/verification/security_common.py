"""Shared helpers for reproducible binary security gates (stdlib only)."""
from __future__ import annotations
import hashlib
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import struct
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def run(command, *, timeout=60, cwd=ROOT):
    result = subprocess.run(list(map(str, command)), cwd=cwd, capture_output=True, timeout=timeout)
    if result.returncode:
        raise AssertionError((list(map(str, command)), result.returncode,
                              result.stdout[-1200:].decode(errors='replace'),
                              result.stderr[-1200:].decode(errors='replace')))
    return result

def elf(path):
    data = Path(path).read_bytes()
    assert data[:6] == b'\x7fELF\x02\x01', 'expected little endian ELF64'
    kind, machine = struct.unpack_from('<HH', data, 16)
    entry, phoff = struct.unpack_from('<QQ', data, 24)
    width, count = struct.unpack_from('<HH', data, 54)
    assert width == 56 and 0 < count < 128
    segments = []
    for i in range(count):
        typ, flags, off, addr, _, size, mem, align = struct.unpack_from('<IIQQQQQQ', data, phoff+i*width)
        assert off+size <= len(data)
        segments.append(dict(type=typ, flags=flags, off=off, addr=addr, size=size, mem=mem, align=align))
    return data, dict(type=kind, machine=machine, entry=entry, segments=segments)

def floor(path):
    data, info = elf(path)
    assert info['type'] == 3, 'PIE required'
    loads = [s for s in info['segments'] if s['type'] == 1]
    assert loads and any(s['flags'] & 1 for s in loads)
    assert all(s['flags'] & 3 != 3 for s in loads), 'W^X required'
    stacks = [s for s in info['segments'] if s['type'] == 0x6474e551]
    assert len(stacks) == 1 and stacks[0]['flags'] == 6, 'explicit NX stack required'
    return info

def file_at(info, addr):
    for s in info['segments']:
        if s['type'] == 1 and s['addr'] <= addr < s['addr']+s['size']:
            return s['off']+addr-s['addr']
    raise AssertionError(('unmapped address', hex(addr)))

def receipt(item, rows, output, *, limits=(), passed=True, **details):
    now = datetime.now(timezone.utc)
    result = dict(schema=1, item=item, date=now.date().isoformat(), measured_utc=now.isoformat(), passed=passed,
                  host=dict(system=platform.system(), machine=platform.machine(), release=platform.release()),
                  base_commit=run(['git','rev-parse','HEAD']).stdout.decode().strip(),
                  worktree_diff_sha256=hashlib.sha256(run(['git','diff','--binary','HEAD']).stdout).hexdigest(),
                  inputs={str(p.relative_to(ROOT)): sha(p) for p in sorted(ROOT.glob('tools/verification/security_*.py'))},
                  checks=rows, limits=list(limits), **details)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True)+'\n')
    print(json.dumps(dict(item=item, passed=result['passed'], checks=len(rows), output=str(output))), flush=True)
    return result

def pin(cpu=None):
    allowed = sorted(os.sched_getaffinity(0))
    cpu = allowed[min(3, len(allowed)-1)] if cpu is None else cpu
    assert cpu in allowed
    os.sched_setaffinity(0, {cpu})
    return cpu
