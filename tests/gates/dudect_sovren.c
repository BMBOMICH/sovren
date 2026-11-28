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
#define DUDECT_IMPLEMENTATION
#include "fixtures/crypto/dudect.h"
#include "emitted_x86_runtime.h"
static uintptr_t target;
/* The pinned compiler documents a conservative all-clobber internal ABI. */
__attribute__((noinline)) static void invoke(void *p) {
  uintptr_t entry=target;
  __asm__ volatile("push %%rbx\n push %%r12\n push %%r13\n push %%r14\n push %%r15\n call *%%rax\n pop %%r15\n pop %%r14\n pop %%r13\n pop %%r12\n pop %%rbx"
    : "+a"(entry),"+D"(p) : : "rsi","rdx","rcx","r8","r9","r10","r11","memory","cc");
}
uint8_t do_one_computation(uint8_t *data) { invoke(data);return data[0]; }
void prepare_inputs(dudect_config_t *c,uint8_t *data,uint8_t *classes) {
  randombytes(data,c->number_measurements*c->chunk_size);
  for(size_t i=0;i<c->number_measurements;i++) {
    classes[i]=randombit();
    if(classes[i]==0) memset(data+i*c->chunk_size,0,c->chunk_size);
  }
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
  uint8_t warm[16]={0};invoke(warm);
  /* FIPS-197 SubBytes of an all-zero state must be 0x63 in all lanes. */
  static const uint8_t aes_zero[16]={0x66,0xe9,0x4b,0xd4,0xef,0x8a,0x2c,0x3b,0x88,0x4c,0xfa,0x59,0xca,0x34,0x2b,0x2e};
  for(int i=0;i<16;i++)if(warm[i]!=(argc==4?aes_zero[i]:0x63))return 8;
  dudect_config_t conf={.chunk_size=16,.number_measurements=argc==4?4000:20000};
  dudect_ctx_t ctx;dudect_init(&ctx,&conf);
  for(int i=0;i<8;i++)if(dudect_main(&ctx)==DUDECT_LEAKAGE_FOUND){dudect_free(&ctx);return 1;}
  ttest_ctx_t *best=max_test(&ctx);
  if(best->n[0]+best->n[1]<DUDECT_ENOUGH_MEASUREMENTS){dudect_free(&ctx);return 9;}
  dudect_free(&ctx);return 0;
}
