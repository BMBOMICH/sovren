/* Windows services for the existing Sovren x86-64 register convention.
 * Each output process owns its state. No translations or source results survive
 * a compiler invocation. Build with native_windows_entry.S into one PIC blob.
 */
typedef unsigned long long U;
typedef long long I;
typedef unsigned int D;
typedef unsigned short W;
typedef unsigned char B;
#define MS __attribute__((ms_abi))
#define H __attribute__((visibility("hidden")))
#define API(index,type) ((type)api[index])
enum {
 A_STD, A_READ, A_WRITE, A_OPEN, A_CLOSE, A_SEEK, A_SIZE,
 A_ALLOC, A_FREE, A_PROTECT, A_EXIT, A_CMD, A_UTF8, A_UTF16,
 A_PID, A_TID, A_TICK, A_QPC, A_QPF, A_SLEEP, A_TIME,
 A_END, A_FLUSH, A_ERROR, A_MODULE, A_INFO, A_ATTR, A_SETATTR,
 A_VEH, A_TEMP, A_DELETE, A_QUERY, A_CREATE, A_WAIT, A_EXITCODE, A_INHERIT,
 A_MOVE, A_SETINFO, A_CTHREAD, A_TLSALLOC, A_TLSGET, A_TLSSET, A_LOCK, A_UNLOCK, A_GETWS, A_SETWS, A_LOCALFREE, A_WER_EXCLUDE, A_WER_UNEXCLUDE, A_KERNEL_END,
 A_WAITADDR, A_WAKEONE, A_WAKEALL, A_SYNCH_END, A_RANDOM, A_SDDL, A_SECURITY, A_ADVAPI_END
};
typedef U (MS *F0)(void);
typedef U (MS *F1)(U);
typedef U (MS *F2)(U,U);
typedef U (MS *F3)(U,U,U);
typedef U (MS *F4)(U,U,U,U);
typedef U (MS *F5)(U,U,U,U,U);
typedef U (MS *F6)(U,U,U,U,U,U);
typedef U (MS *F7)(U,U,U,U,U,U,U);
typedef U (MS *F8)(U,U,U,U,U,U,U,U);
typedef U (MS *F10)(U,U,U,U,U,U,U,U,U,U);
typedef struct {
 U *api;
 U fd[4096];
 U signals[65];
 U veh;
 U startup[2];
 U stack_top;
 U tls_index;
 U thread_index;
 U private_process;
 U alt_stack;
 U alt_size;
 U fault_context;
 U fault_stack_low;
 U service_lock;
 U excluded_count;
 U excluded[512][3];
} State;
typedef struct {
 U *api;
 State *state;
 U entry;
 U argument;
 U stack_top;
 U alt_stack;
 U alt_size;
 U fault_context;
 U fault_stack_low;
} Thread;
extern H U wp_thread_call(U entry,U argument,U stack_top);
extern H U wp_signal_call(U entry,U signal,U stack_top);
extern H void wp_fault_call(U address,U length,U *api) __attribute__((noreturn));
extern H MS U wp_thread_entry(U opaque);

extern H MS U wp_veh_entry(U exception);
static U allocate(U *api,U n) {
 return API(A_ALLOC,F4)(0,n,0x3000,4);
}
static void release(U *api,U p) { if(p) API(A_FREE,F3)(p,0,0x8000); }
static State *state(U *api, U *slot) {
 if(!*slot) {
  State *s=(State*)allocate(api,sizeof(State));
  if(!s) return 0;
  U tls=API(A_TLSALLOC,F0)(),thread=API(A_TLSALLOC,F0)();
  if((D)tls==0xffffffff||(D)thread==0xffffffff) {release(api,(U)s);return 0;}
  s->api=api;s->tls_index=tls;s->thread_index=thread;
  s->fd[0]=API(A_STD,F1)((D)-10);
  s->fd[1]=API(A_STD,F1)((D)-11);
  s->fd[2]=API(A_STD,F1)((D)-12);
  *slot=(U)s;
 }
 return (State*)*slot;
}
static I error(U *api) {
 U e=API(A_ERROR,F0)();
 switch(e) {
 case 2: case 3: return -2;
 case 5: return -13;
 case 6: return -9;
 case 8: case 14: case 1450: case 1455: return -12;
 case 32: case 33: return -16;
 case 80: case 183: return -17;
 case 87: return -22;
 case 109: return -32;
 case 112: return -28;
 case 995: return -4;
 default: return -5;
 }
}
/* Serialize the process-wide WER registry and security descriptor. Secret
 * allocator state and alternate stacks remain owned by each worker's TLS. */
static void service_enter(State *s) {
 while(__atomic_exchange_n(&s->service_lock,1,__ATOMIC_ACQUIRE))
  __asm__ volatile("pause");
}
static void service_leave(State *s) {
 __atomic_store_n(&s->service_lock,0,__ATOMIC_RELEASE);
}
/* Deny new unprivileged process handles the memory/debugging and DACL
 * replacement rights used to inspect secrets. OWNER RIGHTS removes the
 * owner's implicit WRITE_DAC grant. Existing trusted parent handles and
 * elevated debug privileges remain outside this process-local boundary. */
static I private_process_locked(U *api,State *s) {
 if(s->private_process)return 0;
 const B policy[]="D:P(D;;0x000C2BFE;;;WD)(D;;0x000C2BFE;;;OW)(A;;GA;;;OW)(A;;GA;;;SY)";
 U descriptor=0;
 if(!API(A_SDDL,F4)((U)policy,1,(U)&descriptor,0))return error(api);
 U ok=API(A_SECURITY,F3)((U)-1,0x80000004,descriptor);
 I result=ok?0:error(api);API(A_LOCALFREE,F1)(descriptor);
 if(ok)__atomic_store_n(&s->private_process,1,__ATOMIC_RELEASE);
 return result;
}
static I private_process(U *api,State *s) {
 service_enter(s);
 I result=private_process_locked(api,s);
 service_leave(s);return result;
}
/* WER exclusions cover committed VirtualQuery regions, so repeated small
 * allocations in one arena do not exhaust the OS exclusion registry. */
static I exclude_memory_locked(U *api,State *s,U address,U length) {
 if(!address||!length||length>(U)-1-address)return -22;
 U end=address+length;
 while(address<end) {
  B query[48];
  if(API(A_QUERY,F3)(address,(U)query,sizeof(query))!=sizeof(query))return error(api);
  U base=*(U*)query,size=*(U*)(query+24);D status=*(D*)(query+32);
  if(status!=0x1000||!size||size>0xffffffff||base>address||size<address-base||base+size<=address)return -22;
  U found=0;
  for(U i=0;i<s->excluded_count;++i)if(s->excluded[i][0]==base&&s->excluded[i][1]==size)found=1;
  if(!found) {
   if(s->excluded_count==512)return -12;
   if((D)API(A_WER_EXCLUDE,F2)(base,size)!=0)return -5;
   U at=s->excluded_count++;s->excluded[at][0]=base;s->excluded[at][1]=size;s->excluded[at][2]=*(U*)(query+8);
  }
  address=base+size;
 }
 return 0;
}
static I exclude_memory(U *api,State *s,U address,U length) {
 service_enter(s);
 I result=exclude_memory_locked(api,s,address,length);
 service_leave(s);return result;
}
/* Caller holds service_lock across VirtualFree and removal, so another
 * secret allocation cannot reuse a stale registry entry at the same address. */
static void unexclude_allocation(U *api,State *s,U allocation) {
 for(U i=0;i<s->excluded_count;) {
  if(s->excluded[i][2]==allocation &&
     (D)API(A_WER_UNEXCLUDE,F1)(s->excluded[i][0])==0) {
   --s->excluded_count;
   for(U j=0;j<3;++j)s->excluded[i][j]=s->excluded[s->excluded_count][j];
   continue;
  }
  ++i;
 }
}
static I release_memory(U *api,State *s,U address) {
 service_enter(s);
 I result=API(A_FREE,F3)(address,0,0x8000)?0:error(api);
 if(!result)unexclude_allocation(api,s,address);
 service_leave(s);return result;
}
static I lock_memory(U *api,U address,U length) {
 if(!address||!length||length>(U)-1-address)return -22;
 if(API(A_LOCK,F2)(address,length))return 0;
 /* Windows charges locked pages against the minimum working set. Raise its
  * bound only after a real lock refusal, and require the retried lock. */
 U low=0,high=0;
 if(!API(A_GETWS,F3)((U)-1,(U)&low,(U)&high))return error(api);
 U extra=(length+8191)&~4095ULL;
 if(extra<length||low>(U)-1-extra)return -12;
 low+=extra;if(high<low)high=low;
 if(!API(A_SETWS,F3)((U)-1,low,high))return error(api);
 return API(A_LOCK,F2)(address,length)?0:error(api);
}
static U textlen(const B *p) { U n=0; while(p[n]) ++n; return n; }
static W *wide(U *api,const B *p) {
 if(!p) return 0;
 U n=textlen(p); if(n>0x7ffffffe) return 0;
 if(n>=4&&p[0]=='/'&&p[1]=='t'&&p[2]=='m'&&p[3]=='p'&&(n==4||p[4]=='/')) {
  W *w=(W*)allocate(api,(n+32770)*2);if(!w)return 0;
  U prefix=API(A_TEMP,F2)(32768,(U)w);
  U skip=n==4?4:5;
  if(!prefix||prefix>=32768||!API(A_UTF16,F6)(65001,8,(U)(p+skip),n-skip+1,(U)(w+prefix),n+1)) {
   release(api,(U)w);return 0;
  }
  return w;
 }
 U count=API(A_UTF16,F6)(65001,8,(U)p,n+1,0,0);
 if(!count) return 0;
 W *w=(W*)allocate(api,count*2);
 if(!w) return 0;
 if(!API(A_UTF16,F6)(65001,8,(U)p,n+1,(U)w,count)) { release(api,(U)w); return 0; }
 return w;
}
static U protection(U p) {
 if(!(p&7)) return 1;
 if(p&4) return (p&2)?0x40:0x20;
 return (p&2)?4:2;
}
static U handle(State *s,U fd) { return fd<4096?s->fd[fd]:0; }
static I openfile(U *api,State *s,const B *path,U flags) {
 W *w=wide(api,path); if(!w) return -22;
 U access=(flags&3)==0?0x80000000:((flags&3)==1?0x40000000:0xc0000000);
 U disposition=3;
 if(flags&64) disposition=(flags&128)?1:((flags&512)?2:4);
 else if(flags&512) disposition=5;
 U attributes=0x80;
 if(flags&65536)attributes|=0x02000000;
 if(flags&4096)attributes|=0x80000000;
 U share=(flags&0x40000000)?1:7;
 U h=API(A_OPEN,F7)((U)w,access,share,0,disposition,attributes,0);
 release(api,(U)w);
 if(h==(U)-1) return error(api);
 if(flags&1024) {
  I off; if(!API(A_SEEK,F4)(h,0,(U)&off,2)) { I e=error(api);API(A_CLOSE,F1)(h);return e; }
 }
 for(U fd=3;fd<4096;++fd) if(!s->fd[fd]) { s->fd[fd]=h;return fd; }
 API(A_CLOSE,F1)(h);return -24;
}
static I stat_handle(U *api,U h,U out) {
 if(!out) return -14;
 D info[13];
 if(!API(A_INFO,F2)(h,(U)info)) return error(api);
 B *p=(B*)out;for(U i=0;i<144;++i)p[i]=0;
 U *q=(U*)out;
 q[0]=info[7];q[1]=((U)info[11]<<32)|info[12];q[2]=info[10];
 *(D*)(p+24)=((info[0]&16)?0040000:0100000)|((info[0]&1)?0444:0666);
 q[6]=((U)info[8]<<32)|info[9];q[7]=4096;q[8]=(q[6]+511)/512;
 for(U j=0;j<3;++j) {
  U at=j==0?3:(j==1?5:1);
  U tick=((U)info[at+1]<<32)|info[at];
  I epoch=(I)tick-116444736000000000LL;
  q[9+j*2]=(I)(epoch/10000000);q[10+j*2]=(I)(epoch%10000000)*100;
 }
 return 0;
}
/* Private compiler service: bytes safe to wipe in this stack page. Keep
 * Windows' loader frames above the generated program's entry stack intact,
 * and query current protection without committing or changing guard pages. */
static U wipe_span(U *api,State *s,U address,U length) {
 Thread *thread=(Thread*)API(A_TLSGET,F1)(s->thread_index);
 U stack_top=thread?thread->stack_top:s->stack_top;
 if(address>=stack_top)return 0;
 B region[48];
 if(API(A_QUERY,F3)(address,(U)region,sizeof(region))!=sizeof(region))return 0;
 U base=*(U*)region,size=*(U*)(region+24);
 D state=*(D*)(region+32),protect=*(D*)(region+36);
 if(state!=0x1000 || (protect&0x101) || !(protect&0xcc))return 0;
 if(address<base || address-base>=size)return 0;
 U available=size-(address-base);
 if(length>available)length=available;
 if(length>stack_top-address)length=stack_top-address;
 return length&~7ULL;
}
static I launch(U *api,State *s,U path,U arguments,U count) {
 if(!path||!arguments||!count)return -22;
 if(count>32767)return -7;
 U *argv=(U*)arguments,size=1;
 for(U i=0;i<count;++i) {
  if(!argv[i])return -14;
  U length=textlen((B*)argv[i]);if(length>32767||size>131068-length*2-3)return -7;
  size+=length*2+3;
 }
 B *command=(B*)allocate(api,size);if(!command)return -12;
 U at=0;
 for(U i=0;i<count;++i) {
  if(i)command[at++]=' ';command[at++]='"';
  const B *p=(B*)argv[i];U index=0;
  while(p[index]) {
   U slash=0;while(p[index]=='\\'){++slash;++index;}
   U copies=(p[index]=='"'||!p[index])?slash*2:slash;
   for(U k=0;k<copies;++k)command[at++]='\\';
   if(p[index]=='"')command[at++]='\\';
   if(p[index])command[at++]=p[index++];
  }
  command[at++]='"';
 }
 command[at]=0;
 W *program=wide(api,(B*)path),*line=wide(api,command);release(api,(U)command);
 if(!program||!line){release(api,(U)program);release(api,(U)line);return -22;}
 U characters=0;while(line[characters])++characters;
 if(characters>32766){release(api,(U)program);release(api,(U)line);return -7;}
 B startup[104],process[24];
 for(U i=0;i<sizeof(startup);++i)startup[i]=0;
 for(U i=0;i<sizeof(process);++i)process[i]=0;
 *(D*)startup=104;*(D*)(startup+60)=0x100;
 for(U i=0;i<3;++i) {*(U*)(startup+80+i*8)=s->fd[i];API(A_INHERIT,F3)(s->fd[i],1,1);}
 U ok=API(A_CREATE,F10)((U)program,(U)line,0,0,1,0x08000000,0,0,(U)startup,(U)process);
 I result=ok?0:error(api);release(api,(U)program);release(api,(U)line);
 if(!ok)return result;
 U handle=*(U*)process,thread=*(U*)(process+8);
 U waited=API(A_WAIT,F2)(handle,0xffffffff);D code=0;
 if(waited==0xffffffff)result=error(api);
 else if(!API(A_EXITCODE,F2)(handle,(U)&code))result=error(api);
 else result=code;
 API(A_CLOSE,F1)(thread);API(A_CLOSE,F1)(handle);return result;
}
H U wp_exception(U exception,U *slot) {
 State *s=(State*)*slot;if(!s) return 0;
 U *api=s->api;
 U *ep=(U*)exception;D code=*(D*)ep[0];
 U sig=code==0xc0000005||code==0xc00000fd?11:code==0xc000001d?4:
       code==0xc0000094||code==0xc000008e?8:0;
 if(!sig)return 0;
 U handler=__atomic_load_n(&s->signals[sig],__ATOMIC_ACQUIRE);
 if(!handler)return 0;
 if(handler>1) {
  Thread *thread=(Thread*)API(A_TLSGET,F1)(s->thread_index);
  U alternate=thread?thread->alt_stack:s->alt_stack;
  U size=thread?thread->alt_size:s->alt_size;
  if(alternate&&size) {
   U *context=thread?&thread->fault_context:&s->fault_context;
   U *low=thread?&thread->fault_stack_low:&s->fault_stack_low;
   U previous_context=*context,previous_low=*low;
   *context=ep[1];*low=(U)&exception;
   wp_signal_call(handler,sig,alternate+size);
   *context=previous_context;*low=previous_low;
  }
  else ((void(*)(U))handler)(sig);
 }
 return 0;
}
/* Windows owns each worker's guarded native stack. WaitForSingleObject
 * joins the actual kernel thread before the parent closes its handle. */
H MS U wp_thread_main(U opaque) {
 Thread *t=(Thread*)opaque;U *api=t->api;State *s=t->state;
 if(!API(A_TLSSET,F2)(s->thread_index,(U)t)) {API(A_EXIT,F1)(80);return 0;}
 U result=wp_thread_call(t->entry,t->argument,(U)&t->stack_top);
 /* The task epilogue has wiped all secret stack slots before returning. */
 B query[48];
 if(API(A_QUERY,F3)(t->stack_top,(U)query,sizeof(query))==sizeof(query)) {
  service_enter(s);unexclude_allocation(api,s,*(U*)(query+8));service_leave(s);
 }
 API(A_TLSSET,F2)(s->tls_index,0);
 API(A_TLSSET,F2)(s->thread_index,0);
 release(api,(U)t);return result;
}
H I wp_dispatch(U *api,U *slot,U n,U a,U b,U c,U d,U e,U f) {
 (void)f;
 State *s=state(api,slot);if(!s)return -12;
 if(n==65541) {
  Thread *thread=(Thread*)API(A_TLSGET,F1)(s->thread_index);
  U context=thread?thread->fault_context:s->fault_context;
  U low=thread?thread->fault_stack_low:s->fault_stack_low;
  if(!a||b<65536||b>(U)-1-a||!context||!low)return -22;
  /* The handler is already on its private alternate stack. Remove the
   * interrupted Windows CONTEXT and ordinary-stack register copies before
   * the assembly leaf wipes this final stack and enters ExitProcess. */
  for(U i=0;i<1232;++i)((B*)context)[i]=0;
  low&=~7ULL;
  for(;;) {
   U count=wipe_span(api,s,low,(U)-1);
   if(!count)break;
   for(U i=0;i<count;++i)((B*)low)[i]=0;
   low+=count;
  }
  wp_fault_call(a,b,api);
 }
 if(n==65536)return (I)wipe_span(api,s,a,b);
 if(n==65537)return launch(api,s,a,b,c);
 if(n==65538)return API(A_TLSGET,F1)(s->tls_index);
 if(n==158) {
  if(a!=4097||!b)return -22;
  return API(A_TLSSET,F2)(s->tls_index,b)?0:error(api);
 }
 if(n==65539) {
  if(!a||!b)return -22;
  Thread *t=(Thread*)allocate(api,sizeof(Thread));if(!t)return -12;
  t->api=api;t->state=s;t->entry=a;t->argument=b;t->stack_top=0;t->alt_stack=0;t->alt_size=0;t->fault_context=0;t->fault_stack_low=0;
  D tid=0;U h=API(A_CTHREAD,F6)(0,1048576,(U)&wp_thread_entry,(U)t,0,(U)&tid);
  if(!h){I err=error(api);release(api,(U)t);return err;}
  ((U*)b)[1]=h;return tid;
 }
 if(n==65540) {
  if(!a||!((U*)a)[1])return -22;
  U h=((U*)a)[1];U waited=API(A_WAIT,F2)(h,0xffffffff);
  if(waited!=0)return waited==0xffffffff?error(api):-5;
  if(!API(A_CLOSE,F1)(h))return error(api);
  ((U*)a)[1]=0;return 0;
 }
 if(n==202) {
  if(!a||(a&3))return -22;
  U op=b&~128ULL;
  if(op==0) {
   if(d)return -95;
   D expected=(D)c;
   if(__atomic_load_n((D*)a,__ATOMIC_ACQUIRE)!=expected)return -11;
   return API(A_WAITADDR,F4)(a,(U)&expected,4,0xffffffff)?0:error(api);
  }
  if(op==1) {
   if(!c)return 0;
   API(c==1?A_WAKEONE:A_WAKEALL,F1)(a);return 0;
  }
  return -38;
 }
 if(n==0||n==1) {
  U h=handle(s,a);if(!h)return -9;
  if(c>0xffffffff) c=0xffffffff;
  D got=0;U ok=API(n?A_WRITE:A_READ,F5)(h,b,c,(U)&got,0);
  if(!ok) { I err=error(api); if(!n&&err==-32)return 0;return err; }
  return got;
 }
 if(n==2) return openfile(api,s,(B*)a,b);
 if(n==257) { if((I)a!=-100)return -95;return openfile(api,s,(B*)b,c); }
 if(n==3) {
  U h=handle(s,a);if(!h)return -9;
  if(!API(A_CLOSE,F1)(h))return error(api);s->fd[a]=0;return 0;
 }
 if(n==8) {
  U h=handle(s,a);I off;if(!h)return -9;
  if(c>2)return -22;
  if(!API(A_SEEK,F4)(h,b,(U)&off,c))return error(api);return off;
 }
 if(n==5)return stat_handle(api,handle(s,a),b);
 if(n==4||n==6||n==262) {
  const B *path=(B*)a;U out=b;
  if(n==262) {if((I)a!=-100)return -95;path=(B*)b;out=c;}
  W *w=wide(api,path);if(!w)return -22;
  U h=API(A_OPEN,F7)((U)w,0,7,0,3,0x02000000,0);release(api,(U)w);
  if(h==(U)-1)return error(api);
  I result=stat_handle(api,h,out);API(A_CLOSE,F1)(h);return result;
 }
 if(n==9) {
  if(!b||(c&~7ULL)||((c&6)==6))return -22;
  if(!(d&32)) {
   if((d&3)!=2)return -95;
   if((I)e==-1)return -22;
   U h=handle(s,e);if(!h)return -9;
   U p=a;if(!(d&16))p=API(A_ALLOC,F4)(0,b,0x3000,4);
   if(!p)return -12;
   I old=0,position=0;
   if(!API(A_SEEK,F4)(h,0,(U)&old,1)||!API(A_SEEK,F4)(h,f,(U)&position,0)) {
    if(!(d&16))release(api,p);return error(api);
   }
   U done=0;I failure=0;
   while(done<b) {
    D got=0;U chunk=b-done;if(chunk>0xffffffff)chunk=0xffffffff;
    if(!API(A_READ,F5)(h,p+done,chunk,(U)&got,0)){failure=error(api);break;}
    if(!got)break;done+=got;
   }
   API(A_SEEK,F4)(h,old,(U)&position,0);
   if(failure){if(!(d&16))release(api,p);return failure;}
   for(U i=done;i<b;++i)((B*)p)[i]=0;
   if(c!=3){D oldprot;if(!API(A_PROTECT,F4)(p,b,protection(c),(U)&oldprot)){if(!(d&16))release(api,p);return error(api);}}
   return p;
  }
  if((I)e!=-1||f)return -22;
  if(d&16)return -95;
  U p=API(A_ALLOC,F4)(a,b,(c&7)?0x3000:0x2000,protection(c));
  if(!p)return error(api);return p;
 }
 if(n==10) {
  if((c&~7ULL)||((c&6)==6))return -22;
  D old;
  if((c&7)&&!API(A_ALLOC,F4)(a,b,0x1000,protection(c)))return error(api);
  if(!API(A_PROTECT,F4)(a,b,protection(c),(U)&old))return error(api);return 0;
 }
 if(n==11)return release_memory(api,s,a);
 if(n==20) {
  if(c>1024)return -22;U total=0;
  for(U i=0;i<c;++i) {
   U *v=(U*)b;I got=wp_dispatch(api,slot,1,a,v[i*2],v[i*2+1],0,0,0);
   if(got<0)return total?(I)total:got;total+=(U)got;if((U)got<v[i*2+1])break;
  }
  return total;
 }
 if(n==25) {
  if(!a||!b||!c||d!=1)return -22;
  U p=API(A_ALLOC,F4)(0,c,0x3000,4);if(!p)return -12;
  U count=b<c?b:c;for(U i=0;i<count;++i)((B*)p)[i]=((B*)a)[i];
  I result=release_memory(api,s,a);if(result){release(api,p);return result;}return p;
 }
 if(n==82) {
  W *from=wide(api,(B*)a),*to=wide(api,(B*)b);
  if(!from||!to){release(api,(U)from);release(api,(U)to);return -22;}
  U ok=API(A_MOVE,F3)((U)from,(U)to,9);I result=ok?0:error(api);
  release(api,(U)from);release(api,(U)to);return result;
 }
 if(n==91) {
  U h=handle(s,a);if(!h)return -9;
  D info[13];if(!API(A_INFO,F2)(h,(U)info))return error(api);
  U basic[5]={0,0,0,0,0};basic[4]=(b&0222)?info[0]&~1U:info[0]|1U;
  if(!basic[4])basic[4]=0x80;
  return API(A_SETINFO,F4)(h,0,(U)basic,40)?0:error(api);
 }
 if(n==59) {
  if(!b)return -14;U count=0;while(count<32768&&((U*)b)[count])++count;
  if(count==32768)return -7;
  I result=launch(api,s,a,b,count);
  if(result>=0)API(A_EXIT,F1)(result);
  return result;
 }
 if(n==157) {
  if(a==4&&b==0&&!c&&!d&&!e)return private_process(api,s);
  if(a==3&&!b&&!c&&!d&&!e)return __atomic_load_n(&s->private_process,__ATOMIC_ACQUIRE)?0:1;
  return -95;
 }
 if(n==149) {
  /* Scalar secret slots may live on the ordinary native stack. Protect every
   * locked range from WER, including ranges outside the allocator arenas. */
  I result=exclude_memory(api,s,a,b);if(result)return result;
  return lock_memory(api,a,b);
 }
 if(n==150)return API(A_UNLOCK,F2)(a,b)?0:error(api);
 if(n==28) {
  if(c==18)return exclude_memory(api,s,a,b);
  /* Windows CreateProcess never copies these private pages; fork is not
   * implemented. The memory is absent from every child by construction. */
  if(c==14||c==15||c==16||c==0)return 0;
  return -95;
 }
 if(n==131) {
  Thread *thread=(Thread*)API(A_TLSGET,F1)(s->thread_index);
  U *stack=thread?&thread->alt_stack:&s->alt_stack;
  U *size=thread?&thread->alt_size:&s->alt_size;
  if(b){((U*)b)[0]=*stack;((U*)b)[1]=0;((U*)b)[2]=*size;}
  if(a) {
   U base=((U*)a)[0],flags=((U*)a)[1],length=((U*)a)[2];
   if(flags==2){*stack=0;*size=0;return 0;}
   if(flags||!base||length<65536||length>(U)-1-base)return -22;
   B query[48];
   if(API(A_QUERY,F3)(base,(U)query,sizeof(query))!=sizeof(query))return error(api);
   if(*(D*)(query+32)!=0x1000||(*(D*)(query+36)&0x101)||base<*(U*)query||
      length>*(U*)(query+24)-(base-*(U*)query))return -22;
   *stack=base;*size=length;
  }
  return 0;
 }
 if(n==13) {
  if(a==0||a>64)return -22;
  if(c) {for(U i=0;i<32;++i)((B*)c)[i]=0;*(U*)c=__atomic_load_n(&s->signals[a],__ATOMIC_ACQUIRE);}
  if(b) {
   U handler=*(U*)b;I result=0;
   service_enter(s);
   if(!s->veh&&handler>1) {
    s->veh=API(A_VEH,F2)(1,(U)&wp_veh_entry);if(!s->veh)result=error(api);
   }
   if(!result)__atomic_store_n(&s->signals[a],handler,__ATOMIC_RELEASE);
   service_leave(s);
   if(result)return result;
  }
  return 0;
 }
 if(n==60||n==231) {API(A_EXIT,F1)(a);return 0;}
 if(n==39)return API(A_PID,F0)();
 if(n==186)return API(A_TID,F0)();
 if(n==228) {
  if(!b)return -14;
  if(a==1||a==4||a==6||a==7) {
   U q=0,hz=0;if(!API(A_QPC,F1)((U)&q)||!API(A_QPF,F1)((U)&hz)||!hz)return -5;
   ((U*)b)[0]=q/hz;((U*)b)[1]=(q%hz)*1000000000/hz;return 0;
  }
  if(a==0) {U tick=0;API(A_TIME,F1)((U)&tick);tick-=116444736000000000ULL;
   ((U*)b)[0]=tick/10000000;((U*)b)[1]=(tick%10000000)*100;return 0;}
  return -22;
 }
 if(n==96) {if(!a)return -14;U tick=0;API(A_TIME,F1)((U)&tick);tick-=116444736000000000ULL;
  ((U*)a)[0]=tick/10000000;((U*)a)[1]=(tick%10000000)/10;
  if(b){((D*)b)[0]=0;((D*)b)[1]=0;}return 0;}
 if(n==35) {if(!a)return -14;
  if((I)((U*)a)[0]<0||((U*)a)[1]>=1000000000)return -22;
  if(((U*)a)[0]>18446744073709550ULL)return -75;
  U ms=((U*)a)[0]*1000+(((U*)a)[1]+999999)/1000000;
  while(ms>0xfffffffe) {API(A_SLEEP,F1)(0xfffffffe);ms-=0xfffffffe;}
  API(A_SLEEP,F1)(ms);if(b){((U*)b)[0]=0;((U*)b)[1]=0;}return 0;}
 if(n==74) {U h=handle(s,a);if(!h)return -9;if(!API(A_FLUSH,F1)(h))return error(api);return 0;}
 if(n==77) {
  U h=handle(s,a);I old;if(!h)return -9;
  if(!API(A_SEEK,F4)(h,0,(U)&old,1))return error(api);
  I pos;if(!API(A_SEEK,F4)(h,b,(U)&pos,0))return error(api);
  U ok=API(A_END,F1)(h);I err=ok?0:error(api);API(A_SEEK,F4)(h,old,(U)&pos,0);return err;
 }
 if(n==90) {
  W *w=wide(api,(B*)a);if(!w)return -22;
  U attr=API(A_ATTR,F1)((U)w);if((D)attr==0xffffffff){release(api,(U)w);return error(api);}
  attr=(b&0222)?attr&~1ULL:attr|1;
  U ok=API(A_SETATTR,F2)((U)w,attr);release(api,(U)w);return ok?0:error(api);
 }
 if(n==87||n==263) {
  if(n==263&&((I)a!=-100||c))return -95;
  W *w=wide(api,(B*)(n==263?b:a));if(!w)return -22;
  U ok=API(A_DELETE,F1)((U)w);release(api,(U)w);return ok?0:error(api);
 }
 if(n==89) {
  const B *path=(B*)a;const B expect[]="/proc/self/exe";
  U k=0;while(expect[k]&&path[k]==expect[k])++k;
  if(expect[k]||path[k])return -95;
  W *w=(W*)allocate(api,65536);if(!w)return -12;
  U count=API(A_MODULE,F3)(0,(U)w,32768);if(!count||count>=32768){release(api,(U)w);return -36;}
  U need=API(A_UTF8,F8)(65001,0,(U)w,count,0,0,0,0);
  B *tmp=(B*)allocate(api,need+1);if(!tmp){release(api,(U)w);return -12;}
  API(A_UTF8,F8)(65001,0,(U)w,count,(U)tmp,need,0,0);release(api,(U)w);
  if(need>c)need=c;for(U i=0;i<need;++i)((B*)b)[i]=tmp[i]==92?47:tmp[i];release(api,(U)tmp);return need;
 }
 if(n==318) {
  if(c&~3ULL)return -22;U done=0;
  while(done<b) {U chunk=b-done;if(chunk>0xffffffff)chunk=0xffffffff;
   if(!API(A_RANDOM,F2)(a+done,chunk))return done?(I)done:-5;done+=chunk;}
  return done;
 }
 /* Unsupported services report an error. Fork-based compiler work falls back
  * to serial translation; Windows thread services above use kernel threads. */
 return -38;
}
H U wp_start(U *api,U *slot,U stack_top) {
 State *s=state(api,slot);if(!s){API(A_EXIT,F1)(7);return 0;}
 s->stack_top=stack_top;
 const W *cmd=(W*)API(A_CMD,F0)();U n=0;while(cmd[n])++n;
 U capacity=(n+2)*8+(n+2)*6+32;
 B *mem=(B*)allocate(api,capacity);if(!mem){API(A_EXIT,F1)(7);return 0;}
 U *argv=(U*)mem;B *utf8=mem+(n+2)*8;W *arg=(W*)(utf8+(n+2)*4);
 U i=0,argc=0,used=0;
 while(i<n) {
  while(i<n&&(cmd[i]==32||cmd[i]==9))++i;if(i==n)break;
  U out=0,quote=0;
  while(i<n) {
   if(!quote&&(cmd[i]==32||cmd[i]==9))break;
   U slash=0;while(i<n&&cmd[i]==92){++slash;++i;}
   if(i<n&&cmd[i]==34) {
    for(U j=0;j<slash/2;++j)arg[out++]=92;
    if(slash&1){arg[out++]=34;++i;}
    else if(quote&&i+1<n&&cmd[i+1]==34){arg[out++]=34;i+=2;}
    else{quote=!quote;++i;}
   } else {
    for(U j=0;j<slash;++j)arg[out++]=92;
    if(i<n&&(!(!quote&&(cmd[i]==32||cmd[i]==9))))arg[out++]=cmd[i++];
   }
  }
  U bytes=out?API(A_UTF8,F8)(65001,0,(U)arg,out,(U)(utf8+used),(n+2)*4-used,0,0):0;
  argv[argc++]=(U)(utf8+used);utf8[used+bytes]=0;used+=bytes+1;
 }
 argv[argc]=0;s->startup[0]=argc;s->startup[1]=(U)argv;return (U)s->startup;
}
