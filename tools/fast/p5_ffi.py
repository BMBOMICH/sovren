#!/usr/bin/env python3
"""Fresh C ABI interop and dynamic loader RELRO/NOW gate."""
import os
import signal
import shlex
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import p5_values as v
v.CASES.clear()
v.GATE_SOURCE=Path(__file__)
v.GATE_SCOPE='Linux x86-64 scalar C ABI, .so linking and GNU_RELRO/BIND_NOW'
C = r'''#define _GNU_SOURCE
#include <stdint.h>
#include <stdlib.h>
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
int64_t send(int64_t value) { return value+1; }
int64_t c_callback(int64_t (*f)(int64_t), int64_t x) { return f(x); }
static _Thread_local int64_t thread_value;
int64_t c_tls(int64_t value) { thread_value=value; usleep(10000); return thread_value; }
int64_t c_malloc(int64_t value) { int64_t *p=malloc(sizeof *p); if(!p) return -1; *p=value; int64_t result=*p; free(p); return result; }

int64_t c_stack_aligned(int64_t x) {
 uintptr_t p;
#if defined(__aarch64__)
 __asm__ volatile("mov %0, sp" : "=r"(p));
#else
 __asm__ volatile("mov %%rsp, %0" : "=r"(p));
#endif
 return (p & 15)==0 && x==42;
}
int64_t c_preserved(int64_t (*f)(int64_t)) {
#if defined(__aarch64__)
 register uint64_t a __asm__("x19")=0x1122334455667788;
 register uint64_t b __asm__("x20")=0x2233445566778899;
 register uint64_t c __asm__("x21")=0x33445566778899aa;
 register uint64_t d __asm__("x28")=0x445566778899aabb;
#else
 register uint64_t a __asm__("r12")=0x1122334455667788;
 register uint64_t b __asm__("r13")=0x2233445566778899;
 register uint64_t c __asm__("r14")=0x33445566778899aa;
 register uint64_t d __asm__("r15")=0x445566778899aabb;
#endif
 __asm__ volatile("" : "+r"(a),"+r"(b),"+r"(c),"+r"(d));
 int64_t result=f(41);
 __asm__ volatile("" : "+r"(a),"+r"(b),"+r"(c),"+r"(d));
 return result==42 && a==0x1122334455667788 && b==0x2233445566778899 && c==0x33445566778899aa && d==0x445566778899aabb;
}

float c_cbfloat(float (*f)(float,float)) { return f(20.5f,21.5f); }
double c_cbmix(double (*f)(int32_t,float,double)) { return f(10,11.5f,20.5); }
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
 guest_kernel=Path(sys.argv[sys.argv.index('--arm64-kernel')+1]) if '--arm64-kernel' in sys.argv else None
 compiler=v.ROOT/'compilers/linux/compiler'
 if '--compiler' in sys.argv:
  compiler=(v.ROOT/sys.argv[sys.argv.index('--compiler')+1]).resolve()
 compiler_runner=shlex.split(sys.argv[sys.argv.index('--compiler-runner')+1]) if '--compiler-runner' in sys.argv else []
 machine=struct.unpack_from('<H',compiler.read_bytes(),18)[0]
 # A host driver may emit for a different machine; the runner names the
 # target it executes, and an aarch64 cross compiler names it too.
 if 'qemu-aarch64' in ' '.join(shlex.split(sys.argv[sys.argv.index('--runner')+1])) if '--runner' in sys.argv else '':
  machine=183
 if os.environ.get('CC','').startswith('aarch64'):
  machine=183
 assert machine in (62,183),f'unsupported ELF machine {machine}'
 cc=os.environ.get('CC','aarch64-linux-gnu-gcc' if machine==183 else 'gcc')
 deadline=float(sys.argv[sys.argv.index('--timeout')+1]) if '--timeout' in sys.argv else 4
 assert 0 < deadline <= 60, 'timeout must be in (0,60]'
 with tempfile.TemporaryDirectory(prefix='sov-wt7-ffi-') as directory:
  root=Path(directory); source=root/'interop.c'; lib=root/'interop.so'
  source.write_text(C)
  c=subprocess.run([cc,'-shared','-fPIC',str(source),'-o',str(lib)],capture_output=True,timeout=deadline)
  if c.returncode:
   raise RuntimeError(c.stderr.decode())
  guest_artifacts=None
  if guest_kernel:
   if machine!=183:
    raise ValueError('guest FFI requires an AArch64 compiler')
   if '--artifacts' in sys.argv:
    guest_artifacts=Path(sys.argv[sys.argv.index('--artifacts')+1])
   elif '--output' in sys.argv:
    guest_artifacts=Path(sys.argv[sys.argv.index('--output')+1]).with_suffix('.artifacts')
   else:
    raise ValueError('guest FFI requires --output or --artifacts for raw evidence')
   v.GUEST_INPUTS={'ffi/interop.so':lib}
   v.GUEST_SYSTEM_INPUTS={
       '/lib/ld-linux-aarch64.so.1':Path('/usr/aarch64-linux-gnu/lib/ld-linux-aarch64.so.1'),
       '/lib/aarch64-linux-gnu/libc.so.6':Path('/usr/aarch64-linux-gnu/lib/libc.so.6')}
   v.GATE_SCOPE='Linux ARM64 C ABI, dynamic loader RELRO/NOW and full-system Linux guest; no native hardware claim'
  library_name='ffi/interop.so' if guest_kernel else str(lib)
  def decl(name,args,ret): return f'extern "{library_name}" {name} {args} returns {ret}\n'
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
  v.case('C-float-callback',decl('c_cbfloat','callback i64','f32')+'add a f32 b f32:\n    return a + b\nmain:\n    unsafe:\n        print c_cbfloat(cfn(add)) is f32(42)\n','1\n')
  v.case('C-mixed-callback',decl('c_cbmix','callback i64','f64')+'add a i32 b f32 c f64:\n    return f64(a) + f64(b) + c\nmain:\n    unsafe:\n        print c_cbmix(cfn(add)) is f64(42)\n','1\n')
  s,o=sample('c_relro','','i64','c_relro()','1\n');v.case('loader-enforces-RELRO',s,o)
  v.case('extern-needs-unsafe',decl('c_i64','a i64','i64')+v.main_body('print c_i64(42)'),reject=True)
  v.case('extern-exact-parameter-type',decl('c_i8','a i8','i8')+'main:\n    unsafe:\n        print c_i8(42)\n',reject=True)
  v.case('extern-exact-arity',decl('c_i64','a i64','i64')+'main:\n    unsafe:\n        print c_i64()\n',reject=True)
  v.case('extern-no-secret',decl('c_i64','a i64','i64')+'main:\n    secret value: 42\n    unsafe:\n        print c_i64(value)\n',reject=True)
  v.case('extern-declaration-in-task','main:\n    '+decl('c_i64','a i64','i64'),reject=True)
  v.case('C-async-call',decl('c_i32','a i32','i32')+'async child:\n    yield\n    unsafe:\n        return c_i32(i32(42))\nmain:\n    unsafe:\n        f: child()\n    print await(f)\n','42\n')
  v.case('C-worker-call',decl('c_i64','a i64','i64')+'worker value:\n    unsafe:\n        return c_i64(value)\nmain:\n    t: spawn(worker,42)\n    print join(t)\n','42\n')
  v.case('C-thread-TLS-isolation',decl('c_tls','a i64','i64')+'worker value:\n    unsafe:\n        return c_tls(value)\nmain:\n'+''.join(f'    t{i}: spawn(worker,{i})\n' for i in range(8))+'    print '+' + '.join(f'join(t{i})' for i in range(8))+'\n','28\n')
  v.case('C-thread-malloc',decl('c_malloc','a i64','i64')+'worker value:\n    unsafe:\n        return c_malloc(value)\nmain:\n    a: spawn(worker,20)\n    b: spawn(worker,22)\n    print join(a) + join(b)\n','42\n')
  v.case('C-thread-exception',decl('c_i64','a i64','i64')+'worker value:\n    unsafe:\n        x: c_i64(value)\n    raise x\n    return 0\nmain:\n    t: spawn(worker,42)\n    try\n        print join(t)\n    except e\n        print e\n','42\n')
  v.case('C-callback-nested-malloc',decl('c_callback','callback i64 value i64','i64')+decl('c_malloc','a i64','i64')+'native value:\n    unsafe:\n        return c_malloc(value)\nmain:\n    unsafe:\n        print c_callback(cfn(native),42)\n','42\n')
  v.case('C-primitive-name-binding',decl('send','value i64','i64')+v.main_body('unsafe:\n    print send(41)'),'42\n')
  v.case('C-standard-pthread-declaration','extern "libc.so.6" pthread_join thread i64 result i64 returns i32\n'+decl('c_i64','a i64','i64')+'worker value:\n    unsafe:\n        return c_i64(value)\nmain:\n    t: spawn(worker,42)\n    print join(t)\n','42\n')
  v.case('C-stack-alignment',decl('c_stack_aligned','value i64','i64')+'main:\n    unsafe:\n        print 1 + c_stack_aligned(42)\n','2\n')
  v.case('C-callback-preserved-registers',decl('c_preserved','callback i64','i64')+decl('c_malloc','value i64','i64')+'native value:\n    a: value + 1\n    b: value + 2\n    c: value + 3\n    d: value + 4\n    unsafe:\n        result: c_malloc(42)\n    return result + (a + b + c + d) - (value * 4 + 10)\nmain:\n    unsafe:\n        print c_preserved(cfn(native))\n','1\n')
  # Structural checks use a fresh image, then actual loader protection is
  # independently exercised above by a child attempting a RELRO write.
  program=root/'structural.sov'; binary=root/'structural'
  program.write_text(decl('c_i64','a i64','i64')+'main:\n    unsafe:\n        print c_i64(42)\n')
  if guest_kernel:
   sys.path.insert(0,str(v.ROOT/'tools/verification'))
   from arm64_cases import run_cases
   captured=run_cases(compiler=compiler, cases=[dict(name='dynamic-structure',source=program.read_text(),execute=False)],
       kernel=guest_kernel,evidence=guest_artifacts.with_name(guest_artifacts.name+'-structural'),
       child_timeout=int(deadline), installation_root=v.installation_root(compiler),
       extra_inputs=v.GUEST_INPUTS,system_inputs=v.GUEST_SYSTEM_INPUTS)[0]
   assert captured['build']['rc']==0,captured['build']
   assert captured['image'], 'compiler succeeded without an image'
   binary.write_bytes(captured['image'])
  else:
   c=subprocess.run([*compiler_runner,str(compiler),str(program),'-o',str(binary)],capture_output=True,timeout=deadline,cwd=v.ROOT)
   assert c.returncode==0,c.stderr
  data=binary.read_bytes();assert struct.unpack_from('<H',data,18)[0]==machine
  off=struct.unpack_from('<Q',data,32)[0];ent,num=struct.unpack_from('<HH',data,54)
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
