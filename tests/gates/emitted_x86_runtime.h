/* Minimal native thread record for calling freshly emitted Sovren tasks from
 * a C test loader. Match tools/fast/rt.sov::_sov_tls_start without installing
 * the product's process-wide seccomp/exit policy into the test harness. */
#include <asm/prctl.h>
#include <stdint.h>
#include <sys/syscall.h>
#include <unistd.h>

static int emitted_runtime_start(void) {
  uint64_t *record=mmap(NULL,4096,PROT_READ|PROT_WRITE,
                        MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
  if(record==MAP_FAILED)return -1;
  record[0]=(uintptr_t)record;
  record[96/8]=268435456;
  record[128/8]=UINT64_MAX;
  record[136/8]=UINT64_MAX;
  if(syscall(SYS_arch_prctl,ARCH_SET_GS,record))return -1;
  return 0;
}
