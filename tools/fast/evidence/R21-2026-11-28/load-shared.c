#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
int main(int c,char **v){if(c!=2)return 7;void*h=dlopen(v[1],RTLD_NOW);if(!h){puts(dlerror());return 8;}int64_t(*f)(void)=dlsym(h,"sovren_main");if(!f)return 9;int64_t r=f();printf("return=%lld\n",(long long)r);dlclose(h);return r!=0;}
