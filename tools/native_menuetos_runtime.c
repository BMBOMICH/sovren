/* Independently authored from MenuetOS 64 v1.62.20 syscall specifications.
 * Native int 0x60 calls; there is no Linux kernel syscall-number forwarding.
 * The filesystem supplies block/whole-file operations, so each open stream
 * owns a temporary buffer which is released when the stream closes.
 */
typedef unsigned long long U;typedef long long I;typedef unsigned char B;
#define H __attribute__((visibility("hidden")))
static I raw(U n,U a,U b,U c,U d,U e,U *second){
 register U x __asm__("rax")=n,y __asm__("rbx")=a;
 register U z __asm__("rcx")=b,t __asm__("rdx")=c;
 register U v __asm__("r8")=d,w __asm__("r9")=e;
 register U color __asm__("rsi")=0;
 __asm__ volatile("int $0x60":"+a"(x),"+b"(y),"+c"(z),"+d"(t),"+r"(v),"+r"(w),"+S"(color)::"cc","memory");
 if(second)*second=y;return (I)x;
}
static U length(U p){U n=0;while(((B*)p)[n])n++;return n;}
static void copy(U dst,U src,U n){for(U i=0;i<n;i++)((B*)dst)[i]=((B*)src)[i];}
static void zero(U p,U n){for(U i=0;i<n;i++)((B*)p)[i]=0;}
static U allocate(U n){I p=raw(64,2,n,0,0,0,0);return p>=256?(U)p:0;}
static I release(U p){return raw(64,3,p,0,0,0,0)?-22:0;}
static I error(I e){switch(e){case 0:return 0;case 5:case 6:return -2;case 10:case 21:return -5;case 11:case 18:return -28;case 12:return -30;case 14:return -21;case 16:return -17;case 20:return -22;default:return -5;}}
struct Stream {U used,pos,size,buffer,capacity,flags,dirty;B path[4096];};
static struct Stream *streams;
static U console_started,cursor_x=8,cursor_y=20;
static I console_write(U p,U count){
 if(!console_started){raw(0,(8ULL<<32)|640,(8ULL<<32)|480,0xffffffULL|(1ULL<<32),1,(U)"Sovren",0);console_started=1;}
 U buffer=allocate(count+1);if(!buffer)return -12;U start=0;
 for(U i=0;i<=count;i++)if(i==count||((B*)p)[i]=='\n'){
  U size=i-start;copy(buffer,p+start,size);((B*)buffer)[size]=0;
  /* Function 4 supports UTF-8; the 7-bit debug board cannot display it. */
  raw(4,buffer,cursor_x,cursor_y,0,(1ULL<<60)|1,0);
  for(U k=0;k<size;k++)if((((B*)buffer)[k]&0xc0)!=0x80)cursor_x+=6;
  if(i<count){cursor_x=8;cursor_y+=14;((B*)buffer)[0]=0;raw(4,buffer,cursor_x,cursor_y,0,(1ULL<<60)|1,0);}
  start=i+1;
 }
 for(U i=0;i<count;i++)if(((B*)p)[i]<128)raw(63,1,((B*)p)[i],0,0,0,0);
 release(buffer);return count;
}
static U *arguments,argument_count;static B *argument_buffer;
H U menuet_argc(void){
 if(argument_count)return argument_count;
 streams=(struct Stream*)allocate(64*sizeof(*streams));arguments=(U*)allocate(256*sizeof(*arguments));argument_buffer=(B*)allocate(8192);
 if(!streams||!arguments||!argument_buffer){raw(512,0,0,0,0,0,0);for(;;){}}
 zero((U)streams,64*sizeof(*streams));zero((U)arguments,256*sizeof(*arguments));
 arguments[0]=(U)"sovren";argument_count=1;
 U p=*(volatile U*)48;U n=p?length(p):0;if(n>=8192)return 1;
 copy((U)argument_buffer,p,n);argument_buffer[n]=0;
 U r=0,w=0;
 while(r<n&&argument_count<255){
  while(r<n&&(argument_buffer[r]==' '||argument_buffer[r]=='\t'))r++;
  if(r==n)break;arguments[argument_count++]=(U)(argument_buffer+w);U quote=0;
  while(r<n){B c=argument_buffer[r++];if(c=='"'){quote=!quote;continue;}if(!quote&&(c==' '||c=='\t'))break;argument_buffer[w++]=c;}
  argument_buffer[w++]=0;
 }
 arguments[argument_count]=0;return argument_count;
}
H U menuet_argv(void){menuet_argc();return (U)arguments;}
static I open_stream(U path,U flags){
 if(!path)return -14;U n=length(path);if(n>=4096)return -36;
 if(flags&~(3ULL|64|128|512|1024|524288))return -95;
 U slot=3;while(slot<64&&streams[slot].used)slot++;if(slot==64)return -24;
 struct Stream *s=&streams[slot];U size=0;B probe[512];I q=raw(58,0,0,1,(U)probe,path,&size);
 if(q && !(flags&64))return error(q);
 if(!q && (flags&64)&&(flags&128))return -17;
 if(q && q!=5&&q!=6)return error(q);
 U cap=((size+511)&~511ULL);if(cap<512)cap=512;U buffer=allocate(cap);if(!buffer)return -12;
 zero(buffer,cap);
 if(!q&&size){I r=raw(58,0,0,cap/512,buffer,path,0);if(r){release(buffer);return error(r);}}
 if(flags&512)size=0;
 s->used=1;s->pos=(flags&1024)?size:0;s->size=size;s->capacity=cap;s->buffer=buffer;s->flags=flags;s->dirty=(q!=0)||(flags&512);
 copy((U)s->path,path,n+1);return slot;
}
static I close_stream(U fd){
 if(fd<3||fd>=64||!streams[fd].used)return -9;struct Stream*s=&streams[fd];I result=0;
 if(s->dirty){
  /* Menuet's write creates a whole file. Remove the old version first. */
  I r=raw(58,2,0,0,0,(U)s->path,0);if(r&&r!=5&&r!=6&&r!=16)result=error(r);
  if(!result)result=error(raw(58,1,0,s->size,s->buffer,(U)s->path,0));
 }
 release(s->buffer);zero((U)s,sizeof(*s));return result;
}
static I transfer(U n,U fd,U p,U count){
 if(n==1&&(fd==1||fd==2))return console_write(p,count);
 if(fd<3||fd>=64||!streams[fd].used)return -9;struct Stream*s=&streams[fd];
 if(n==0){if((s->flags&3)==1)return -9;if(s->pos>=s->size)return 0;if(count>s->size-s->pos)count=s->size-s->pos;copy(p,s->buffer+s->pos,count);s->pos+=count;return count;}
 if(!(s->flags&3))return -9;if(s->flags&1024)s->pos=s->size;
 if(count>~s->pos)return -27;U end=s->pos+count;
 if(end>s->capacity){U cap=s->capacity;while(cap<end){if(cap>~0ULL/2)return -27;cap*=2;}U b=allocate(cap);if(!b)return -12;zero(b,cap);copy(b,s->buffer,s->size);release(s->buffer);s->buffer=b;s->capacity=cap;}
 if(s->pos>s->size)zero(s->buffer+s->size,s->pos-s->size);copy(s->buffer+s->pos,p,count);s->pos=end;if(s->size<end)s->size=end;s->dirty=1;return count;
}
H I bp_dispatch(U n,U a,U b,U c,U d,U e,U f){
 (void)e;(void)f;
 if(n==0||n==1)return transfer(n,a,b,c);
 if(n==2)return open_stream(a,b);
 if(n==257){if((I)a!=-100&&*(B*)b!='/')return -95;return open_stream(b,c);}
 if(n==3)return close_stream(a);
 if(n==8){if(a<3||a>=64||!streams[a].used)return -9;struct Stream*s=&streams[a];I base=c==0?0:c==1?(I)s->pos:c==2?(I)s->size:-1;if(base<0||(I)b<-base||((I)b>0&&base>0x7fffffffffffffffLL-(I)b))return -22;return s->pos=base+(I)b;}
 if(n==4||n==5||n==6||n==262){
  if(n==6||(n==262&&d))return -95;I fd=n==5?(I)a:open_stream(n==262?b:a,0);if(fd<0)return fd;
  U out=n==262?c:b;if(!out)return -14;zero(out,144);U*q=(U*)out;q[2]=1;((unsigned int*)out)[6]=0100644;q[6]=streams[fd].size;q[7]=512;q[8]=(streams[fd].size+511)/512;
  if(n!=5)close_stream(fd);return 0;
 }
 if(n==9){if(a||!(d&32)||d&16||c!=3)return -95;U p=allocate(b);if(!p)return -12;zero(p,b);return p;}
 if(n==11)return release(a);
 if(n==10)return -95; /* Public Menuet allocator has no mprotect operation. */
 if(n==27){U size=*(volatile U*)32;for(U at=a;at<a+b;at+=4096){U found=at<size;U count=raw(64,4,0,0,0,0,0);for(U i=0;!found&&i<count;i++){U start=raw(64,4,2+i*2,0,0,0,0),len=raw(64,4,3+i*2,0,0,0,0);if(at>=start&&at-start<len)found=1;}if(!found)return -12;}zero(c,(b+4095)/4096);return 0;}
 if(n==39||n==186)return raw(111,0,0,0,0,0,0);
 if(n==60||n==231){raw(512,0,0,0,0,0,0);for(;;){} }
 if(n==87)return error(raw(58,2,0,0,0,a,0));
 return -38;
}
