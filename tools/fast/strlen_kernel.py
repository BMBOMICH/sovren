#!/usr/bin/env python3
"""Page-safe AVX2 length scanning, assembled bytes and real compiler lanes."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import subprocess
import tempfile

from compact_emitters import instruction_bytes
from compiler_descriptor import signature
from keyword_ids import function
from source_dependencies import stage_relative_includes

ROOT = Path(__file__).resolve().parents[2]
HARNESS = r'''
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
extern size_t k_strlen(const char *);
static unsigned long cases;
static void check(unsigned char *p,size_t n) {
  size_t got=k_strlen((char*)p);
  if(got!=n){fprintf(stderr,"length %zu != %zu at alignment %zu\n",got,n,(uintptr_t)p&127);exit(1);}
  ++cases;
}
int main(void) {
  if(!__builtin_cpu_supports("avx2"))return 77;
  size_t bytes=32768;
  unsigned char *m=mmap(0,bytes+8192,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
  if(m==MAP_FAILED||mprotect(m,4096,PROT_NONE)||mprotect(m+4096+bytes,4096,PROT_NONE))return 2;
  unsigned char *data=m+4096,*end=data+bytes;
  memset(data,1,bytes);end[-1]=0;
  for(size_t n=0;n<bytes;++n)check(end-n-1,n);
  for(size_t off=0;off<128;++off)for(size_t n=0;n<2048;++n){
    unsigned char *p=data+off;p[n]=0;check(p,n);p[n]=1;
  }
  for(unsigned value=1;value<=255;++value){
    memset(data,value,bytes);
    for(size_t n=0;n<512;++n){
      unsigned char *p=end-513;p[n]=0;check(p,n);p[n]=value;
    }
  }
  /* Earlier zeros must win even when every following vector also has zeros. */
  for(size_t off=0;off<128;++off){
    memset(data,1,4096);memset(data+off+257,0,512);
    check(data+off,257);
  }
  printf("%lu\n",cases);
  return 0;
}
'''
SOURCE = '''main:
  unsafe:
    mapping: syscall(9,0,24576,3,34,0 - 1,0)
    if mapping < 0
      return 3
    if syscall(10,mapping,4096,0,0,0,0) is not 0
      return 4
    if syscall(10,mapping + 20480,4096,0,0,0,0) is not 0
      return 5
    data: mapping + 4096
    at: 0
    as long as at < 16384
      poke_byte(data,at,107)
      at: at + 1
    end: data + 16384
    poke_byte(end,0 - 1,0)
    n: 0
    as long as n < 16384
      if simd_strlen(end - n - 1) is not n
        return 6
      n: n + 1
    n: 0
    as long as n < 512
      poke_byte(data,n,0)
      if simd_strlen(data) is not n
        return 7
      poke_byte(data,n,107)
      n: n + 1
    print 16896
  return 0
'''


def run(command):
    p = subprocess.run([str(v) for v in command], cwd=ROOT, capture_output=True, timeout=30)
    assert p.returncode == 0, (list(map(str, command)), p.returncode, p.stdout[-500:], p.stderr[-1500:])
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--compiler', type=Path, default=ROOT / 'compilers/linux/compiler')
    ap.add_argument('--output', type=Path)
    a = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    core_path = ROOT / 'tools/fast/native_core.sov'
    core = core_path.read_text()
    expected = instruction_bytes(function(core, 'emit_strlen'))
    lanes = {}
    with tempfile.TemporaryDirectory(prefix='sov-strlen-') as td:
        td = Path(td)
        obj, raw, harness, probe = (td / name for name in ('kernels.o', 'kernels.bin', 'probe.c', 'probe'))
        run(['as', '--64', '-o', obj, ROOT / 'tools/fast/kernels_c3.S'])
        run(['objcopy', '-O', 'binary', '--only-section=.text', obj, raw])
        symbols = run(['nm', '-S', '--defined-only', obj]).stdout.decode().splitlines()
        row = next(line.split() for line in symbols if line.split()[-1] == 'k_strlen')
        off, size = int(row[0], 16), int(row[1], 16)
        assert raw.read_bytes()[off:off+size] == expected, 'assembled/embedded strlen differs'
        harness.write_text(HARNESS)
        run(['gcc', '-O2', harness, obj, '-o', probe])
        direct_cases = int(run([probe]).stdout)
        source_compiler = td / 'source-compiler'
        variant = core.replace('emit_strlen', 'reference_emit_strlen')
        source_path = td / 'source-compiler.sov'
        source_path.write_text(variant)
        stage_relative_includes(core_path, td, variant)
        run([a.compiler.resolve(), source_path, '-o', source_compiler, '--unsafe', '--allow-fs'])
        sig = signature(core, 'emit_strlen')
        assert sig not in source_compiler.read_bytes(), 'source-emitter lane selected native emitter'
        src = td / 'input.sov'
        src.write_text(SOURCE)
        hashes = {}
        for lane, compiler, flags in (
            ('native', a.compiler.resolve(), []),
            ('source-emitter', source_compiler, []),
            ('no-simd', a.compiler.resolve(), ['--no-simd'])):
            image = td / lane
            run([compiler, src, '-o', image, '--unsafe', *flags])
            selected = expected in image.read_bytes()
            assert selected == (lane != 'no-simd'), (lane, 'kernel selection', selected)
            result = run([image])
            assert result.stdout == b'16896\n' and not result.stderr, (lane, result)
            hashes[lane] = hashlib.sha256(image.read_bytes()).hexdigest()
            lanes[lane] = dict(cases=16896, kernel_selected=selected, image_sha256=hashes[lane])
        assert hashes['native'] == hashes['source-emitter'], 'source/native emitters differ'
    report = dict(passed=True, direct_cases=direct_cases, compiler_lanes=lanes,
                  kernel_bytes=len(expected), kernel_sha256=hashlib.sha256(expected).hexdigest(),
                  compiler_sha256=hashlib.sha256(a.compiler.read_bytes()).hexdigest(),
                  source_sha256=hashlib.sha256(core.encode()).hexdigest(),
                  bounds='Leading/trailing PROT_NONE, every 128-byte alignment, every length to 32 KiB, all 255 nonzero byte values, earliest-zero ordering',
                  cpu='x86-64 AVX2; existing --no-simd scalar fallback checked separately')
    if a.output:
        a.output.write_text(json.dumps(report, indent=2) + '\n')
    print(direct_cases, 'assembled guard cases and 16896 cases in each native/source-emitter/no-simd lane')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
