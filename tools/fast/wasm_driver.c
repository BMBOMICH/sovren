#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "tools/wasm/wasm_backend.c"

static U dalloc(U n) { return (U)malloc(n); }
static I dwrite(U path, U ptr, U n) {
    FILE *f = fopen((const char *)path, "wb");
    if (!f) return -1;
    size_t w = fwrite((const void *)ptr, 1, (size_t)n, f);
    fclose(f);
    return (I)w;
}

/* argv: elf-in wasm-out [variant]  (1=WASI, 6=browser) */
int main(int argc, char **argv) {
    if (argc < 3) return 2;
    FILE *f = fopen(argv[1], "rb");
    if (!f) return 3;
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    unsigned char *buf = (unsigned char *)malloc((size_t)n);
    if (!buf || fread(buf, 1, (size_t)n, f) != (size_t)n) return 4;
    fclose(f);
    State s;
    memset(&s, 0, sizeof(s));
    s.alloc = dalloc;
    s.write = dwrite;
    s.variant = argc > 3 ? atoi(argv[3]) : 1;
    U r = sov_wasm_backend(&s, (U)buf, (U)n, (U)argv[2]);
    if (!r) {
        fprintf(stderr, "wasm backend failed pc=%llu op=%llu\n",
                (unsigned long long)s.error_pc, (unsigned long long)s.error_op);
        return 5;
    }
    return 0;
}
