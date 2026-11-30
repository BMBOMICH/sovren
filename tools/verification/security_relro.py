#!/usr/bin/env python3
"""Prove meaningful GNU RELRO on native x64 and a full ARM64 target kernel."""
import argparse
import gzip
import hashlib
import os
from pathlib import Path
import platform
import resource
import shutil
import stat
import struct
import subprocess
import sys
import tempfile

ROOT = Path(os.environ.get('SOVREN_SECURITY_ROOT', Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(ROOT / 'tools/verification'))
from security_common import elf, file_at, floor, receipt, run, sha
from kernel_seccomp import newc

C = r"""#define _GNU_SOURCE
#include <link.h>
#include <stdint.h>
#include <signal.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>
struct range { uintptr_t address, length, got; };
static int find(struct dl_phdr_info *p, size_t n, void *argument) {
 (void)n;
 if (p->dlpi_name && p->dlpi_name[0]) return 0;
 struct range *r = argument;
 const ElfW(Dyn) *dynamic = 0;
 for (int i=0; i<p->dlpi_phnum; ++i) {
  const ElfW(Phdr) *h = &p->dlpi_phdr[i];
  if (h->p_type == PT_GNU_RELRO) {
   r->address=p->dlpi_addr+h->p_vaddr; r->length=h->p_memsz;
  }
  if (h->p_type == PT_DYNAMIC) dynamic=(void *)(p->dlpi_addr+h->p_vaddr);
 }
 uintptr_t rela=0, size=0;
 if (!dynamic) return 1;
 for (const ElfW(Dyn) *d=dynamic; d->d_tag!=DT_NULL; ++d) {
  if (d->d_tag==DT_RELA) rela=d->d_un.d_ptr;
  if (d->d_tag==DT_RELASZ) size=d->d_un.d_val;
 }
 if (rela && rela<p->dlpi_addr) rela+=p->dlpi_addr;
 if (!rela) return 1;
 for (size_t i=0; i<size/sizeof(ElfW(Rela)); ++i) {
  const ElfW(Rela) *entry=(const ElfW(Rela) *)rela+i;
#if defined(__aarch64__)
  int is_got=ELF64_R_TYPE(entry->r_info)==R_AARCH64_GLOB_DAT;
#else
  int is_got=ELF64_R_TYPE(entry->r_info)==R_X86_64_GLOB_DAT;
#endif
  uintptr_t at=p->dlpi_addr+entry->r_offset;
  if (is_got && at>=r->address && at+sizeof(uintptr_t)<=r->address+r->length) {
   r->got=at; break;
  }
 }
 return 1;
}
long security_relro(long positive_control) {
 struct range r={0};
 dl_iterate_phdr(find,&r);
 if (!r.address || !r.length || !r.got) return -1;
 pid_t child=fork();
 if (child<0) return -2;
 if (!child) {
  if (positive_control) {
   long page=sysconf(_SC_PAGESIZE);
   uintptr_t base=r.address & ~((uintptr_t)page-1);
   uintptr_t end=(r.address+r.length+page-1)&~((uintptr_t)page-1);
   /* This private child is a diagnostic control. Only the RELRO data page
      becomes writable; no executable mapping or release image changes. */
   if (mprotect((void *)base,end-base,PROT_READ|PROT_WRITE)) _exit(92);
  }
  *(volatile unsigned char *)r.got ^= 1;
  _exit(0);
 }
 int status=0;
 if (waitpid(child,&status,0)!=child) return -3;
 return positive_control ? WIFEXITED(status)&&WEXITSTATUS(status)==0 :
                          WIFSIGNALED(status)&&WTERMSIG(status)==SIGSEGV;
}
"""
INIT = r"""#include <stdio.h>
#include <sys/reboot.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <unistd.h>
int main(void) {
 struct utsname u;
 if (uname(&u)) return 3;
 printf("RELRO-KERNEL %s %s %s\n",u.sysname,u.release,u.machine);
 for (int sample=0; sample<3; ++sample) {
  printf("RELRO-SAMPLE %d\n",sample);fflush(stdout);
  pid_t child=fork();
  if (!child) {execl("/probe","/probe",(char *)0);_exit(127);}
  int status=0;
  if (child<0 || waitpid(child,&status,0)!=child) return 4;
  printf("RELRO-STATUS %d\n",WIFEXITED(status)?WEXITSTATUS(status):128+WTERMSIG(status));
 }
 puts("RELRO-DONE");fflush(stdout);
 sync();reboot(RB_POWER_OFF);return 5;
}
"""


def build(directory, arch, virtual):
    default = ROOT / ('compilers/linux/compiler' if arch == 'x64' else 'compilers/linux/arm64/compiler.arm64')
    key = 'SOVREN_SECURITY_X64_COMPILER' if arch == 'x64' else 'SOVREN_SECURITY_ARM64_COMPILER'
    compiler = Path(os.environ.get(key, default))
    runner = [] if arch == 'x64' else ['qemu-aarch64']
    c_compiler = 'gcc' if arch == 'x64' else 'aarch64-linux-gnu-gcc'
    source = directory / 'relro.c'; source.write_text(C)
    library = directory / 'libsecurity-relro.so'
    command = [c_compiler, '-O2', '-Wall', '-Wextra', '-Werror', '-fPIC', '-shared', source,
               '-Wl,-z,relro,-z,now', '-o', library]
    if arch == 'x64': command.insert(1, '-fcf-protection=branch')
    run(command)
    soname = '/lib/libsecurity-relro.so' if virtual else str(library)
    text = (f'extern "{soname}" security_relro mode i64 returns i64\n'
            'main:\n    unsafe:\n        print security_relro(0)\n        print security_relro(1)\n    return 0\n')
    source = directory / 'probe.sov'; source.write_text(text)
    image = directory / 'probe'
    run([*runner, compiler, source, '-o', image])
    data, info = elf(image); floor(image)
    relro = [s for s in info['segments'] if s['type'] == 0x6474e552]
    dynamic = [s for s in info['segments'] if s['type'] == 2]
    assert len(relro) == len(dynamic) == 1 and relro[0]['mem'] > 0
    relro, dynamic = relro[0], dynamic[0]
    assert relro['addr'] <= dynamic['addr'] and dynamic['addr'] + dynamic['mem'] <= relro['addr'] + relro['mem']
    tags = dict(struct.unpack_from('<QQ', data, dynamic['off'] + offset)
                for offset in range(0, dynamic['size'], 16))
    assert tags.get(30, 0) & 8 and 24 in tags and tags.get(0x6ffffffb, 0) & 1, 'BIND_NOW required'
    # Direct GLOB_DAT calls need no PLT or DT_PLTGOT. Require the actual
    # relocation destinations to lie in RELRO and test one of those cells.
    assert tags.get(9) == 24 and tags.get(8, 0) > 0 and tags[8] % 24 == 0
    relocations = [struct.unpack_from('<QQq', data, file_at(info, tags[7]) + offset)
                   for offset in range(0, tags[8], 24)]
    got = [address for address, symbol, addend in relocations
           if symbol & 0xffffffff == (6 if arch == 'x64' else 1025)]
    assert got and all(relro['addr'] <= address and address + 8 <= relro['addr'] + relro['mem']
                       for address in got), 'GOT relocation destinations must be inside RELRO'
    return image, library, dict(architecture=arch, compiler_sha256=sha(compiler),
        source_sha256=sha(source), image_sha256=sha(image), image_bytes=len(data),
        c_source_sha256=hashlib.sha256(C.encode()).hexdigest(), library_sha256=sha(library),
        c_compile_command=list(map(str, command)), relro=relro, dynamic=dynamic, got=got,
        bind_now=True, size_policy='Measured without a byte cap; security floor is mandatory')


def virtual_run(directory, image, library, kernel, expected_hash):
    assert sha(kernel) == expected_hash, 'kernel fixture hash differs'
    src, init = directory/'init.c', directory/'init'; src.write_text(INIT)
    run(['aarch64-linux-gnu-gcc', '-Os', '-static', '-s', src, '-o', init])
    entries = [('dev', stat.S_IFDIR|0o755, b'',0,0), ('lib', stat.S_IFDIR|0o755,b'',0,0),
               ('dev/console',stat.S_IFCHR|0o600,b'',5,1), ('dev/null',stat.S_IFCHR|0o666,b'',1,3)]
    for name, path in [('init',init),('probe',image),('lib/libsecurity-relro.so',library),
        ('lib/ld-linux-aarch64.so.1',Path('/usr/aarch64-linux-gnu/lib/ld-linux-aarch64.so.1')),
        ('lib/libc.so.6',Path('/usr/aarch64-linux-gnu/lib/libc.so.6'))]:
        entries.append((name,stat.S_IFREG|0o755,path.read_bytes(),0,0))
    ramdisk = directory/'initrd'; ramdisk.write_bytes(newc(entries))
    boot = kernel
    if kernel.read_bytes()[:2] == b'\x1f\x8b':
        boot = directory/'Image'; boot.write_bytes(gzip.decompress(kernel.read_bytes()))
    command = ['qemu-system-aarch64','-machine','virt','-cpu','cortex-a57','-accel','tcg','-m','512',
        '-smp','1','-nographic','-no-reboot','-nic','none','-kernel',boot,'-initrd',ramdisk,
        '-append','console=ttyAMA0 rdinit=/init panic=-1 quiet']
    p = subprocess.run(list(map(str,command)),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT,timeout=120)
    serial = p.stdout.decode(errors='replace').replace('\r','')
    assert p.returncode == 0 and serial.count('RELRO-DONE') == 1, serial[-4000:]
    rows=[]
    for sample in range(3):
        fragment=serial.split(f'RELRO-SAMPLE {sample}\n',1)[1].split('RELRO-STATUS ',1)
        assert fragment[0] == '1\n1\n' and int(fragment[1].splitlines()[0]) == 0, serial
        rows.append(dict(sample=sample,exit=0,stdout='1\n1\n',relro_write_fault=True,writable_child_control=True))
    return rows, dict(mode='full-system-ARM64-target-kernel',command=list(map(str,command)),
        kernel_sha256=sha(kernel),boot_kernel_sha256=sha(boot),init_sha256=sha(init),initrd_sha256=sha(ramdisk),
        libc_sha256=sha('/usr/aarch64-linux-gnu/lib/libc.so.6'),
        loader_sha256=sha('/usr/aarch64-linux-gnu/lib/ld-linux-aarch64.so.1'),serial=serial,
        qemu_sha256=sha(shutil.which('qemu-system-aarch64')))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=['native','vm'],required=True)
    parser.add_argument('--kernel',type=Path)
    parser.add_argument('--kernel-sha256')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    if args.mode == 'native': assert platform.machine() == 'x86_64'
    else: assert args.kernel and args.kernel_sha256
    with tempfile.TemporaryDirectory(prefix='sovren-relro-') as td:
        directory=Path(td);image,library,inputs=build(directory,'x64' if args.mode=='native' else 'arm64',args.mode=='vm')
        if args.mode == 'vm': rows,execution=virtual_run(directory,image,library,args.kernel,args.kernel_sha256)
        else:
            rows=[]
            for sample in range(3):
                p=subprocess.run([image],capture_output=True,timeout=20)
                assert (p.returncode,p.stdout,p.stderr) == (0,b'1\n1\n',b''),(p.returncode,p.stdout,p.stderr)
                rows.append(dict(sample=sample,exit=0,stdout='1\n1\n',relro_write_fault=True,writable_child_control=True))
            execution=dict(mode='native-x64-target-kernel',kernel=platform.release())
        receipt('S01-meaningful-loader-RELRO',rows,args.output,inputs_extra=inputs,execution=execution,
            harness_sha256=sha(__file__),limits=['Only Linux target kernels are qualified; foreign and Apple loaders remain separate.',
            'The private child control changes only its own data-page permission and is never a release image.'])

if __name__ == '__main__': main()
