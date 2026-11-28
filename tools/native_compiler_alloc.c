/* Fresh zero-filled arena chunks, compiler process lifetime. Portable OS
 * mapping goes through state[2]; no direct Linux calls in this helper. */
#include <stdint.h>
typedef uint64_t U;
typedef U (*F1)(U);
U compiler_arena_alloc_native(U size,U *state){
    U n=size;
    if ((int64_t)n<1) n=16;
    if (n<=1024) n=(n+15)&~(U)15;
    else n=(n+4095)&~(U)4095;
    if (n>65536){
        U want=1048576;
        while (want<n+16) want*=2;
        want*=4;
        U base=((F1)state[2])(want);
        *(U*)base=n;*(U*)(base+8)=want-16;
        return base+16;
    }
    U cur=state[0];
    if (!cur || cur+n+16>state[1]){
        U want=1048576;
        if (want<n+16) want=(n+4111)&~(U)4095;
        cur=((F1)state[2])(want);
        state[1]=cur+want;
    }
    *(U*)cur=n;*(U*)(cur+8)=n;state[0]=cur+n+16;
    return cur+16;
}
