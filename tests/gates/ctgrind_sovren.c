/* Test-only loader: invoke the exact emitted Sovren AES code from dudect.
 * The ELF is a fresh local compiler output, never an untrusted input. */
#define _GNU_SOURCE
#include <elf.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <signal.h>
#include <ucontext.h>
#include <stdint.h>
#include <valgrind/memcheck.h>
#include "emitted_x86_runtime.h"
static uintptr_t target;
/* The pinned compiler documents a conservative all-clobber internal ABI. */
__attribute__((noinline)) static void invoke(void *p) {
  uintptr_t entry=target;
  __asm__ volatile("push %%rbx\n push %%r12\n push %%r13\n push %%r14\n push %%r15\n call *%%rax\n pop %%r15\n pop %%r14\n pop %%r13\n pop %%r12\n pop %%rbx"
    : "+a"(entry),"+D"(p) : : "rsi","rdx","rcx","r8","r9","r10","r11","memory","cc");
}
static void fault(int n,siginfo_t *info,void *v){
  ucontext_t *u=v;
  fprintf(stderr,"emitted dudect fault: rip=%llx fault=%p r14=%llx target=%llx\n",(unsigned long long)u->uc_mcontext.gregs[REG_RIP],info->si_addr,(unsigned long long)u->uc_mcontext.gregs[REG_R14],(unsigned long long)target);
  _exit(10);
}
int main(int argc,char **argv) {
  struct sigaction sa={.sa_sigaction=fault,.sa_flags=SA_SIGINFO};sigaction(SIGSEGV,&sa,0);
  if(argc!=3 && argc!=4)return 2;
  FILE *f=fopen(argv[1],"rb");if(!f)return 3;
  Elf64_Ehdr h;if(fread(&h,sizeof h,1,f)!=1||memcmp(h.e_ident,ELFMAG,SELFMAG)||h.e_machine!=EM_X86_64)return 4;
  uintptr_t loadbase=h.e_type==ET_DYN?0x600000000000UL:0;
  for(unsigned i=0;i<h.e_phnum;i++) {
    Elf64_Phdr p;fseek(f,(long)(h.e_phoff+i*h.e_phentsize),SEEK_SET);
    if(fread(&p,sizeof p,1,f)!=1)return 5;
    if(p.p_type!=PT_LOAD)continue;
    uintptr_t start=(loadbase+p.p_vaddr)&~4095UL;size_t sz=(loadbase+p.p_vaddr-start+p.p_memsz+4095)&~4095UL;
    void *mem=mmap((void*)start,sz,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS|MAP_FIXED_NOREPLACE,-1,0);
    if(mem==MAP_FAILED){perror("map emitted ELF");return 6;}
    fseek(f,(long)p.p_offset,SEEK_SET);if(fread((void*)(loadbase+p.p_vaddr),1,p.p_filesz,f)!=p.p_filesz)return 7;
    int prot=((p.p_flags&PF_R)?PROT_READ:0)|((p.p_flags&PF_W)?PROT_WRITE:0)|((p.p_flags&PF_X)?PROT_EXEC:0);
    if((prot&(PROT_WRITE|PROT_EXEC))==(PROT_WRITE|PROT_EXEC)||mprotect(mem,sz,prot))return 11;
  }
  fclose(f);target=loadbase+strtoull(argv[2],NULL,0);
  if(emitted_runtime_start())return 12;
  unsigned char data[32];
  for(unsigned k=0;k<2;k++) {
    for(unsigned j=0;j<32;j++)data[j]=(unsigned char)(k*71+j*13);
    VALGRIND_MAKE_MEM_UNDEFINED(data,sizeof data);
    invoke(data);
    VALGRIND_MAKE_MEM_DEFINED(data,sizeof data);
  }
  return 0;
}
