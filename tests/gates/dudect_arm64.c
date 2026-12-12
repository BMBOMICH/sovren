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
#include "dudect.h"
static uintptr_t target;
/* The pinned compiler documents a conservative all-clobber internal ABI. */
__attribute__((noinline)) static void invoke(void *p) {
  register uintptr_t entry __asm__("x16")=target;
  register void *arg __asm__("x0")=p;
  __asm__ volatile("sub sp, sp, #16\n str x0, [sp]\n blr x16\n add sp, sp, #16"
    : "+r"(entry), "+r"(arg) : : "x1","x2","x3","x4","x5","x6","x7","x8","x9","x10","x11","x12","x13","x14","x15","x17","x18","x19","x20","x21","x22","x23","x24","x25","x26","x27","x28","x30","memory","cc");
}
uint8_t do_one_computation(uint8_t *data) { invoke(data);return data[0]; }
void prepare_inputs(dudect_config_t *c,uint8_t *data,uint8_t *classes) {
  randombytes(data,c->number_measurements*c->chunk_size);
  for(size_t i=0;i<c->number_measurements;i++) {
    classes[i]=randombit();
    if(classes[i]==0) memset(data+i*c->chunk_size,0,c->chunk_size);
  }
}
int main(int argc,char **argv) {
  if(argc!=3 && argc!=4)return 2;
  FILE *f=fopen(argv[1],"rb");if(!f)return 3;
  Elf64_Ehdr h;if(fread(&h,sizeof h,1,f)!=1||memcmp(h.e_ident,ELFMAG,SELFMAG)||h.e_machine!=EM_AARCH64)return 4;
  uintptr_t loadbase=h.e_type==ET_DYN?0x600000000000UL:0;
  for(unsigned i=0;i<h.e_phnum;i++) {
    Elf64_Phdr p;fseek(f,(long)(h.e_phoff+i*h.e_phentsize),SEEK_SET);
    if(fread(&p,sizeof p,1,f)!=1)return 5;
    if(p.p_type!=PT_LOAD)continue;
    uintptr_t start=(loadbase+p.p_vaddr)&~4095UL;size_t sz=(loadbase+p.p_vaddr-start+p.p_memsz+4095)&~4095UL;
    void *mem=mmap((void*)start,sz,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS|MAP_FIXED_NOREPLACE,-1,0);
    if(mem==MAP_FAILED){perror("map emitted ELF");return 6;}
    fseek(f,(long)p.p_offset,SEEK_SET);if(fread((void*)(loadbase+p.p_vaddr),1,p.p_filesz,f)!=p.p_filesz)return 7;
    __builtin___clear_cache((char *)mem,(char *)mem+sz);
    int prot=((p.p_flags&PF_R)?PROT_READ:0)|((p.p_flags&PF_W)?PROT_WRITE:0)|((p.p_flags&PF_X)?PROT_EXEC:0);
    if((prot&(PROT_WRITE|PROT_EXEC))==(PROT_WRITE|PROT_EXEC)||mprotect(mem,sz,prot))return 11;
  }
  fclose(f);target=loadbase+strtoull(argv[2],NULL,0);
  uint8_t warm[64]={0};invoke(warm);
  /* FIPS-197 SubBytes of an all-zero state must be 0x63 in all lanes. */
  static const uint8_t aes_zero[16]={0x66,0xe9,0x4b,0xd4,0xef,0x8a,0x2c,0x3b,0x88,0x4c,0xfa,0x59,0xca,0x34,0x2b,0x2e};
  for(int i=0;i<8;i++) {
    uint64_t expected=(0x63 & (1<<i)) ? UINT64_MAX : 0;
    if(((uint64_t *)warm)[i]!=expected)return 8;
  }
  dudect_config_t conf={.chunk_size=64,.number_measurements=argc==4?4000:20000};
  dudect_ctx_t ctx;dudect_init(&ctx,&conf);
  for(int i=0;i<8;i++)if(dudect_main(&ctx)==DUDECT_LEAKAGE_FOUND){dudect_free(&ctx);return 1;}
  ttest_ctx_t *best=max_test(&ctx);
  if(best->n[0]+best->n[1]<DUDECT_ENOUGH_MEASUREMENTS){dudect_free(&ctx);return 9;}
  double value=fabs(t_compute(best));
  printf("SOVREN_DUDECT={\"max_abs_t\":%.9g,\"measurements\":%.0f}\n",value,best->n[0]+best->n[1]);
  int failed=!isfinite(value)||value>4.5;
  dudect_free(&ctx);return failed;

}
