#!/usr/bin/env python3
"""Fresh C ABI interop and dynamic loader RELRO/NOW gate."""
import os
import signal
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import p5_values as v
v.CASES.clear()
v.GATE_SOURCE=Path(__file__)
v.GATE_SCOPE='Linux x86-64 scalar SysV C ABI, .so linking and GNU_RELRO/BIND_NOW'
C = r'''#define _GNU_SOURCE
#include <stdint.h>
#include <link.h>
#include <unistd.h>
#include <sys/wait.h>
#include <signal.h>
int8_t c_i8(int8_t a) { return a; }
uint8_t c_u8(uint8_t a) { return a; }
int16_t c_i16(int16_t a) { return a; }
uint16_t c_u16(uint16_t a) { return a; }
int32_t c_i32(int32_t a) { return a; }
uint32_t c_u32(uint32_t a) { return a; }
int64_t c_i64(int64_t a) { return a; }
uint64_t c_u64(uint64_t a) { return a; }
float c_float(float a, float b) { return a+b; }
double c_double(double a, double b) { return a+b; }
double c_mix(int64_t a, double b, float c, uint8_t d) { return a+b+c+d; }
int64_t c_six(int64_t a,int64_t b,int64_t c,int64_t d,int64_t e,int64_t f) { return a+b+c+d+e+f; }
int64_t c_mutate(int64_t *p) { *p=42; return 0; }
int64_t c_callback(int64_t (*f)(int64_t), int64_t x) { return f(x); }
static int probe(struct dl_phdr_info *p, size_t n, void *arg) {
 (void)n;
 if(p->dlpi_name && p->dlpi_name[0]) return 0;
 for(int i=0;i<p->dlpi_phnum;i++) if(p->dlpi_phdr[i].p_type==PT_GNU_RELRO) {
   *(uintptr_t*)arg=p->dlpi_addr+p->dlpi_phdr[i].p_vaddr;
   return 1;
 }
 return 0;
}
int64_t c_relro(void) {
 uintptr_t at=0; dl_iterate_phdr(probe,&at); if(!at) return 0;
 pid_t p=fork(); if(p<0) return 0;
 if(!p) { *(volatile unsigned char*)at^=1; _exit(0); }
 int status=0; if(waitpid(p,&status,0)!=p) return 0;
 return WIFSIGNALED(status) && WTERMSIG(status)==SIGSEGV;
}
'''

def main():
 with tempfile.TemporaryDirectory(prefix='sov-wt7-ffi-') as directory:
  root=Path(directory); source=root/'interop.c'; lib=root/'interop.so'
  source.write_text(C)
  c=subprocess.run(['gcc','-shared','-fPIC',str(source),'-o',str(lib)],capture_output=True,timeout=4)
  if c.returncode:
   raise RuntimeError(c.stderr.decode())
  def decl(name,args,ret): return f'extern "{lib}" {name} {args} returns {ret}\n'
  def sample(name,args,ret,expr,expected):
   return decl(name,args,ret)+'main:\n    unsafe:\n        print '+expr+'\n',expected
  for ty,val in [('i8',-128),('u8',255),('i16',-32768),('u16',65535),('i32',-2147483648),('u32',4294967295),('i64',-9223372036854775808),('u64',18446744073709551615)]:
   s,o=sample('c_'+ty,'a '+ty,ty,f'c_{ty}({ty}({val}))',f'{val}\n');v.case('C-'+ty,s,o)
  for ty,name in [('f32','c_float'),('f64','c_double')]:
   s,o=sample(name,'a '+ty+' b '+ty,ty,f'{name}({ty}(1.5),{ty}(2.25)) is {ty}(3.75)','1\n');v.case('C-'+ty,s,o)
  s,o=sample('c_mix','a i64 b f64 c f32 d u8','f64','c_mix(10,f64(20.5),f32(10.5),u8(1)) is f64(42)','1\n');v.case('C-mixed-registers',s,o)
  s,o=sample('c_six','a i64 b i64 c i64 d i64 e i64 f i64','i64','1 + c_six(1,2,3,4,5,26)','42\n');v.case('C-six-in-nested-expression',s,o)
  s,o=sample('c_mutate','p i64','i64','c_mutate(addr_of value)','0\n42\n');s=s.replace('    unsafe:', '    value: 1\n    unsafe:')+'    print value\n';v.case('C-mutates-spilled-local',s,o)
  v.case('C-callback',decl('c_callback','callback i64 value i64','i64')+'add value:\n    return value + 1\nmain:\n    unsafe:\n        print c_callback(addr_of add,41)\n','42\n')
  s,o=sample('c_relro','','i64','c_relro()','1\n');v.case('loader-enforces-RELRO',s,o)
  v.case('extern-needs-unsafe',decl('c_i64','a i64','i64')+v.main_body('print c_i64(42)'),reject=True)
  v.case('extern-exact-parameter-type',decl('c_i8','a i8','i8')+'main:\n    unsafe:\n        print c_i8(42)\n',reject=True)
  v.case('extern-exact-arity',decl('c_i64','a i64','i64')+'main:\n    unsafe:\n        print c_i64()\n',reject=True)
  v.case('extern-no-secret',decl('c_i64','a i64','i64')+'main:\n    secret value: 42\n    unsafe:\n        print c_i64(value)\n',reject=True)
  v.case('extern-declaration-in-task','main:\n    '+decl('c_i64','a i64','i64'),reject=True)
  # Structural checks use a fresh image, then actual loader protection is
  # independently exercised above by a child attempting a RELRO write.
  compiler=v.ROOT/'compilers/linux/compiler'
  if '--compiler' in sys.argv:
   compiler=(v.ROOT/sys.argv[sys.argv.index('--compiler')+1]).resolve()
  program=root/'structural.sov'; binary=root/'structural'
  program.write_text(decl('c_i64','a i64','i64')+'main:\n    unsafe:\n        print c_i64(42)\n')
  c=subprocess.run([str(compiler),str(program),'-o',str(binary)],capture_output=True,timeout=4,cwd=v.ROOT)
  assert c.returncode==0,c.stderr
  data=binary.read_bytes();off=struct.unpack_from('<Q',data,32)[0];ent,num=struct.unpack_from('<HH',data,54)
  ph=[struct.unpack_from('<IIQQQQQQ',data,off+i*ent) for i in range(num)]
  assert any(p[0]==3 for p in ph),'PT_INTERP missing'
  relro=next(p for p in ph if p[0]==0x6474e552)
  dyn=next(p for p in ph if p[0]==2)
  tags=dict(struct.unpack_from('<QQ',data,dyn[2]+i) for i in range(0,dyn[5],16))
  assert tags[30]&8,'DF_BIND_NOW missing'
  assert 24 in tags and tags[0x6ffffffb]&1,'NOW missing'
  assert relro[3]<=dyn[3] and dyn[3]+dyn[5]<=relro[3]+relro[6]
  assert all(p[1]&3!=3 for p in ph if p[0]==1),'writable executable LOAD'
  print('ELF PT_INTERP/PT_GNU_RELRO/DF_BIND_NOW structure passed',flush=True)
  return v.main()
if __name__=='__main__':
 raise SystemExit(main())
