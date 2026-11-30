#!/usr/bin/env python3
"""Fresh C ABI interop and dynamic loader RELRO/NOW gate."""
import os
import signal
import shlex
import struct
import subprocess
import sys
import tempfile
import hashlib
import json
import platform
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

def embedded_host_probe(compiler, runner, machine, timeout):
 """Build a shared image with build_shared.py, then load and call from C."""
 root = Path(tempfile.mkdtemp(prefix='sov-wt7-embed-'))
 try:
  arch = 'arm64' if machine == 183 else 'x64'
  compiler = Path(compiler).resolve()
  app = root / 'entry.sov'
  app.write_text('main:\n    return 42\n')
  shared_compiler = root / 'embedded-compiler'
  shared_image = root / 'embedded-app.so'
  host_source = root / 'host.c'
  host = root / 'host'
  host_source.write_text(r'''#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
int main(int argc,char **argv){
 if(argc!=2)return 7;
 for(int i=0;i<16;i++){
  void *h=dlopen(argv[1],RTLD_NOW|RTLD_LOCAL);
  if(!h){fprintf(stderr,"dlopen: %s\n",dlerror());return 8;}
  int64_t(*entry)(void)=(int64_t(*)(void))dlsym(h,"sovren_main");
  if(!entry){fprintf(stderr,"dlsym: %s\n",dlerror());return 9;}
  if(entry()!=42)return 10;
  if(dlclose(h)!=0){fprintf(stderr,"dlclose: %s\n",dlerror());return 11;}
 }
 puts("16");
 return 0;
}
''')
  def run(command):
   result = subprocess.run(command, cwd=v.ROOT, capture_output=True, timeout=timeout,
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
   if result.returncode:
    raise RuntimeError({'command': list(map(str, command)), 'exit': result.returncode,
                        'stdout': result.stdout.decode(errors='replace'),
                        'stderr': result.stderr.decode(errors='replace')})
   return result
  builder = Path(__file__).with_name('build_shared.py')
  build_command = [sys.executable, '-B', str(builder), '--arch', arch, '--output', str(shared_compiler)]
  build = run(build_command)
  emit_command = [str(shared_compiler), str(app), '-o', str(shared_image)]
  emit = run(emit_command)
  image_bytes = shared_image.read_bytes()
  if image_bytes[:6] != b'\x7fELF\x02\x01':
   raise RuntimeError('embedded image is not little-endian ELF64')
  output_machine = struct.unpack_from('<H', image_bytes, 18)[0]
  if output_machine != machine:
   raise RuntimeError({'expected_machine': machine, 'actual_machine': output_machine})
  phoff = struct.unpack_from('<Q', image_bytes, 32)[0]
  phentsize, phnum = struct.unpack_from('<HH', image_bytes, 54)
  if phentsize != 56 or phnum > 64:
   raise RuntimeError({'program_header_size': phentsize, 'program_header_count': phnum})
  phdrs = [struct.unpack_from('<IIQQQQQQ', image_bytes, phoff+i*phentsize) for i in range(phnum)]
  loads = [p for p in phdrs if p[0] == 1]
  dynamics = [p for p in phdrs if p[0] == 2]
  relros = [p for p in phdrs if p[0] == 0x6474e552]
  if len(dynamics) != 1 or len(relros) != 1 or any(p[1] & 3 == 3 for p in loads):
   raise RuntimeError({'dynamic_segments': len(dynamics), 'relro_segments': len(relros),
                       'writable_executable_load': any(p[1] & 3 == 3 for p in loads)})
  dynamic_segment, relro_segment = dynamics[0], relros[0]
  if not (relro_segment[2] <= dynamic_segment[2] and
          dynamic_segment[2] + dynamic_segment[5] <= relro_segment[2] + relro_segment[5]):
   raise RuntimeError('dynamic table is not covered by GNU_RELRO')
  def vaddr_offset(address, length):
   for segment in loads:
    if segment[3] <= address and address + length <= segment[3] + segment[5]:
     return segment[2] + address - segment[3]
   raise RuntimeError(f'ELF virtual address is outside file-backed PT_LOAD segments: {address:#x}')
  tags = {}
  for at in range(dynamic_segment[2], dynamic_segment[2] + dynamic_segment[5], 16):
   tag, value = struct.unpack_from('<QQ', image_bytes, at)
   if tag == 0:
    break
   tags[tag] = value
  if any(tag not in tags for tag in (4,5,6,10,11)) or tags[11] != 24:
   raise RuntimeError('shared ELF is missing bounded SysV hash/symbol metadata')
  hash_at = vaddr_offset(tags[4], 8)
  buckets, chains = struct.unpack_from('<II', image_bytes, hash_at)
  if not (1 <= buckets <= 4096 and 1 < chains <= 4096):
   raise RuntimeError({'hash_buckets': buckets, 'hash_chains': chains})
  hash_bytes = 8 + 4 * (buckets + chains)
  vaddr_offset(tags[4], hash_bytes)
  vaddr_offset(tags[5], tags[10])
  vaddr_offset(tags[6], tags[11] * chains)
  relro_start, relro_end = relro_segment[3], relro_segment[3] + relro_segment[5]
  if any(not (relro_start <= tags[tag] and tags[tag] + size <= relro_end)
         for tag, size in ((4,hash_bytes),(5,tags[10]),(6,tags[11]*chains))):
   raise RuntimeError('dynamic hash/string/symbol tables escape GNU_RELRO')
  hash_value = 0
  for byte in b'sovren_main':
   hash_value = (hash_value << 4) + byte
   high = hash_value & 0xf0000000
   if high:
    hash_value ^= high >> 24
   hash_value &= ~high
  symbol_index = struct.unpack_from('<I', image_bytes, hash_at+8+4*(hash_value%buckets))[0]
  found_entry = None
  for _ in range(chains):
   if symbol_index == 0 or symbol_index >= chains:
    break
   symbol_at = vaddr_offset(tags[6] + symbol_index * 24, 24)
   name_offset = struct.unpack_from('<I', image_bytes, symbol_at)[0]
   info = image_bytes[symbol_at+4]
   section = struct.unpack_from('<H', image_bytes, symbol_at+6)[0]
   value = struct.unpack_from('<Q', image_bytes, symbol_at+8)[0]
   if name_offset < tags[10]:
    name_at = vaddr_offset(tags[5]+name_offset, tags[10]-name_offset)
    name = image_bytes[name_at:image_bytes.index(0, name_at, name_at+tags[10]-name_offset)]
    if name == b'sovren_main' and info >> 4 == 1 and info & 15 == 2 and section != 0:
     found_entry = value
     break
   symbol_index = struct.unpack_from('<I', image_bytes, hash_at+8+4*buckets+4*symbol_index)[0]
  if found_entry is None or not any(p[1] & 1 and p[3] <= found_entry < p[3]+p[5] for p in loads):
   raise RuntimeError('SysV hash does not resolve the exported executable sovren_main entry')
  cc = os.environ.get('CC', 'aarch64-linux-gnu-gcc' if machine == 183 else 'gcc')
  cc_command = [cc, '-O2', '-Wall', '-Wextra', '-Werror', str(host_source), '-ldl', '-o', str(host)]
  cbuild = run(cc_command)
  host_command = [*runner, str(host), str(shared_image)]
  executed = run(host_command)
  if executed.stdout != b'16\n':
   raise RuntimeError({'command': list(map(str, host_command)), 'stdout': executed.stdout.decode(errors='replace')})
  sha = lambda data: hashlib.sha256(data).hexdigest()
  return {
   'scope': 'C host dlopen/dlsym/call/dlclose of a Sovren-produced shared ELF; Linux '+arch+(' via user-QEMU' if runner else ' native'),
   'platform': platform.platform(), 'target_machine': machine,
   'compiler_sha256': sha(compiler.read_bytes()),
   'shared_builder_sha256': sha(builder.read_bytes()),
   'shared_core_sha256': sha((v.ROOT / ('tools/fast/native_core_arm64.sov' if machine == 183 else 'tools/fast/native_core.sov')).read_bytes()),
   'shared_builder_engine_sha256': sha(shared_compiler.read_bytes()),
   'app_source_sha256': sha(app.read_bytes()),
   'shared_image_sha256': sha(shared_image.read_bytes()),
   'host_source_sha256': sha(host_source.read_bytes()),
   'host_binary_sha256': sha(host.read_bytes()),
   'commands': [list(map(str, build_command)), list(map(str, emit_command)),
                list(map(str, cc_command)), list(map(str, host_command))],
   'build_stdout_sha256': sha(build.stdout), 'emit_stdout_sha256': sha(emit.stdout),
   'host_stdout_sha256': sha(executed.stdout), 'expected_stdout': '16\\n',
   'dlopen_call_dlclose_cycles': 16, 'each_call_returned': 42,
   'public_symbol_sovren_main': True,
   'symbol_resolution_evidence': 'C host resolved sovren_main with dlsym and invoked it successfully on every cycle',
   'timing_claim': False,
  }
 finally:
  if os.environ.get('SOVREN_KEEP_EMBED') != '1':
   import shutil
   shutil.rmtree(root)

def option_value(flag, default=None):
 for index, argument in enumerate(sys.argv):
  if argument == flag:
   if index + 1 >= len(sys.argv):
    raise ValueError('missing value for '+flag)
   return sys.argv[index+1]
  if argument.startswith(flag+'='):
   return argument[len(flag)+1:]
 return default

def main():
 compiler=v.ROOT/'compilers/linux/compiler'
 compiler_arg=option_value('--compiler')
 if compiler_arg is not None:
  compiler=(v.ROOT/compiler_arg).resolve()
 compiler_runner=shlex.split(option_value('--compiler-runner',''))
 runner=shlex.split(option_value('--runner',''))
 machine=struct.unpack_from('<H',compiler.read_bytes(),18)[0]
 assert machine in (62,183),f'unsupported ELF machine {machine}'
 cc=os.environ.get('CC','aarch64-linux-gnu-gcc' if machine==183 else 'gcc')
 deadline=float(option_value('--timeout','4'))
 assert 0 < deadline <= 60, 'timeout must be in (0,60]'
 with tempfile.TemporaryDirectory(prefix='sov-wt7-ffi-') as directory:
  root=Path(directory); source=root/'interop.c'; lib=root/'interop.so'
  source.write_text(C)
  c=subprocess.run([cc,'-shared','-fPIC',str(source),'-o',str(lib)],capture_output=True,timeout=deadline)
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
  v.case('C-float-callback',decl('c_cbfloat','callback i64','f32')+'add a f32 b f32:\n    return a + b\nmain:\n    unsafe:\n        print c_cbfloat(cfn(add)) is f32(42)\n','1\n')
  v.case('C-mixed-callback',decl('c_cbmix','callback i64','f64')+'add a i32 b f32 c f64:\n    return f64(a) + f64(b) + c\nmain:\n    unsafe:\n        print c_cbmix(cfn(add)) is f64(42)\n','1\n')
  s,o=sample('c_relro','','i64','c_relro()','1\n');v.case('loader-enforces-RELRO',s,o)
  v.case('extern-needs-unsafe',decl('c_i64','a i64','i64')+v.main_body('print c_i64(42)'),reject=True)
  v.case('extern-exact-parameter-type',decl('c_i8','a i8','i8')+'main:\n    unsafe:\n        print c_i8(42)\n',reject=True)
  v.case('extern-exact-arity',decl('c_i64','a i64','i64')+'main:\n    unsafe:\n        print c_i64()\n',reject=True)
  aggregate = 'struct CPair:\n    first i64\n    second i64\n'
  v.case('extern-by-value-aggregate-parameter-refused',aggregate+decl('c_take','value CPair','i64')+'main:\n    return 0\n',reject=True)
  v.case('extern-by-value-aggregate-return-refused',aggregate+decl('c_make','','CPair')+'main:\n    return 0\n',reject=True)
  v.case('extern-no-secret',decl('c_i64','a i64','i64')+'main:\n    secret value: 42\n    unsafe:\n        print c_i64(value)\n',reject=True)
  v.case('extern-declaration-in-task','main:\n    '+decl('c_i64','a i64','i64'),reject=True)
  v.case('C-async-call',decl('c_i32','a i32','i32')+'async child:\n    yield\n    unsafe:\n        return c_i32(i32(42))\nmain:\n    f: child()\n    print await(f)\n','42\n')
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
  embedding = embedded_host_probe(compiler, runner, machine, deadline)
  print('C host embedded shared image passed: '+embedding['scope'],flush=True)
  exit_code = v.main()
  output_arg=option_value('--output')
  if output_arg is None:
   output_arg=option_value('-o')
  output = Path(output_arg) if output_arg is not None else None
  if output is not None and output.is_file():
   report = json.loads(output.read_text())
   report['embedded_host'] = embedding
   output.write_text(json.dumps(report, indent=2)+'\n')
  return exit_code
if __name__=='__main__':
 raise SystemExit(main())
