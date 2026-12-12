/* Test-only loader: invoke a genuine exported AAPCS main through dlopen. */
#include <dlfcn.h>
#include <stdio.h>
int main(int argc,char **argv) {
    if (argc < 2) return 120;
    void *library = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!library) { fprintf(stderr,"%s\n",dlerror()); return 121; }
    long (*entry)(long,char **) = dlsym(library,"main");
    if (!entry) { fprintf(stderr,"%s\n",dlerror()); return 122; }
    return (int)entry(argc - 1, argv + 1);
}
