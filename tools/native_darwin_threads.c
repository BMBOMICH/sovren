/* Shared Darwin pthread services. Imports are bound by dyld before LC_MAIN.
 * The OS keeps its FS/TPIDR TCB; Sovren owns a pthread-specific TLS record.
 * No result, compiler state or input bytes survive a process invocation. */
typedef unsigned long long U;
typedef long long I;
typedef unsigned int D;
typedef unsigned char B;
#define H __attribute__((visibility("hidden")))
typedef U (*F0)(void);
typedef U (*F1)(U);
typedef U (*F2)(U,U);
typedef U (*F3)(U,U,U);
typedef U (*F4)(U,U,U,U);
enum { CREATE,JOIN,KEY_CREATE,KEY_GET,KEY_SET,ATTR_INIT,ATTR_DESTROY,
       ATTR_STACK,ATTR_GUARD,IMPORT_COUNT };
extern H U *mp_services(void);
extern H I mp_kernel(U n,U a,U b,U c,U d,U e,U f);
typedef struct { U key; } State;
typedef struct { U entry,argument; } Thread;
#define API(n,T) ((T)api[n])
static State *state(U *api) {
 U *slot=(U*)((B*)api+16384);
 if(!*slot) {
  I p=mp_kernel(197,0,4096,3,0x1002,(U)-1,0);
  if(p<0)return 0;
  State *s=(State*)(U)p;
  if(API(KEY_CREATE,F2)((U)&s->key,0)) {
   mp_kernel(73,p,4096,0,0,0,0);return 0;
  }
  /* The import page becomes read-only after dyld has finished binding it. */
  if(mp_kernel(74,(U)api,16384,1,0,0,0)) {
   mp_kernel(73,p,4096,0,0,0,0);return 0;
  }
  *slot=(U)s;
 }
 return (State*)*slot;
}
static U thread_main(U opaque) {
 Thread *t=(Thread*)opaque;
 U (*entry)(U)=(U(*)(U))t->entry;
 U argument=t->argument;
 U result=entry(argument);
 U *api=mp_services();State *s=state(api);
 if(s)API(KEY_SET,F2)(s->key,0);
 mp_kernel(73,(U)t,4096,0,0,0,0);
 return result;
}
H I mp_threads(U n,U a,U b,U c) {
 U *api=mp_services();State *s=state(api);if(!s)return -12;
 if(n==65538)return API(KEY_GET,F1)(s->key);
 if(n==158) {
  if(a!=4097||!b)return -22;
  return API(KEY_SET,F2)(s->key,b)?-5:0;
 }
 if(n==65539) {
  if(!a||!b)return -22;
  I p=mp_kernel(197,0,4096,3,0x1002,(U)-1,0);if(p<0)return p;
  Thread *t=(Thread*)(U)p;t->entry=a;t->argument=b;
  B attributes[256];U handle=0;
  I result=(I)API(ATTR_INIT,F1)((U)attributes);
  if(!result) {
   result=(I)API(ATTR_STACK,F2)((U)attributes,1048576);
   if(!result)result=(I)API(ATTR_GUARD,F2)((U)attributes,16384);
   if(!result)result=(I)API(CREATE,F4)((U)&handle,(U)attributes,(U)&thread_main,(U)t);
   API(ATTR_DESTROY,F1)((U)attributes);
  }
  if(result){mp_kernel(73,p,4096,0,0,0,0);return -5;}
  ((U*)b)[1]=handle;return 1;
 }
 if(n==65540) {
  if(!a)return -22;
  U handle=((U*)a)[1];
  if(!handle)return -22;
  I result=(I)API(JOIN,F2)(handle,0);
  if(result)return -5;
  ((U*)a)[1]=0;return 0;
 }
 (void)c;return -38;
}
