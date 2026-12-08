/* Exercise the production adapter against POSIX pthreads on Linux. This
 * qualifies adapter state/ownership, not Apple's loader or kernel ABI. */
#define _GNU_SOURCE
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>
#include <sched.h>
#include "../../native_darwin_threads.c"

static U *services;
static _Atomic unsigned ready, release_workers, failures;
static unsigned protected_imports;
H U *mp_services(void) { return services; }
H I mp_kernel(U n,U a,U b,U c,U d,U e,U f) {
 (void)d;(void)e;(void)f;
 if(n==197) {
  void *p=mmap((void*)(uintptr_t)a,b,c,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
  return p==MAP_FAILED?-12:(I)(uintptr_t)p;
 }
 if(n==73)return munmap((void*)(uintptr_t)a,b);
 if(n==74) {
  if(a==(U)(uintptr_t)services&&b==16384&&c==PROT_READ)protected_imports++;
  return mprotect((void*)(uintptr_t)a,b,c);
 }
 return -38;
}
static U key_create(U key,U destructor) {
 return pthread_key_create((pthread_key_t*)(uintptr_t)key,(void(*)(void*))(uintptr_t)destructor);
}
static U key_get(U key) {return (U)(uintptr_t)pthread_getspecific(key);}
static U key_set(U key,U value) {return pthread_setspecific(key,(void*)(uintptr_t)value);}
static U create(U handle,U attr,U entry,U arg) {
 return pthread_create((pthread_t*)(uintptr_t)handle,(pthread_attr_t*)(uintptr_t)attr,
   (void*(*)(void*))(uintptr_t)entry,(void*)(uintptr_t)arg);
}
static U join(U handle,U result) {return pthread_join(handle,(void**)(uintptr_t)result);}
static U attr_init(U attr) {return pthread_attr_init((pthread_attr_t*)(uintptr_t)attr);}
static U attr_destroy(U attr) {return pthread_attr_destroy((pthread_attr_t*)(uintptr_t)attr);}
static U attr_stack(U attr,U size) {return pthread_attr_setstacksize((pthread_attr_t*)(uintptr_t)attr,size);}
static U attr_guard(U attr,U size) {return pthread_attr_setguardsize((pthread_attr_t*)(uintptr_t)attr,size);}
static U worker(U descriptor) {
 U *d=(U*)(uintptr_t)descriptor, tls=descriptor+256;
 if(mp_threads(65538,0,0,0)!=0||mp_threads(158,4097,tls,0)!=0)atomic_fetch_add(&failures,1);
 pthread_attr_t attr;size_t size=0,guard=0;
 if(pthread_getattr_np(pthread_self(),&attr))atomic_fetch_add(&failures,1);
 else {
  pthread_attr_getstacksize(&attr,&size);pthread_attr_getguardsize(&attr,&guard);
  pthread_attr_destroy(&attr);
  if(size!=1048576||guard!=16384)atomic_fetch_add(&failures,1);
 }
 atomic_fetch_add(&ready,1);
 while(!atomic_load(&release_workers))sched_yield();
 for(unsigned i=0;i<10000;i++)if(mp_threads(65538,0,0,0)!=(I)tls)atomic_fetch_add(&failures,1);
 d[2]=tls;
 return 42;
}
static void require(int condition) {if(!condition){fputs("adapter assertion failed\n",stderr);exit(1);}}
int main(void) {
 alarm(30);
 services=mmap(0,32768,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
 require(services!=MAP_FAILED);
 U imports[]={ (U)(uintptr_t)create,(U)(uintptr_t)join,(U)(uintptr_t)key_create,
  (U)(uintptr_t)key_get,(U)(uintptr_t)key_set,(U)(uintptr_t)attr_init,
  (U)(uintptr_t)attr_destroy,(U)(uintptr_t)attr_stack,(U)(uintptr_t)attr_guard };
 for(unsigned i=0;i<IMPORT_COUNT;i++)services[i]=imports[i];
 require(mp_threads(65538,0,0,0)==0);
 U main_tls[32]={42};
 require(mp_threads(158,4097,(U)(uintptr_t)main_tls,0)==0);
 require(mp_threads(158,0,1,0)==-22&&mp_threads(65539,0,0,0)==-22&&mp_threads(65540,0,0,0)==-22);
 for(unsigned batch=0;batch<80;batch++) {
  U *descriptors[8];atomic_store(&ready,0);atomic_store(&release_workers,0);
  for(unsigned i=0;i<8;i++) {
   descriptors[i]=mmap(0,4096,3,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);require(descriptors[i]!=MAP_FAILED);
   require(mp_threads(65539,(U)(uintptr_t)worker,(U)(uintptr_t)descriptors[i],0)==1);
  }
  while(atomic_load(&ready)<8)sched_yield();
  require(mp_threads(65538,0,0,0)==(I)(uintptr_t)main_tls);
  atomic_store(&release_workers,1);
  for(unsigned i=0;i<8;i++) {
   U d=(U)(uintptr_t)descriptors[i];
   require(mp_threads(65540,d,0,0)==0&&descriptors[i][2]==d+256);
   require(mp_threads(65540,d,0,0)==-22);
   require(munmap(descriptors[i],4096)==0);
  }
 }
 require(protected_imports==1&&atomic_load(&failures)==0);
 pid_t child=fork();require(child>=0);
 if(!child){services[0]=0;_exit(2);}
 int status;require(waitpid(child,&status,0)==child&&WIFSIGNALED(status)&&WTERMSIG(status)==11);
 puts("640 workers; 6400000 isolated TLS reads; guarded stacks; joins; read-only imports: PASS");
 return 0;
}
