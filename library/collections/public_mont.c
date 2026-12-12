/* Public RSA arithmetic only. Variable-time; never use with secret exponents.
 * Base-2^32 limbs occupy uint64_t slots to match bigint.sov exactly.
 * The caller supplies every bounded buffer. No allocation, globals or syscalls.
 */
#include <stdint.h>
#include <stddef.h>
typedef uint64_t U;
#define MASK UINT64_C(4294967295)
static int cmp(const U*a,const U*b,size_t z){while(z--){if(a[z]!=b[z])return a[z]>b[z]?1:-1;}return 0;}
static void sub(const U*a,const U*b,U*out,size_t z){U borrow=0;for(size_t j=0;j<z;j++){U v=a[j]-b[j]-borrow;out[j]=v&MASK;borrow=v>>63;}}
static void mont(const U*a,const U*b,const U*n,U nv,size_t z,U*out,U*t){
 for(size_t j=0;j<z+2;j++)t[j]=0;
 for(size_t i=0;i<z;i++){
  U carry=0;
  for(size_t j=0;j<z;j++){U uv=t[j]+a[j]*b[i]+carry;t[j]=uv&MASK;carry=uv>>32;}
  U uv=t[z]+carry;t[z]=uv&MASK;t[z+1]=uv>>32;
  U m=(t[0]*nv)&MASK;carry=0;
  for(size_t j=0;j<z;j++){uv=t[j]+m*n[j]+carry;if(j)t[j-1]=uv&MASK;carry=uv>>32;}
  uv=t[z]+carry;t[z-1]=uv&MASK;t[z]=t[z+1]+(uv>>32);t[z+1]=0;
 }
 if(t[z]||cmp(t,n,z)>=0)sub(t,n,out,z);else for(size_t j=0;j<z;j++)out[j]=t[j];
}
/* Division by a normalized public modulus after one radix shift.
 * The leading two limbs overestimate the quotient by at most two. */
static void radix_mod(U*r,const U*n,size_t z){
 U hi=r[z-1];for(size_t j=z-1;j;j--)r[j]=r[j-1];r[0]=0;
 U q=((hi<<32)|r[z-1])/n[z-1];if(q>MASK)q=MASK;
 U carry=0,borrow=0;
 for(size_t j=0;j<z;j++){U p=q*n[j]+carry;carry=p>>32;U v=r[j]-(p&MASK)-borrow;r[j]=v&MASK;borrow=v>>63;}
 U top=hi-carry-borrow;
 while(top>>63){carry=0;for(size_t j=0;j<z;j++){U v=r[j]+n[j]+carry;r[j]=v&MASK;carry=v>>32;}top+=carry;}
}

/* ctx: n,r2,x,xr,rr,one,t,res,nlimbs,exponent,nexponent. */
__attribute__((section(".text.mln_entry"),visibility("hidden")))
long mln_entry(const uintptr_t*ctx){
 size_t z=ctx[8],ne=ctx[10];if(!z||z>256||!ne||ne>1024)return 0;
 U*n=(U*)ctx[0],*r2=(U*)ctx[1],*x=(U*)ctx[2],*xr=(U*)ctx[3],*rr=(U*)ctx[4],*one=(U*)ctx[5],*t=(U*)ctx[6],*res=(U*)ctx[7];
 const unsigned char*e=(const unsigned char*)ctx[9];if(!(n[0]&1))return 0;
 size_t k=0;
 if(n[z-1]>=UINT64_C(2147483648)){for(size_t j=0;j<z*2;j++)radix_mod(r2,n,z);k=z*64;}
 for(;k<z*64;k++){
  U carry=0;for(size_t j=0;j<z;j++){U v=(r2[j]<<1)|carry;r2[j]=v&MASK;carry=v>>32;}
  if(carry||cmp(r2,n,z)>=0)sub(r2,n,r2,z);
 }
 U nv=1;for(int k=0;k<5;k++)nv=(nv*(2-n[0]*nv))&MASK;nv=(-nv)&MASK;
 mont(one,r2,n,nv,z,xr,t);mont(x,r2,n,nv,z,rr,t);
 int started=0;
 for(size_t i=0;i<ne;i++)for(int bit=7;bit>=0;bit--){
  if(started)mont(xr,xr,n,nv,z,xr,t);
  if((e[i]>>bit)&1){mont(xr,rr,n,nv,z,xr,t);started=1;}
 }
 mont(xr,one,n,nv,z,res,t);return 1;
}
