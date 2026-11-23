#include <dlfcn.h>
#include <stdio.h>
int main(int argc, char **argv) {
    if (argc < 2) return 120;
    void *h = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!h) { fprintf(stderr, "%s\n", dlerror()); return 121; }
    long (*f)(long, char **) = dlsym(h, "main");
    if (!f) { fprintf(stderr, "%s\n", dlerror()); return 122; }
    return (int)f(argc - 1, argv + 1);
}
