/* fast_singlepass.c — SA-style single-pass direct-emission compiler for Sovren.
 *
 * Emits its OWN clean ELF64 executables.  We do NOT clone the 7-pass
 * compiler's instruction encodings: the oracle is behavioural (identical
 * stdout/stderr/exit status) plus a self-compilation fixed point.
 *
 *   - 8 MB BSS arena (mmap growth only if needed); no malloc, no caching.
 *   - One tokenizing pass, then a straight forward emit pass.  Expressions
 *     become machine code directly: no AST, no statement tree, no lists.
 *   - Flat forward patch table for every jump/label and every data address.
 *   - Unsupported construct -> return 3 (caller uses the 7-pass compiler).
 *
 * Build: gcc -O2 -static -o fast_singlepass fast_singlepass.c
 * Use:   ./fast_singlepass SRC -o OUT [--bench N]
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#define TSTR(t) (int)((t)->n), (char*)((t)->p)
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include "fast/fast_runtime.h"

#define ARENA_INITIAL (8u << 20)
#define ARENA_MAX     (256u << 20)
#define CODE_MAX      (1u << 20)
#define DATA_MAX      (1u << 20)
#define MAX_SYM       65536
#define MAX_LOC       4096
#define MAX_FN        16384
#define MAX_PEND      262144

#define CODE_BASE 0x400080u          /* code lives here (vaddr) */
#define CODE_FOFF 0x80u              /* ... at this file offset */

/* ------------------------------------------------------------------ arena */
static uint8_t arena_bss[ARENA_INITIAL];
static const uint8_t *g_src; static size_t g_srclen;
static size_t dlen, datacap;
static uint8_t *data;
static uint8_t *arena = arena_bss;
static size_t arena_cap = ARENA_INITIAL, arena_used;
static void *arena_take(size_t n) {
    n = (n + 15u) & ~(size_t)15u;
    if (arena_used + n <= arena_cap) { void *p = arena + arena_used; arena_used += n; return p; }
    if (arena_cap >= ARENA_MAX) return NULL;
    size_t cap = arena_cap * 2;
    while (cap < arena_used + n) cap *= 2;
    uint8_t *na = mmap(NULL, cap, PROT_READ|PROT_WRITE, MAP_PRIVATE|MAP_ANONYMOUS|MAP_NORESERVE, -1, 0);
    if (na == MAP_FAILED) return NULL;
    memcpy(na, arena, arena_used);
    arena = na; arena_cap = cap; arena_used = arena_used;
    void *p = arena + arena_used; arena_used += n; return p;
}

/* ----------------------------------------------------------------- tokens */
enum { T_EOF, T_IDENT, T_NUM, T_STR, T_PUNCT, T_NL };
typedef struct { int kind, col; const uint8_t *p; size_t n; long long num; } Tok;

static Tok *toks; static int ntok;

static size_t *nl_off; static int n_nl, nl_ready;
static int trace_mode;                       /* FAST_TRACE=1: report each statement */
static size_t trace_nl; static int trace_nl_ok;
static void nl_build(void) {
    n_nl = 0;
    nl_off = arena_take(sizeof(size_t) * (g_srclen + 1));
    if (!nl_off) return;
    for (size_t i = 0; i < g_srclen; i++) if (g_src[i] == '\n') nl_off[n_nl++] = i;
    nl_ready = 1;
}
static int line_of(const uint8_t *p) {
    if (!nl_ready) return 0;
    if (p < g_src) return 1;
    size_t off = (size_t)(p - g_src);
    int lo = 0, hi = n_nl - 1, ans = 0;
    while (lo <= hi) {
        int mid = (lo + hi) / 2;
        if (nl_off[mid] < off) { ans = mid + 1; lo = mid + 1; } else hi = mid - 1;
    }
    return ans + 1;
}
static size_t data_lit(const char *z) {     /* append a literal string to the data image */
    size_t off = dlen;
    while (*z) { if (dlen + 8 < datacap) data[dlen++] = (uint8_t)*z; z++; }
    while (dlen & 7) data[dlen++] = 0;
    return off;
}
static int is_id0(int c) { return (c>='a'&&c<='z')||(c>='A'&&c<='Z')||c=='_'; }
static int is_idc(int c) { return is_id0(c)||(c>='0'&&c<='9'); }

static int tokenize(const uint8_t *s, size_t n) {
    toks = arena_take(sizeof(Tok) * (n * 2 + 16));
    if (!toks) return -1;
    size_t i = 0; int col = 0; ntok = 0;
    while (i < n) {
        uint8_t c = s[i];
        if (c == '\n') {
            if (ntok && toks[ntok-1].kind != T_NL) {
                Tok *t = &toks[ntok++];
                t->kind = T_NL; t->col = col; t->p = s+i; t->n = 0; t->num = 0;
            }
            i++; col = 0; continue;
        }
        if (c == ' ' || c == '\t' || c == '\r') { i++; col++; continue; }
        if (c == '#') { while (i < n && s[i] != '\n') i++; continue; }
        Tok *t = &toks[ntok];
        t->col = col; t->num = 0;
        if (is_id0(c)) {
            size_t st = i; while (i < n && is_idc(s[i])) i++;
            t->kind = T_IDENT; t->p = s+st; t->n = i-st;
            ntok++; col += (int)(i-st); continue;
        }
        if (c >= '0' && c <= '9') {
            long long v = 0; size_t st = i;
            while (i < n && s[i] >= '0' && s[i] <= '9') { v = v*10 + (s[i]-'0'); i++; }
            t->kind = T_NUM; t->num = v; t->p = s+st; t->n = i-st;
            ntok++; col += (int)(i-st); continue;
        }
        if (c == '\'' || c == '"') {
            int q = c; size_t st = ++i; col++;
            while (i < n && s[i] != q) { if (s[i] == '\n') return -1; if (s[i] == '\\' && i + 1 < n) i += 2; else i++; }
            if (i >= n) return -1;
            t->kind = T_STR; t->p = s+st; t->n = i-st;
            i++; col += (int)(t->n+2); ntok++; continue;
        }
        static const char *two[] = { "->",";;","<=",">=","!=","==","<<",">>",NULL };
        int m = 0;
        for (int k = 0; two[k]; k++)
            if (i+1 < n && s[i]==(uint8_t)two[k][0] && s[i+1]==(uint8_t)two[k][1]) {
                t->kind = T_PUNCT; t->p = s+i; t->n = 2; ntok++; i += 2; col += 2; m = 1; break;
            }
        if (m) continue;
        if (!strchr(":()[],+-*/%&|^<>=!.;~{}?@$`", c)) {
            if (getenv("FAST_DEBUG")) {
                fprintf(stderr, "TOKENIZE: bad byte 0x%02x '%c' at %zu\n  ", c, (c >= 32 && c < 127) ? c : '.', i);
                size_t q = (i > 60 ? i - 60 : 0);
                for (size_t z = q; z < i + 20 && z < n; z++) fputc((s[z] >= 32 && s[z] < 127) ? s[z] : '.', stderr);
                fprintf(stderr, "\n");
            }
            return -1;
        }
        t->kind = T_PUNCT; t->p = s+i; t->n = 1; ntok++; i++; col++; continue;
    }
    for (int k = 0; k < 2; k++) {
        Tok *t = &toks[ntok++];
        t->kind = k ? T_EOF : T_NL; t->col = 0; t->p = s+n; t->n = 0; t->num = 0;
    }
    return 0;
}

static int tok_is(Tok *t, const char *s) {
    size_t n = strlen(s);
    return t->kind == T_PUNCT && t->n == n && memcmp(t->p, s, n) == 0;
}
static int tok_word(Tok *t, const char *s) {
    size_t n = strlen(s);
    return t->kind == T_IDENT && t->n == n && memcmp(t->p, s, n) == 0;
}

/* ------------------------------------------------------------------- code */
static uint8_t *code;
static size_t clen, g_data_off;
static size_t codecap = CODE_MAX; static int emit_overflow;
static void e1(uint8_t b) { if (clen >= codecap) { emit_overflow = 1; return; } code[clen++] = b; }
static void eb(const void *p, size_t n) { memcpy(code+clen, p, n); clen += n; }
static void e4(uint32_t v) { memcpy(code+clen, &v, 4); clen += 4; }
static void e8(uint64_t v) { memcpy(code+clen, &v, 8); clen += 8; }

/* pending fixups */
enum { P_FN, P_PRINT_INT, P_PRINT_STR, P_ATOI, P_ALLOC, P_EXIT };
typedef struct { size_t at; int kind; size_t target; } Pend;
static Pend pend[MAX_PEND]; static int npend;
static void add_pend(size_t at, int kind, size_t target) {
    if (npend < MAX_PEND) { pend[npend].at = at; pend[npend].kind = kind; pend[npend].target = target; npend++; }
}
/* pending data-address immediates */
typedef struct { size_t at; size_t data_off; } Dpend;
static Dpend dpend[MAX_PEND]; static int ndpend;
static struct { size_t at, target; } drel[65536]; static int ndrel;
static struct { size_t at, fn; } cpend[65536]; static int ncpend;

static void mov_rax_imm(uint64_t v) { e1(0x48); e1(0xb8); e8(v); }
static int scratch_slot; static int is_main_fn; static int argc_slot, argv_slot;
static int fn_text[MAX_FN];        /* function yields text */
static int text_local[MAX_LOC + 4];/* locals holding text */
static void store_daddr_rax(size_t data_off) {   /* [global] = rax */
    e1(0x48); e1(0xb9);                          /* mov rcx, imm64 (address) */
    if (ndpend < MAX_PEND) { dpend[ndpend].at = clen; dpend[ndpend].data_off = data_off; ndpend++; }
    e8(0);
    e1(0x48); e1(0x89); e1(0x01);                /* mov [rcx], rax */
}

static void mov_rax_daddr(size_t data_off) {
    e1(0x48); e1(0xb8);
    if (ndpend < MAX_PEND) { dpend[ndpend].at = clen; dpend[ndpend].data_off = data_off; ndpend++; }
    e8(0);
}
static size_t rel32_field(size_t op_len) { size_t a = clen + op_len; e4(0); return a; }
static size_t call_now(size_t target, int kind) {
    e1(0xe8); size_t a = rel32_field(0); add_pend(a, kind, target); return a;
}
static size_t jmp_now(void) { e1(0xe9); size_t a = rel32_field(0); return a; }
static size_t jcc_now(int cc) { e1(0x0f); e1((uint8_t)(0x80|cc)); return rel32_field(0); }
enum { CC_E=4, CC_NE=5, CC_L=12, CC_GE=13, CC_LE=14, CC_G=15 };
static void fix_rel(size_t at, size_t target_code_off) {
    int32_t rel = (int32_t)((long)target_code_off - (long)(at + 4));
    memcpy(code+at, &rel, 4);
}

/* ------------------------------------------------------------------ syms */
typedef struct { const uint8_t *p; size_t n; int kind; long long val; } Sym;
/* kind: 0 = function (val = code offset), 1 = global (val = data offset) */
static Sym syms[MAX_SYM]; static int nsym;
static int fnparams(size_t sym_index);
static Sym *sym_find(const uint8_t *p, size_t n) {
    for (int i = 0; i < nsym; i++) if (syms[i].n == n && !memcmp(syms[i].p, p, n)) return &syms[i];
    return NULL;
}
static Sym *sym_add(const uint8_t *p, size_t n, int kind, long long val) {
    if (nsym >= MAX_SYM) return NULL;
    Sym *s = &syms[nsym++]; s->p = p; s->n = n; s->kind = kind; s->val = val; return s;
}

/* --------------------------------------------------------------- strings */
static size_t str_dec_len;                    /* decoded length of the last add_string */
static size_t add_string(Tok *t, int nl) {
    size_t off = dlen;
    for (size_t i = 0; i < t->n; i++) {
        uint8_t c = t->p[i];
        if (c == '\\' && i + 1 < t->n) {
            uint8_t e = t->p[++i];
            switch (e) {
                case 'n': c = '\n'; break;
                case 't': c = '\t'; break;
                case 'r': c = '\r'; break;
                case '0': c = 0;    break;
                case '\\': c = '\\'; break;
                case '"':  c = '"';  break;
                case '\'': c = '\''; break;
                default:  c = e;    break;
            }
        }
        if (dlen + 8 >= datacap) { emit_overflow = 1; break; }
        data[dlen++] = c;
    }
    str_dec_len = dlen - off;
    if (nl) data[dlen++] = '\n';
    data[dlen++] = 0;                             /* always NUL-terminate */
    while (dlen & 7) data[dlen++] = 0;
    return off;
}

/* ------------------------------------------------------------- fn context */
typedef struct { const uint8_t *p; size_t n; int slot; } Loc;
static Loc locs[MAX_LOC]; static int nloc;
static size_t ret_jumps[256]; static int nret;
static int fn_frame;
static int if_pending = -1;
static size_t else_skip; static int have_else_skip;
static size_t brk[64]; static int nbreak;      /* jumps emitted by `leave`   */

static int loc_slot(Tok *t) {
    for (int i = 0; i < nloc; i++) if (locs[i].n == t->n && !memcmp(locs[i].p, t->p, t->n)) return locs[i].slot;
    return 0;
}
static void mov_rax_slot(int slot) {
    long d = -8L*slot;
    e1(0x48); e1(0x8b);
    if (d >= -128) { e1(0x45); e1((uint8_t)(int8_t)d); } else { e1(0x85); e4((uint32_t)(int32_t)d); }
}
static void mov_slot_rax(int slot) {
    long d = -8L*slot;
    e1(0x48); e1(0x89);
    if (d >= -128) { e1(0x45); e1((uint8_t)(int8_t)d); } else { e1(0x85); e4((uint32_t)(int32_t)d); }
}
static void mov_slot_reg(int slot, const uint8_t *enc) {  /* enc = 3-byte mov [rbp-d],reg */
    long d = -8L*slot;
    if (d >= -128) { e1(enc[0]); e1(enc[1]); e1((uint8_t)(enc[2] | 0x40)); e1((uint8_t)(int8_t)d); }
    else { e1(enc[0]); e1(enc[1]); e1((uint8_t)(enc[2] | 0x80)); e4((uint32_t)(int32_t)d); }
}

static Tok *tp;

/* rax holds a text pointer: print it as a NUL-terminated string */
static int print_text_rax(void) {
    Sym *sl = sym_find((const uint8_t *)"_sov_strlen", 11);
    if (!sl) return -1;
    e1(0x50);                                          /* push rax        */
    e1(0x48); e1(0x89); e1(0xc7);                      /* mov rdi,rax     */
    call_now((size_t)(sl - syms), P_FN);               /* _sov_strlen     */
    e1(0x48); e1(0x89); e1(0xc6);                      /* mov rsi,rax     */
    e1(0x58);                                          /* pop rdi         */
    call_now(0, P_PRINT_STR);
    return 0;
}

static int expr(void);
static int stmt(void);
static int block(int parent_col);

/* --------------------------------------------------------------- builtins */
static int builtin_call(Tok *name) {
    /* syscall(nr, a1..a6) : Linux x86-64, rax=nr rdi rsi rdx r10 r8 r9 */
    if (name->n == 7 && !memcmp(name->p, "syscall", 7)) {
        int n = 0;
        while (!tok_is(tp, ")")) {
            if (expr()) return -1;
            e1(0x50); n++;
            if (tok_is(tp, ",")) { tp++; continue; }
            break;
        }
        if (!tok_is(tp, ")")) return -1;
        tp++;
        if (n > 7) return -1;
        static const int rr[7] = { 0, 7, 6, 2, 10, 8, 9 };   /* rax rdi rsi rdx r10 r8 r9 */
        for (int i2 = 0; i2 < 7; i2++) {
            int r = rr[i2];
            if (i2 >= n) {                       /* missing argument: zero it */
                e1(r >= 8 ? 0x4d : 0x48); e1(0x31);
                e1((uint8_t)(0xc0 | ((r & 7) << 3) | (r & 7)));
                continue;
            }
            int d = 8 * (n - 1 - i2);
            e1(r >= 8 ? 0x4c : 0x48); e1(0x8b);
            e1((uint8_t)(0x40 | ((r & 7) << 3) | 0x04)); e1(0x24); e1((uint8_t)d);
        }
        if (n) { e1(0x48); e1(0x83); e1(0xc4); e1((uint8_t)(8 * n)); }
        e1(0x0f); e1(0x05);                      /* syscall */
        return 0;
    }
    /* atomics */
    if (name->n >= 7 && !memcmp(name->p, "atomic_", 7)) {
        int is_load = (name->n == 11 && !memcmp(name->p, "atomic_load", 11));
        int is_fence = (name->n == 12 && !memcmp(name->p, "atomic_fence", 12));
        int is_notify = (name->n == 13 && !memcmp(name->p, "atomic_notify", 13));
        if (is_fence || is_notify) {
            if (!tok_is(tp, ")")) return -1; tp++;
            if (is_fence) { e1(0x0f); e1(0xae); e1(0xf0); }   /* mfence */
            else mov_rax_imm(0);
            return 0;
        }
        if (is_load) {
            if (expr()) return -1;
            e1(0x48); e1(0x8b); e1(0x00);                     /* mov rax,[rax] */
            if (!tok_is(tp, ")")) return -1; tp++; return 0;
        }
        if (name->n == 12 && !memcmp(name->p, "atomic_store", 12)) {
            if (expr()) return -1; e1(0x50);
            if (!tok_is(tp, ",")) return -1; tp++;
            if (expr()) return -1;
            e1(0x5a);                                          /* pop rdx = addr */
            e1(0x48); e1(0x89); e1(0x02);                      /* mov [rdx],rax */
            if (!tok_is(tp, ")")) return -1; tp++; return 0;
        }
        if ((name->n == 10 && !memcmp(name->p, "atomic_add", 10)) ||
            (name->n == 14 && !memcmp(name->p, "atomic_rmw_add", 14))) {
            if (expr()) return -1; e1(0x50);
            if (!tok_is(tp, ",")) return -1; tp++;
            if (expr()) return -1;
            e1(0x5a);
            e1(0xf0); e1(0x48); e1(0x0f); e1(0xc1); e1(0x02);  /* lock xadd [rdx],rax */
            if (!tok_is(tp, ")")) return -1; tp++; return 0;
        }
        if (name->n == 11 && !memcmp(name->p, "atomic_swap", 11)) {
            if (expr()) return -1; e1(0x50);
            if (!tok_is(tp, ",")) return -1; tp++;
            if (expr()) return -1;
            e1(0x5a);
            e1(0x48); e1(0x87); e1(0x02);                      /* xchg [rdx],rax */
            if (!tok_is(tp, ")")) return -1; tp++; return 0;
        }
        if (name->n == 10 && !memcmp(name->p, "atomic_cas", 10)) {
            if (expr()) return -1; e1(0x50);                   /* addr    */
            if (!tok_is(tp, ",")) return -1; tp++;
            if (expr()) return -1; e1(0x50);                   /* expect  */
            if (!tok_is(tp, ",")) return -1; tp++;
            if (expr()) return -1;
            e1(0x48); e1(0x89); e1(0xc1);                      /* rcx=new   */
            e1(0x58);                                          /* rax=expect*/
            e1(0x5a);                                          /* rdx=addr  */
            e1(0xf0); e1(0x48); e1(0x0f); e1(0xb1); e1(0x0a);  /* lock cmpxchg [rdx],rcx */
            if (!tok_is(tp, ")")) return -1; tp++; return 0;
        }
        return -2;
    }
    /* wrapping arithmetic: wrap_add wrap_sub wrap_mul wrap_div wrap_mod */
    if (name->n == 8 && !memcmp(name->p, "wrap_add", 8)) {
        if (expr()) return -1; e1(0x50);
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc1); e1(0x58);
        e1(0x48); e1(0x01); e1(0xc8);                  /* add rax,rcx */
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->n == 8 && !memcmp(name->p, "wrap_sub", 8)) {
        if (expr()) return -1; e1(0x50);
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc1); e1(0x58);
        e1(0x48); e1(0x29); e1(0xc8);                  /* sub rax,rcx */
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->n == 8 && !memcmp(name->p, "wrap_mul", 8)) {
        if (expr()) return -1; e1(0x50);
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc1); e1(0x58);
        e1(0x48); e1(0x0f); e1(0xaf); e1(0xc1);        /* imul rax,rcx */
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if ((name->n == 8 && !memcmp(name->p, "wrap_div", 8)) ||
        (name->n == 8 && !memcmp(name->p, "wrap_mod", 8))) {
        int mod = name->p[5] == 'm';
        if (expr()) return -1; e1(0x50);
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc1); e1(0x58);        /* rcx=b rax=a */
        e1(0x48); e1(0x99);                            /* cqo    */
        e1(0x48); e1(0xf7); e1(0xf9);                  /* idiv rcx */
        if (mod) { e1(0x48); e1(0x89); e1(0xd0); }     /* mov rax,rdx */
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    /* bitwise helpers: band bor bxor bshl bshr bnot */
    if (name->n == 4 && !memcmp(name->p, "band", 4)) {
        if (expr()) return -1; e1(0x50);
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc1); e1(0x58);        /* rcx=b, rax=a */
        e1(0x48); e1(0x21); e1(0xc8);                  /* and rax,rcx */
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->n == 3 && !memcmp(name->p, "bor", 3)) {
        if (expr()) return -1; e1(0x50);
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc1); e1(0x58);
        e1(0x48); e1(0x09); e1(0xc8);                  /* or rax,rcx */
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->n == 4 && !memcmp(name->p, "bxor", 4)) {
        if (expr()) return -1; e1(0x50);
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc1); e1(0x58);
        e1(0x48); e1(0x31); e1(0xc8);                  /* xor rax,rcx */
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->n == 4 && !memcmp(name->p, "bshl", 4)) {
        if (expr()) return -1; e1(0x50);
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc1); e1(0x58);
        e1(0x48); e1(0xd3); e1(0xe0);                  /* shl rax,cl */
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->n == 4 && !memcmp(name->p, "bshr", 4)) {
        if (expr()) return -1; e1(0x50);
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc1); e1(0x58);
        e1(0x48); e1(0xd3); e1(0xe8);                  /* shr rax,cl */
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->n == 4 && !memcmp(name->p, "bsar", 4)) {
        if (expr()) return -1; e1(0x50);
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc1); e1(0x58);
        e1(0x48); e1(0xd3); e1(0xf8);                  /* sar rax,cl */
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->n == 4 && !memcmp(name->p, "bnot", 4)) {
        if (expr()) return -1;
        e1(0x48); e1(0xf7); e1(0xd0);                  /* not rax */
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    /* peek_rawN(addr, space) / poke_rawN(addr, space, value) : space is always 0 here */
    if (name->n > 8 && (!memcmp(name->p, "peek_raw", 8) || !memcmp(name->p, "poke_raw", 8))) {
        int w = 0, i8 = 8;
        while (i8 < (int)name->n && name->p[i8] >= '0' && name->p[i8] <= '9') { w = w * 10 + (name->p[i8] - '0'); i8++; }
        if (w != 8 && w != 16 && w != 32 && w != 64) return -2;
        if (name->p[1] == 'e') {                       /* peek */
            if (expr()) return -1; e1(0x50);           /* addr */
            if (!tok_is(tp, ",")) return -1; tp++;
            if (expr()) return -1;                     /* space (ignored) */
            e1(0x48); e1(0x89); e1(0xc1); e1(0x58);    /* rcx=space, rax=addr */
            if (w == 64) { e1(0x48); e1(0x8b); e1(0x00); }
            else if (w == 32) { e1(0x8b); e1(0x00); }
            else if (w == 16) { e1(0x0f); e1(0xb7); e1(0x00); }
            else { e1(0x0f); e1(0xb6); e1(0x00); }
            if (!tok_is(tp, ")")) return -1; tp++; return 0;
        }
        if (expr()) return -1; e1(0x50);               /* addr */
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1; e1(0x50);               /* space */
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1;                         /* value */
        e1(0x59); e1(0x5a);                            /* rcx=space, rdx=addr */
        if (w == 64) { e1(0x48); e1(0x89); e1(0x02); }
        else if (w == 32) { e1(0x89); e1(0x02); }
        else if (w == 16) { e1(0x66); e1(0x89); e1(0x02); }
        else { e1(0x88); e1(0x02); }
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->n == 9 && !memcmp(name->p, "peek_byte", 9)) {
        if (expr()) return -1; e1(0x50);
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc1); e1(0x58);
        e1(0x0f); e1(0xb6); e1(0x04); e1(0x08);
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->n == 9 && !memcmp(name->p, "poke_byte", 9)) {
        if (expr()) return -1; e1(0x50);
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1; e1(0x50);
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc2); e1(0x59); e1(0x58);
        e1(0x88); e1(0x14); e1(0x08);
        if (!tok_is(tp, ")")) return -1; tp++;
        mov_rax_imm(0); return 0;
    }
    if (name->n == 8 && !memcmp(name->p, "peek_ptr", 8)) {
        if (expr()) return -1; e1(0x50);
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc1); e1(0x58);   /* rcx=idx, rax=base */
        e1(0x48); e1(0xc1); e1(0xe1); e1(0x03);   /* shl rcx,3: pointer-word index */
        e1(0x48); e1(0x8b); e1(0x04); e1(0x08);   /* mov rax,[rax+rcx]              */
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if ((name->n == 8 && !memcmp(name->p, "peek_i64", 8)) ||
        (name->n == 8 && !memcmp(name->p, "peek_i32", 8))) {
        int w = name->p[6] == '6' ? 3 : 2;
        if (expr()) return -1; e1(0x50);
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc1); e1(0x58);   /* rcx = byte offset (no scaling) */
        if (w == 3) { e1(0x48); e1(0x8b); e1(0x04); e1(0x08); }
        else        { e1(0x8b); e1(0x04); e1(0x08); }        /* mov eax,[rax+rcx] */
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if ((name->n == 8 && !memcmp(name->p, "poke_i64", 8)) ||
        (name->n == 8 && !memcmp(name->p, "poke_i32", 8))) {
        int w = name->p[6] == '6' ? 3 : 2;
        if (expr()) return -1; e1(0x50);
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1; e1(0x50);
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc2); e1(0x59); e1(0x58);
        if (w == 3) { e1(0x48); e1(0x89); e1(0x14); e1(0x08); }
        else        { e1(0x89); e1(0x14); e1(0x08); }   /* byte offset (no scaling) */
        if (!tok_is(tp, ")")) return -1; tp++;
        mov_rax_imm(0); return 0;
    }
    if (name->n == 10 && !memcmp(name->p, "_sov_alloc", 10)) {
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc7);
        call_now(0, P_ALLOC);
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->n == 9 && !memcmp(name->p, "_sov_atoi", 9)) {
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc7);
        call_now(0, P_ATOI);
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->n == 10 && !memcmp(name->p, "_sov_exit", 10)) {
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc7);
        call_now(0, P_EXIT);
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    return -2;      /* not a builtin */
}

/* ------------------------------------------------------------ expressions */
static int primary(void) {
    Tok *t = tp;
    if (t->kind == T_NUM) { mov_rax_imm((uint64_t)t->num); tp++; return 0; }
    if (t->kind == T_STR) { mov_rax_daddr(add_string(t, 0)); tp++; return 0; }
    if (tok_is(t, "(")) { tp++; if (expr()) return -1; if (!tok_is(tp, ")")) return -1; tp++; return 0; }
    if (tok_is(t, "-")) { tp++; if (primary()) return -1; e1(0x48); e1(0xf7); e1(0xd8); return 0; }
    if (tok_word(t, "blank")) { tp++; mov_rax_imm(0); return 0; }   /* `blank` = empty */
    if (tok_word(t, "addr_of")) {                 /* address of a global's slot */
        tp++;
        if (tp->kind != T_IDENT) return -1;
        int lslot = loc_slot(tp);
        if (lslot) {                              /* address of a local slot */
            tp++;
            long d = -8L * lslot;
            e1(0x48); e1(0x8d);
            if (d >= -128) { e1(0x45); e1((uint8_t)(int8_t)d); }
            else { e1(0x85); e4((uint32_t)(int32_t)d); }
            return 0;
        }
        Sym *g = sym_find(tp->p, tp->n);
        if (g && g->kind == 1) { tp++; mov_rax_daddr((size_t)g->val); return 0; }
        if (tp->kind == T_IDENT) {                /* address of a runtime stub */
            int tag = 0;
            if (tp->n == 10 && !memcmp(tp->p, "_sov_alloc", 10)) tag = 1;
            else if (tp->n == 9 && !memcmp(tp->p, "_sov_atoi", 9)) tag = 2;
            else if (tp->n == 10 && !memcmp(tp->p, "_sov_print", 10)) tag = 3;
            if (tag) {
                tp++;
                e1(0x48); e1(0xb8);               /* mov rax, imm64 */
                if (ncpend < 65536) { cpend[ncpend].at = clen; cpend[ncpend].fn = (size_t)(-tag); ncpend++; }
                e8(0);
                return 0;
            }
        }
        if (g && g->kind == 0) {                  /* address of a function */
            tp++;
            e1(0x48); e1(0xb8);                   /* mov rax, imm64 */
            if (ncpend < 65536) { cpend[ncpend].at = clen; cpend[ncpend].fn = (size_t)(g - syms); ncpend++; }
            e8(0);
            return 0;
        }
        return -1;
    }
    if (tok_word(t, "leave") &&
        !(tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == '(')) {
        tp++;                                     /* `leave` = break the loop */
        size_t j = jmp_now();
        if (nbreak < 64) brk[nbreak++] = j;
        return 0;
    }
    if (tok_word(t, "as")) {                      /* `as text expr` : identity cast */
        tp++;
        if (tp->kind == T_IDENT) tp++;
        return primary();
    }
    if ((tok_word(t, "argc") || tok_word(t, "argv")) && !loc_slot(t)) {
        int is_argc = tok_word(t, "argc");
        tp++;
        if (!is_main_fn) return -1;
        mov_rax_slot(is_argc ? argc_slot : argv_slot);
        return 0;
    }
    if (tok_word(t, "not")) { tp++; if (primary()) return -1;
        e1(0x48); e1(0x85); e1(0xc0);                 /* test rax,rax */
        e1(0x0f); e1(0x94); e1(0xc0);                 /* sete al      */
        e1(0x0f); e1(0xb6); e1(0xc0);                 /* movzx eax,al */
        return 0; }
    if (t->kind == T_IDENT) {
        tp++;
        if (tok_is(tp, "(")) {
            tp++;
            int r = builtin_call(t);
            if (r != -2) return r;
            /* user call */
            static const uint8_t argreg[6][3] = {
                {0x48,0x89,0xc7},{0x48,0x89,0xc6},{0x48,0x89,0xc2},
                {0x48,0x89,0xc1},{0x49,0x89,0xc0},{0x49,0x89,0xc1}
            };
            int n = 0;
            while (!tok_is(tp, ")")) {
                if (expr()) return -1;
                e1(0x50); n++;
                if (tok_is(tp, ",")) { tp++; continue; }
                break;
            }
            if (!tok_is(tp, ")")) return -1;
            tp++;
            if (n > 16) return -1;
            {   /* missing trailing arguments default to blank (0) */
                Sym *fn0 = sym_find(t->p, t->n);
                if (fn0 && fn0->kind == 0) {
                    int np = fnparams((size_t)(fn0 - syms));
                    while (n < np && n < 16) { mov_rax_imm(0); e1(0x50); n++; }
                }
            }
            int spill = 0;
            if (n <= 6) {
                for (int i = n - 1; i >= 0; i--) { e1(0x58); eb(argreg[i], 3); }  /* pop THEN move */
            } else {
                /* arg i sits at [rsp+8*(n-i)]; keep arg7..argn on the stack for the
                   callee ([rbp+16]=arg7) and load arg1..arg6 out of the slots. */
                static const int rr[6] = { 7, 6, 2, 1, 8, 9 };   /* rdi rsi rdx rcx r8 r9 */
                for (int i = 0; i < 6; i++) {
                    int d = 8 * (n - 1 - i);
                    e1(rr[i] >= 8 ? 0x4c : 0x48); e1(0x8b);
                    e1((uint8_t)(0x40 | ((rr[i] & 7) << 3) | 0x04)); e1(0x24); e1((uint8_t)d);
                }
                spill = 8 * n;
            }
            Sym *f = sym_find(t->p, t->n);
            if (getenv("FAST_DEBUG") && t->n == 7 && !memcmp(t->p, "dirname", 7))
                { long idx = f ? (long)(f - syms) : -1L;
                  fprintf(stderr, "DIRNAME: f=%p kind=%d idx=%ld val=%lld name=[%.*s] n=%d off=%ld\n",
                          (void*)f, f ? f->kind : -1, idx, f ? f->val : -1LL,
                          f ? f->n : 0, f ? (const char *)f->p : "", f ? f->n : 0,
                          (f && g_src) ? (long)(f->p - g_src) : -1L); }
            if (!f || f->kind != 0) {
                if (getenv("FAST_DEBUG")) fprintf(stderr, "UNRESOLVED CALLEE %.*s (found=%p kind=%d)\n", TSTR(t), (void*)f, f ? f->kind : -1);
                return -1;
            }
            call_now((size_t)(f - syms), P_FN);
            if (spill) { e1(0x48); e1(0x81); e1(0xc4); e4((uint32_t)spill); }   /* add rsp,8n */
            return 0;
        }
        int slot = loc_slot(t);
        if (slot) { mov_rax_slot(slot); return 0; }
        Sym *g0 = sym_find(t->p, t->n);
        if (g0 && g0->kind == 0) {          /* bare zero-argument call: `leave` */
            call_now((size_t)(g0 - syms), P_FN);
            return 0;
        }
        Sym *g = sym_find(t->p, t->n);
        if (g && g->kind == 1) {
            mov_rax_daddr((size_t)g->val);
            e1(0x48); e1(0x8b); e1(0x00);                     /* mov rax,[rax] */
            return 0;
        }
        if (tok_word(t, "argc") || tok_word(t, "argv")) return -1;
        return -1;
    }
    return -1;
}

static int mul_level(void) {
    if (primary()) return -1;
    for (;;) {
        Tok *t = tp;
        if (tok_is(t,"*")||tok_is(t,"/")||tok_is(t,"%")||tok_is(t,"&")||tok_is(t,"<<")||tok_is(t,">>")) {
            char c0 = (char)t->p[0]; int two = t->n == 2;
            tp++;
            e1(0x50);
            if (primary()) return -1;
            e1(0x48); e1(0x89); e1(0xc1); e1(0x58);
            if (c0 == '*')      { e1(0x48); e1(0x0f); e1(0xaf); e1(0xc1); }
            else if (c0 == '/') { e1(0x48); e1(0x99); e1(0x48); e1(0xf7); e1(0xf9); }
            else if (c0 == '%') { e1(0x48); e1(0x99); e1(0x48); e1(0xf7); e1(0xf9); e1(0x48); e1(0x89); e1(0xd0); }
            else if (c0 == '&') { e1(0x48); e1(0x21); e1(0xc8); }
            else if (two && c0=='<') { e1(0x48); e1(0xd3); e1(0xe0); }
            else if (two && c0=='>') { e1(0x48); e1(0xd3); e1(0xf8); }
            else return -1;
            continue;
        }
        break;
    }
    return 0;
}

static int sum_level(void) {
    if (mul_level()) return -1;
    for (;;) {
        Tok *t = tp;
        if (tok_is(t,"+")||tok_is(t,"-")||tok_is(t,"|")||tok_is(t,"^")) {
            char c0 = (char)t->p[0];
            tp++;
            e1(0x50);
            if (mul_level()) return -1;
            e1(0x48); e1(0x89); e1(0xc1); e1(0x58);
            if (c0 == '+')      { e1(0x48); e1(0x01); e1(0xc8); }
            else if (c0 == '-') { e1(0x48); e1(0x29); e1(0xc8); }
            else if (c0 == '|') { e1(0x48); e1(0x09); e1(0xc8); }
            else                { e1(0x48); e1(0x31); e1(0xc8); }
            continue;
        }
        break;
    }
    return 0;
}

static int expr(void) {
    if (sum_level()) return -1;
    for (;;) {
        Tok *t = tp;
        if (tok_word(t,"and") || tok_word(t,"or")) {
            int is_and = tok_word(t,"and");
            tp++;
            e1(0x50);
            if (sum_level()) return -1;
            e1(0x48); e1(0x89); e1(0xc1); e1(0x58);
            /* normalise both to 0/1 then combine */
            e1(0x48); e1(0x85); e1(0xc0); e1(0x0f); e1(0x95); e1(0xc0);   /* setne al */
            e1(0x48); e1(0x0f); e1(0xb6); e1(0xc0);                        /* movzx eax,al */
            e1(0x48); e1(0x85); e1(0xc9); e1(0x0f); e1(0x95); e1(0xc1);
            e1(0x48); e1(0x0f); e1(0xb6); e1(0xc9);
            if (is_and) { e1(0x48); e1(0x21); e1(0xc8); }
            else        { e1(0x48); e1(0x09); e1(0xc8); }
            continue;
        }
        break;
    }
    return 0;
}

/* -------------------------------------------------------------- condition */
/* setcc al + movzx eax,al -> rax is exactly 0 or 1 */
static void setcc_al(int cc) {
    e1(0x0f); e1((uint8_t)(0x90 | cc)); e1(0xc0);
    e1(0x0f); e1(0xb6); e1(0xc0);
}

static int cmp_op(Tok *t) {
    if (tok_is(t,"=")||tok_is(t,"==")) return CC_E;
    if (tok_is(t,"!=")) return CC_NE;
    if (tok_is(t,"<"))  return CC_L;
    if (tok_is(t,">"))  return CC_G;
    if (tok_is(t,"<=")) return CC_LE;
    if (tok_is(t,">=")) return CC_GE;
    if (tok_word(t,"is")) return CC_E;
    return -1;
}

/* does `(` ... `)` at depth 1 contain a comparison? then it is a boolean group */
static int cond(int *cc);
static int group_is_bool(Tok *p) {
    if (!(p->kind == T_PUNCT && p->n == 1 && p->p[0] == '(')) return 0;
    int depth = 0;
    for (; p->kind != T_EOF; p++) {
        if (p->kind == T_PUNCT && p->n == 1 && p->p[0] == '(') { depth++; continue; }
        if (p->kind == T_PUNCT && p->n == 1 && p->p[0] == ')') { if (--depth == 0) return 0; continue; }
        if (depth != 1) continue;
        if (p->kind == T_IDENT && ((p->n == 2 && !memcmp(p->p,"is",2)) ||
                                   (p->n == 3 && !memcmp(p->p,"and",3)) ||
                                   (p->n == 2 && !memcmp(p->p,"or",2)))) return 1;
        if (p->kind == T_PUNCT && (p->n == 2 || p->n == 1)) {
            char c0 = (char)p->p[0];
            if (c0 == '<' || c0 == '>' || c0 == '=') return 1;
            if (c0 == '!' && p->n == 2) return 1;
        }
    }
    return 0;
}

/* one comparison chain: left op right op right ... -> 0/1 in rax.
   `A is 41 is 1` means (A is 41) is 1, so the loop keeps going. */
static int cond_chain(void) {
    if (tok_is(tp, "(") && group_is_bool(tp)) {
        tp++;                                       /* boolean group */
        int cg; if (cond(&cg)) return -1;
        if (!tok_is(tp, ")")) return -1;
        tp++;
    } else if (sum_level()) return -1;
    for (;;) {
        int c = cmp_op(tp);
        if (c < 0) break;
        int isnode = tok_word(tp, "is");
        tp++;
        if (isnode && tok_word(tp, "not")) { tp++; c = CC_NE; }
        e1(0x50);                                  /* push left */
        if (sum_level()) return -1;
        e1(0x48); e1(0x89); e1(0xc1); e1(0x58);    /* rcx = right, rax = left */
        e1(0x48); e1(0x39); e1(0xc8);              /* cmp rax,rcx */
        setcc_al(c);
    }
    e1(0x48); e1(0x85); e1(0xc0);                  /* test rax,rax */
    setcc_al(CC_NE);                               /* normalise to 0/1 */
    return 0;
}

/* conditions may combine comparisons with and/or */
static int cond(int *cc) {
    if (cond_chain()) return -1;
    for (;;) {
        int is_and;
        if (tok_word(tp, "and")) is_and = 1;
        else if (tok_word(tp, "or")) is_and = 0;
        else break;
        tp++;
        e1(0x50);
        if (cond_chain()) return -1;
        e1(0x59);
        if (is_and) { e1(0x48); e1(0x21); e1(0xc8); }
        else        { e1(0x48); e1(0x09); e1(0xc8); }
    }
    e1(0x48); e1(0x85); e1(0xc0);                  /* test rax,rax */
    *cc = CC_NE;
    return 0;
}

typedef struct { Tok *name; Tok *params[16]; int nparams; Tok *body; int col; } Fn;
static Fn fns[MAX_FN]; static int nfn;
static int fnparams(size_t sym_index) {
    if (sym_index >= (size_t)nsym) return -1;
    for (int i = 0; i < nfn; i++)
        if (fns[i].name->n == syms[sym_index].n &&
            !memcmp(fns[i].name->p, syms[sym_index].p, syms[sym_index].n))
            return fns[i].nparams;
    return -1;
}

/* ------------------------------------------------------------- statements */
/* indentation of the line a statement starts on (statements may begin mid-line
   after `;;`, in which case the block parent is the line's indent, not t->col) */
static int line_indent(Tok *t) {
    Tok *q = t;
    while (q > toks && q[-1].kind != T_NL) q--;
    return (q > toks) ? q->col : t->col;
}
static int stmt(void) {
    Tok *t = tp;
    if (trace_mode == 1) {                /* FAST_TRACE=1: print the line being executed */
        if (!trace_nl_ok) { trace_nl = data_lit("\n"); trace_nl_ok = 1; }
        mov_rax_imm((uint64_t)line_of(t->p));
        e1(0x48); e1(0x89); e1(0xc7);
        call_now(0, P_PRINT_INT);
        mov_rax_daddr(trace_nl);
        e1(0x48); e1(0x89); e1(0xc7);
        call_now(0, P_PRINT_STR);
    }
    int col0 = line_indent(t);
    if (tok_word(t, "print")) {
        tp++;
        if (tp->kind == T_STR) {
            Tok *s = tp++;
            size_t off = add_string(s, 1);
            size_t plen = str_dec_len + 1;
            long long reps = 1;
            if (tp->kind == T_NUM) {
                reps = tp->num; tp++;
                if (tok_word(tp, "times")) tp++; else return -1;
            }
            if (reps == 1) {
                mov_rax_daddr(off);
                e1(0x48); e1(0x89); e1(0xc7);                 /* mov rdi,rax */
                mov_rax_imm((uint64_t)plen);
                e1(0x48); e1(0x89); e1(0xc6);                 /* mov rsi,rax */
                call_now(0, P_PRINT_STR);
            } else {
                mov_rax_imm((uint64_t)reps);
                mov_slot_rax(scratch_slot);
                size_t top = clen;
                mov_rax_slot(scratch_slot);
                e1(0x48); e1(0x85); e1(0xc0);                 /* test rax,rax */
                size_t jz = jcc_now(CC_E);
                mov_rax_daddr(off);
                e1(0x48); e1(0x89); e1(0xc7);
                mov_rax_imm((uint64_t)plen);
                e1(0x48); e1(0x89); e1(0xc6);
                call_now(0, P_PRINT_STR);
                mov_rax_slot(scratch_slot);
                e1(0x48); e1(0xc7); e1(0xc1); e4(1);          /* mov rcx,1 */
                e1(0x48); e1(0x29); e1(0xc8);                 /* sub rax,rcx */
                mov_slot_rax(scratch_slot);
                size_t back = jmp_now(); fix_rel(back, top);
                fix_rel(jz, clen);
            }
            return 0;
        }
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc7);
        call_now(0, P_PRINT_INT);
        return 0;
    }
    if (tok_word(t, "stop")) {
        tp++;
        mov_rax_imm(1);
        e1(0x48); e1(0x89); e1(0xc7);
        call_now(0, P_EXIT);
        return 0;
    }
    if (tok_word(t, "return")) {
        tp++;
        if (tp->kind == T_NL || tp->kind == T_EOF || (tok_is(tp,";;") || tok_is(tp,";"))) mov_rax_imm(0);
        else if (expr()) return -1;
        if (nret < 256) ret_jumps[nret++] = jmp_now();
        return 0;
    }
    if (tok_word(t, "if")) {
        tp++;
        int is_else = 0;
        if (tok_word(tp,"not")) { tp++; is_else = 1; }
        if (is_else && (tp->kind == T_NL || tok_is(tp,";;") || tok_is(tp,";"))) {
            if (if_pending < 0) return -1;           /* `if not` + block = else */
            size_t jf = (size_t)if_pending; if_pending = -1;
            fix_rel(jf, clen);
            if (block(col0)) return -1;
            if (have_else_skip) { fix_rel(else_skip, clen); have_else_skip = 0; }
            return 0;
        }
        if (is_else && !tok_is(tp,"->")) {          /* `if not <cond> ->` = else-if */
            if (if_pending < 0) return -1;
            size_t jf = (size_t)if_pending; if_pending = -1;
            fix_rel(jf, clen);
            int cc2; if (cond(&cc2)) return -1;
            size_t jf2 = jcc_now(cc2 ^ 1);
            if (tok_is(tp,"->")) { tp++;
            if (!(tp->kind == T_NL || tp->kind == T_EOF || tok_is(tp,";;") || tok_is(tp,";")))
                { if (stmt()) return -1; }
            if (block(col0)) return -1; }
            else if (block(col0)) return -1;
            Tok *q2 = tp;
            while (q2->kind == T_NL || tok_is(q2,";;")) q2++;
            if (tok_word(q2,"if") && tok_word(q2+1,"not")) { if_pending = (int)jf2; }
            else { fix_rel(jf2, clen); }
            if (have_else_skip) { fix_rel(else_skip, clen); have_else_skip = 0; }
            return 0;
        }
        if (is_else && tok_is(tp,"->")) {          /* bare `if not ->` = else */
            if (if_pending < 0) return -1;
            size_t jf = (size_t)if_pending; if_pending = -1;
            fix_rel(jf, clen);
            tp++;
            if (stmt()) return -1;
            if (block(col0)) return -1;
            if (have_else_skip) { fix_rel(else_skip, clen); have_else_skip = 0; }
            return 0;
        }
        int cc; if (cond(&cc)) return -1;
        if (is_else) {
            if (if_pending < 0) return -1;
            size_t jfalse = (size_t)if_pending; if_pending = -1;
            fix_rel(jfalse, clen);
            if (!tok_is(tp,"->")) return -1;
            tp++;
            return stmt();
        }
        size_t jfalse = jcc_now(cc ^ 1);
        if (tok_is(tp,"->")) { tp++;
            if (!(tp->kind == T_NL || tp->kind == T_EOF || tok_is(tp,";;") || tok_is(tp,";")))
                { if (stmt()) return -1; }
            if (block(col0)) return -1; }
        else if (block(col0)) return -1;
        /* is the very next statement an `if not` (else) clause? */
        Tok *q = tp;
        while (q->kind == T_NL || tok_is(q,";;")) q++;
        if (tok_word(q,"if") && tok_word(q+1,"not")) {
            else_skip = jmp_now(); have_else_skip = 1;
            if_pending = (int)jfalse;
        } else {
            fix_rel(jfalse, clen);
        }
        return 0;
    }
    if (tok_word(t, "as")) {
        tp++;
        if (!tok_word(tp,"long") || !tok_word(tp+1,"as")) return -1;
        tp += 2;
        size_t top = clen;
        int bmark = nbreak;
        int cc; if (cond(&cc)) return -1;
        size_t jout = jcc_now(cc ^ 1);
        if (tok_is(tp,"->")) { tp++;
            if (!(tp->kind == T_NL || tp->kind == T_EOF || tok_is(tp,";;") || tok_is(tp,";")))
                { if (stmt()) return -1; }
            if (block(col0)) return -1; }
        else if (block(col0)) return -1;
        size_t back = jmp_now(); fix_rel(back, top);
        fix_rel(jout, clen);
        while (nbreak > bmark) fix_rel(brk[--nbreak], clen);
        return 0;
    }
    if (tok_word(t, "do")) {                      /* `do forever` + block */
        tp++;
        if (!tok_word(tp, "forever")) return -1;
        tp++;
        size_t top = clen;
        int bmark = nbreak;
        if (tok_is(tp,"->")) { tp++;
            if (!(tp->kind == T_NL || tp->kind == T_EOF || tok_is(tp,";;") || tok_is(tp,";")))
                { if (stmt()) return -1; }
            if (block(col0)) return -1; }
        else if (block(col0)) return -1;
        size_t back = jmp_now(); fix_rel(back, top);
        while (nbreak > bmark) fix_rel(brk[--nbreak], clen);
        return 0;
    }
    if (t->kind == T_IDENT && t->n == 4 && !memcmp(t->p, "emit", 4) &&
        tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ':') {
        tp += 2;                                    /* `emit:` + block of raw bytes */
        for (;;) {
            if (tp->kind == T_NL) { tp++; continue; }
            if (tp->kind == T_EOF) break;
            if (tp->col <= col0) break;
            if (tp->kind != T_NUM) return -1;
            e1((uint8_t)tp->num);
            tp++;
        }
        return 0;
    }
    if (t->kind == T_IDENT && tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ':') {
        Tok *name = tp; tp += 2;
        int istext = 0;
        if (tp->kind == T_STR) istext = 1;                     /* x: "literal" */
        else if (tp->kind == T_IDENT) {                        /* x: f(...) */
            for (int j = 0; j < nfn; j++)
                if (fn_text[j] && fns[j].name->n == tp->n && !memcmp(fns[j].name->p, tp->p, tp->n))
                    { istext = 1; break; }
        }
        /* an undeclared target is created first so `x: x + 1` reads 0 */
        {   Sym *cg = sym_find(name->p, name->n);
            if (!loc_slot(name) && !(cg && cg->kind == 1)) {
            if (nloc + 1 >= MAX_LOC) return -1;
            int ns = ++nloc;
            locs[nloc-1].p = name->p; locs[nloc-1].n = name->n; locs[nloc-1].slot = ns;
            mov_rax_imm(0);
            mov_slot_rax(ns);
            }
        }
        if (expr()) return -1;
        int slot = loc_slot(name);
        if (slot) { (void)istext; mov_slot_rax(slot); return 0; }
        Sym *gt = sym_find(name->p, name->n);
        if (gt && gt->kind == 1) { store_daddr_rax((size_t)gt->val); return 0; }
        /* otherwise it is a fresh local (a variable shadows a function name) */
        if (nloc + 1 >= MAX_LOC) return -1;
        int fs = ++nloc;
        locs[nloc-1].p = name->p; locs[nloc-1].n = name->n; locs[nloc-1].slot = fs;
        mov_slot_rax(fs);
        return 0;
    }
    if (t->kind == T_IDENT) { if (expr()) return -1; return 0; }   /* bare call */
    return -1;
}

static int block(int parent_col) {
    /* A nested block must never leak its pending `if not` / else-skip state out
       to the enclosing level: the outer `if` decides those only after its own
       block has finished.  Save, clear, restore. */
    int    sav_pend = if_pending;
    size_t sav_skip = else_skip;
    int    sav_have = have_else_skip;
    if_pending = -1; have_else_skip = 0;
    int rc = 0;
    for (;;) {
        while (tp->kind == T_NL || (tok_is(tp,";;") || tok_is(tp,";"))) tp++;
        if (tp->kind == T_EOF) break;
        if (tp->col <= parent_col) break;
        if (stmt()) { rc = -1; break; }
    }
    if_pending = sav_pend; else_skip = sav_skip; have_else_skip = sav_have;
    return rc;
}

/* ------------------------------------------------------------ fn scanning */


/* count locals in a body region (tokens up to a token at col <= col) */
static void scan_locals(Tok *b, int col, int *maxslot) {
    int n = 0;
    for (Tok *q = b; q->kind != T_EOF; q++) {
        if (q->kind != T_NL && q->col <= col && q != b) break;
        if (q->kind == T_IDENT && q[1].kind == T_PUNCT && q[1].n == 1 &&
            q[1].p[0] == ':' && q[2].kind != T_NL) {
            n++;
        }
    }
    *maxslot = n < MAX_LOC ? n : 0;
}

/* --------------------------------------------------------------- emit EOF */
static void emit_start(size_t main_off) {
    e1(0x48); e1(0x8b); e1(0x3c); e1(0x24);          /* mov rdi,[rsp]      */
    e1(0x48); e1(0x8d); e1(0x74); e1(0x24); e1(0x08);/* lea rsi,[rsp+8]    */
    call_now(main_off, P_FN);   /* main_off is a sym index */
    e1(0x48); e1(0x89); e1(0xc7);                    /* mov rdi,rax        */
    e1(0xb8); e4(60);                                /* mov eax,60         */
    e1(0x0f); e1(0x05);                              /* syscall            */
}

static int compile_fn(Fn *f) {
    nloc = 0; nret = 0; if_pending = -1; nbreak = 0;
    for (int i = 0; i < MAX_LOC + 4; i++) text_local[i] = 0;
    int nslots; scan_locals(f->body, f->col, &nslots);
    nslots += f->nparams;
    is_main_fn = (f->name->n == 4 && !memcmp(f->name->p, "main", 4));
    argc_slot = 0; argv_slot = 0;
    if (is_main_fn) { argc_slot = nslots + 1; argv_slot = nslots + 2; nslots += 2; }
    if (trace_mode == 2) {                 /* FAST_TRACE=2: report each function entry */
        if (!trace_nl_ok) { trace_nl = data_lit("\n"); trace_nl_ok = 1; }
        mov_rax_imm((uint64_t)line_of(f->name->p));
        e1(0x48); e1(0x89); e1(0xc7);
        call_now(0, P_PRINT_INT);
        mov_rax_daddr(trace_nl);
        e1(0x48); e1(0x89); e1(0xc7);
        call_now(0, P_PRINT_STR);
    }
    scratch_slot = nslots + 1;
    fn_frame = 16 * ((nslots + 3) / 2 + 1);
    e1(0x55);                       /* push rbp   */
    e1(0x48); e1(0x89); e1(0xe5);   /* mov rbp,rsp*/
    e1(0x48); e1(0x81); e1(0xec); e4((uint32_t)fn_frame);
    /* declare params in order, storing incoming registers */
    static const uint8_t preg[6][3] = {
        {0x48,0x89,0x7d},{0x48,0x89,0x75},{0x48,0x89,0x55},
        {0x48,0x89,0x4d},{0x4c,0x89,0x45},{0x4c,0x89,0x4d}
    };
    /* locals are function-scoped in Sovren: every assignment target in the body
       is a local for the whole function, so it may be read before its first
       store (the reference hoists declarations the same way). */
    const uint8_t *h_p[MAX_LOC]; int h_n[MAX_LOC]; int nhoist = 0;
    for (Tok *q = f->body; q->kind != T_EOF; q++) {
        if (q->kind != T_NL && q->col <= f->col && q != f->body) break;
        if (q->kind == T_IDENT && q[1].kind == T_PUNCT && q[1].n == 1 &&
            q[1].p[0] == ':' && q[2].kind != T_NL) {
            int dup = 0;
            {   Sym *gg = sym_find(q->p, q->n);      /* a global is never shadowed */
                if (gg && gg->kind == 1) dup = 1;
            }
            for (int k = 0; k < f->nparams && !dup; k++)
                if (f->params[k]->n == q->n && !memcmp(f->params[k]->p, q->p, q->n)) dup = 1;
            for (int k = 0; k < nhoist; k++)
                if (!dup && h_n[k] == q->n && !memcmp(h_p[k], q->p, q->n)) dup = 1;
            if (!dup && nhoist < MAX_LOC) { h_p[nhoist] = q->p; h_n[nhoist] = q->n; nhoist++; }
        }
    }
    if (f->nparams + nhoist > nslots) nslots = f->nparams + nhoist;
    for (int i = 0; i < f->nparams; i++) {
        locs[nloc].p = f->params[i]->p; locs[nloc].n = f->params[i]->n;
        locs[nloc].slot = nloc + 1; nloc++;
        if (i < 6) mov_slot_reg(locs[nloc-1].slot, preg[i]);
        else {                                        /* 7th+ arg: [rbp+16+8*(i-6)] */
            int d = 16 + 8 * (i - 6);
            e1(0x48); e1(0x8b);
            if (d <= 127) { e1(0x45); e1((uint8_t)d); }
            else { e1(0x85); e4((uint32_t)d); }
            mov_slot_rax(locs[nloc-1].slot);
        }
    }
    for (int i = 0; i < nhoist; i++) {          /* hoisted locals follow the params */
        if (nloc >= MAX_LOC) break;
        locs[nloc].p = h_p[i]; locs[nloc].n = h_n[i];
        locs[nloc].slot = nloc + 1; nloc++;
        {   /* the reference zero-initialises every hoisted local: a read before
               its first assignment sees 0, never garbage.  mov qword [rbp-d],0 */
            int d = 8 * locs[nloc-1].slot;
            e1(0x48); e1(0xc7);
            if (d <= 127) { e1(0x45); e1((uint8_t)(256 - d)); }
            else { e1(0x85); e4((uint32_t)(0u - (uint32_t)d)); }
            e4(0u);
        }
    }
    if (is_main_fn && f->nparams == 0) {
        mov_slot_reg(argc_slot, (const uint8_t *)"\x48\x89\x7d");   /* mov [rbp-d],rdi */
        mov_slot_reg(argv_slot, (const uint8_t *)"\x48\x89\x75");   /* mov [rbp-d],rsi */
    }
    tp = f->body;
    if (block(f->col)) return -1;
    e1(0x31); e1(0xc0);             /* xor eax,eax : implicit return 0 */
    size_t epi = clen;
    for (int i = 0; i < nret; i++) fix_rel(ret_jumps[i], epi);
    e1(0xc9); e1(0xc3);             /* leave; ret  */
    return 0;
}

/* ---------------------------------------------------------- use splicing */
#define MAX_USE 4096
static char used_mod[MAX_USE][256]; static int nused;
static uint8_t *expbuf; static size_t expcap;

static int splice_overflow;   /* last splice() failed for lack of buffer space */

static int already_used(const char *nm) {
    for (int i = 0; i < nused; i++) if (!strcmp(used_mod[i], nm)) return 1;
    if (nused >= MAX_USE) { if (getenv("FAST_DEBUG")) fprintf(stderr, "USE TABLE FULL\n"); return 1; }
    snprintf(used_mod[nused++], sizeof used_mod[0], "%s", nm);
    return 0;
}
static int file_exists(const char *p) { FILE *f = fopen(p, "rb"); if (!f) return 0; fclose(f); return 1; }

/* expand `use NAME` / `include PATH`; returns bytes written to out (0 = error) */
static size_t splice(const uint8_t *in, size_t len, uint8_t *out, size_t cap,
                     const char *dir, int depth) {
    if (depth > 32) { if (getenv("FAST_DEBUG")) fprintf(stderr, "SPLICE: depth limit at %s\n", dir); return (size_t)-1; }
    size_t w = 0, i = 0;
    int ublk = -1;                        /* indent of an open `use:` block */
    while (i < len) {
        size_t ls = i;
        while (i < len && in[i] != '\n') i++;
        size_t le = i;
        if (i < len) i++;
        size_t k = ls;
        while (k < le && (in[k] == ' ' || in[k] == '\t')) k++;
        size_t ws = k;
        while (k < le && is_idc(in[k])) k++;
        size_t wl = k - ws;
        int is_use = (wl == 3 && !memcmp(in + ws, "use", 3));
        int is_inc = (wl == 7 && !memcmp(in + ws, "include", 7));
        /* `use:` introduces an indented block of module names */
        if (is_use && k < le && in[k] == ':') { ublk = (int)(ws - ls); continue; }
        if (ublk >= 0) {
            if (le == ws) continue;                       /* blank line in block */
            if ((int)(ws - ls) > ublk) { is_use = 1; k = ws; }   /* member name */
            else ublk = -1;
        }
        if (!(is_use || is_inc)) {
            if (w + (le - ls) + 1 > cap) { splice_overflow = 1; return (size_t)-1; }
            memcpy(out + w, in + ls, le - ls); w += le - ls;
            out[w++] = '\n';
            continue;
        }
        size_t a = k;
        while (a < le && (in[a] == ' ' || in[a] == '\t')) a++;
        size_t b = a;
        while (b < le && in[b] != ' ' && in[b] != '\t') b++;
        char name[160]; size_t nl = b - a;
        while (nl && (name[nl-1] == ',' || name[nl-1] == ';' || name[nl-1] == '#'))
            nl--;
        if (!nl || nl >= sizeof name) { if (getenv("FAST_DEBUG")) fprintf(stderr, "SPLICE: bad module name (len %zu)\n", nl); return (size_t)-1; }
        memcpy(name, in + a, nl); name[nl] = 0;
        char path[700]; int have = 0;
        {   /* explicit search order: as written, then module dir, then the
               library / shared / linux kit directories */
            char rel[900];
            const char *try1[] = { "%s", NULL };                    /* as written */
            (void)try1;
#define TRY1(f) do { if (!have) { snprintf(rel, sizeof rel, f, name);             if (file_exists(rel)) { snprintf(path, sizeof path, "%s", rel); have = 1; } } } while (0)
#define TRY2(f) do { if (!have) { snprintf(rel, sizeof rel, f, dir, name);             if (file_exists(rel)) { snprintf(path, sizeof path, "%s", rel); have = 1; } } } while (0)
            TRY1("%s");
            TRY2("%s/%s");
            TRY2("%s/%s.sov");
            TRY2("%s/library/%s.sov");
            TRY2("%s/../library/%s.sov");
            TRY1("library/%s.sov");
            TRY1("library/%s");
            TRY2("%s/../shared/%s.sov");
            TRY1("compilers/shared/%s.sov");
            TRY1("compilers/shared/%s");
            TRY2("%s/../linux/%s.sov");
            TRY1("compilers/linux/%s.sov");
            TRY1("compilers/linux/%s");
#undef TRY1
#undef TRY2
        }
        if (!have) { if (getenv("FAST_DEBUG")) fprintf(stderr, "SPLICE: cannot resolve `%s` (from %s)\n", name, dir); return (size_t)-1; }
        if (getenv("FAST_SPLICE_DEBUG")) fprintf(stderr, "  + %s -> %s\n", name, path);
        if (already_used(name)) { if (getenv("FAST_SPLICE_DEBUG")) fprintf(stderr, "    (already included)\n"); continue; }
        FILE *f = fopen(path, "rb");
        if (!f) return 0;
        struct stat st2;
        if (fstat(fileno(f), &st2)) { fclose(f); return 0; }
        uint8_t *tmp = arena_take((size_t)st2.st_size + 1);
        size_t cap2 = (size_t)st2.st_size * 4 + 8192;
        if (!tmp) { fclose(f); if (getenv("FAST_DEBUG")) fprintf(stderr, "SPLICE: arena exhausted for %s\n", name); return (size_t)-1; }
        size_t got = fread(tmp, 1, (size_t)st2.st_size, f);
        fclose(f);
        char d2[600]; snprintf(d2, sizeof d2, "%s", path);
        char *sl2 = strrchr(d2, '/');
        if (sl2) *sl2 = 0; else snprintf(d2, sizeof d2, ".");
        size_t sub; uint8_t *tmp2 = NULL;
        int nused_save = nused;            /* a retry must not keep the failed attempt's set */
        for (;;) {
            nused = nused_save;
            size_t amark2 = arena_used;      /* reclaim the whole failed attempt */
            tmp2 = arena_take(cap2);
            if (!tmp2) { if (getenv("FAST_DEBUG")) fprintf(stderr, "SPLICE: arena exhausted (out) for %s\n", name); return (size_t)-1; }
            splice_overflow = 0;
            sub = splice(tmp, got, tmp2, cap2 - 1, d2, depth + 1);
            if (sub != (size_t)-1) goto spliced_ok;
            arena_used = amark2;
            if (!splice_overflow || cap2 > (64u << 20)) { if (getenv("FAST_DEBUG")) fprintf(stderr, "SPLICE: gave up on %s (cap2=%zu ovf=%d)\n", name, cap2, splice_overflow); return (size_t)-1; }
            cap2 *= 4;                                  /* not enough room: retry bigger */
        }
    spliced_ok:;
        if (w + sub > cap) { splice_overflow = 1; return (size_t)-1; }
        memcpy(out + w, tmp2, sub); w += sub;
    }
    return w;
}

int main(int argc, char **argv) {
    if (argc < 4 || strcmp(argv[2], "-o") != 0) {
        fprintf(stderr, "usage: %s SRC -o OUT [--bench N]\n", argv[0]);
        return 2;
    }
    int bench = (argc >= 5 && !strcmp(argv[4], "--bench"));
    long bench_n = (bench && argc >= 6) ? atol(argv[5]) : 2000;

    FILE *f = fopen(argv[1], "rb");
    if (!f) return 2;
    struct stat st;
    if (fstat(fileno(f), &st)) return 2;
    uint8_t *src = arena_take((size_t)st.st_size + 1);
    if (!src) return 2;
    size_t n = fread(src, 1, (size_t)st.st_size, f);
    fclose(f);
    src[n] = 0;
    /* `use NAME` -> library/NAME.sov, `include PATH` -> PATH (textual splice) */
    expcap = (size_t)st.st_size * 16 + (4u << 20);
    uint8_t *expout = NULL;
    char dir[512]; snprintf(dir, sizeof dir, "%s", argv[1]);
    char *sl = strrchr(dir, '/');
    if (sl) *sl = 0; else snprintf(dir, sizeof dir, ".");
    size_t en;
    for (;;) {
        size_t amark0 = arena_used;
        expbuf = arena_take(expcap);
        expout = arena_take(expcap);
        if (!expbuf || !expout) return 2;
        memcpy(expbuf, src, n + 1);
        splice_overflow = 0;
        nused = 0;
        en = splice(expbuf, n, expout, expcap - 1, dir, 0);
        if (en != (size_t)-1) break;
        arena_used = amark0;
        if (!splice_overflow || expcap >= (64u << 20)) {
            if (getenv("FAST_DEBUG")) fprintf(stderr, "SPLICE FAILED (cap %zu)\n", expcap);
            return 3;
        }
        expcap *= 2;                       /* not enough room: retry bigger */
    }
    if (getenv("FAST_DEBUG"))
        fprintf(stderr, "SPLICE dir=%s in=%zu out=%zu (0=kept original)\n", dir, n, en);


    if (en) { expout[en] = 0; src = expout; n = en; }
    if (getenv("FAST_SAVE")) { FILE *sf = fopen(getenv("FAST_SAVE"), "wb"); if (sf) { fwrite(src, 1, n, sf); fclose(sf); } }
    g_src = src; g_srclen = n;
    /* append the _sov_* prelude (DCE drops whatever is unused) */
    {
        const char *cands[3] = { getenv("FAST_PRELUDE"), "tools/fast/prelude.sov", "prelude.sov" };
        for (int c = 0; c < 3; c++) {
            if (!cands[c]) continue;
            FILE *pf = fopen(cands[c], "rb");
            if (!pf) continue;
            struct stat pst;
            if (fstat(fileno(pf), &pst)) { fclose(pf); break; }
            uint8_t *pb = arena_take((size_t)pst.st_size + 2);
            if (getenv("FAST_DEBUG")) fprintf(stderr, "PB %p size=%ld used=%zu cap=%zu\n", (void*)pb, (long)pst.st_size, arena_used, arena_cap);
            if (!pb) { fclose(pf); break; }
            size_t pn = fread(pb, 1, (size_t)pst.st_size, pf);
            fclose(pf);
            uint8_t *fin = arena_take(n + pn + 2);
            if (fin) {
                memcpy(fin, src, n);
                fin[n] = '\n';
                memcpy(fin + n + 1, pb, pn);
                n = n + 1 + pn;
                fin[n] = 0;
                src = fin;
                if (getenv("FAST_DEBUG")) fprintf(stderr, "PRELUDE %s +%zu bytes\n", cands[c], pn);
            }
            break;
        }
        g_src = src; g_srclen = n;
    }
    if (getenv("FAST_DUMP")) { FILE *df = fopen(getenv("FAST_DUMP"), "wb"); if (df) { fwrite(src, 1, n, df); fclose(df); } }

    if (getenv("FAST_TRACE")) { trace_mode = atoi(getenv("FAST_TRACE")); if (!trace_mode) trace_mode = 1; nl_build(); }
    codecap = (size_t)g_srclen * 48 + (4u << 20);
    datacap = (size_t)g_srclen * 8 + (1u << 20);
    code = arena_take(codecap); data = arena_take(datacap);
    if (!code || !data) return 2;

    struct timespec t0, t1;
    if (bench) clock_gettime(CLOCK_MONOTONIC, &t0);
    long reps = bench ? bench_n : 1;
    size_t out_total = 0;
    size_t amark = arena_used;      /* per-iteration allocations are recycled */
    for (long it = 0; it < reps; it++) {
        if (it) arena_used = amark;
        nsym = 0; nfn = 0; npend = 0; ndpend = 0; clen = 0; dlen = 0; nloc = 0; ndrel = 0; ncpend = 0;
        if (tokenize(src, n)) {
            if (getenv("FAST_DEBUG")) fprintf(stderr, "TOKENIZE FAILED (%zu bytes)\n", n);
            return 3;
        }
        if (getenv("FAST_TDUMP")) {
            int l0 = atoi(getenv("FAST_TL0") ? getenv("FAST_TL0") : "1");
            int l1 = atoi(getenv("FAST_TL1") ? getenv("FAST_TL1") : "999999");
            const uint8_t *cur = g_src; int ln = 1;
            for (int q = 0; q < ntok; q++) {
                Tok *z = &toks[q];
                while (cur < z->p && cur < g_src + g_srclen) { if (*cur == '\n') ln++; cur++; }
                if (ln < l0) continue;
                if (ln > l1) break;
                fprintf(stderr, "L%d c%d k%d n%d [%.*s]\n", ln, z->col, z->kind, z->n,
                        (int)(z->n > 24 ? 24 : z->n), (const char *)z->p);
            }
        }
        /* pass 1: functions and globals */
        for (Tok *q = toks; q->kind != T_EOF; q++) {
            if (q->kind != T_IDENT || q->col != 0) continue;
            /* name [params] ':' */
            Tok *r = q + 1;
            while (r->kind == T_IDENT ||
                   (r->kind == T_PUNCT && r->n == 1 && r->p[0] == ',')) r++;
            if (!(r->kind == T_PUNCT && r->n == 1 && r->p[0] == ':')) continue;
            if (r[1].kind != T_NL && r[1].kind != T_EOF) {   /* global: name: value */
                long long v = 0;
                if (r[1].kind == T_STR) {            /* NAME: "text"  -> pointer to text */
                    size_t soff = add_string(&r[1], 1);
                    size_t at = dlen;
                    long long z = 0; memcpy(data + dlen, &z, 8); dlen += 8;
                    if (ndrel < 65536) { drel[ndrel].at = at; drel[ndrel].target = soff; ndrel++; }
                    if (!sym_add(q->p, q->n, 1, (long long)at)) { if (getenv("FAST_DEBUG")) fprintf(stderr, "SYM FULL (global %.*s)\n", TSTR(q)); return 3; }
                    while (q->kind != T_NL && q->kind != T_EOF) q++;
                    continue;
                }
                if (r[1].kind == T_IDENT && r[1].n == 5 && !memcmp(r[1].p, "blank", 5)) v = 0;
                else if (r[1].kind == T_NUM) v = r[1].num; else { if (getenv("FAST_DEBUG")) fprintf(stderr, "GLOBAL VAL kind=%d name=%.*s\n", r[1].kind, TSTR(q)); return 3; }
                size_t off = dlen;
                memcpy(data + dlen, &v, 8); dlen += 8;
                if (!sym_add(q->p, q->n, 1, (long long)off)) { if (getenv("FAST_DEBUG")) fprintf(stderr, "SYM FULL (global %.*s)\n", q); return 3; }
                while (q->kind != T_NL && q->kind != T_EOF) q++;
                continue;
            }
            if (nfn >= MAX_FN) { if (getenv("FAST_DEBUG")) fprintf(stderr, "MAX_FN\n"); return 3; }
            Fn *fn = &fns[nfn++];
            fn->name = q; fn->nparams = 0; fn->col = q->col;
            for (Tok *p = q + 1; p < r; p++) {
                if (p->kind == T_PUNCT && p->n == 1 && p->p[0] == ',') continue;
                if (p->kind != T_IDENT) { if (getenv("FAST_DEBUG")) fprintf(stderr, "PARAM NOT IDENT kind=%d fn=%.*s\n", p->kind, TSTR(q)); return 3; }
                if (fn->nparams >= 16) { if (getenv("FAST_DEBUG")) fprintf(stderr, "TOO MANY PARAMS fn=%.*s\n", TSTR(q)); return 3; }
                fn->params[fn->nparams++] = p;
            }
            fn->body = r + 1;
            if (!sym_add(q->p, q->n, 0, 0)) { if (getenv("FAST_DEBUG")) fprintf(stderr, "SYM FULL (fn %.*s)\n", q); return 3; }
            q = r;
        }
        /* ---- which functions produce text? (drives `print` of a variable) ---- */
        for (int i = 0; i < nfn; i++) fn_text[i] = 0;
        for (int pass = 0; pass < 4; pass++) {
            int changed = 0;
            for (int i = 0; i < nfn; i++) {
                if (fn_text[i]) continue;
                Tok *b = fns[i].body;
                Tok *e = (i + 1 < nfn) ? fns[i+1].name : toks + ntok;
                for (Tok *q = b; q < e && q->kind != T_EOF; q++) {
                    if (!(q->kind == T_IDENT && q->n == 6 && !memcmp(q->p, "return", 6))) continue;
                    Tok *v = q + 1;
                    if (v->kind == T_STR) { fn_text[i] = 1; changed = 1; break; }
                    if (v->kind == T_IDENT) {
                        for (int j = 0; j < nfn; j++)
                            if (fn_text[j] && fns[j].name->n == v->n && !memcmp(fns[j].name->p, v->p, v->n))
                                { fn_text[i] = 1; changed = 1; break; }
                        if (fn_text[i]) break;
                        if (v->n > 4 && !memcmp(v->p, "str_", 4)) { fn_text[i] = 1; changed = 1; break; }
                    }
                    break;
                }
            }
            if (!changed) break;
        }

        /* ---- automatic reachability DCE (worklist over the symbol table) ---- */
        {
            int reach[MAX_FN]; int work[MAX_FN]; int nw = 0;
            for (int i = 0; i < nfn; i++) reach[i] = 0;
            int mfi = -1;
            for (int i = 0; i < nfn; i++)
                if (fns[i].name->n == 4 && !memcmp(fns[i].name->p, "main", 4)) mfi = i;
            if (mfi < 0) {
                if (getenv("FAST_DEBUG")) fprintf(stderr, "NO MAIN: %d functions found (emitting empty program)\n", nfn);
                nfn = 0;                      /* nothing reachable: _start exits 0 */
            } else {
                reach[mfi] = 1; work[nw++] = mfi;
            }
            while (nw) {
                int fi = work[--nw];
                Tok *b = fns[fi].body;
                Tok *e = (fi + 1 < nfn) ? fns[fi+1].name : toks + ntok;
                for (Tok *q = b; q < e && q->kind != T_EOF; q++) {
                    if (q->kind != T_IDENT) continue;
                    if (!(q[1].kind == T_PUNCT && q[1].n == 1 && q[1].p[0] == '(')) continue;
                    for (int k = 0; k < nfn; k++)
                        if (!reach[k] && fns[k].name->n == q->n &&
                            !memcmp(fns[k].name->p, q->p, q->n)) {
                            reach[k] = 1;
                            if (nw < MAX_FN) work[nw++] = k;
                            break;
                        }
                }
            }
            for (int i = 0; i < nfn; i++) fns[i].nparams = fns[i].nparams;   /* keep */
            for (int i = 0; i < nfn; i++) fns[i].col = reach[i] ? 0 : -1;   /* -1 = dead */
        }

        /* emit _start placeholder then every reachable function */
        size_t pad = CODE_FOFF - 0;                      /* handled by caller */
        (void)pad;
        clen = 0;
        size_t start_at = clen;
        /* reserve _start (19 bytes) */
        clen += 24;
        for (int i = 0; i < nfn; i++) {
            if (fns[i].col < 0) continue;          /* dead function: never emitted */
            fns[i].col = 0;
            Sym *s = sym_find(fns[i].name->p, fns[i].name->n);
            s->val = (long long)clen;
            if (emit_overflow) {
                if (getenv("FAST_DEBUG")) fprintf(stderr, "EMIT OVERFLOW (code %zu/%zu data %zu/%zu)\n", clen, codecap, dlen, datacap);
                return 3;
            }
            { const char *so = getenv("FAST_SYMOFF");
              if (so && strlen(so) == fns[i].name->n &&
                  !memcmp(so, fns[i].name->p, fns[i].name->n)) {
                  size_t b0 = clen;
                  if (compile_fn(&fns[i])) return 3;
                  fprintf(stderr, "SYMOFF %s start=%zu len=%zu\n", so, b0, clen - b0);
                  continue;
              } }
            if (compile_fn(&fns[i])) {
                if (getenv("FAST_DEBUG"))
                    {
                        int idx = (int)(tp - toks);
                        {   /* line number of the failing token in the spliced stream */
                            int ln = 1;
                            if (g_src && tp->p >= g_src)
                                for (const uint8_t *z = g_src; z < tp->p && z < g_src + g_srclen; z++)
                                    if (*z == '\n') ln++;
                            fprintf(stderr, "UNSUPPORTED fn=%.*s line=%d idx=%d kind=%d col=%d bytes=",
                                    (int)fns[i].name->n, (const char *)fns[i].name->p, ln, idx, tp->kind, tp->col);
                        }
                        if (getenv("FAST_TOKS")) {
                            int lo = idx - 16; if (lo < 0) lo = 0;
                            fprintf(stderr, "\n  toks: ");
                            for (int q = lo; q <= idx; q++) {
                                Tok *z = &toks[q];
                                fprintf(stderr, "[%d k%d c%d %.*s] ", q, z->kind, z->col,
                                        (int)(z->n > 14 ? 14 : z->n), (const char *)z->p);
                            }
                            fprintf(stderr, "\n");
                        }
                        for (int b = 0; b < 16 && b < (int)tp->n + 2; b++) {
                            unsigned char c = tp->p[b];
                            if (c == '\n') fprintf(stderr, "\\n");
                            else if (c == ' ') fprintf(stderr, "_");
                            else if (c >= 32 && c < 127) fprintf(stderr, "%c", c);
                            else fprintf(stderr, "\\x%02x", c);
                        }
                        fprintf(stderr, "\n");
                        {   /* the source line the failure is on */
                            const uint8_t *q = tp->p;
                            while (q > g_src && q[-1] != '\n') q--;
                            const uint8_t *e = q;
                            while (e < g_src + g_srclen && *e != '\n') e++;
                            if (e - q > 110) e = q + 110;
                            fprintf(stderr, "  LINE[%d]: ", tp->col);
                            for (const uint8_t *z = q; z < e; z++) fputc(*z == '\t' ? ' ' : *z, stderr);
                            fprintf(stderr, "\n");
                        }
                    }
                return 3;
            }
        }
        /* _start now that main's offset is known */
        Sym *m = sym_find((const uint8_t *)"main", 4);
        size_t save = clen; clen = start_at;
        if (m) emit_start((size_t)(m - syms));
        else {                                   /* no entry point: exit(0) */
            e1(0xb8); e4(60);                    /* mov eax,60 */
            e1(0x31); e1(0xff);                  /* xor edi,edi */
            e1(0x0f); e1(0x05);                  /* syscall    */
        }
        clen = save;

        /* runtime */
        if (getenv("FAST_DEBUG")) fprintf(stderr, "COUNTS npend=%d ndpend=%d ncpend=%d ndrel=%d nfn=%d nsym=%d clen=%zu dlen=%zu\n",
                                           npend, ndpend, ncpend, ndrel, nfn, nsym, clen, dlen);
        size_t rt_base = clen;
        eb(FRT_BLOB, FRT_BLOB_SIZE);
        size_t rt_print_int = rt_base + FRT_FRT_PRINT_INT, rt_print_str = rt_base + FRT_FRT_PRINT_STR;
        size_t rt_atoi = rt_base + FRT_FRT_ATOI, rt_alloc = rt_base + FRT_FRT_ALLOC, rt_exit = rt_base + FRT_FRT_EXIT;

        /* data */
        size_t data_off = (clen + 15u) & ~15u;
        g_data_off = data_off;
        {   /* sanity: two globals must never share a data slot */
            int bad = 0;
            for (int i = 0; i < nsym && bad < 8; i++) if (syms[i].kind == 1)
                for (int j = i + 1; j < nsym; j++) if (syms[j].kind == 1 && syms[j].val == syms[i].val) {
                    fprintf(stderr, "SLOT COLLISION %.*s <-> %.*s off=%lld\n",
                            (int)syms[i].n, (const char*)syms[i].p, (int)syms[j].n, (const char*)syms[j].p, syms[i].val);
                    bad++; break;
                }
        }
        if (getenv("FAST_GSYM")) {
            const char *nm = getenv("FAST_GSYM"); size_t nl = strlen(nm);
            for (int i = 0; i < nsym; i++)
                if (syms[i].n == nl && !memcmp(syms[i].p, nm, nl))
                    fprintf(stderr, "GSYM %s kind=%d off=%lld va=%#lx dupidx=%d\n", nm,
                            syms[i].kind, syms[i].val,
                            (unsigned long)(CODE_BASE + data_off + (size_t)syms[i].val), i);
        }
        if (getenv("FAST_GADDR")) {
            unsigned long want = strtoul(getenv("FAST_GADDR"), NULL, 0);
            fprintf(stderr, "GLOBALS near %#lx (data_off=%#zx):\n", want, data_off);
            for (int i = 0; i < nsym; i++)
                if (syms[i].kind == 1) {
                    unsigned long va = (unsigned long)(CODE_BASE + data_off + (size_t)syms[i].val);
                    if (va + 64 > want && va < want + 64)
                        fprintf(stderr, "  %.*s off=%lld va=%#lx\n", (int)syms[i].n, (const char*)syms[i].p, syms[i].val, va);
                }
        }

        for (int i = 0; i < ndrel; i++) {              /* data -> data pointers */
            uint64_t va = CODE_BASE + data_off + drel[i].target;
            memcpy(data + drel[i].at, &va, 8);
        }
        /* resolve fixups: code offsets are image-relative from CODE_BASE */
        for (int i = 0; i < npend; i++) {
            size_t tgt;
            switch (pend[i].kind) {
                case P_FN:        tgt = (size_t)syms[pend[i].target].val; break;
                case P_PRINT_INT: tgt = rt_print_int; break;
                case P_PRINT_STR: tgt = rt_print_str; break;
                case P_ATOI:      tgt = rt_atoi; break;
                case P_ALLOC:     tgt = rt_alloc; break;
                case P_EXIT:      tgt = rt_exit; break;
                default: return 3;
            }
            fix_rel(pend[i].at, tgt);
        }
        for (int i = 0; i < ncpend; i++) {
            long tag = -(long)cpend[i].fn;
            size_t co;
            if (tag > 0) {
                switch (tag) {
                    case 1: co = rt_base + FRT_FRT_ALLOC; break;
                    case 2: co = rt_base + FRT_FRT_ATOI; break;
                    case 3: co = rt_base + FRT_FRT_PRINT_STR; break;
                    default: return 3;
                }
            } else co = (size_t)syms[cpend[i].fn].val;
            uint64_t va = CODE_BASE + (uint64_t)co;
            memcpy(code + cpend[i].at, &va, 8);
        }
        for (int i = 0; i < ndpend; i++) {
            uint64_t va = CODE_BASE + data_off + (uint64_t)dpend[i].data_off;
            memcpy(code + dpend[i].at, &va, 8);
        }
        out_total = data_off + dlen;
        /* every iteration re-emits from scratch; nothing is cached */
    }
    if (bench) {
        clock_gettime(CLOCK_MONOTONIC, &t1);
        double us = ((t1.tv_sec-t0.tv_sec)*1e9 + (t1.tv_nsec-t0.tv_nsec))/1e3/(double)bench_n;
        fprintf(stderr, "compile: %.2f us/iter over %ld iters\n", us, bench_n);
    }

    /* ---- build the image: header + 1 PT_LOAD (RWX) + code + data ------- */
    size_t total = CODE_FOFF + out_total;
    uint8_t *img = calloc(1, total);
    if (!img) return 2;
    uint8_t *e = img;
    e[0]=0x7f; e[1]='E'; e[2]='L'; e[3]='F'; e[4]=2; e[5]=1; e[6]=1;
    *(uint16_t*)(e+16) = 2;                  /* ET_EXEC */
    *(uint16_t*)(e+18) = 62;
    *(uint32_t*)(e+20) = 1;
    *(uint64_t*)(e+24) = CODE_BASE;
    *(uint64_t*)(e+32) = 64;
    *(uint16_t*)(e+52) = 64; *(uint16_t*)(e+54) = 56; *(uint16_t*)(e+56) = 1;
    uint8_t *p = e + 64;
    *(uint32_t*)(p+0) = 1; *(uint32_t*)(p+4) = 7;      /* LOAD RWX */
    *(uint64_t*)(p+8) = 0; *(uint64_t*)(p+16) = 0x400000;
    *(uint64_t*)(p+24) = 0x400000;
    *(uint64_t*)(p+32) = total; *(uint64_t*)(p+40) = total;
    *(uint64_t*)(p+48) = 0x1000;
    memcpy(img + CODE_FOFF, code, clen);
    memcpy(img + CODE_FOFF + g_data_off, data, dlen);

    FILE *o = fopen(argv[3], "wb");
    if (!o) return 2;
    fwrite(img, 1, total, o);
    fclose(o);
    chmod(argv[3], 0755);
    return 0;
}
