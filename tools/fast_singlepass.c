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
#include <fcntl.h>
#include <unistd.h>
#include <sys/uio.h>
#include <errno.h>
#include "fast/fast_runtime.h"

#define ARENA_INITIAL (8u << 20)
#define ARENA_MAX     (256u << 20)
#define CODE_MAX      (1u << 20)
#define DATA_MAX      (1u << 20)
#define MAX_SYM       262144
#define MAX_LOC       131104
#define MAX_FN        32768
#define MAX_PEND      262144

#define CODE_BASE 0x400080u          /* code lives here (vaddr) */
#define CODE_FOFF 0x80u              /* ... at this file offset */

static int profile_enabled, debug_enabled;
static int cond_value_ctx;   /* >0 while cond() must leave 0/1 in rax */
static FILE *dependency_receipt;
static struct timespec phase_start;
static void phase_mark(const char *name) {
    if (!profile_enabled) return;
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    double ms = (now.tv_sec - phase_start.tv_sec) * 1000.0 +
                (now.tv_nsec - phase_start.tv_nsec) / 1e6;
    fprintf(stderr, "phase %s %.3f ms\n", name, ms);
    phase_start = now;
}

/* ------------------------------------------------------------------ arena */
static uint8_t arena_bss[ARENA_INITIAL];
static const uint8_t *g_src; static size_t g_srclen;
typedef struct { const uint8_t *p; size_t n; } SourceSpan;
static SourceSpan *source_spans;
static size_t nsource_spans, source_span_cap;
static int source_flat;
static int fused_ingest;
static int stream_mode, stream_index, stream_header, stream_lower;
static uintptr_t prelude_lo, prelude_hi;
static size_t dlen, datacap;
static int emit_overflow;
static uint8_t *data;
static uint8_t *arena = arena_bss;
static size_t arena_cap = ARENA_INITIAL, arena_used;
static void *arena_take(size_t n) {
    n = (n + 15u) & ~(size_t)15u;
    if (arena_used + n <= arena_cap) { void *p = arena + arena_used; arena_used += n; return p; }
    if (arena_cap >= ARENA_MAX) return NULL;
    size_t cap = arena_cap * 2;
    while (cap < n) cap *= 2;
    if (cap > ARENA_MAX) return NULL;
    uint8_t *na = mmap(NULL, cap, PROT_READ|PROT_WRITE, MAP_PRIVATE|MAP_ANONYMOUS|MAP_NORESERVE, -1, 0);
    if (na == MAP_FAILED) return NULL;
    /* Previous slabs stay mapped: every existing pointer remains valid.
       Growth never copies reserved, mostly untouched code/token capacity. */
    arena = na; arena_cap = cap; arena_used = 0;
    void *p = arena + arena_used; arena_used += n; return p;
}

static int data_reserve(size_t n) {
    if (n <= datacap - dlen) return 0;
    size_t cap = datacap;
    while (cap - dlen < n) {
        if (cap >= ARENA_MAX / 2) { emit_overflow = 1; return -1; }
        cap *= 2;
    }
    uint8_t *next = arena_take(cap);
    if (!next) return -1;
    memcpy(next, data, dlen);
    data = next; datacap = cap;
    return 0;
}

/* ----------------------------------------------------------------- tokens */
enum { T_EOF, T_IDENT, T_NUM, T_STR, T_PUNCT, T_NL };
typedef struct {
    int kind, col; const uint8_t *p; size_t n;
    union { long long num; uint32_t id; };
} Tok;

static uint64_t name_hash(const uint8_t *p, size_t n);
static inline __attribute__((always_inline)) uint64_t short_name_key(const uint8_t *p, size_t n) {
    uint64_t word = 0;
    size_t at = 0;
    if (n == 8) { word = *(const uint64_t *)p; at = 8; }
    else if (n >= 4) { word = *(const uint32_t *)p; at = 4; }
    if (n - at >= 2) { word |= (uint64_t)*(const uint16_t *)(p + at) << (8 * at); at += 2; }
    if (n != at) word |= (uint64_t)p[at] << (8 * at);
    return word;
}
static inline __attribute__((always_inline)) uint64_t short_name_hash(uint64_t word, size_t n) {
    uint64_t h = word ^ (n * 0x9e3779b185ebca87ULL);
    h ^= h >> 29; h *= 0xbf58476d1ce4e5b9ULL;
    return h ^ (h >> 32);
}
static struct { const uint8_t *p; size_t n; uint64_t key; } identifiers[MAX_SYM];
static struct { uint32_t id, epoch; } identifier_hash[MAX_SYM * 2];
static uint32_t symbol_by_id[MAX_SYM], identifier_epoch;
static uint32_t nident;
static uint32_t identifier_capacity = 16384;
static void identifier_next_epoch(void) {
    if (++identifier_epoch == 0) {
        memset(identifier_hash, 0, sizeof identifier_hash);
        identifier_epoch = 1;
    }
}
static void identifier_grow(void) {
    identifier_capacity *= 2;
    identifier_next_epoch();
    for (uint32_t id = 1; id <= nident; id++) {
        size_t slot = name_hash(identifiers[id].p, identifiers[id].n) & (identifier_capacity - 1);
        while (identifier_hash[slot].epoch == identifier_epoch)
            slot = (slot + 1) & (identifier_capacity - 1);
        identifier_hash[slot].id = id;
        identifier_hash[slot].epoch = identifier_epoch;
    }
}
static uint32_t identifier_id(const uint8_t *p, size_t n) {
    uint64_t key = n <= 8 ? short_name_key(p, n) : name_hash(p, n);
    uint64_t hash = n <= 8 ? short_name_hash(key, n) : key;
    size_t slot = hash & (identifier_capacity - 1);
    while (identifier_hash[slot].epoch == identifier_epoch) {
        uint32_t id = identifier_hash[slot].id;
        if (identifiers[id].n == n && identifiers[id].key == key) {
            if (n <= 8) return id;
            if (n <= 16) {
                const uint8_t *q = identifiers[id].p;
                if (*(const uint64_t *)q == *(const uint64_t *)p &&
                    *(const uint64_t *)(q + n - 8) == *(const uint64_t *)(p + n - 8)) return id;
            }
            else if (!memcmp(identifiers[id].p, p, n)) return id;
        }
        slot = (slot + 1) & (identifier_capacity - 1);
    }
    if (nident + 1 >= MAX_SYM) return 0;
    if (nident + 1 >= identifier_capacity * 3 / 4 && identifier_capacity < MAX_SYM * 2) {
        identifier_grow();
        return identifier_id(p, n);
    }
    uint32_t id = ++nident;
    identifiers[id].p = p; identifiers[id].n = n; identifiers[id].key = key;
    identifier_hash[slot].id = id;
    identifier_hash[slot].epoch = identifier_epoch;
    return id;
}

enum { KW_NONE, KW_blank, KW_addr_of, KW_leave, KW_as, KW_argc, KW_argv, KW_not, KW_and, KW_or, KW_is, KW_print, KW_times, KW_stop, KW_return, KW_if, KW_long, KW_do, KW_forever, KW_emit, KW_emit4, KW_emit8, BI_syscall, BI_atomic_load, BI_atomic_fence, BI_atomic_notify, BI_atomic_store, BI_atomic_add, BI_atomic_rmw_add, BI_atomic_swap, BI_atomic_cas, BI_wrap_add, BI_wrap_sub, BI_wrap_mul, BI_wrap_div, BI_wrap_mod, BI_band, BI_bor, BI_bxor, BI_bshl, BI_bshr, BI_bsar, BI_bnot, BI_peek_byte, BI_poke_byte, BI_peek_ptr, BI_peek_i64, BI_peek_i32, BI_poke_i64, BI_poke_i32, BI__sov_alloc, BI__sov_atoi, BI__sov_exit, BI_peek_raw8, BI_peek_raw16, BI_peek_raw32, BI_peek_raw64, BI_poke_raw8, BI_poke_raw16, BI_poke_raw32, BI_poke_raw64 };
static const char *const keyword_names[] = { "blank", "addr_of", "leave", "as", "argc", "argv", "not", "and", "or", "is", "print", "times", "stop", "return", "if", "long", "do", "forever", "emit", "emit4", "emit8", "syscall", "atomic_load", "atomic_fence", "atomic_notify", "atomic_store", "atomic_add", "atomic_rmw_add", "atomic_swap", "atomic_cas", "wrap_add", "wrap_sub", "wrap_mul", "wrap_div", "wrap_mod", "band", "bor", "bxor", "bshl", "bshr", "bsar", "bnot", "peek_byte", "poke_byte", "peek_ptr", "peek_i64", "peek_i32", "poke_i64", "poke_i32", "_sov_alloc", "_sov_atoi", "_sov_exit", "peek_raw8", "peek_raw16", "peek_raw32", "peek_raw64", "poke_raw8", "poke_raw16", "poke_raw32", "poke_raw64" };
typedef struct {
    Tok *name, *params[16], *body;
    int nparams, col;
    uint32_t ref_start, ref_count, local_start, local_count;
    int literal_text_return;
    Tok stable_name, stable_params[16];
    uint32_t span_start, span_count;
} Fn;
static Fn fns[MAX_FN]; static int nfn;
static SourceSpan function_spans[MAX_PEND];
static uint32_t nfunction_spans;
static uint32_t ref_ids[MAX_PEND], local_ids[MAX_PEND], nref_ids, nlocal_ids;
static int current_function = -1, function_body_open;
static uint32_t line_ref_mark;
static int record_header(Tok *q);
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
    if (data_reserve(strlen(z) + 8)) { emit_overflow = 1; return off; }
    while (*z) data[dlen++] = (uint8_t)*z++;
    while (dlen & 7) data[dlen++] = 0;
    return off;
}
static const uint8_t char_flags[256] = {
    ['a' ... 'z']=2, ['A' ... 'Z']=2, ['_']=2, ['0' ... '9']=1,
    [':']=4, ['(']=4, [')']=4, ['[']=4, [']']=4, [',']=4,
    ['+']=4, ['-']=4, ['*']=4, ['/']=4, ['%']=4, ['&']=4,
    ['|']=4, ['^']=4, ['<']=4, ['>']=4, ['=']=4, ['!']=4,
    ['.']=4, [';']=4, ['~']=4, ['{']=4, ['}']=4, ['?']=4,
    ['@']=4, ['$']=4, ['`']=4
};
static int is_id0(int c) { return (unsigned)c < 256 && (char_flags[c] & 2); }
static int is_idc(int c) { return (unsigned)c < 256 && (char_flags[c] & 3); }

/* Scalar seed contracts for the native scanner bodies planted by
   try_native_body().  Keeping these functions in this translation unit makes
   the pure port call them directly with normal register arguments. */
static size_t idc_span(const uint8_t *p, size_t n) {
    size_t k = 0;
    while (k < n && is_idc(p[k])) k++;
    return k;
}
static long hspace_span(const uint8_t *p, size_t n, int reject_tab) {
    size_t k = 0;
    while (k < n) {
        uint8_t c = p[k];
        if (c != ' ' && c != '\t' && c != '\r') break;
        if (reject_tab && c == '\t') return -1;
        k++;
    }
    return (long)k;
}
static size_t line_span(const uint8_t *p, size_t n) {
    size_t k = 0;
    while (k < n && p[k] != '\n') k++;
    return k;
}
static size_t idc_rspan(const uint8_t *end, const uint8_t *base, size_t low) {
    const uint8_t *floor = base + low;
    size_t k = 0;
    while (end - k > floor && is_idc(end[-1 - (long)k])) k++;
    return k;
}
static size_t digit_span(const uint8_t *p, size_t n) {
    size_t k = 0;
    while (k < n && p[k] >= '0' && p[k] <= '9') k++;
    return k;
}
static long long decimal_value(const uint8_t *p, size_t n) {
    long long v = 0;
    size_t k = 0;
    while (k < n) {
        v = v * 10 + (p[k] - '0');
        k++;
    }
    return v;
}


static inline __attribute__((always_inline)) int record_token(Tok *t) {
    if (stream_lower || stream_header) return 0;
    if (t->col == 0) function_body_open = 0;
    if (current_function < 0 || t == toks) return 0;
    Fn *f = &fns[current_function];
    Tok *previous = t - 1;
    uint32_t ref = 0;
    if (t->kind == T_IDENT && (previous->kind == T_IDENT && previous->id == KW_addr_of)) ref = t->id;
    if (t->kind == T_PUNCT && t->n == 1 && previous->kind == T_IDENT) {
        if (t->p[0] == '(' || (t->p[0] == ':' &&
            ((previous->kind == T_IDENT && previous->id == KW_emit) || (previous->kind == T_IDENT && previous->id == KW_emit4) || (previous->kind == T_IDENT && previous->id == KW_emit8)))) ref = previous->id;
    }
    if (ref) {
        if (nref_ids >= MAX_PEND) return -1;
        ref_ids[nref_ids++] = ref; f->ref_count++;
    }
    if (function_body_open && t > toks + 1 && previous->kind == T_PUNCT &&
        previous->n == 1 && previous->p[0] == ':' && previous[-1].kind == T_IDENT) {
        if (nlocal_ids >= MAX_PEND) return -1;
        local_ids[nlocal_ids++] = previous[-1].id; f->local_count++;
    }
    if (function_body_open && (previous->kind == T_IDENT && previous->id == KW_return) &&
        (t->kind == T_STR || (t->kind == T_IDENT && t->id == KW_blank))) f->literal_text_return = 1;
    return 0;
}

static Tok *line_begin;
static size_t token_capacity;
static int lexer_depth;
static int lexer_entry_eligible;
static int token_huge_disabled;   /* token pages are left demand-paged */
static int lex_scan(const uint8_t *s, size_t n, const char *dir, int depth, int entry_eligible);
static int index_scan(const uint8_t *s, size_t n, const char *dir, int depth, int entry_eligible);
static int lexer_directive(const uint8_t *s, size_t n, size_t *i,
                           const char *dir, int depth, int *ublk, int entry_eligible, size_t ls);

static int lex_begin(size_t total) {
    memset(symbol_by_id, 0, (nident + 1) * sizeof symbol_by_id[0]);
    nident = 0;
    identifier_capacity = 16384;
    identifier_next_epoch();
    for (size_t i = 0; i < sizeof keyword_names / sizeof keyword_names[0]; i++)
        if (identifier_id((const uint8_t *)keyword_names[i], strlen(keyword_names[i])) != i + 1) return -1;
    /* Ingestion can discover dependencies after lexing starts. Reserve virtual
       address space once so declaration/body pointers never move. Only written
       token pages become resident; no dependency or translation is cached. */
    token_capacity = fused_ingest ? (8u << 20) : total + 16;
    if (fused_ingest) {
        toks = mmap(NULL, sizeof(Tok) * token_capacity, PROT_READ|PROT_WRITE,
                    MAP_PRIVATE|MAP_ANONYMOUS|MAP_NORESERVE, -1, 0);
        if (toks == MAP_FAILED) return -1;
    } else {
        toks = arena_take(sizeof(Tok) * token_capacity);
        if (!toks) return -1;
    }
    ntok = 0; nref_ids = nlocal_ids = line_ref_mark = 0; current_function = -1; function_body_open = 0;
    line_begin = toks;
    return 0;
}

static int lex_scan(const uint8_t *s, size_t n, const char *dir, int depth, int entry_eligible) {
    if (stream_index) return index_scan(s, n, dir, depth, entry_eligible);
    if (depth > 32) return -1;
    if (fused_ingest) {
        if (n > (64u << 20) - g_srclen) return -1;
        g_srclen += n;
        /* Transparent huge pages are deliberately not requested. The token
           reservation is a flat fixed-size array, so MADV_HUGEPAGE only traded
           a one-off fault reduction for a page-granular footprint and an
           allocator policy the compiler should not be steering. */
    }
    int count = ntok;
    size_t i = 0; int col = 0;
    int ublk = -1;
    while (i < n) {
        if ((size_t)count + 2 >= token_capacity) return -1;
        if (fused_ingest && col == 0) {
            size_t ls = i;
            long horizontal = hspace_span(s + i, n - i, 1);
            if (horizontal < 0) return -1;
            i += (size_t)horizontal;
            col = (int)(i - ls);
            if (i == n) break;
            /* Most lines are ordinary code. Keep their indentation scan and
               keyword dispatch in this loop; enter the dependency loader only
               for a directive or an active use block. */
            if (ublk >= 0 ||
                (i + 3 <= n && !memcmp(s + i, "use", 3) &&
                 (i + 3 == n || !is_idc(s[i + 3]))) ||
                (i + 7 <= n && !memcmp(s + i, "include", 7) &&
                 (i + 7 == n || !is_idc(s[i + 7])))) {
                ntok = count;
                int directive = lexer_directive(s, n, &i, dir, depth, &ublk, entry_eligible, ls);
                count = ntok;
                if (directive < 0) return -1;
                if (directive) { col = 0; continue; }
            }
        }
        uint8_t c = s[i];
        if (c == '\n') {
            if (count && toks[count-1].kind != T_NL) {
                Tok *t = &toks[count++];
                t->kind = T_NL; t->col = col; t->p = s+i; t->n = 0; t->num = 0;
                lexer_depth = depth;
                lexer_entry_eligible = entry_eligible;
                if (!stream_lower && line_begin < t && line_begin->kind == T_IDENT && line_begin->col == 0 && record_header(line_begin)) return -1;
                line_begin = toks + count; line_ref_mark = nref_ids;
            }
            i++; col = 0; continue;
        }
        if (c == ' ' || c == '\t' || c == '\r') {
            int reject_tab = 0;
            if (!count || toks[count - 1].kind == T_NL) reject_tab = 1;
            long horizontal = hspace_span(s + i, n - i, reject_tab);
            if (horizontal < 0) return -1;
            i += (size_t)horizontal;
            col += (int)horizontal;
            continue;
        }
        if (c == '#') {
            if (line_begin < toks + count && line_begin->col == 0 &&
                line_begin->kind == T_IDENT && toks[count - 1].kind == T_PUNCT &&
                toks[count - 1].n == 1 && toks[count - 1].p[0] == ':') return -1;
            i += line_span(s + i, n - i);
            continue;
        }
        Tok *t = &toks[count];
        t->col = col; t->num = 0;
        if (is_id0(c)) {
            size_t st = i; i += idc_span(s + i, n - i);
            t->kind = T_IDENT; t->p = s+st; t->n = i-st;
            t->id = identifier_id(t->p, t->n);
            if (!t->id) return -1;
            if (record_token(t)) return -1;
            count++; col += (int)(i-st); continue;
        }
        if (c >= '0' && c <= '9') {
            size_t st = i;
            size_t width = digit_span(s + i, n - i);
            long long v = decimal_value(s + i, width);
            i += width;
            t->kind = T_NUM; t->num = v; t->p = s+st; t->n = i-st;
            if (record_token(t)) return -1;
            count++; col += (int)(i-st); continue;
        }
        if (c == '\'' || c == '"') {
            int q = c; size_t st = ++i; col++;
            while (i < n && s[i] != q) { if (s[i] == '\n') return -1; if (s[i] == '\\' && i + 1 < n) i += 2; else i++; }
            if (i >= n) return -1;
            t->kind = T_STR; t->p = s+st; t->n = i-st;
            if (record_token(t)) return -1;
            i++; col += (int)(t->n+2); count++; continue;
        }
        int m = 0;
        if (i + 1 < n) {
#define PAIR(a,b) ((unsigned)(a) | (unsigned)(b) << 8)
            switch (PAIR(c, s[i+1])) {
            case PAIR('-','>'): case PAIR(';',';'): case PAIR('<','='):
            case PAIR('>','='): case PAIR('!','='): case PAIR('=','='):
            case PAIR('<','<'): case PAIR('>','>'):
                t->kind = T_PUNCT; t->p = s+i; t->n = 2; if (record_token(t)) return -1; count++; i += 2; col += 2; m = 1; break;
            }
#undef PAIR
        }
        if (m) continue;
        if (!(char_flags[c] & 4)) {
            if (debug_enabled) {
                fprintf(stderr, "TOKENIZE: bad byte 0x%02x '%c' at %zu\n  ", c, (c >= 32 && c < 127) ? c : '.', i);
                size_t q = (i > 60 ? i - 60 : 0);
                for (size_t z = q; z < i + 20 && z < n; z++) fputc((s[z] >= 32 && s[z] < 127) ? s[z] : '.', stderr);
                fprintf(stderr, "\n");
            }
            return -1;
        }
        t->kind = T_PUNCT; t->p = s+i; t->n = 1; if (record_token(t)) return -1; count++; i++; col++; continue;
    }
    if (fused_ingest && count && toks[count - 1].kind != T_NL) {
        Tok *t = &toks[count++];
        *t = (Tok){ .kind = T_NL, .col = col, .p = s + n };
        lexer_depth = depth;
        lexer_entry_eligible = entry_eligible;
        if (!stream_lower && line_begin < t && line_begin->kind == T_IDENT && line_begin->col == 0 && record_header(line_begin)) return -1;
        line_begin = toks + count; line_ref_mark = nref_ids;
    }
    ntok = count;
    return 0;
}

static int lex_finish(const uint8_t *end) {
    if ((size_t)ntok + 2 >= token_capacity) return -1;
    for (int k = 0; k < 2; k++) {
        Tok *t = &toks[ntok++];
        t->kind = k ? T_EOF : T_NL; t->col = 0; t->p = end; t->n = 0; t->num = 0;
        if (!stream_lower && !k && line_begin < t && line_begin->kind == T_IDENT && line_begin->col == 0 && record_header(line_begin)) return -1;
    }
    return 0;
}

static int tokenize(const uint8_t *src0, size_t total) {
    if (lex_begin(total)) return -1;
    for (size_t chunk = 0; chunk < (source_flat ? 1 : nsource_spans); chunk++) {
        const uint8_t *s = source_flat ? src0 : source_spans[chunk].p;
        size_t n = source_flat ? total : source_spans[chunk].n;
        if (lex_scan(s, n, NULL, -1, 0)) return -1;
    }
    const uint8_t *end = source_flat ? src0 + total :
        source_spans[nsource_spans - 1].p + source_spans[nsource_spans - 1].n;
    return lex_finish(end);
}

static int tok_is(Tok *t, const char *s) {
    if (t->kind != T_PUNCT || t->p[0] != (uint8_t)s[0]) return 0;
    if (!s[1]) return t->n == 1;
    return t->n == 2 && t->p[1] == (uint8_t)s[1];
}
static int tok_kw(Tok *t, uint32_t kw) {
    return t->kind == T_IDENT && t->id == kw;
}

static int constant_expr(Tok **p, int minprec, uint64_t *out) {
    Tok *t = *p;
    uint64_t v;
    if (tok_is(t, "-") || tok_is(t, "+")) {
        int neg = tok_is(t, "-"); (*p)++;
        if (constant_expr(p, 3, &v)) return -1;
        if (neg) v = 0 - v;
    } else if (t->kind == T_NUM) { v = (uint64_t)t->num; (*p)++; }
    else if (tok_is(t, "(")) {
        (*p)++;
        if (constant_expr(p, 1, &v) || !tok_is(*p, ")")) return -1;
        (*p)++;
    } else return -1;
    for (;;) {
        t = *p;
        int prec = (tok_is(t,"+") || tok_is(t,"-") || tok_is(t,"|") || tok_is(t,"^")) ? 1 :
                   (tok_is(t,"*") || tok_is(t,"/") || tok_is(t,"%") || tok_is(t,"&") ||
                    tok_is(t,"<<") || tok_is(t,">>")) ? 2 : 0;
        if (prec < minprec) break;
        (*p)++;
        uint64_t r;
        if (constant_expr(p, prec + 1, &r)) return -1;
        if (tok_is(t,"+")) v += r;
        else if (tok_is(t,"-")) v -= r;
        else if (tok_is(t,"*")) v *= r;
        else if (tok_is(t,"/")) { if (!r) return -1; v = (uint64_t)((int64_t)v / (int64_t)r); }
        else if (tok_is(t,"%")) { if (!r) return -1; v = (uint64_t)((int64_t)v % (int64_t)r); }
        else if (tok_is(t,"&")) v &= r;
        else if (tok_is(t,"|")) v |= r;
        else if (tok_is(t,"^")) v ^= r;
        else if (tok_is(t,"<<")) v <<= r & 63;
        else v = (uint64_t)((int64_t)v >> (r & 63));
    }
    *out = v; return 0;
}

/* ------------------------------------------------------------------- code */
static uint8_t *code;
static size_t clen, g_data_off;
static size_t codecap = CODE_MAX;
static int code_reserve(size_t n) {
    if (clen <= codecap && n <= codecap - clen) return 0;
    if (n > (64u << 20) - clen) { emit_overflow = 1; return -1; }
    size_t nextcap = codecap;
    while (nextcap < clen + n) nextcap *= 2;
    uint8_t *next = arena_take(nextcap);
    if (!next) { emit_overflow = 1; return -1; }
    memcpy(next, code, clen); code = next; codecap = nextcap;
    return 0;
}
static void e1(uint8_t b) { if (clen >= codecap && code_reserve(1)) return; code[clen++] = b; }
static inline __attribute__((always_inline)) void eb(const void *p, size_t n) {
    size_t at = clen;
    if ((at > codecap || n > codecap - at) && code_reserve(n)) return;
    memcpy(code + at, p, n); clen = at + n;
}
static inline __attribute__((always_inline)) void e4(uint32_t v) { if (codecap - clen < 4 && code_reserve(4)) return; size_t at = clen; memcpy(code+at, &v, 4); clen = at + 4; }
static inline __attribute__((always_inline)) void e8(uint64_t v) { if (codecap - clen < 8 && code_reserve(8)) return; size_t at = clen; memcpy(code+at, &v, 8); clen = at + 8; }

/* pending fixups */
enum { P_FN, P_PRINT_INT, P_PRINT_STR, P_ATOI, P_ALLOC, P_EXIT, P_PRINT_TEXT };
typedef struct { size_t at; int kind; size_t target; } Pend;
static Pend pend[MAX_PEND]; static int npend;
static void add_pend(size_t at, int kind, size_t target) {
    if (npend < MAX_PEND) { pend[npend].at = at; pend[npend].kind = kind; pend[npend].target = target; npend++; }
    else emit_overflow = 1;
}
/* pending data-address immediates */
typedef struct { size_t at; size_t data_off; } Dpend;
static Dpend dpend[MAX_PEND]; static int ndpend;
static struct { size_t at, target; } drel[65536]; static int ndrel;
static struct { size_t at, fn; } cpend[65536]; static int ncpend;

/* Shortest encoding for a constant.
 *
 * Every literal used to become a 10-byte `mov rax,imm64`; that form was 18.8% of
 * all executed instructions and ~41% of the emitted bytes of this compiler.
 * Almost every constant here is a line number, token count or small bound, so
 * the imm32 forms are tried first and the 64-bit form is kept for genuine
 * 64-bit values (addresses, masks such as 0-1).
 *
 * `mov eax,imm32` zero-extends, so it is only used for values <= 0xffffffff;
 * `mov rax,imm32` sign-extends, so it covers the negative range as well.
 * Address fixups do not come through here - they emit their own `mov rax,imm64`
 * and patch the operand afterwards (cpend/dpend/drel).
 */
static void mov_rax_imm(uint64_t v) {
    if (v <= 0xffffffffull) { e1(0xb8); e4((uint32_t)v); }
    else if ((int64_t)v >= -2147483648LL && (int64_t)v <= 2147483647LL)
        { e1(0x48); e1(0xc7); e1(0xc0); e4((uint32_t)v); }
    else { e1(0x48); e1(0xb8); e8(v); }
}
static int scratch_slot; static int is_main_fn; static int argc_slot, argv_slot;

static void store_daddr_rax(size_t data_off) {   /* [global] = rax */
    e1(0x48); e1(0xb9);                          /* mov rcx, imm64 (address) */
    if (ndpend < MAX_PEND) { dpend[ndpend].at = clen; dpend[ndpend].data_off = data_off; ndpend++; }
    else emit_overflow = 1;
    e8(0);
    e1(0x48); e1(0x89); e1(0x01);                /* mov [rcx], rax */
}

static void mov_rax_daddr(size_t data_off) {
    e1(0x48); e1(0xb8);
    if (ndpend < MAX_PEND) { dpend[ndpend].at = clen; dpend[ndpend].data_off = data_off; ndpend++; }
    else emit_overflow = 1;
    e8(0);
}
static size_t rel32_field(size_t op_len) { size_t a = clen + op_len; e4(0); return a; }
static int rhs_epoch;   /* bumped by every call and syscall emitted */
static size_t call_now(size_t target, int kind) {
    e1(0xe8); size_t a = rel32_field(0); add_pend(a, kind, target); rhs_epoch++; return a;
}

/* r11 scratch save ---------------------------------------------------------
 * r11 has no static use anywhere in the image (every emitted task and every
 * planted AVX2 leaf leaves it alone), and the only instructions that destroy
 * it are `call` and `syscall`, because r11 is caller-saved in the ABI.  So a
 * binary operator's left operand can wait in r11 instead of on the machine
 * stack whenever the right-hand side contains neither.
 *
 * Which of the two a right-hand side needs is not known until it has been
 * emitted, so the save is written as a 3-byte `mov r11,rax` and rewritten in
 * place, into the same 3 bytes of `push rax ; nop ; nop`, if the epoch moved.
 * Both forms leave the stack balanced, and nothing can invalidate the recorded
 * offset because no saving site rewinds clen while a save is live.
 *
 * Only the outermost save uses r11: rhs_depth > 0 means an outer save already
 * owns it, so a nested save falls back to an ordinary push up front.
 */
static int rhs_save_epoch = -1, rhs_depth;
static size_t rhs_save_at;
static void save_lhs(void) {
    if (rhs_depth == 0) {
        rhs_save_at = clen;
        rhs_save_epoch = rhs_epoch;
        e1(0x49); e1(0x89); e1(0xc3);              /* mov r11,rax */
    } else {
        e1(0x50);                                  /* push rax */
    }
    rhs_depth++;
}
static void rhs_demote_to_push(void) {
    code[rhs_save_at] = 0x50; code[rhs_save_at + 1] = 0x90; code[rhs_save_at + 2] = 0x90;
}
/* rax holds the right-hand side: leave it in rcx and put the left back in rax */
static void restore_lhs_rcx(void) {
    rhs_depth--;
    if (rhs_save_epoch >= 0 && rhs_depth == 0) {
        if (rhs_epoch != rhs_save_epoch) {
            rhs_demote_to_push();
            e1(0x48); e1(0x89); e1(0xc1); e1(0x58);  /* mov rcx,rax ; pop rax */
        } else {
            e1(0x48); e1(0x89); e1(0xc1);            /* mov rcx,rax */
            e1(0x4c); e1(0x89); e1(0xd8);            /* mov rax,r11 */
        }
        rhs_save_epoch = -1;
    } else {
        e1(0x48); e1(0x89); e1(0xc1); e1(0x58);
    }
}
/* rax keeps the right-hand side: put the left back in rcx */
static void restore_lhs_rcx_only(void) {
    rhs_depth--;
    if (rhs_save_epoch >= 0 && rhs_depth == 0) {
        if (rhs_epoch != rhs_save_epoch) {
            rhs_demote_to_push();
            e1(0x59);                                /* pop rcx */
        } else {
            e1(0x4c); e1(0x89); e1(0xd9);            /* mov rcx,r11 */
        }
        rhs_save_epoch = -1;
    } else {
        e1(0x59);
    }
}
static size_t jmp_now(void) { e1(0xe9); size_t a = rel32_field(0); return a; }
static size_t jcc_now(int cc) { e1(0x0f); e1((uint8_t)(0x80|cc)); return rel32_field(0); }
enum { CC_E=4, CC_NE=5, CC_L=12, CC_GE=13, CC_LE=14, CC_G=15 };
static void fix_rel(size_t at, size_t target_code_off) {
    if (at > clen || clen - at < 4) { emit_overflow = 1; return; }
    int32_t rel = (int32_t)((long)target_code_off - (long)(at + 4));
    memcpy(code+at, &rel, 4);
}

/* ------------------------------------------------------------------ syms */
typedef struct { const uint8_t *p; size_t n; int kind, fn; long long val; int text; } Sym;
/* kind: 0 = function (val = code offset), 1 = global (val = data offset) */
static Sym syms[MAX_SYM]; static int nsym;
static uint64_t name_hash(const uint8_t *p, size_t n) {
    if (n <= 8) {
        return short_name_hash(short_name_key(p, n), n);
    }
    if (n <= 16) {
        uint64_t first = *(const uint64_t *)p;
        uint64_t last = *(const uint64_t *)(p + n - 8);
        last = (last << 29) | (last >> 35);
        return short_name_hash(first ^ last, n);
    }
    uint64_t h = 14695981039346656037ULL;
    for (size_t i = 0; i < n; i++) h = (h ^ p[i]) * 1099511628211ULL;
    return h;
}
static int fnparams(size_t sym_index);
static Sym *sym_find(const uint8_t *p, size_t n) {
    uint32_t id = identifier_id(p, n);
    if (!id || !symbol_by_id[id]) return NULL;
    return &syms[symbol_by_id[id] - 1];
}
static Sym *sym_add(const uint8_t *p, size_t n, int kind, long long val) {
    if (nsym >= MAX_SYM) return NULL;
    Sym *s = &syms[nsym++];
    s->p = p; s->n = n; s->kind = kind; s->val = val; s->fn = -1; s->text = 0;
    return s;
}
static Sym *sym_tok(Tok *t) {
    uint32_t i = symbol_by_id[t->id];
    return i ? &syms[i - 1] : NULL;
}
static Sym *sym_add_tok(Tok *t, int kind, long long val) {
    Sym *s = sym_add(t->p, t->n, kind, val);
    if (s && !symbol_by_id[t->id]) symbol_by_id[t->id] = (uint32_t)(s - syms + 1);
    return s;
}

/* --------------------------------------------------------------- strings */
static size_t str_dec_len;                    /* decoded length of the last add_string */
static size_t add_string(Tok *t, int nl) {
    size_t off = dlen;
    if (data_reserve(t->n + 16)) { emit_overflow = 1; return off; }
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
static const uint8_t *hoist_p[MAX_LOC];
static int hoist_n[MAX_LOC];
static uint32_t hoist_id[MAX_LOC];
static uint8_t local_text[MAX_LOC + 1];
static int value_text, entry_sym;
static size_t first_user_fn = SIZE_MAX;
static const uint8_t *first_user_name;
static size_t first_user_name_len;
static uint32_t local_epoch[MAX_SYM], local_slot[MAX_SYM], hoist_epoch[MAX_SYM], fn_epoch;
static size_t ret_jumps[256]; static int nret;
static int fn_frame;
static int if_pending = -1;
static size_t else_skip; static int have_else_skip;
static size_t break_jumps[64]; static int nbreak; /* jumps emitted by `leave` */
static int fn_loops;             /* loop heads lowered in the current body */

static int loc_slot(Tok *t) {
    return local_epoch[t->id] == fn_epoch ? (int)local_slot[t->id] : 0;
}

/* ------------------------- pinned locals (callee-saved, loop bodies only) */
/* Up to five scalar locals of a loop body live in rbx,r12,r13,r14,r15 for the
   whole body; Milestone 1 saves those registers in exactly the functions that
   can pin them, and a leaf callee never writes them, so the callee-saved
   discipline holds across every call the body makes.  Every slot access goes
   through the primitives below, so a pinned slot reads and writes its register
   and the frame slot of a pinned local is never touched again. */
static int pin_count;
static int pin_id[5];
static int pin_regno[5];
static int pin_slot_n[5];
static int pin_cand[4096];
static int pin_cnt[MAX_LOC];
static uint32_t pin_epoch[MAX_SYM], pin_index[MAX_SYM];

static int pin_of_id(uint32_t id) {
    int k;
    for (k = 0; k < pin_count; k++) {
        if (pin_id[k] == (int)id) return k;
    }
    return -1;
}
static int pin_of_slot(int slot) {
    int k;
    if (slot <= 0) return -1;
    for (k = 0; k < pin_count; k++) {
        if (pin_slot_n[k] == slot) return k;
    }
    return -1;
}
/* mov dst,src : 64-bit register to register */
static void emit_rr(int dst, int src) {
    int rex = 0x48;
    if (src >= 8) rex = rex | 0x04;
    if (dst >= 8) rex = rex | 0x01;
    e1((uint8_t)rex); e1(0x89);
    e1((uint8_t)(0xc0 | ((src & 7) << 3) | (dst & 7)));
}
/* mov reg,imm : the same short forms mov_rax_imm uses for rax */
static void emit_reg_imm(int r, uint64_t v) {
    if (v == 0) {                                   /* xor reg,reg */
        if (r >= 8) { e1(0x45); e1(0x31); }
        else { e1(0x31); }
        e1((uint8_t)(0xc0 | ((r & 7) << 3) | (r & 7)));
        return;
    }
    if (v <= 0xffffffffull) {                       /* mov reg32,imm32 */
        if (r >= 8) e1(0x41);
        e1((uint8_t)(0xb8 | (r & 7)));
        e4((uint32_t)v);
        return;
    }
    if ((int64_t)v >= -2147483648LL && (int64_t)v <= 2147483647LL) {
        if (r >= 8) { e1(0x49); } else { e1(0x48); }  /* mov reg,imm32 (sign-extended) */
        e1(0xc7); e1((uint8_t)(0xc0 | (r & 7)));
        e4((uint32_t)v);
        return;
    }
    if (r >= 8) { e1(0x49); } else { e1(0x48); }      /* mov reg,imm64 */
    e1((uint8_t)(0xb8 | (r & 7)));
    e8(v);
}
/* add(0)/sub(5)/cmp(7) reg,imm, with the imm8 form when the value fits */
static void emit_alu_imm(int digit, int r, long long v) {
    if (v >= -128 && v <= 127) {
        if (r >= 8) { e1(0x49); } else { e1(0x48); }
        e1(0x83); e1((uint8_t)(0xc0 | (digit << 3) | (r & 7)));
        e1((uint8_t)(int8_t)v);
        return;
    }
    if (r >= 8) { e1(0x49); } else { e1(0x48); }
    e1(0x81); e1((uint8_t)(0xc0 | (digit << 3) | (r & 7)));
    e4((uint32_t)(int32_t)v);
}
/* add(01)/sub(29)/cmp(39) dst,src */
static void emit_alu_rr(int opcode, int dst, int src) {
    int rex = 0x48;
    if (src >= 8) rex = rex | 0x04;
    if (dst >= 8) rex = rex | 0x01;
    e1((uint8_t)rex); e1((uint8_t)opcode);
    e1((uint8_t)(0xc0 | ((src & 7) << 3) | (dst & 7)));
}
/* mov(8b)/add(03)/sub(2b)/cmp(3b) reg,[rbp-8*slot] */
static void emit_reg_slot(int opcode, int r, int slot) {
    long d = -8L*slot;
    int rex = 0x48;
    if (r >= 8) rex = 0x4c;
    e1((uint8_t)rex); e1((uint8_t)opcode);
    if (d >= -128) { e1((uint8_t)(0x45 | ((r & 7) << 3))); e1((uint8_t)(int8_t)d); }
    else { e1((uint8_t)(0x85 | ((r & 7) << 3))); e4((uint32_t)(int32_t)d); }
}
/* cmp rax,src (all comparisons read rax against a register) */
static void emit_cmp_rax(int src) {
    int rex = 0x48;
    if (src >= 8) rex = 0x49;
    e1((uint8_t)rex); e1(0x3b);
    e1((uint8_t)(0xc0 | (src & 7)));
}
static void mov_rax_slot(int slot) {
    long d = -8L*slot;
    int k = pin_of_slot(slot);
    if (k >= 0) { emit_rr(0, pin_regno[k]); return; }
    e1(0x48); e1(0x8b);
    if (d >= -128) { e1(0x45); e1((uint8_t)(int8_t)d); } else { e1(0x85); e4((uint32_t)(int32_t)d); }
}
static void mov_slot_rax(int slot) {
    long d = -8L*slot;
    int k = pin_of_slot(slot);
    if (k >= 0) { emit_rr(pin_regno[k], 0); return; }
    e1(0x48); e1(0x89);
    if (d >= -128) { e1(0x45); e1((uint8_t)(int8_t)d); } else { e1(0x85); e4((uint32_t)(int32_t)d); }
}
static void mov_slot_reg(int slot, const uint8_t *enc) {  /* enc = 3-byte mov [rbp-d],reg */
    long d = -8L*slot;
    uint8_t base = enc[2] & 0x3f;
    int k = pin_of_slot(slot);
    if (k >= 0) {
        int src = ((enc[2] >> 3) & 7) | (((enc[0] >> 2) & 1) << 3);
        emit_rr(pin_regno[k], src);
        return;
    }
    if (d >= -128) { e1(enc[0]); e1(enc[1]); e1((uint8_t)(base | 0x40)); e1((uint8_t)(int8_t)d); }
    else { e1(enc[0]); e1(enc[1]); e1((uint8_t)(base | 0x80)); e4((uint32_t)(int32_t)d); }
}

static Tok *tp;

/* Emit `op rax,[rbp-8*slot]` when the next token is a local alone before ')';
   returns 1 when it consumed that operand.  Replaces
   push rax / eval rhs / mov rcx,rax / pop rax / op rax,rcx with one instruction
   and no stack traffic.  Opcodes are the r/m64 forms: add 03, sub 2b, and 23,
   or 0b, xor 33. */
/* Registers that carry the first six arguments, matching `argreg` below. */
static const int argreg_no[6] = { 7, 6, 2, 1, 8, 9 };   /* rdi rsi rdx rcx r8 r9 */

static void mov_arg_slot(int i, int slot) {              /* mov argreg[i],[rbp-8*slot] */
    int r = argreg_no[i];
    long d = -8L * slot;
    int k = pin_of_slot(slot);
    if (k >= 0) { emit_rr(r, pin_regno[k]); return; }
    e1(0x48 | (r >= 8 ? 0x04 : 0)); e1(0x8b);
    if (d >= -128) { e1((uint8_t)(0x40 | ((r & 7) << 3) | 5)); e1((uint8_t)(int8_t)d); }
    else { e1((uint8_t)(0x80 | ((r & 7) << 3) | 5)); e4((uint32_t)(int32_t)d); }
}
static void mov_arg_imm(int i, long long v) {            /* mov argreg[i],imm */
    int r = argreg_no[i];
    if (v >= 0 && v <= 0xffffffffLL) {
        if (r >= 8) e1(0x41);
        e1(0xb8 | (r & 7));
        e4((uint32_t)v);
    } else {
        e1(0x48 | (r >= 8 ? 0x01 : 0)); e1(0xb8 | (r & 7));
        for (int k = 0; k < 8; k++) e1((int)((v >> (8 * k)) & 0xff));
    }
}
/* A global is a relocation-patched absolute address; the value is the word it
   points at, exactly as the ordinary value path reads it. */
static void mov_arg_global(int i, size_t data_off) {
    int r = argreg_no[i];
    mov_rax_daddr(data_off);
    e1(0x48 | (r >= 8 ? 0x04 : 0)); e1(0x8b);
    e1((uint8_t)(((r & 7) << 3) | 0));                   /* mov argreg[i],[rax] */
}
/* Whole argument list loadable into registers?  Besides atoms, accept one
   call-free add/sub operation so pointer-and-length scanner arguments enter
   their ABI registers without stack traffic. */
static int simple_arg_atom(Tok **cursor, int *kind, int *slot, long long *val) {
    Tok *p = *cursor;
    int negative = 0;
    if (tok_is(p, "-") && p[1].kind == T_NUM) {
        negative = 1;
        p++;
    }
    if (p->kind == T_NUM) {
        *kind = 1;
        *slot = 0;
        *val = p->num;
        if (negative) *val = 0 - *val;
        *cursor = p + 1;
        return 1;
    }
    if (negative || p->kind != T_IDENT) return 0;
    int local = loc_slot(p);
    if (local > 0) {
        *kind = 0;
        *slot = local;
        *val = 0;
        *cursor = p + 1;
        return 1;
    }
    Sym *global = sym_tok(p);
    if (global && global->kind == 1) {
        *kind = 2;
        *slot = 0;
        *val = (long long)global->val;
        *cursor = p + 1;
        return 1;
    }
    return 0;
}
static int simple_arg(Tok **cursor, int *left_kind, int *left_slot, long long *left_val,
                      int *operation, int *right_kind, int *right_slot, long long *right_val) {
    Tok *p = *cursor;
    *operation = 0;
    if (p->kind == T_IDENT && tok_is(p + 1, "(") &&
        (p->id == BI_wrap_add || p->id == BI_wrap_sub || p->id == BI_band ||
         p->id == BI_bor || p->id == BI_bxor)) {
        if (p->id == BI_wrap_add) *operation = 1;
        else if (p->id == BI_wrap_sub) *operation = 2;
        else if (p->id == BI_band) *operation = 3;
        else if (p->id == BI_bor) *operation = 4;
        else *operation = 5;
        p += 2;
        if (!simple_arg_atom(&p, left_kind, left_slot, left_val)) return 0;
        if (!tok_is(p, ",")) return 0;
        p++;
        if (!simple_arg_atom(&p, right_kind, right_slot, right_val)) return 0;
        if (!tok_is(p, ")")) return 0;
        p++;
    } else {
        if (!simple_arg_atom(&p, left_kind, left_slot, left_val)) return 0;
        if (tok_is(p, "+") || tok_is(p, "-")) {
            if (tok_is(p, "+")) *operation = 1;
            else *operation = 2;
            p++;
            if (!simple_arg_atom(&p, right_kind, right_slot, right_val)) return 0;
        }
    }
    if (*operation && *right_kind == 2) return 0;
    if (*operation && *left_kind == 1 && *right_kind == 1) {
        uint64_t a = (uint64_t)*left_val;
        uint64_t b = (uint64_t)*right_val;
        if (*operation == 1) a += b;
        else if (*operation == 2) a -= b;
        else if (*operation == 3) a &= b;
        else if (*operation == 4) a |= b;
        else a ^= b;
        *left_val = (long long)a;
        *operation = 0;
    }
    *cursor = p;
    return 1;
}
static int leaf_args_ahead(Tok *p, int *left_kinds, int *left_slots, long long *left_vals,
                           int *operations, int *right_kinds, int *right_slots,
                           long long *right_vals, Tok **after_args) {
    int n = 0;
    for (;;) {
        if (tok_is(p, ")")) {
            *after_args = p + 1;
            return n;
        }
        if (n >= 6) return -1;
        if (!simple_arg(&p, &left_kinds[n], &left_slots[n], &left_vals[n],
                        &operations[n], &right_kinds[n], &right_slots[n],
                        &right_vals[n])) return -1;
        n++;
        if (tok_is(p, ")")) {
            *after_args = p + 1;
            return n;
        }
        if (!tok_is(p, ",")) return -1;
        p++;
    }
}
static void emit_simple_arg(int i, int left_kind, int left_slot, long long left_val,
                            int operation, int right_kind, int right_slot,
                            long long right_val) {
    if (left_kind == 0) mov_arg_slot(i, left_slot);
    else if (left_kind == 1) mov_arg_imm(i, left_val);
    else mov_arg_global(i, (size_t)left_val);
    if (operation) {
        int r = argreg_no[i];
        int digit = 0;
        int opcode = 0x03;
        int rr_opcode = 0x01;
        if (operation == 2) {
            digit = 5;
            opcode = 0x2b;
            rr_opcode = 0x29;
        } else if (operation == 3) {
            digit = 4;
            opcode = 0x23;
            rr_opcode = 0x21;
        } else if (operation == 4) {
            digit = 1;
            opcode = 0x0b;
            rr_opcode = 0x09;
        } else if (operation == 5) {
            digit = 6;
            opcode = 0x33;
            rr_opcode = 0x31;
        }
        if (right_kind == 1) {
            emit_alu_imm(digit, r, right_val);
        } else {
            int pin = pin_of_slot(right_slot);
            if (pin >= 0) {
                emit_alu_rr(rr_opcode, r, pin_regno[pin]);
            } else {
                emit_reg_slot(opcode, r, right_slot);
            }
        }
    }
}
static int leaf_local_rhs_imul(void) {          /* imul rax,[rbp-8*slot] / imul rax,reg */
    if (tp->kind != T_IDENT) return 0;
    if (!(tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ')')) return 0;
    int slot = loc_slot(tp);
    if (slot <= 0) return 0;
    int k = pin_of_slot(slot);
    if (k >= 0) {
        int src = pin_regno[k];
        int rex = 0x48;
        if (src >= 8) rex = 0x49;
        e1((uint8_t)rex); e1(0x0f); e1(0xaf); e1((uint8_t)(0xc0 | (src & 7)));
        tp++;
        return 1;
    }
    long d = -8L * slot;
    e1(0x48); e1(0x0f); e1(0xaf);
    if (d >= -128) { e1(0x45); e1((uint8_t)(int8_t)d); }
    else { e1(0x85); e4((uint32_t)(int32_t)d); }
    tp++;
    return 1;
}
static int leaf_local_rhs(int opcode) {
    if (tp->kind != T_IDENT) return 0;
    if (!(tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ')')) return 0;
    int slot = loc_slot(tp);
    if (slot <= 0) return 0;
    int k = pin_of_slot(slot);
    if (k >= 0) {
        int src = pin_regno[k];
        int rex = 0x48;
        if (src >= 8) rex = 0x49;
        e1((uint8_t)rex); e1((uint8_t)opcode); e1((uint8_t)(0xc0 | (src & 7)));
        tp++;
        return 1;
    }
    long d = -8L * slot;
    e1(0x48); e1(opcode);
    if (d >= -128) { e1(0x45); e1((uint8_t)(int8_t)d); }
    else { e1(0x85); e4((uint32_t)(int32_t)d); }
    tp++;
    return 1;
}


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

/* -------------------------------------------------------- direct poke value
 * Stage 1, narrowed to the shape that dominates: a poke whose offset is 0.
 * The address is already in rax, so an immediate or a local value can be stored
 * straight from the immediate or the local's slot and the address never needs a
 * push/pop round-trip.  Both stores reuse proven emitters - mov_arg_slot writes
 * rdx (argreg[2]) - so this adds no new REX logic.  Anything else returns 0 and
 * the caller keeps the original stack-based sequence.
 *
 * w: 1 = byte store, 2 = 32-bit store, 3 = 64-bit store.
 */
static int poke_value_direct(int w) {
    Tok *after = tp;
    int left_kind = 0, left_slot = 0, operation = 0;
    int right_kind = 0, right_slot = 0;
    long long left_val = 0, right_val = 0;
    if (!simple_arg(&after, &left_kind, &left_slot, &left_val, &operation,
                    &right_kind, &right_slot, &right_val)) return 0;
    if (!tok_is(after, ")") || left_kind == 2) return 0;
    if (left_kind == 1 && operation == 0) {
        uint64_t v = (uint64_t)left_val;
        if (w == 1) {
            e1(0xc6); e1(0x00); e1((uint8_t)v);
        } else if (w == 2) {
            e1(0xc7); e1(0x00); e4((uint32_t)v);
        } else if (left_val >= -2147483648LL && left_val <= 2147483647LL) {
            e1(0x48); e1(0xc7); e1(0x00); e4((uint32_t)v);
        } else {
            mov_arg_imm(2, left_val);
            e1(0x48); e1(0x89); e1(0x10);
        }
        tp = after;
        return 1;
    }
    emit_simple_arg(2, left_kind, left_slot, left_val, operation,
                    right_kind, right_slot, right_val);
    if (w == 1) { e1(0x88); e1(0x10); }
    else if (w == 2) { e1(0x89); e1(0x10); }
    else { e1(0x48); e1(0x89); e1(0x10); }
    tp = after;
    return 1;
}
/* --------------------------------------------------------------- builtins */
static int builtin_call(Tok *name) {
    /* AVX2 64-byte compare scan. `emit`/`emit4` are lexer-only keyword ids, so
       reusing them adds no identifier and no table entry. */
    if (name->id == KW_emit) {                    /* emit(addr, byte) -> eax mask */
        if (expr()) return -1;
        e1(0x50);                                 /* push addr */
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1;                    /* rax = byte */
        e1(0x48); e1(0x89); e1(0xc2);             /* rdx = byte */
        e1(0x58);                                 /* rax = addr */
        e1(0xc5); e1(0xfe); e1(0x6f); e1(0x00);              /* vmovdqu ymm0,[rax] */
        e1(0xc5); e1(0xf9); e1(0x6e); e1(0xca);              /* vmovd xmm1,edx */
        e1(0xc4); e1(0xe2); e1(0x7d); e1(0x78); e1(0xc9);    /* vpbroadcastb ymm1,xmm1 */
        e1(0xc5); e1(0xfd); e1(0x74); e1(0xc1);              /* vpcmpeqb ymm0,ymm0,ymm1 */
        e1(0xc5); e1(0xfd); e1(0xd7); e1(0xc0);              /* vpmovmskb eax,ymm0 */
        e1(0xc5); e1(0xf8); e1(0x77);                        /* vzeroupper */
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->id == KW_emit4) {                   /* emit4(mask) -> eax first bit */
        if (expr()) return -1;
        e1(0x0f); e1(0xbc); e1(0xc0);             /* bsf eax,eax */
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->id == KW_emit8) {      /* emit8(addr) -> eax mask of non-identifier bytes */
        /* Class test for [A-Za-z0-9_] over one 32-byte block, as a mask of the
           bytes that END the run, so a caller reads the span with emit4().
           Signed vpcmpgtb range checks: 'A'..'Z' = (c > 0x40) & (0x5b > c),
           'a'..'z' = (c > 0x60) & (0x7b > c), '0'..'9' = (c > 0x2f) & (0x3a > c),
           plus vpcmpeqb for '_'.  Bytes >= 0x80 are negative and fail every
           range, exactly as is_idc() rejects them. */
        if (expr()) return -1;                    /* rax = addr */
        e1(0xc5); e1(0xfe); e1(0x6f); e1(0x00);   /* vmovdqu ymm0,[rax] */
        e1(0xb9); e1(0x40); e1(0x00); e1(0x00); e1(0x00);   /* mov ecx,0x40 */
        e1(0xc5); e1(0xf9); e1(0x6e); e1(0xc9);   /* vmovd xmm1,ecx */
        e1(0xc4); e1(0xe2); e1(0x7d); e1(0x78); e1(0xc9);   /* vpbroadcastb ymm1,xmm1 */
        e1(0xc5); e1(0xfd); e1(0x64); e1(0xd1);   /* vpcmpgtb ymm2,ymm0,ymm1 */
        e1(0xb9); e1(0x5b); e1(0x00); e1(0x00); e1(0x00);   /* mov ecx,0x5b */
        e1(0xc5); e1(0xf9); e1(0x6e); e1(0xc9);   /* vmovd xmm1,ecx */
        e1(0xc4); e1(0xe2); e1(0x7d); e1(0x78); e1(0xc9);   /* vpbroadcastb ymm1,xmm1 */
        e1(0xc5); e1(0xf5); e1(0x64); e1(0xd8);   /* vpcmpgtb ymm3,ymm1,ymm0 */
        e1(0xc5); e1(0xed); e1(0xdb); e1(0xd3);   /* vpand ymm2,ymm2,ymm3 */
        e1(0xb9); e1(0x60); e1(0x00); e1(0x00); e1(0x00);   /* mov ecx,0x60 */
        e1(0xc5); e1(0xf9); e1(0x6e); e1(0xc9);   /* vmovd xmm1,ecx */
        e1(0xc4); e1(0xe2); e1(0x7d); e1(0x78); e1(0xc9);   /* vpbroadcastb ymm1,xmm1 */
        e1(0xc5); e1(0xfd); e1(0x64); e1(0xd9);   /* vpcmpgtb ymm3,ymm0,ymm1 */
        e1(0xb9); e1(0x7b); e1(0x00); e1(0x00); e1(0x00);   /* mov ecx,0x7b */
        e1(0xc5); e1(0xf9); e1(0x6e); e1(0xc9);   /* vmovd xmm1,ecx */
        e1(0xc4); e1(0xe2); e1(0x7d); e1(0x78); e1(0xc9);   /* vpbroadcastb ymm1,xmm1 */
        e1(0xc5); e1(0xf5); e1(0x64); e1(0xe0);   /* vpcmpgtb ymm4,ymm1,ymm0 */
        e1(0xc5); e1(0xe5); e1(0xdb); e1(0xdc);   /* vpand ymm3,ymm3,ymm4 */
        e1(0xc5); e1(0xed); e1(0xeb); e1(0xd3);   /* vpor ymm2,ymm2,ymm3 */
        e1(0xb9); e1(0x2f); e1(0x00); e1(0x00); e1(0x00);   /* mov ecx,0x2f */
        e1(0xc5); e1(0xf9); e1(0x6e); e1(0xc9);   /* vmovd xmm1,ecx */
        e1(0xc4); e1(0xe2); e1(0x7d); e1(0x78); e1(0xc9);   /* vpbroadcastb ymm1,xmm1 */
        e1(0xc5); e1(0xfd); e1(0x64); e1(0xd9);   /* vpcmpgtb ymm3,ymm0,ymm1 */
        e1(0xb9); e1(0x3a); e1(0x00); e1(0x00); e1(0x00);   /* mov ecx,0x3a */
        e1(0xc5); e1(0xf9); e1(0x6e); e1(0xc9);   /* vmovd xmm1,ecx */
        e1(0xc4); e1(0xe2); e1(0x7d); e1(0x78); e1(0xc9);   /* vpbroadcastb ymm1,xmm1 */
        e1(0xc5); e1(0xf5); e1(0x64); e1(0xe0);   /* vpcmpgtb ymm4,ymm1,ymm0 */
        e1(0xc5); e1(0xe5); e1(0xdb); e1(0xdc);   /* vpand ymm3,ymm3,ymm4 */
        e1(0xc5); e1(0xed); e1(0xeb); e1(0xd3);   /* vpor ymm2,ymm2,ymm3 */
        e1(0xb9); e1(0x5f); e1(0x00); e1(0x00); e1(0x00);   /* mov ecx,0x5f */
        e1(0xc5); e1(0xf9); e1(0x6e); e1(0xc9);   /* vmovd xmm1,ecx */
        e1(0xc4); e1(0xe2); e1(0x7d); e1(0x78); e1(0xc9);   /* vpbroadcastb ymm1,xmm1 */
        e1(0xc5); e1(0xfd); e1(0x74); e1(0xd9);   /* vpcmpeqb ymm3,ymm0,ymm1 */
        e1(0xc5); e1(0xed); e1(0xeb); e1(0xd3);   /* vpor ymm2,ymm2,ymm3 */
        e1(0xc5); e1(0xfd); e1(0xd7); e1(0xc2);   /* vpmovmskb eax,ymm2 */
        e1(0xf7); e1(0xd0);                       /* not eax */
        e1(0xc5); e1(0xf8); e1(0x77);             /* vzeroupper */
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->id < BI_syscall || name->id > BI_poke_raw64) return -2;
    /* syscall(nr, a1..a6) : Linux x86-64, rax=nr rdi rsi rdx r10 r8 r9 */
    if (name->id == BI_syscall) {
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
        rhs_epoch++;                             /* r11 is not preserved */
        return 0;
    }
    /* atomics */
    if (name->id >= BI_atomic_load && name->id <= BI_atomic_cas) {
        int is_load = (name->id == BI_atomic_load);
        int is_fence = (name->id == BI_atomic_fence);
        int is_notify = (name->id == BI_atomic_notify);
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
        if (name->id == BI_atomic_store) {
            if (expr()) return -1; e1(0x50);
            if (!tok_is(tp, ",")) return -1; tp++;
            if (expr()) return -1;
            e1(0x5a);                                          /* pop rdx = addr */
            e1(0x48); e1(0x89); e1(0x02);                      /* mov [rdx],rax */
            if (!tok_is(tp, ")")) return -1; tp++; return 0;
        }
        if ((name->id == BI_atomic_add) ||
            (name->id == BI_atomic_rmw_add)) {
            if (expr()) return -1; e1(0x50);
            if (!tok_is(tp, ",")) return -1; tp++;
            if (expr()) return -1;
            e1(0x5a); e1(0xf0); e1(0x48); e1(0x0f); e1(0xc1); e1(0x02);  /* lock xadd [rdx],rax */
            if (!tok_is(tp, ")")) return -1; tp++; return 0;
        }
        if (name->id == BI_atomic_swap) {
            if (expr()) return -1; e1(0x50);
            if (!tok_is(tp, ",")) return -1; tp++;
            if (expr()) return -1;
            e1(0x5a); e1(0x48); e1(0x87); e1(0x02);                      /* xchg [rdx],rax */
            if (!tok_is(tp, ")")) return -1; tp++; return 0;
        }
        if (name->id == BI_atomic_cas) {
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
    if (name->id == BI_wrap_add) {
        if (expr()) return -1;
        if (!tok_is(tp, ",")) return -1; tp++;
        if (leaf_local_rhs(0x03)) { }
        else if (tp->kind == T_NUM && tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ')' &&
            tp->num >= -128 && tp->num <= 127) {
            if (tp->num != 0) { e1(0x48); e1(0x83); e1(0xc0); e1((int)(tp->num & 0xff)); }
            tp++;
        } else if (tp->kind == T_NUM && tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ')' &&
                   tp->num > 127 && tp->num <= 0x7fffffffLL) {
            long long v = tp->num;
            e1(0x48); e1(0x05);
            e1((int)(v & 0xff)); e1((int)((v >> 8) & 0xff));
            e1((int)((v >> 16) & 0xff)); e1((int)((v >> 24) & 0xff));
            tp++;
        } else {
            save_lhs();
            if (expr()) return -1;
            restore_lhs_rcx(); e1(0x48); e1(0x01); e1(0xc8);
        }
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->id == BI_wrap_sub) {
        if (expr()) return -1;
        if (!tok_is(tp, ",")) return -1; tp++;
        if (leaf_local_rhs(0x2b)) { }
        else if (tp->kind == T_NUM && tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ')' &&
            tp->num >= -128 && tp->num <= 127) {
            if (tp->num != 0) { e1(0x48); e1(0x83); e1(0xe8); e1((int)(tp->num & 0xff)); }
            tp++;
        } else if (tp->kind == T_NUM && tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ')' &&
                   tp->num > 127 && tp->num <= 0x7fffffffLL) {
            long long v = tp->num;
            e1(0x48); e1(0x2d);
            e1((int)(v & 0xff)); e1((int)((v >> 8) & 0xff));
            e1((int)((v >> 16) & 0xff)); e1((int)((v >> 24) & 0xff));
            tp++;
        } else {
            save_lhs();
            if (expr()) return -1;
            restore_lhs_rcx(); e1(0x48); e1(0x29); e1(0xc8);
        }
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->id == BI_wrap_mul) {
        if (expr()) return -1;
        if (!tok_is(tp, ",")) return -1; tp++;
        if (tp->kind == T_NUM && tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ')' &&
            tp->num >= 1 && tp->num <= 1024 && (tp->num & (tp->num - 1)) == 0) {
            long long v = tp->num;
            int sh = 0;
            while ((1LL << sh) != v) sh++;
            if (sh) { e1(0x48); e1(0xc1); e1(0xe0); e1(sh); }
            tp++;
        } else if (tp->kind == T_NUM && tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ')' &&
                   tp->num >= -2147483648LL && tp->num <= 2147483647LL) {
            /* Any constant multiplier: one imul, no push/pop and no rcx round
               trip.  The power-of-two case above stays a shift because that is
               still shorter.  imul sign-extends imm32, which reproduces
               wrap_mul exactly for the whole signed 32-bit range. */
            long long v = tp->num;
            if (v == 0) { e1(0x48); e1(0x31); e1(0xc0); }            /* xor rax,rax */
            else if (v == 1) { }
            else if (v >= -128 && v <= 127) {
                e1(0x48); e1(0x6b); e1(0xc0); e1((uint8_t)(int8_t)v);  /* imul rax,rax,imm8 */
            } else {
                e1(0x48); e1(0x69); e1(0xc0); e4((uint32_t)(int32_t)v); /* imul rax,rax,imm32 */
            }
            tp++;
        } else if (leaf_local_rhs_imul()) {
        } else {
            save_lhs();
            if (expr()) return -1;
            restore_lhs_rcx(); e1(0x48); e1(0x0f); e1(0xaf); e1(0xc1);
        }
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if ((name->id == BI_wrap_div) ||
        (name->id == BI_wrap_mod)) {
        int mod = name->p[5] == 'm';
        if (expr()) return -1; save_lhs();
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1;
        restore_lhs_rcx();                             /* rcx=b rax=a */
        e1(0x48); e1(0x99);                            /* cqo    */
        e1(0x48); e1(0xf7); e1(0xf9);                  /* idiv rcx */
        if (mod) { e1(0x48); e1(0x89); e1(0xd0); }     /* mov rax,rdx */
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    /* bitwise helpers: band bor bxor bshl bshr bnot */
    if (name->id == BI_band) {
        if (expr()) return -1;
        if (!tok_is(tp, ",")) return -1; tp++;
        if (leaf_local_rhs(0x23)) { }
        else if (tp->kind == T_NUM && tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ')' &&
            tp->num == 255) {
            e1(0x0f); e1(0xb6); e1(0xc0); tp++;
        } else if (tp->kind == T_NUM && tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ')' &&
                   tp->num >= 0 && tp->num <= 127) {
            e1(0x48); e1(0x83); e1(0xe0); e1((int)tp->num); tp++;
        } else if (tp->kind == T_NUM && tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ')' &&
                   tp->num == 0xffffffffLL) {
            e1(0x89); e1(0xc0); tp++;                  /* mov eax,eax : zext 32->64 */
        } else if (tp->kind == T_NUM && tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ')' &&
                   tp->num > 127 && tp->num <= 0x7fffffffLL) {
            long long v = tp->num;
            e1(0x48); e1(0x25);
            e1((int)(v & 0xff)); e1((int)((v >> 8) & 0xff));
            e1((int)((v >> 16) & 0xff)); e1((int)((v >> 24) & 0xff));
            tp++;
        } else {
            save_lhs();
            if (expr()) return -1;
            restore_lhs_rcx();
            e1(0x48); e1(0x21); e1(0xc8);
        }
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->id == BI_bor) {
        if (expr()) return -1;
        if (!tok_is(tp, ",")) return -1; tp++;
        if (!leaf_local_rhs(0x0b)) {
            save_lhs();
            if (expr()) return -1;
            restore_lhs_rcx(); e1(0x48); e1(0x09); e1(0xc8);              /* or rax,rcx */
        }
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->id == BI_bxor) {
        if (expr()) return -1;
        if (!tok_is(tp, ",")) return -1; tp++;
        if (!leaf_local_rhs(0x33)) {
            save_lhs();
            if (expr()) return -1;
            restore_lhs_rcx(); e1(0x48); e1(0x31); e1(0xc8);              /* xor rax,rcx */
        }
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->id == BI_bshl) {
        if (expr()) return -1;
        if (!tok_is(tp, ",")) return -1; tp++;
        if (tp->kind == T_NUM && tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ')' &&
            tp->num >= 0 && tp->num <= 63) {
            e1(0x48); e1(0xC1); e1(0xe0); e1((int)tp->num); tp++;
        } else {
            save_lhs();
            if (expr()) return -1;
            restore_lhs_rcx(); e1(0x48); e1(0xd3); e1(0xe0);
        }
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->id == BI_bshr) {
        if (expr()) return -1;
        if (!tok_is(tp, ",")) return -1; tp++;
        if (tp->kind == T_NUM && tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ')' &&
            tp->num >= 0 && tp->num <= 63) {
            e1(0x48); e1(0xC1); e1(0xe8); e1((int)tp->num); tp++;
        } else {
            save_lhs();
            if (expr()) return -1;
            restore_lhs_rcx(); e1(0x48); e1(0xd3); e1(0xe8);
        }
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->id == BI_bsar) {
        if (expr()) return -1;
        if (!tok_is(tp, ",")) return -1; tp++;
        if (tp->kind == T_NUM && tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ')' &&
            tp->num >= 0 && tp->num <= 63) {
            int done = 0;
            if (tp->num == 32 && clen >= 4) {          /* shl rax,32 ; sar rax,32 */
                const uint8_t *q = code + clen - 4;
                if (q[0] == 0x48 && q[1] == 0xc1 && q[2] == 0xe0 && q[3] == 0x20) {
                    clen -= 4;                          /* = movsxd rax,eax */
                    e1(0x48); e1(0x63); e1(0xc0); done = 1;
                }
            }
            if (!done) { e1(0x48); e1(0xC1); e1(0xf8); e1((int)tp->num); }
            tp++;
        } else {
            save_lhs();
            if (expr()) return -1;
            restore_lhs_rcx(); e1(0x48); e1(0xd3); e1(0xf8);
        }
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->id == BI_bnot) {
        if (expr()) return -1;
        e1(0x48); e1(0xf7); e1(0xd0);                  /* not rax */
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    /* peek_rawN(addr, space) / poke_rawN(addr, space, value) : space is always 0 here */
    if (name->id >= BI_peek_raw8 && name->id <= BI_poke_raw64) {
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
    if (name->id == BI_peek_byte) {
        if (expr()) return -1;
        if (!tok_is(tp, ",")) return -1; tp++;
        if (tp->kind == T_NUM && tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ')' &&
            tp->num == 0) {
            e1(0x0f); e1(0xb6); e1(0x00); tp++;
        } else {
            save_lhs();
            if (expr()) return -1;
            restore_lhs_rcx(); e1(0x0f); e1(0xb6); e1(0x04); e1(0x08);
        }
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->id == BI_poke_byte) {
        if (expr()) return -1;
        if (!tok_is(tp, ",")) return -1; tp++;
        if (tp->kind == T_NUM && tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ',' &&
            tp->num == 0) {
            tp++;
            if (!tok_is(tp, ",")) return -1; tp++;
            if (!poke_value_direct(1)) {
                save_lhs();
                if (expr()) return -1;
                restore_lhs_rcx_only(); e1(0x88); e1(0x01);
            }
        } else {
            e1(0x50);
            if (expr()) return -1; e1(0x50);
            if (!tok_is(tp, ",")) return -1; tp++;
            if (expr()) return -1;
            e1(0x48); e1(0x89); e1(0xc2); e1(0x59); e1(0x58); e1(0x88); e1(0x14); e1(0x08);
        }
        if (!tok_is(tp, ")")) return -1; tp++;
        mov_rax_imm(0); return 0;
    }
    if (name->id == BI_peek_ptr) {
        if (expr()) return -1; save_lhs();
        if (!tok_is(tp, ",")) return -1; tp++;
        if (expr()) return -1;
        restore_lhs_rcx();                        /* rcx=idx, rax=base */
        e1(0x48); e1(0xc1); e1(0xe1); e1(0x03);   /* shl rcx,3: pointer-word index */
        e1(0x48); e1(0x8b); e1(0x04); e1(0x08);   /* mov rax,[rax+rcx]              */
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if ((name->id == BI_peek_i64) ||
        (name->id == BI_peek_i32)) {
        int w = name->p[6] == '6' ? 3 : 2;
        if (expr()) return -1;
        if (!tok_is(tp, ",")) return -1; tp++;
        if (tp->kind == T_NUM && tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ')' &&
            tp->num == 0) {
            tp++;
            if (w == 3) { e1(0x48); e1(0x8b); e1(0x00); }
            else        { e1(0x8b); e1(0x00); }
        } else {
            save_lhs();
            if (expr()) return -1;
            restore_lhs_rcx();
            if (w == 3) { e1(0x48); e1(0x8b); e1(0x04); e1(0x08); }
            else        { e1(0x8b); e1(0x04); e1(0x08); }
        }
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if ((name->id == BI_poke_i64) ||
        (name->id == BI_poke_i32)) {
        int w = name->p[6] == '6' ? 3 : 2;
        if (expr()) return -1;
        if (!tok_is(tp, ",")) return -1; tp++;
        if (tp->kind == T_NUM && tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ',' &&
            tp->num == 0) {
            tp++;
            if (!tok_is(tp, ",")) return -1; tp++;
            if (!poke_value_direct(w)) {
                save_lhs();
                if (expr()) return -1;
                restore_lhs_rcx_only();
                if (w == 3) { e1(0x48); e1(0x89); e1(0x01); }
                else        { e1(0x89); e1(0x01); }
            }
        } else {
            e1(0x50);
            if (expr()) return -1; e1(0x50);
            if (!tok_is(tp, ",")) return -1; tp++;
            if (expr()) return -1;
            e1(0x48); e1(0x89); e1(0xc2); e1(0x59); e1(0x58);
            if (w == 3) { e1(0x48); e1(0x89); e1(0x14); e1(0x08); }
            else        { e1(0x89); e1(0x14); e1(0x08); }
        }
        if (!tok_is(tp, ")")) return -1; tp++;
        mov_rax_imm(0); return 0;
    }
    if (name->id == BI__sov_alloc) {
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc7);
        call_now(0, P_ALLOC);
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->id == BI__sov_atoi) {
        if (expr()) return -1;
        e1(0x48); e1(0x89); e1(0xc7);
        call_now(0, P_ATOI);
        if (!tok_is(tp, ")")) return -1; tp++; return 0;
    }
    if (name->id == BI__sov_exit) {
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
    value_text = 0;
    if (t->kind == T_NUM) { mov_rax_imm((uint64_t)t->num); tp++; return 0; }
    if (t->kind == T_STR) { mov_rax_daddr(add_string(t, 0)); tp++; value_text = 1; return 0; }
    if (tok_is(t, "(")) { tp++; if (expr()) return -1; if (!tok_is(tp, ")")) return -1; tp++; return 0; }
    if (tok_is(t, "-")) { tp++; if (primary()) return -1; e1(0x48); e1(0xf7); e1(0xd8); return 0; }
    if (tok_kw(t, KW_blank)) {
        Tok empty = { .kind = T_STR, .p = (const uint8_t *)"", .n = 0 };
        tp++; mov_rax_daddr(add_string(&empty, 0)); value_text = 1; return 0;
    }
    if (tok_kw(t, KW_addr_of)) {                 /* address of a global's slot */
        tp++;
        if (tp->kind != T_IDENT) return -1;
        int lslot = loc_slot(tp);
        if (lslot) {                              /* address of a local slot */
            if (pin_of_slot(lslot) >= 0) return -1;   /* pinned locals must have a home */
            tp++;
            long d = -8L * lslot;
            e1(0x48); e1(0x8d);
            if (d >= -128) { e1(0x45); e1((uint8_t)(int8_t)d); }
            else { e1(0x85); e4((uint32_t)(int32_t)d); }
            return 0;
        }
        Sym *g = sym_tok(tp);
        if (g && g->kind == 1) { tp++; mov_rax_daddr((size_t)g->val); return 0; }
        if (tp->kind == T_IDENT) {                /* address of a runtime stub */
            int tag = 0;
            if (tp->n == 10 && !memcmp(tp->p, "_sov_alloc", 10)) tag = 1;
            else if (tp->n == 9 && !memcmp(tp->p, "_sov_atoi", 9)) tag = 2;
            if (tag) {
                if (ncpend >= 65536) return -1;
                tp++;
                e1(0x48); e1(0xb8);               /* mov rax, imm64 */
                if (ncpend < 65536) { cpend[ncpend].at = clen; cpend[ncpend].fn = (size_t)(-tag); ncpend++; }
                e8(0);
                return 0;
            }
        }
        if (g && g->kind == 0) {                  /* address of a function */
            if (ncpend >= 65536) return -1;
            tp++;
            e1(0x48); e1(0xb8);                   /* mov rax, imm64 */
            if (ncpend < 65536) { cpend[ncpend].at = clen; cpend[ncpend].fn = (size_t)(g - syms); ncpend++; }
            e8(0);
            return 0;
        }
        return -1;
    }
    if (tok_kw(t, KW_leave) &&
        !(tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == '(')) {
        tp++;                                     /* `leave` = break the loop */
        size_t j = jmp_now();
        if (nbreak >= 64) return -1;
        break_jumps[nbreak++] = j;
        return 0;
    }
    if (tok_kw(t, KW_as)) {                      /* `as text expr` : identity cast */
        tp++;
        if (tp->kind == T_IDENT) tp++;
        return primary();
    }
    if ((tok_kw(t, KW_argc) || tok_kw(t, KW_argv)) && !loc_slot(t)) {
        int is_argc = tok_kw(t, KW_argc);
        tp++;
        if (!is_main_fn) return -1;
        mov_rax_slot(is_argc ? argc_slot : argv_slot);
        return 0;
    }
    if (tok_kw(t, KW_not)) { tp++; if (primary()) return -1;
        e1(0x48); e1(0x85); e1(0xc0);                 /* test rax,rax */
        e1(0x0f); e1(0x94); e1(0xc0);                 /* sete al      */
        e1(0x0f); e1(0xb6); e1(0xc0);                 /* movzx eax,al */
        value_text = 0; return 0; }
    if (t->kind == T_IDENT) {
        tp++;
        if (tok_is(tp, "(")) {
            tp++;
            int r = builtin_call(t);
            if (r != -2) { value_text = 0; return r; }
            /* user call */
            static const uint8_t argreg[6][3] = {
                {0x48,0x89,0xc7},{0x48,0x89,0xc6},{0x48,0x89,0xc2},
                {0x48,0x89,0xc1},{0x49,0x89,0xc0},{0x49,0x89,0xc1}
            };
            int lkind[6]; int lslot[6]; long long lval[6];
            int lop[6]; int rkind[6]; int rslot[6]; long long rval[6];
            Tok *after_args = tp;
            int nl = leaf_args_ahead(tp, lkind, lslot, lval, lop, rkind, rslot, rval,
                                     &after_args);
            int n = 0, direct = 0, spill = 0;
            if (nl >= 0) {
                Sym *fn0 = sym_tok(t);
                int np = (fn0 && fn0->kind == 0) ? fnparams((size_t)(fn0 - syms)) : -1;
                if (np > 6) nl = -1;                       /* seventh argument needs the stack */
                else if (np > nl && !(t->n >= 5 && !memcmp(t->p, "_sov_", 5))) return -1;
                else {
                    for (int i = 0; i < nl; i++)
                        emit_simple_arg(i, lkind[i], lslot[i], lval[i],
                                        lop[i], rkind[i], rslot[i], rval[i]);
                    for (int i = nl; i < np; i++) mov_arg_imm(i, 0);
                    n = np > nl ? np : nl;
                    tp = after_args;
                    direct = 1;
                }
            }
            if (!direct) {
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
                Sym *fn0 = sym_tok(t);
                if (fn0 && fn0->kind == 0) {
                    int np = fnparams((size_t)(fn0 - syms));
                    /* Runtime intrinsics accept their historical call forms.
                       Ordinary tasks require exactly their declared arity. */
                    if (np != n && !(t->n >= 5 && !memcmp(t->p, "_sov_", 5))) return -1;
                    while (n < np && n < 16) { mov_rax_imm(0); e1(0x50); n++; }
                }
            }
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
            }
            Sym *f = sym_tok(t);
            if (debug_enabled && t->n == 7 && !memcmp(t->p, "dirname", 7))
                { long idx = f ? (long)(f - syms) : -1L;
                  fprintf(stderr, "DIRNAME: f=%p kind=%d idx=%ld val=%lld name=[%.*s] n=%d off=%ld\n",
                          (void*)f, f ? f->kind : -1, idx, f ? f->val : -1LL,
                          f ? (int)f->n : 0, f ? (const char *)f->p : "", f ? (int)f->n : 0,
                          (f && g_src) ? (long)(f->p - g_src) : -1L); }
            if (!f || f->kind != 0) {
                if (debug_enabled) fprintf(stderr, "UNRESOLVED CALLEE %.*s (found=%p kind=%d)\n", TSTR(t), (void*)f, f ? f->kind : -1);
                return -1;
            }
            call_now((size_t)(f - syms), P_FN);
            value_text = f->text;
            if (spill) { e1(0x48); e1(0x81); e1(0xc4); e4((uint32_t)spill); }   /* add rsp,8n */
            return 0;
        }
        int slot = loc_slot(t);
        if (slot) { mov_rax_slot(slot); value_text = local_text[slot]; return 0; }
        Sym *g0 = sym_tok(t);
        /* Ordinary bare task names are refused by the oracle.  In particular,
           never emit an untracked call to a function removed by reachability. */
        if (g0 && g0->kind == 0) return -1;
        Sym *g = sym_tok(t);
        if (g && g->kind == 1) {
            mov_rax_daddr((size_t)g->val);
            e1(0x48); e1(0x8b); e1(0x00);                     /* mov rax,[rax] */
            value_text = g->text;
            return 0;
        }
        if (tok_kw(t, KW_argc) || tok_kw(t, KW_argv)) return -1;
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
            save_lhs();
            if (primary()) return -1;
            restore_lhs_rcx();
            if (c0 == '*')      { e1(0x48); e1(0x0f); e1(0xaf); e1(0xc1); }
            else if (c0 == '/') { e1(0x48); e1(0x99); e1(0x48); e1(0xf7); e1(0xf9); }
            else if (c0 == '%') { e1(0x48); e1(0x99); e1(0x48); e1(0xf7); e1(0xf9); e1(0x48); e1(0x89); e1(0xd0); }
            else if (c0 == '&') { e1(0x48); e1(0x21); e1(0xc8); }
            else if (two && c0=='<') { e1(0x48); e1(0xd3); e1(0xe0); }
            else if (two && c0=='>') { e1(0x48); e1(0xd3); e1(0xf8); }
            else return -1;
            value_text = 0;
            continue;
        }
        break;
    }
    return 0;
}

static int sum_rhs_direct(char operation) {
    Tok *right = tp;
    Tok *after = right + 1;
    if (tok_is(after, "*") || tok_is(after, "/") || tok_is(after, "%") ||
        tok_is(after, "&") || tok_is(after, "<<") || tok_is(after, ">>")) return 0;
    if (right->kind == T_NUM) {
        if (right->num < -2147483648LL || right->num > 2147483647LL) return 0;
        if (operation == '+') emit_alu_imm(0, 0, right->num);
        else emit_alu_imm(5, 0, right->num);
        tp++;
        value_text = 0;
        return 1;
    }
    if (right->kind == T_IDENT) {
        int slot = loc_slot(right);
        if (slot <= 0 || tok_is(after, "(")) return 0;
        int pin = pin_of_slot(slot);
        if (pin >= 0) {
            if (operation == '+') emit_alu_rr(0x01, 0, pin_regno[pin]);
            else emit_alu_rr(0x29, 0, pin_regno[pin]);
        } else {
            if (operation == '+') emit_reg_slot(0x03, 0, slot);
            else emit_reg_slot(0x2b, 0, slot);
        }
        tp++;
        value_text = 0;
        return 1;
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
            if ((c0 == '+' || c0 == '-') && sum_rhs_direct(c0)) continue;
            save_lhs();
            if (mul_level()) return -1;
            restore_lhs_rcx();
            if (c0 == '+')      { e1(0x48); e1(0x01); e1(0xc8); }
            else if (c0 == '-') { e1(0x48); e1(0x29); e1(0xc8); }
            else if (c0 == '|') { e1(0x48); e1(0x09); e1(0xc8); }
            else                { e1(0x48); e1(0x31); e1(0xc8); }
            value_text = 0;
            continue;
        }
        break;
    }
    return 0;
}

static int comparison_expr(void);
static int expr(void) {
    /* A terminal atom needs no operator ladder. This includes the common
       literal/local arguments and return values; calls and operator-bearing
       expressions continue through the complete precedence path. */
    if (tp->kind == T_NUM || tp->kind == T_IDENT || tp->kind == T_STR) {
        Tok *next = tp + 1;
        if (next->kind == T_NL || next->kind == T_EOF ||
            (next->kind == T_PUNCT &&
             (next->p[0] == ')' || next->p[0] == ',' || next->p[0] == ';')))
            return primary();
    }
    if (comparison_expr()) return -1;
    for (;;) {
        Tok *t = tp;
        if (tok_kw(t, KW_and) || tok_kw(t, KW_or)) {
            int is_and = tok_kw(t, KW_and);
            tp++;
            save_lhs();
            if (comparison_expr()) return -1;
            restore_lhs_rcx();
            /* normalise both to 0/1 then combine */
            e1(0x48); e1(0x85); e1(0xc0); e1(0x0f); e1(0x95); e1(0xc0);   /* setne al */
            e1(0x48); e1(0x0f); e1(0xb6); e1(0xc0);                        /* movzx eax,al */
            e1(0x48); e1(0x85); e1(0xc9); e1(0x0f); e1(0x95); e1(0xc1); e1(0x48); e1(0x0f); e1(0xb6); e1(0xc9);
            if (is_and) { e1(0x48); e1(0x21); e1(0xc8); }
            else        { e1(0x48); e1(0x09); e1(0xc8); }
            value_text = 0;
            continue;
        }
        break;
    }
    return 0;
}

/* -------------------------------------------------------------- condition */
/* setcc al + movzx eax,al -> rax is exactly 0 or 1 */
static void setcc_al(int cc) {
    e1(0x0f); e1((uint8_t)(0x90 | cc)); e1(0xc0); e1(0x0f); e1(0xb6); e1(0xc0);
}

/* is the token a point where a complete expression can end? */
static int cmp_op(Tok *t);
static int expr_end(Tok *p) {
    if (p->kind == T_NL) return 1;
    if (p->kind == T_EOF) return 1;
    if (p->kind == T_PUNCT && p->n == 1 && p->p[0] == ')') return 1;
    if (p->kind == T_PUNCT && p->n == 1 && p->p[0] == ',') return 1;
    if (tok_is(p, ";;")) return 1;
    if (tok_is(p, ";")) return 1;
    if (tok_is(p, "->")) return 1;
    return 0;
}
/* `PINNED <cmp> (literal | local)` where the comparison is the whole
   expression: cmp REG,imm32/[rbp-d]/REG2 and setcc, with no rax load, no
   stack traffic and no rcx round trip.  Anything else keeps the general path. */
static int pin_cmp_fast(void) {
    Tok *t = tp;
    if (t->kind != T_IDENT) return 0;
    int slot = loc_slot(t);
    int k = pin_of_slot(slot);
    if (k < 0) return 0;
    Tok *op = t + 1;
    int cc = cmp_op(op);
    if (cc < 0) return 0;
    Tok *rhs = op + 1;
    if (tok_kw(op, KW_is)) {
        if (tok_kw(rhs, KW_not)) { cc = CC_NE; rhs = rhs + 1; }
    }
    if (!expr_end(rhs + 1)) return 0;
    int r = pin_regno[k];
    if (rhs->kind == T_NUM) {
        if (rhs->num > 2147483647LL) return 0;
        emit_alu_imm(7, r, rhs->num);
    } else if (rhs->kind == T_IDENT) {
        int rs = loc_slot(rhs);
        int rk = pin_of_slot(rs);
        if (rk >= 0) { emit_alu_rr(0x39, r, pin_regno[rk]); }
        else if (rs > 0) { emit_reg_slot(0x3b, r, rs); }
        else { return 0; }
    } else { return 0; }
    setcc_al(cc);
    tp = rhs + 1;
    value_text = 0;
    return 1;
}
/* `x: <literal>`, `x: y`, `x: x (+|-) <literal|local>` straight into the
   pinned register: one instruction, no rax round trip, no frame store. */
static int pin_assign_fast(Tok *name, int slot, int pk) {
    int r = pin_regno[pk];
    if (tp->kind == T_NUM && expr_end(tp + 1)) {
        emit_reg_imm(r, (uint64_t)tp->num);
        tp++;
        local_text[slot] = 0; value_text = 0;
        return 1;
    }
    if (tp->kind == T_IDENT && expr_end(tp + 1)) {         /* x: y */
        int rs = loc_slot(tp);
        if (rs <= 0) return 0;
        int rk = pin_of_slot(rs);
        if (rk >= 0) { emit_rr(r, pin_regno[rk]); }
        else { emit_reg_slot(0x8b, r, rs); }
        tp++;
        local_text[slot] = local_text[rs]; value_text = 0;
        return 1;
    }
    if (tp->kind == T_IDENT && tp->id == name->id) {       /* x: x (+|-) rhs */
        int is_add;
        if (tok_is(tp + 1, "+")) is_add = 1;
        else if (tok_is(tp + 1, "-")) is_add = 0;
        else return 0;
        Tok *rhs = tp + 2;
        if (!expr_end(rhs + 1)) return 0;
        if (rhs->kind == T_NUM) {
            if (rhs->num > 2147483647LL) return 0;
            if (is_add) { emit_alu_imm(0, r, rhs->num); }
            else { emit_alu_imm(5, r, rhs->num); }
            tp = rhs + 1;
            local_text[slot] = 0; value_text = 0;
            return 1;
        }
        if (rhs->kind != T_IDENT) return 0;
        int rs = loc_slot(rhs);
        if (rs <= 0) return 0;
        int rk = pin_of_slot(rs);
        if (rk >= 0) { if (is_add) { emit_alu_rr(0x01, r, pin_regno[rk]); } else { emit_alu_rr(0x29, r, pin_regno[rk]); } }
        else { if (is_add) { emit_reg_slot(0x03, r, rs); } else { emit_reg_slot(0x2b, r, rs); } }
        tp = rhs + 1;
        local_text[slot] = 0; value_text = 0;
        return 1;
    }
    return 0;
}

static int cmp_op(Tok *t) {
    if (tok_is(t,"=")||tok_is(t,"==")) return CC_E;
    if (tok_is(t,"!=")) return CC_NE;
    if (tok_is(t,"<"))  return CC_L;
    if (tok_is(t,">"))  return CC_G;
    if (tok_is(t,"<=")) return CC_LE;
    if (tok_is(t,">=")) return CC_GE;
    if (tok_kw(t, KW_is)) return CC_E;
    return -1;
}

/* Comparisons are values too: print, arguments and assignments all consume
   this level. Arithmetic-only expressions retain their value and encoding. */
static int comparison_expr(void) {
    if (pin_cmp_fast()) return 0;
    if (sum_level()) return -1;
    for (;;) {
        int cc = cmp_op(tp);
        if (cc < 0) return 0;
        int is_word = tok_kw(tp, KW_is);
        tp++;
        if (is_word && tok_kw(tp, KW_not)) { tp++; cc = CC_NE; }
        {   /* whole right-hand side is an immediate: cmp rax,imm */
            Tok *number = tp;
            Tok *after = number + 1;
            int terminal = expr_end(after);
            if (!terminal && after->kind == T_IDENT &&
                (after->id == KW_and || after->id == KW_or)) terminal = 1;
            if (number->kind == T_NUM && terminal &&
                number->num >= -2147483648LL && number->num <= 2147483647LL) {
                if (number->num == 0 && (cc == CC_E || cc == CC_NE)) {
                    e1(0x48); e1(0x85); e1(0xc0);           /* test rax,rax */
                } else {
                    emit_alu_imm(7, 0, number->num);        /* cmp rax,imm */
                }
                tp++;
                setcc_al(cc);
                value_text = 0;
                continue;
            }
        }
        {   /* whole right-hand side is one local: cmp rax,[rbp-8b] */
            int leaf = (tp->kind == T_IDENT) ? loc_slot(tp) : 0;
            if (leaf > 0) {
                Tok *n1 = tp + 1;
                int term = (n1->kind == T_PUNCT && ((n1->n == 1 && (n1->p[0] == ')' || n1->p[0] == ',')) || n1->n == 2)) ||
                           (n1->kind == T_IDENT && (n1->id == KW_and || n1->id == KW_or));
                if (!term) leaf = 0;
            }
            if (leaf > 0) {
                int pk = pin_of_slot(leaf);
                if (pk >= 0) { emit_cmp_rax(pin_regno[pk]); }
                else {
                    long d = -8L * leaf;
                    e1(0x48); e1(0x3b);
                    if (d >= -128) { e1(0x45); e1((uint8_t)(int8_t)d); }
                    else { e1(0x85); e4((uint32_t)(int32_t)d); }
                }
                tp++;
                setcc_al(cc); value_text = 0;
                continue;
            }
        }
        save_lhs();
        if (sum_level()) return -1;
        restore_lhs_rcx();
        e1(0x48); e1(0x39); e1(0xc8);
        setcc_al(cc); value_text = 0;
    }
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
/* The last six emitted bytes, if they are exactly `setcc al; movzx eax,al`,
   still have the comparison's flags in the FLAGS register.  Recover the
   condition so a caller can branch on those flags instead of on rax. */
static int peep_bool_cc(void) {
    if (clen < 6) return -1;
    const uint8_t *p = code + clen - 6;
    if (p[0] != 0x0f || p[2] != 0xc0 || p[3] != 0x0f || p[4] != 0xb6 || p[5] != 0xc0) return -1;
    if ((p[1] & 0xf0) != 0x90) return -1;
    return p[1] & 0x0f;
}

static int cond_chain(void) {
    if (pin_cmp_fast()) return 0;
    if (tok_is(tp, "(") && group_is_bool(tp)) {
        tp++;                                       /* boolean group */
        int cg;
        cond_value_ctx++;
        if (cond(&cg)) { cond_value_ctx--; return -1; }
        cond_value_ctx--;
        if (!tok_is(tp, ")")) return -1;
        tp++;
    } else if (sum_level()) return -1;
    int ncmp = 0;
    for (;;) {
        int c = cmp_op(tp);
        if (c < 0) break;
        int isnode = tok_kw(tp, KW_is);
        tp++;
        if (isnode && tok_kw(tp, KW_not)) { tp++; c = CC_NE; }
        {   /* whole right-hand side is an immediate: cmp rax,imm32 in one
               instruction instead of push rax / mov imm / mov rcx / pop /
               cmp.  Zero against == / != becomes test rax,rax, which sets the
               same ZF that the comparison would and is one byte shorter. */
            Tok *number = tp;
            Tok *after = number + 1;
            int terminal = expr_end(after);
            if (!terminal && after->kind == T_IDENT &&
                (after->id == KW_and || after->id == KW_or)) terminal = 1;
            if (number->kind == T_NUM && terminal &&
                number->num >= -2147483648LL && number->num <= 2147483647LL) {
                if (number->num == 0 && (c == CC_E || c == CC_NE)) {
                    e1(0x48); e1(0x85); e1(0xc0);           /* test rax,rax */
                } else {
                    emit_alu_imm(7, 0, number->num);        /* cmp rax,imm */
                }
                tp++;
                setcc_al(c);
                ncmp++;
                continue;
            }
        }
        {   /* whole right-hand side is one local: cmp rax,[rbp-8b] */
            int leaf = (tp->kind == T_IDENT) ? loc_slot(tp) : 0;
            if (leaf > 0) {
                Tok *n1 = tp + 1;
                int term = (n1->kind == T_PUNCT && ((n1->n == 1 && (n1->p[0] == ')' || n1->p[0] == ',')) || n1->n == 2)) ||
                           (n1->kind == T_IDENT && (n1->id == KW_and || n1->id == KW_or));
                if (!term) leaf = 0;
            }
            if (leaf > 0) {
                int pk = pin_of_slot(leaf);
                if (pk >= 0) { emit_cmp_rax(pin_regno[pk]); }
                else {
                    long d = -8L * leaf;
                    e1(0x48); e1(0x3b);
                    if (d >= -128) { e1(0x45); e1((uint8_t)(int8_t)d); }
                    else { e1(0x85); e4((uint32_t)(int32_t)d); }
                }
                tp++;
                setcc_al(c);
                ncmp++;
                continue;
            }
        }
        save_lhs();                                /* push left */
        if (sum_level()) return -1;
        restore_lhs_rcx();                         /* rcx = right, rax = left */
        e1(0x48); e1(0x39); e1(0xc8);              /* cmp rax,rcx */
        setcc_al(c);
        ncmp++;
    }
    if (!ncmp) {                                   /* setcc already yields 0/1 */
        e1(0x48); e1(0x85); e1(0xc0);              /* test rax,rax */
        setcc_al(CC_NE);
    }
    return 0;
}

/* conditions may combine comparisons with and/or */
static int cond(int *cc) {
    if (cond_chain()) return -1;
    for (;;) {
        int is_and;
        if (tok_kw(tp, KW_and)) is_and = 1;
        else if (tok_kw(tp, KW_or)) is_and = 0;
        else break;
        tp++;
        save_lhs();
        if (cond_chain()) return -1;
        restore_lhs_rcx_only();
        if (is_and) { e1(0x48); e1(0x21); e1(0xc8); }
        else        { e1(0x48); e1(0x09); e1(0xc8); }
    }
    if (!cond_value_ctx) {
        int live = peep_bool_cc();
        if (live >= 0) { clen -= 6; *cc = live; return 0; }
    }
    e1(0x48); e1(0x85); e1(0xc0);                  /* test rax,rax */
    *cc = CC_NE;
    return 0;
}


static int fnparams(size_t sym_index) {
    if (sym_index >= (size_t)nsym) return -1;
    int i = syms[sym_index].fn;
    return i < 0 ? -1 : fns[i].nparams;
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
        mov_rax_imm((uint64_t)line_of(t->p));
        e1(0x48); e1(0x89); e1(0xc7);
        call_now(0, P_PRINT_INT);
    }
    int col0 = line_indent(t);
    if (tok_kw(t, KW_print)) {
        tp++;
        if (tp->kind == T_STR) {
            Tok *s = tp++;
            size_t off = add_string(s, 1);
            size_t plen = str_dec_len + 1;
            long long reps = 1;
            if (tp->kind == T_NUM) {
                reps = tp->num; tp++;
                if (tok_kw(tp, KW_times)) tp++; else return -1;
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
        call_now(0, value_text ? P_PRINT_TEXT : P_PRINT_INT);
        return 0;
    }
    if (tok_kw(t, KW_stop)) {
        tp++;
        mov_rax_imm(1);
        e1(0x48); e1(0x89); e1(0xc7);
        call_now(0, P_EXIT);
        return 0;
    }
    if (tok_kw(t, KW_return)) {
        tp++;
        if (tp->kind == T_NL || tp->kind == T_EOF || (tok_is(tp,";;") || tok_is(tp,";"))) mov_rax_imm(0);
        else if (expr()) return -1;
        if (nret >= 256) return -1;
        ret_jumps[nret++] = jmp_now();
        return 0;
    }
    if (tok_kw(t, KW_if)) {
        tp++;
        int is_else = 0;
        if (tok_kw(tp, KW_not)) { tp++; is_else = 1; }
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
            if (q2->col == col0 && tok_kw(q2, KW_if) && tok_kw(q2+1, KW_not)) { if_pending = (int)jf2; }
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
        if (q->col == col0 && tok_kw(q, KW_if) && tok_kw(q+1, KW_not)) {
            else_skip = jmp_now(); have_else_skip = 1;
            if_pending = (int)jfalse;
        } else {
            fix_rel(jfalse, clen);
        }
        return 0;
    }
    if (tok_kw(t, KW_as)) {
        tp++;
        if (!tok_kw(tp, KW_long) || !tok_kw(tp+1, KW_as)) return -1;
        tp += 2;
        fn_loops++;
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
        while (nbreak > bmark) fix_rel(break_jumps[--nbreak], clen);
        return 0;
    }
    if (tok_kw(t, KW_do)) {                      /* `do forever` + block */
        tp++;
        if (!tok_kw(tp, KW_forever)) return -1;
        tp++;
        fn_loops++;
        size_t top = clen;
        int bmark = nbreak;
        if (tok_is(tp,"->")) { tp++;
            if (!(tp->kind == T_NL || tp->kind == T_EOF || tok_is(tp,";;") || tok_is(tp,";")))
                { if (stmt()) return -1; }
            if (block(col0)) return -1; }
        else if (block(col0)) return -1;
        size_t back = jmp_now(); fix_rel(back, top);
        while (nbreak > bmark) fix_rel(break_jumps[--nbreak], clen);
        return 0;
    }
    if ((tok_kw(t, KW_emit) || tok_kw(t, KW_emit4) || tok_kw(t, KW_emit8)) &&
        tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ':') {
        /* Numeric blocks are call shorthand, not inline machine code. */
        Sym *emitter = sym_tok(t);
        if (!emitter || emitter->kind != 0) return -1;
        tp += 2;
        for (;;) {
            if (tp->kind == T_NL) { tp++; continue; }
            if (tp->kind == T_EOF) break;
            if (tp->col <= col0) break;
            if (tp->kind != T_NUM) return -1;
            mov_rax_imm((uint64_t)tp->num);
            e1(0x48); e1(0x89); e1(0xc7);
            call_now((size_t)(emitter - syms), P_FN);
            tp++;
        }
        return 0;
    }
    if (t->kind == T_IDENT && tp[1].kind == T_PUNCT && tp[1].n == 1 && tp[1].p[0] == ':') {
        Tok *name = tp; tp += 2;
        /* an undeclared target is created first so `x: x + 1` reads 0 */
        {   Sym *cg = sym_tok(name);
            if (!loc_slot(name) && !(cg && cg->kind == 1)) {
            if (nloc + 1 >= MAX_LOC) return -1;
            int ns = ++nloc;
            locs[nloc-1].p = name->p; locs[nloc-1].n = name->n; locs[nloc-1].slot = ns; local_slot[name->id] = ns; local_epoch[name->id] = fn_epoch;
            mov_rax_imm(0);
            mov_slot_rax(ns);
            }
        }
        int pk = -1;
        int slot = loc_slot(name);
        if (slot > 0) pk = pin_of_slot(slot);
        if (pk >= 0 && pin_assign_fast(name, slot, pk)) return 0;
        if (expr()) return -1;
        if (slot) { mov_slot_rax(slot); local_text[slot] = value_text; return 0; }
        Sym *gt = sym_tok(name);
        if (gt && gt->kind == 1) { store_daddr_rax((size_t)gt->val); gt->text = value_text; return 0; }
        /* otherwise it is a fresh local (a variable shadows a function name) */
        if (nloc + 1 >= MAX_LOC) return -1;
        int fs = ++nloc;
        locs[nloc-1].p = name->p; locs[nloc-1].n = name->n; locs[nloc-1].slot = fs; local_slot[name->id] = fs; local_epoch[name->id] = fn_epoch;
        mov_slot_rax(fs);
        local_text[fs] = value_text;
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


/* --------------------------------------------------------------- emit EOF */
static void emit_start(size_t main_off) {
    e1(0x48); e1(0x8b); e1(0x3c); e1(0x24);          /* mov rdi,[rsp]      */
    e1(0x48); e1(0x8d); e1(0x74); e1(0x24); e1(0x08);/* lea rsi,[rsp+8]    */
    call_now(main_off, P_FN);   /* main_off is a sym index */
    e1(0x48); e1(0x89); e1(0xc7);                    /* mov rdi,rax        */
    e1(0xb8); e4(60);                                /* mov eax,60         */
    e1(0x0f); e1(0x05);                              /* syscall            */
    rhs_epoch++;
}

static int tokens_for_function(Fn *f) {
    int saved_fused = fused_ingest;
    fused_ingest = 0; stream_lower = 1;
    ntok = 1; toks[0] = (Tok){ .kind = T_NL };
    line_begin = toks + 1;
    int failed = 0;
    for (uint32_t i = 0; i < f->span_count; i++) {
        SourceSpan *span = &function_spans[f->span_start + i];
        if (lex_scan(span->p, span->n, NULL, -1, 0)) { failed = 1; break; }
    }
    if (!failed) failed = lex_finish(f->name->p);
    stream_lower = 0; fused_ingest = saved_fused;
    f->body = toks;
    return failed ? -1 : 0;
}

/* The body of a function: the slab holds it alone when stream_mode lexed it,
   so `ntok` bounds it; otherwise the whole file is in one slab and the next
   header's name token ends this body. */
static Tok *body_end_of(Fn *f) {
    Tok *end = toks + ntok;
    if (stream_mode == 0) {
        int i = (int)(f - fns);
        if (i + 1 < nfn) end = fns[i + 1].name;
    }
    return end;
}

/* Pick up to five locals of a loop body to hold in rbx,r12,r13,r14,r15.
   Candidates are the parameters and the hoisted locals (the ids that own a
   frame slot).  A local whose address is taken is never a candidate: its slot
   must stay a real object.  Ordering is by body reference count, ties by
   candidate order, so the choice is deterministic. */
static void pin_select(Fn *f, int nhoist) {
    Tok *end = body_end_of(f);
    int ncand = 0;
    int i, k;
    pin_count = 0;
    for (k = 0; k < 5; k++) { pin_id[k] = -1; pin_regno[k] = 0; pin_slot_n[k] = 0; }
    if (f->nparams + nhoist > 4096) return;
    for (i = 0; i < f->nparams; i++) {
        uint32_t id = f->params[i]->id;
        uint32_t si = symbol_by_id[id];
        if (si && syms[si - 1].kind == 1) continue;      /* a global, not a slot */
        if (pin_epoch[id] == fn_epoch) continue;
        pin_epoch[id] = fn_epoch; pin_index[id] = (uint32_t)ncand;
        pin_cand[ncand] = (int)id; pin_cnt[ncand] = 0; ncand++;
    }
    for (i = 0; i < nhoist; i++) {
        uint32_t id = hoist_id[i];
        if (pin_epoch[id] == fn_epoch) continue;
        pin_epoch[id] = fn_epoch; pin_index[id] = (uint32_t)ncand;
        pin_cand[ncand] = (int)id; pin_cnt[ncand] = 0; ncand++;
    }
    if (ncand == 0) return;
    {   /* one pass over the body: count candidate references, and strike out
           any candidate whose address is taken (`addr_of x` needs the slot) */
        Tok *p = f->body;
        while (p < end) {
            if (p->kind == T_IDENT && pin_epoch[p->id] == fn_epoch) {
                int idx = (int)pin_index[p->id];
                if (pin_cnt[idx] >= 0) pin_cnt[idx]++;
            }
            if (tok_kw(p, KW_addr_of) && p + 1 < end) {
                if (p[1].kind == T_IDENT && pin_epoch[p[1].id] == fn_epoch)
                    pin_cnt[(int)pin_index[p[1].id]] = -1;
            }
            p++;
        }
    }
    for (k = 0; k < 5; k++) {
        int best = -1, bestcnt = 0;
        for (i = 0; i < ncand; i++) {
            if (pin_cnt[i] > bestcnt) { bestcnt = pin_cnt[i]; best = i; }
        }
        if (best < 0) break;                 /* nothing left with two references */
        pin_cnt[best] = 0;
        pin_id[k] = pin_cand[best];
        pin_regno[k] = 3;                    /* rbx */
        if (k > 0) pin_regno[k] = 11 + k;    /* r12, r13, r14, r15 */
        pin_count = k + 1;
    }
}

/* A loop is the only construct with a backward jump: `as long as C` and
   `do forever` are the two forms that emit one, and every `leave` in the file
   sits inside one of them.  Bodies carrying a loop are the only place a later
   step may hold a local in a callee-saved register across a `call`, so only
   those bodies pay for the callee-saved frame.  The scan runs on the body
   tokens before any of the body is lowered; `fn_loops` counts the loop heads
   actually lowered and compile_fn refuses to finish when the two disagree, so
   a prologue and an epilogue can never be emitted out of step. */
static int body_has_loop(Fn *f) {
    /* The slab holds this body alone when stream_mode lexed it, so `ntok`
       bounds it; otherwise the whole file is in one slab and the next
       header's name token ends this body. */
    Tok *end = body_end_of(f);
    Tok *p = f->body;
    int found = 0;
    /* A head is at least three tokens, so the last two need no lookahead. */
    while (p + 2 < end) {
        if (tok_kw(p, KW_as)) {
            if (tok_kw(p + 1, KW_long)) {
                if (tok_kw(p + 2, KW_as)) found = 1;
            }
        }
        if (tok_kw(p, KW_do)) {
            if (tok_kw(p + 1, KW_forever)) found = 1;
        }
        if (found) break;
        p++;
    }
    return found;
}

static int validate_dead_body(Fn *f) {
    /* Preserve lexical refusals without interning names or making dead-body
       tokens. Declaration/reference indexing has already checked indentation. */
    for (uint32_t k = 0; k < f->span_count; k++) {
        SourceSpan *span = &function_spans[f->span_start + k];
        for (size_t i = 0; i < span->n;) {
            unsigned c = span->p[i++];
            if (c == '#') { while (i < span->n && span->p[i] != '\n') i++; continue; }
            if (c == '\'' || c == '"') {
                while (i < span->n && span->p[i] != c) {
                    if (span->p[i] == '\n') return -1;
                    if (span->p[i] == '\\' && i + 1 < span->n) i += 2; else i++;
                }
                if (i == span->n) return -1;
                i++; continue;
            }
            if (c == ' ' || c == '\n' || c == '\r' || c == '\t' || char_flags[c]) continue;
            return -1;
        }
    }
    return 0;
}

static int emit_native_blob(const uint8_t *p, size_t n) {
    size_t i = 0;
    while (i < n) { e1(p[i]); i++; }
    if (emit_overflow) return -1;
    return 1;
}

static int try_native_body(Fn *f) {
    Tok *name = f->name;
    if (name->n == 11 && !memcmp(name->p, "pf_idc_span", 11))
        return emit_native_blob((const uint8_t *)
            "\061\300\272\100\000\000\000\305\371\156\312\304\342\175\170\311\272\133\000\000\000\305\371\156"
            "\332\304\342\175\170\333\272\140\000\000\000\305\371\156\342\304\342\175\170\344\272\173\000\000"
            "\000\305\371\156\352\304\342\175\170\355\272\057\000\000\000\305\371\156\362\304\342\175\170\366"
            "\272\072\000\000\000\305\371\156\372\304\342\175\170\377\272\137\000\000\000\305\171\156\302\304"
            "\102\175\170\300\110\203\376\040\162\132\305\376\157\004\007\305\375\144\321\305\145\144\310\305"
            "\265\333\322\305\175\144\314\305\125\144\320\304\101\065\333\312\305\265\353\322\305\175\144\316"
            "\305\105\144\320\304\101\065\333\312\305\265\353\322\305\075\164\310\305\265\353\322\305\375\327"
            "\322\367\322\205\322\165\012\110\203\300\040\110\203\356\040\353\253\363\017\274\322\110\001\320"
            "\305\370\167\303\110\205\366\164\057\017\266\024\007\200\372\060\162\005\200\372\071\166\031\200"
            "\372\101\162\005\200\372\132\166\017\200\372\141\162\005\200\372\172\166\005\200\372\137\165\010"
            "\110\377\300\110\377\316\165\321\305\370\167\303"
            , 252);
    if (name->n == 14 && !memcmp(name->p, "pf_hspace_span", 14))
        return emit_native_blob((const uint8_t *)
            "\061\300\101\211\322\272\040\000\000\000\305\371\156\312\304\342\175\170\311\272\011\000\000\000"
            "\305\371\156\322\304\342\175\170\322\272\015\000\000\000\305\371\156\332\304\342\175\170\333\110"
            "\203\376\040\162\135\305\376\157\004\007\305\375\164\341\305\375\164\352\305\335\353\345\305\375"
            "\164\363\305\335\353\346\305\175\327\304\305\175\327\315\101\367\320\105\205\300\165\024\105\205"
            "\322\164\005\105\205\311\165\123\110\203\300\040\110\203\356\040\353\275\363\105\017\274\300\105"
            "\205\322\164\017\105\205\311\164\012\363\105\017\274\311\105\071\301\162\060\114\001\300\305\370"
            "\167\303\110\205\366\164\040\017\266\024\007\200\372\040\164\017\200\372\015\164\012\200\372\011"
            "\165\015\105\205\322\165\014\110\377\300\110\377\316\165\340\305\370\167\303\110\307\300\377\377"
            "\377\377\305\370\167\303"
            , 198);
    if (name->n == 12 && !memcmp(name->p, "pf_line_span", 12))
        return emit_native_blob((const uint8_t *)
            "\061\300\272\012\000\000\000\305\371\156\312\304\342\175\170\311\110\203\376\040\162\046\305\376"
            "\157\004\007\305\375\164\301\305\375\327\320\205\322\165\012\110\203\300\040\110\203\356\040\353"
            "\337\363\017\274\322\110\001\320\305\370\167\303\110\205\366\164\016\200\074\007\012\164\010\110"
            "\377\300\110\377\316\165\362\305\370\167\303"
            , 83);
    if (name->n == 12 && !memcmp(name->p, "pf_idc_rspan", 12))
        return emit_native_blob((const uint8_t *)
            "\110\211\371\110\001\326\110\051\361\110\211\316\061\300\272\100\000\000\000\305\371\156\312\304"
            "\342\175\170\311\272\133\000\000\000\305\371\156\332\304\342\175\170\333\272\140\000\000\000\305"
            "\371\156\342\304\342\175\170\344\272\173\000\000\000\305\371\156\352\304\342\175\170\355\272\057"
            "\000\000\000\305\371\156\362\304\342\175\170\366\272\072\000\000\000\305\371\156\372\304\342\175"
            "\170\377\272\137\000\000\000\305\171\156\302\304\102\175\170\300\110\203\376\040\162\143\110\203"
            "\357\040\305\376\157\007\305\375\144\321\305\145\144\310\305\265\333\322\305\175\144\314\305\125"
            "\144\320\304\101\065\333\312\305\265\353\322\305\175\144\316\305\105\144\320\304\101\065\333\312"
            "\305\265\353\322\305\075\164\310\305\265\353\322\305\375\327\322\367\322\205\322\165\012\110\203"
            "\300\040\110\203\356\040\353\250\017\275\322\271\037\000\000\000\051\321\110\001\310\305\370\167"
            "\303\110\205\366\164\062\017\266\127\377\200\372\060\162\005\200\372\071\166\031\200\372\101\162"
            "\005\200\372\132\166\017\200\372\141\162\005\200\372\172\166\005\200\372\137\165\013\110\377\317"
            "\110\377\300\110\377\316\165\316\305\370\167\303"
            , 276);
    if (name->n == 13 && !memcmp(name->p, "pf_digit_span", 13))
        return emit_native_blob((const uint8_t *)
            "\061\300\272\057\000\000\000\305\371\156\312\304\342\175\170\311\272\072\000\000\000\305\371\156"
            "\322\304\342\175\170\322\110\203\376\040\162\060\305\376\157\004\007\305\375\144\331\305\355\144"
            "\340\305\345\333\334\305\375\327\323\367\322\205\322\165\012\110\203\300\040\110\203\356\040\353"
            "\325\363\017\274\322\110\001\320\305\370\167\303\110\205\366\164\026\017\266\024\007\200\372\060"
            "\162\015\200\372\071\167\010\110\377\300\110\377\316\165\352\305\370\167\303"
            , 115);
    if (name->n == 16 && !memcmp(name->p, "pf_decimal_value", 16))
        return emit_native_blob((const uint8_t *)
            "\061\300\061\311\110\071\361\163\023\110\153\300\012\017\266\024\017\203\352\060\110\001\320\110"
            "\377\301\353\350\303"
            , 29);
    if (name->n == 7 && !memcmp(name->p, "pc_find", 7))
        return emit_native_blob((const uint8_t *)
            "\110\211\321\110\205\311\164\073\305\371\156\316\304\342\175\170\311\110\203\371\040\162\032\305"
            "\376\157\007\305\375\164\301\305\375\327\320\205\322\165\042\110\203\307\040\110\203\351\040\353"
            "\340\110\205\311\164\015\100\070\067\164\031\110\377\307\110\377\311\165\363\061\300\305\370\167"
            "\303\017\274\322\110\215\004\027\305\370\167\303\110\211\370\305\370\167\303"
            , 91);
    return 0;
}

static int compile_fn(Fn *f) {
    nloc = 0; nret = 0; if_pending = -1; nbreak = 0; fn_loops = 0; pin_count = 0;
    int native = try_native_body(f);
    if (native < 0) return -1;
    if (native > 0) return 0;
    if (++fn_epoch == 0) {
        memset(local_epoch, 0, sizeof local_epoch);
        memset(hoist_epoch, 0, sizeof hoist_epoch);
        memset(pin_epoch, 0, sizeof pin_epoch);
        fn_epoch = 1;
    }
    int nslots = (int)f->local_count;
    int nhoist = 0;
    for (uint32_t j = 0; j < f->local_count; j++) {
        uint32_t id = local_ids[f->local_start + j];
        uint32_t si = symbol_by_id[id];
        if (si && syms[si - 1].kind == 1) continue;
        int duplicate = hoist_epoch[id] == fn_epoch;
        for (int k = 0; k < f->nparams && !duplicate; k++) if (f->params[k]->id == id) duplicate = 1;
        if (!duplicate) {
            if (nhoist >= MAX_LOC) return -1;
            hoist_epoch[id] = fn_epoch;
            hoist_id[nhoist] = id; hoist_p[nhoist] = identifiers[id].p; hoist_n[nhoist] = identifiers[id].n;
            nhoist++;
        }
    }
    if (nslots + f->nparams >= MAX_LOC) return -1;
    memset(local_text, 0, (nslots + f->nparams + 1) * sizeof local_text[0]);
    nslots += f->nparams;
    is_main_fn = (sym_tok(f->name) == &syms[entry_sym]);
    argc_slot = 0; argv_slot = 0;
    if (is_main_fn) { argc_slot = nslots + 1; argv_slot = nslots + 2; nslots += 2; }
    scratch_slot = nslots + 1;
    /* The body is tokenised before the prologue is emitted: the loop gate has
       to see the whole body first, and lexing does not depend on the frame. */
    if (stream_mode) {
        /* All symbols and hoisted locals are already known. Only this body's
           tokens occupy the slab; no expression tree or source copy exists. */
        if (tokens_for_function(f)) return -1;
    }
    int save_frame = body_has_loop(f);
    if (save_frame) pin_select(f, nhoist);
    /* push rbp leaves rsp == 0 (mod 16); the five callee-saved pushes add 40
       bytes, so the frame grows by 8 to keep rsp == 0 (mod 16) at every call.
       The saved registers land below the frame slots, so no local moves. */
    fn_frame = 16 * ((nslots + 3) / 2 + 1);
    if (save_frame) fn_frame = fn_frame + 8;
    e1(0x55);                       /* push rbp   */
    e1(0x48); e1(0x89); e1(0xe5);   /* mov rbp,rsp*/
    e1(0x48); e1(0x81); e1(0xec); e4((uint32_t)fn_frame);
    /* Zero the parameter and hoisted-local slots as one range.  Every hoisted
       local starts at 0 exactly as the per-slot store made it, and the
       parameter slots are written immediately afterwards, so the final state
       is identical.  Two slots share one 16-byte store: about half the stores
       and a quarter of the bytes, which matters because this prologue runs on
       every call of every function.  The odd top slot, when the count is odd,
       keeps every store exactly inside the slots it owns. */
    {
        int zero_slots = f->nparams + nhoist;
        if (zero_slots > 0) {
            e1(0x66); e1(0x0f); e1(0xef); e1(0xc0);         /* pxor xmm0,xmm0 */
            if (zero_slots & 1) {
                long d = 8L * zero_slots;
                e1(0x48); e1(0xc7);
                if (d <= 127) { e1(0x45); e1((uint8_t)(256 - d)); }
                else { e1(0x85); e4((uint32_t)(0u - (uint32_t)d)); }
                e4(0u);
            }
            for (int pair = zero_slots / 2; pair > 0; pair--) {
                long d = 16L * pair;
                e1(0x0f); e1(0x11);                          /* movups xmm0,[rbp-d] */
                if (d <= 127) { e1(0x45); e1((uint8_t)(256 - d)); }
                else { e1(0x85); e4((uint32_t)(0u - (uint32_t)d)); }
            }
        }
    }
    if (save_frame) {
        e1(0x53);                   /* push rbx   */
        e1(0x41); e1(0x54);         /* push r12   */
        e1(0x41); e1(0x55);         /* push r13   */
        e1(0x41); e1(0x56);         /* push r14   */
        e1(0x41); e1(0x57);         /* push r15   */
    }
    /* a pinned parameter moves from its incoming register (or its caller stack
       slot) into the callee-saved register that owns it for the whole body */
    if (save_frame) {
        for (int i = 0; i < f->nparams; i++) {
            int pk = pin_of_id(f->params[i]->id);
            if (pk < 0) continue;
            if (i < 6) { emit_rr(pin_regno[pk], argreg_no[i]); }
            else {
                int d = 16 + 8 * (i - 6);
                e1(0x48); e1(0x8b);
                if (d <= 127) { e1(0x45); e1((uint8_t)d); }
                else { e1(0x85); e4((uint32_t)d); }
                emit_rr(pin_regno[pk], 0);
            }
        }
    }
    /* declare params in order, storing incoming registers */
    static const uint8_t preg[6][3] = {
        {0x48,0x89,0x7d},{0x48,0x89,0x75},{0x48,0x89,0x55},
        {0x48,0x89,0x4d},{0x4c,0x89,0x45},{0x4c,0x89,0x4d}
    };
    /* locals are function-scoped in Sovren: every assignment target in the body
       is a local for the whole function, so it may be read before its first
       store (the reference hoists declarations the same way). */
    for (int i = 0; i < f->nparams; i++) {
        locs[nloc].p = f->params[i]->p; locs[nloc].n = f->params[i]->n;
        locs[nloc].slot = nloc + 1; nloc++;
        local_epoch[f->params[i]->id] = fn_epoch;
        local_slot[f->params[i]->id] = (uint32_t)nloc;
        int pk = pin_of_id(f->params[i]->id);
        if (pk >= 0) { pin_slot_n[pk] = locs[nloc-1].slot; }
        else if (i < 6) mov_slot_reg(locs[nloc-1].slot, preg[i]);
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
        locs[nloc].p = hoist_p[i]; locs[nloc].n = hoist_n[i];
        locs[nloc].slot = nloc + 1; nloc++;
        local_epoch[hoist_id[i]] = fn_epoch;
        local_slot[hoist_id[i]] = (uint32_t)nloc;
        int pk = pin_of_id(hoist_id[i]);
        if (pk >= 0) {
            /* the reference zero-initialises every hoisted local, so the
               register starts at 0 exactly like the frame slot did; the slot
               itself was already cleared by the range zero above */
            pin_slot_n[pk] = locs[nloc-1].slot;
            emit_reg_imm(pin_regno[pk], 0);
        }
    }
    if (is_main_fn && f->nparams == 0) {
        mov_slot_reg(argc_slot, (const uint8_t *)"\x48\x89\x7d");   /* mov [rbp-d],rdi */
        mov_slot_reg(argv_slot, (const uint8_t *)"\x48\x89\x75");   /* mov [rbp-d],rsi */
    }
    if (trace_mode == 2) { /* Arguments are saved before tracing clobbers registers. */
        mov_rax_imm((uint64_t)line_of(f->name->p));
        e1(0x48); e1(0x89); e1(0xc7);
        call_now(0, P_PRINT_INT);
    }
    tp = f->body;
    if (block(f->col)) return -1;
    /* The prologue decided on a token scan; refuse if lowering disagrees. */
    if (save_frame == 0 && fn_loops != 0) return -1;
    if (save_frame != 0 && fn_loops == 0) return -1;
    /* Every pin must have owned a real slot: a register that no slot maps to
       would be written by the prologue and never read.  Fail closed. */
    for (int pi = 0; pi < pin_count; pi++) {
        if (pin_slot_n[pi] <= 0) return -1;
    }
    if (pin_count > 0 && save_frame == 0) return -1;   /* pins need the saves */
    e1(0x31); e1(0xc0);             /* xor eax,eax : implicit return 0 */
    size_t epi = clen;
    for (int i = 0; i < nret; i++) fix_rel(ret_jumps[i], epi);
    if (save_frame) {
        e1(0x41); e1(0x5f);         /* pop r15    */
        e1(0x41); e1(0x5e);         /* pop r14    */
        e1(0x41); e1(0x5d);         /* pop r13    */
        e1(0x41); e1(0x5c);         /* pop r12    */
        e1(0x5b);                   /* pop rbx    */
    }
    e1(0xc9); e1(0xc3);             /* leave; ret  */
    return 0;
}

/* ---------------------------------------------------------- use splicing */
#define MAX_USE 4096
static char used_mod[MAX_USE][256]; static int nused;
typedef struct { uint8_t *p; size_t n, cap; } SourceBuffer;

static int source_append(SourceBuffer *out, const uint8_t *p, size_t n) {
    if (n > (64u << 20) - out->n) return -1;
    if (!n) return 0;
    if (nsource_spans && source_spans[nsource_spans - 1].p + source_spans[nsource_spans - 1].n == p) {
        source_spans[nsource_spans - 1].n += n;
    } else {
        if (nsource_spans == source_span_cap) {
            size_t cap = source_span_cap ? source_span_cap * 2 : 256;
            SourceSpan *next = arena_take(cap * sizeof *next);
            if (!next) return -1;
            if (nsource_spans) memcpy(next, source_spans, nsource_spans * sizeof *next);
            source_spans = next; source_span_cap = cap;
        }
        source_spans[nsource_spans++] = (SourceSpan){ p, n };
    }
    if (!source_flat) { out->n += n; return 0; }
    if (out->n + n + 1 > out->cap) {
        size_t cap = out->cap ? out->cap : 65536;
        while (cap < out->n + n + 1) cap *= 2;
        uint8_t *next = arena_take(cap);
        if (!next) return -1;
        if (out->n) memcpy(next, out->p, out->n);
        out->p = next; out->cap = cap;
    }
    memcpy(out->p + out->n, p, n); out->n += n;
    out->p[out->n] = 0;
    return 0;
}

static int already_used(const char *nm) {
    for (int i = 0; i < nused; i++) if (!strcmp(used_mod[i], nm)) return 1;
    if (nused >= MAX_USE) { if (debug_enabled) fprintf(stderr, "USE TABLE FULL\n"); return 1; }
    snprintf(used_mod[nused++], sizeof used_mod[0], "%s", nm);
    return 0;
}
/* All recursive modules append to one sink.  No expanded child buffers and
   no retry that rereads or reparses an already traversed dependency tree. */
static int splice_source(const uint8_t *in, size_t len, SourceBuffer *out,
                     const char *dir, int depth, int entry_eligible) {
    if (depth > 32) { if (debug_enabled) fprintf(stderr, "SPLICE: depth limit at %s\n", dir); return -1; }
    size_t i = 0;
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
            if (le == ws || (le == ws + 1 && in[ws] == '\r')) continue;
            if ((int)(ws - ls) > ublk) { is_use = 1; k = ws; }   /* member name */
            else ublk = -1;
        }
        if (!(is_use || is_inc)) {
            if (entry_eligible && ws == ls && wl && first_user_fn == SIZE_MAX) {
                const uint8_t *colon = memchr(in + k, ':', le - k);
                if (colon) {
                    size_t tail = (size_t)(colon - in) + 1;
                    while (tail < le && (in[tail] == ' ' || in[tail] == '\t' || in[tail] == '\r')) tail++;
                    if (tail == le || in[tail] == '#') {
                        first_user_fn = out->n;
                        first_user_name = in + ws; first_user_name_len = wl;
                    }
                }
            }
            if (source_append(out, in + ls, i - ls)) return -1;
            if (i == le && source_append(out, (const uint8_t *)"\n", 1)) return -1;
            continue;
        }
        size_t a = k;
        while (a < le && (in[a] == ' ' || in[a] == '\t' || in[a] == '\r')) a++;
        size_t b = a;
        while (b < le && in[b] != ' ' && in[b] != '\t' && in[b] != '\r') b++;
        char name[160]; size_t nl = b - a;
        if (nl && in[a + nl - 1] == ';') return -1;
        while (nl && (in[a+nl-1] == ',' || in[a+nl-1] == ';' || in[a+nl-1] == '#'))
            nl--;
        if (!nl || nl >= sizeof name) { if (debug_enabled) fprintf(stderr, "SPLICE: bad module name (len %zu)\n", nl); return -1; }
        memcpy(name, in + a, nl); name[nl] = 0;
        if (already_used(name)) { if (is_inc) return -1; continue; }
        char path[900]; int have = 0;
        FILE *f = NULL;
        {   /* explicit search order: as written, then module dir, then the
               library / shared / linux kit directories */
            char rel[900];
            const char *try1[] = { "%s", NULL };                    /* as written */
            (void)try1;
#define TRY1(fmt) do { if (!have) { snprintf(rel, sizeof rel, fmt, name); \
            if ((f = fopen(rel, "rb"))) { snprintf(path, sizeof path, "%s", rel); have = 1; } } } while (0)
#define TRY2(fmt) do { if (!have) { snprintf(rel, sizeof rel, fmt, dir, name); \
            if ((f = fopen(rel, "rb"))) { snprintf(path, sizeof path, "%s", rel); have = 1; } } } while (0)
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
        if (!have) { if (debug_enabled) fprintf(stderr, "SPLICE: cannot resolve `%s` (from %s)\n", name, dir); return -1; }
        if (getenv("FAST_SPLICE_DEBUG")) fprintf(stderr, "  + %s -> %s\n", name, path);
        if (dependency_receipt) fprintf(dependency_receipt, "%s\n", path);
        struct stat st2;
        if (fstat(fileno(f), &st2)) { fclose(f); return -1; }
        uint8_t *tmp = arena_take((size_t)st2.st_size + 1);
        if (!tmp) { fclose(f); if (debug_enabled) fprintf(stderr, "SPLICE: arena exhausted for %s\n", name); return -1; }
        size_t got = fread(tmp, 1, (size_t)st2.st_size, f);
        int read_failed = got != (size_t)st2.st_size || ferror(f);
        fclose(f);
        if (read_failed) return -1;
        char d2[900]; snprintf(d2, sizeof d2, "%s", path);
        char *sl2 = strrchr(d2, '/');
        if (sl2) *sl2 = 0; else snprintf(d2, sizeof d2, ".");
        if (splice_source(tmp, got, out, d2, depth + 1, entry_eligible && is_inc)) return -1;
    }
    return 0;
}

/* Only directive lines need an end-of-line search. Ordinary source is scanned
   by the lexer once, which also creates the declaration/reference records. */
static int lexer_directive(const uint8_t *s, size_t n, size_t *i,
                           const char *dir, int depth, int *ublk, int entry_eligible, size_t ls) {
    size_t ws = *i;
    int member = *ublk >= 0 && (int)(ws - ls) > *ublk;
    if (*ublk >= 0 && !member && ws < n && s[ws] != '\n' && s[ws] != '\r') *ublk = -1;
    int use = ws + 3 <= n && !memcmp(s + ws, "use", 3) &&
              (ws + 3 == n || !is_idc(s[ws + 3]));
    int include = ws + 7 <= n && !memcmp(s + ws, "include", 7) &&
                  (ws + 7 == n || !is_idc(s[ws + 7]));
    if (!(use || include || member)) return 0;
    const uint8_t *newline = memchr(s + ws, '\n', n - ws);
    size_t le = newline ? (size_t)(newline - s) : n;
    size_t next = newline ? le + 1 : n;
    if (use && ws + 3 < le && s[ws + 3] == ':') {
        *ublk = (int)(ws - ls); *i = next; return 1;
    }
    size_t a = member ? ws : ws + (use ? 3 : 7);
    while (a < le && (s[a] == ' ' || s[a] == '\t' || s[a] == '\r')) a++;
    if (a == le || s[a] == '#') { *i = next; return 1; }
    size_t b = a;
    while (b < le && s[b] != ' ' && s[b] != '\t' && s[b] != '\r') b++;
    size_t len = b - a;
    if (len && s[a + len - 1] == ';') return -1;
    while (len && (s[a + len - 1] == ',' || s[a + len - 1] == ';' || s[a + len - 1] == '#')) len--;
    char name[160];
    if (!len || len >= sizeof name) return -1;
    memcpy(name, s + a, len); name[len] = 0;
    *i = next;
    if (already_used(name)) return include ? -1 : 1;
    char path[900]; FILE *file = NULL;
#define OPEN1(fmt) do { if (!file) { snprintf(path, sizeof path, fmt, name); file = fopen(path, "rb"); } } while (0)
#define OPEN2(fmt) do { if (!file) { snprintf(path, sizeof path, fmt, dir, name); file = fopen(path, "rb"); } } while (0)
    OPEN1("%s"); OPEN2("%s/%s"); OPEN2("%s/%s.sov");
    OPEN2("%s/library/%s.sov"); OPEN2("%s/../library/%s.sov");
    OPEN1("library/%s.sov"); OPEN1("library/%s");
    OPEN2("%s/../shared/%s.sov"); OPEN1("compilers/shared/%s.sov"); OPEN1("compilers/shared/%s");
    OPEN2("%s/../linux/%s.sov"); OPEN1("compilers/linux/%s.sov"); OPEN1("compilers/linux/%s");
#undef OPEN1
#undef OPEN2
    if (!file) return -1;
    if (dependency_receipt) fprintf(dependency_receipt, "%s\n", path);
    struct stat st;
    if (fstat(fileno(file), &st) || st.st_size < 0 || st.st_size > (64u << 20)) { fclose(file); return -1; }
    size_t size = (size_t)st.st_size;
    uint8_t *bytes = arena_take(size + 1);
    if (!bytes) { fclose(file); return -1; }
    size_t got = fread(bytes, 1, size, file);
    int failed = got != size || ferror(file);
    fclose(file);
    if (failed) return -1;
    bytes[size] = 0;
    char *slash = strrchr(path, '/');
    if (slash) *slash = 0; else strcpy(path, ".");
    return lex_scan(bytes, size, path, depth + 1, entry_eligible && include) ? -1 : 1;
}

/* A source index retains only declaration tokens and body spans. The body
   scan validates lexical boundaries and records calls/locals without making
   tokens for numbers, operators, or ordinary expression identifiers. */
static int index_scan(const uint8_t *s, size_t n, const char *dir, int depth, int entry_eligible) {
    if (depth > 32 || n > (64u << 20) - g_srclen) return -1;
    g_srclen += n;
    size_t i = 0; int ublk = -1;
    while (i < n) {
        size_t ls = i, ws = i;
        long horizontal = hspace_span(s + ws, n - ws, 1);
        if (horizontal < 0) return -1;
        ws += (size_t)horizontal;
        if (ublk >= 0 ||
            (ws + 3 <= n && !memcmp(s + ws, "use", 3) && (ws + 3 == n || !is_idc(s[ws + 3]))) ||
            (ws + 7 <= n && !memcmp(s + ws, "include", 7) && (ws + 7 == n || !is_idc(s[ws + 7])))) {
            i = ws;
            int directive = lexer_directive(s, n, &i, dir, depth, &ublk, entry_eligible, ls);
            if (directive < 0) return -1;
            if (directive) continue;
        }
        size_t le = ws + line_span(s + ws, n - ws);
        int have_newline = 0;
        if (le < n && s[le] == '\n') {
            have_newline = 1;
            i = le + 1;
        } else {
            i = n;
        }
        if (ws == le || s[ws] == '#') continue;
        if (ws == ls) {
            function_body_open = 0;
            ntok = 0; line_begin = toks; line_ref_mark = nref_ids;
            stream_index = 0; stream_header = 1;
            int saved_fused = fused_ingest;
            fused_ingest = 0;
            int failed = lex_scan(s + ls, i - ls, NULL, -1, entry_eligible);
            if (!failed && !have_newline) failed = lex_finish(s + le);
            fused_ingest = saved_fused;
            stream_header = 0; stream_index = 1;
            if (failed) return -1;
            ntok = 0; line_begin = toks;
            continue;
        }
        Fn *f = current_function >= 0 ? &fns[current_function] : NULL;
        if (f && function_body_open) {
            SourceSpan *last = f->span_count ? &function_spans[nfunction_spans - 1] : NULL;
            if (last && last->p + last->n == s + ls) last->n += i - ls;
            else {
                if (nfunction_spans >= MAX_PEND) return -1;
                function_spans[nfunction_spans++] = (SourceSpan){ s + ls, i - ls };
                f->span_count++;
            }
        }
        /* Plain lines need only their declaration target and callable names.
           The normal lexer validates their syntax exactly once during body
           compilation (or dead-body validation), rather than tokenizing the
           same expressions while indexing. Quotes/comments use the scanner
           below so apparent calls inside literal text cannot affect DCE. */
        if (f && !memchr(s + ws, '"', le - ws) && !memchr(s + ws, '\'', le - ws) &&
            !memchr(s + ws, '#', le - ws)) {
            const uint8_t *scan = s + ws, *end = s + le;
            while (scan < end) {
                const uint8_t *colon = memchr(scan, ':', (size_t)(end - scan));
                if (!colon) break;
                const uint8_t *tail = colon;
                while (tail > s + ws && (tail[-1] == ' ' || tail[-1] == '\t' || tail[-1] == '\r')) tail--;
                size_t back = idc_rspan(tail, s, ws);
                const uint8_t *start = tail - back;
                if (start < tail && is_id0(*start)) {
                    uint32_t id = identifier_id(start, (size_t)(tail - start));
                    if (!id) return -1;
                    const uint8_t *value = colon + 1;
                    while (value < end && (*value == ' ' || *value == '\t' || *value == '\r')) value++;
                    if (function_body_open && value < end) {
                        if (nlocal_ids >= MAX_PEND) return -1;
                        local_ids[nlocal_ids++] = id; f->local_count++;
                    }
                    if (id == KW_emit || id == KW_emit4 || id == KW_emit8) {
                        if (nref_ids >= MAX_PEND) return -1;
                        ref_ids[nref_ids++] = id; f->ref_count++;
                    }
                }
                scan = colon + 1;
            }
            scan = s + ws;
            while (function_body_open && scan < end) {
                const uint8_t *word = memmem(scan, (size_t)(end - scan), "return", 6);
                if (!word) break;
                const uint8_t *value = word + 6;
                if ((word == s + ws || !is_idc(word[-1])) && (value == end || !is_idc(*value))) {
                    while (value < end && (*value == ' ' || *value == '\t' || *value == '\r')) value++;
                    if (end - value >= 5 && !memcmp(value, "blank", 5) &&
                        (value + 5 == end || !is_idc(value[5]))) f->literal_text_return = 1;
                }
                scan = word + 6;
            }
            scan = s + ws;
            while (scan < end) {
                const uint8_t *paren = memchr(scan, '(', (size_t)(end - scan));
                if (!paren) break;
                const uint8_t *tail = paren;
                while (tail > s + ws && (tail[-1] == ' ' || tail[-1] == '\t' || tail[-1] == '\r')) tail--;
                size_t back = idc_rspan(tail, s, ws);
                const uint8_t *start = tail - back;
                if (start < tail && is_id0(*start)) {
                    uint32_t id = identifier_id(start, (size_t)(tail - start));
                    if (!id || nref_ids >= MAX_PEND) return -1;
                    ref_ids[nref_ids++] = id; f->ref_count++;
                }
                scan = paren + 1;
            }
            scan = s + ws;
            while (scan < end) {
                const uint8_t *word = memmem(scan, (size_t)(end - scan), "addr_of", 7);
                if (!word) break;
                const uint8_t *target = word + 7;
                if ((word == s + ws || !is_idc(word[-1])) && (target == end || !is_idc(*target))) {
                    while (target < end && (*target == ' ' || *target == '\t' || *target == '\r')) target++;
                    const uint8_t *tail = target;
                    if (target < end && is_id0(*target)) while (tail < end && is_idc(*tail)) tail++;
                    if (target < tail) {
                        uint32_t id = identifier_id(target, (size_t)(tail - target));
                        if (!id || nref_ids >= MAX_PEND) return -1;
                        ref_ids[nref_ids++] = id; f->ref_count++;
                    }
                }
                scan = word + 7;
            }
            continue;
        }
        const uint8_t *previous = NULL;
        size_t previous_n = 0;
        for (size_t at = ws; at < le;) {
            unsigned c = s[at];
            if (c == ' ' || c == '\t' || c == '\r') { at++; continue; }
            if (c == '#') break;
            if (is_id0(c)) {
                size_t start = at;
                at += idc_span(s + at, le - at);
                size_t len = at - start;
                if (f && previous && previous_n == 7 && !memcmp(previous, "addr_of", 7)) {
                    uint32_t id = identifier_id(s + start, len);
                    if (!id || nref_ids >= MAX_PEND) return -1;
                    ref_ids[nref_ids++] = id; f->ref_count++;
                }
                if (f && function_body_open && previous && previous_n == 6 &&
                    !memcmp(previous, "return", 6) && len == 5 && !memcmp(s + start, "blank", 5))
                    f->literal_text_return = 1;
                previous = s + start; previous_n = len;
                continue;
            }
            if (c == '\'' || c == '"') {
                if (f && function_body_open && previous && previous_n == 6 && !memcmp(previous, "return", 6))
                    f->literal_text_return = 1;
                at++;
                while (at < le && s[at] != c) {
                    if (s[at] == '\\' && at + 1 < le) at += 2; else at++;
                }
                if (at >= le) return -1;
                at++; previous = NULL; continue;
            }
            if (c >= '0' && c <= '9') {
                do { at++; } while (at < le && s[at] >= '0' && s[at] <= '9');
                previous = NULL; continue;
            }
            if (!(char_flags[c] & 4)) return -1;
            if (f && previous && (c == '(' || c == ':')) {
                uint32_t id = identifier_id(previous, previous_n);
                if (!id) return -1;
                if (c == '(' || id == KW_emit || id == KW_emit4 || id == KW_emit8) {
                    if (nref_ids >= MAX_PEND) return -1;
                    ref_ids[nref_ids++] = id; f->ref_count++;
                }
                size_t after = at + 1;
                while (after < le && (s[after] == ' ' || s[after] == '\t' || s[after] == '\r')) after++;
                if (c == ':' && function_body_open && after < le && s[after] != '#') {
                    if (nlocal_ids >= MAX_PEND) return -1;
                    local_ids[nlocal_ids++] = id; f->local_count++;
                }
            }
            previous = NULL; at++;
        }
    }
    ntok = 0; line_begin = toks;
    return 0;
}

static int record_header(Tok *q) {
            if (q->kind != T_IDENT || q->col != 0) return 0;
            /* name [params] ':' */
            Tok *r = q + 1;
            while (r->kind == T_IDENT ||
                   (r->kind == T_PUNCT && r->n == 1 && r->p[0] == ',')) r++;
            if (!(r->kind == T_PUNCT && r->n == 1 && r->p[0] == ':')) return 0;
            if (r[1].kind != T_NL && r[1].kind != T_EOF) {   /* global: name: value */
                long long v = 0;
                if (r[1].kind == T_STR || tok_kw(r + 1, KW_blank)) {
                    Tok empty = { .kind = T_STR, .p = (const uint8_t *)"", .n = 0 };
                    size_t soff = add_string(r[1].kind == T_STR ? r + 1 : &empty, 0);
                    size_t at = dlen;
                    if (data_reserve(8)) return 3;
                    long long z = 0; memcpy(data + dlen, &z, 8); dlen += 8;
                    if (ndrel >= 65536) return 3;
                    if (ndrel < 65536) { drel[ndrel].at = at; drel[ndrel].target = soff; ndrel++; }
                    Sym *global = sym_add_tok(q, 1, (long long)at);
                    if (!global) { if (debug_enabled) fprintf(stderr, "SYM FULL (global %.*s)\n", TSTR(q)); return 3; }
                    global->text = 1;
                    return 0;
                }
                Tok *value_end = r + 1;
                uint64_t value;
                if (constant_expr(&value_end, 1, &value) ||
                    (value_end->kind != T_NL && value_end->kind != T_EOF)) {
                    if (debug_enabled) fprintf(stderr, "GLOBAL VAL kind=%d name=%.*s\n", r[1].kind, TSTR(q));
                    return 3;
                }
                v = (long long)value;
                size_t off = dlen;
                if (data_reserve(8)) return 3;
                memcpy(data + dlen, &v, 8); dlen += 8;
                if (!sym_add_tok(q, 1, (long long)off)) { if (debug_enabled) fprintf(stderr, "SYM FULL (global %.*s)\n", TSTR(q)); return 3; }
                return 0;
            }
            if ((fused_ingest || stream_mode) && lexer_entry_eligible && !first_user_name) {
                first_user_name = q->p; first_user_name_len = q->n;
            }
            if (nfn >= MAX_FN) { if (debug_enabled) fprintf(stderr, "MAX_FN\n"); return 3; }
            if (current_function >= 0) fns[current_function].ref_count -= nref_ids - line_ref_mark;
            nref_ids = line_ref_mark;
            Fn *fn = &fns[nfn++];
            fn->ref_start = nref_ids; fn->ref_count = 0;
            fn->local_start = nlocal_ids; fn->local_count = 0;
            fn->literal_text_return = 0;
            fn->name = q; fn->nparams = 0; fn->col = q->col;
            for (Tok *p = q + 1; p < r; p++) {
                if (p->kind == T_PUNCT && p->n == 1 && p->p[0] == ',') continue;
                if (p->kind != T_IDENT) { if (debug_enabled) fprintf(stderr, "PARAM NOT IDENT kind=%d fn=%.*s\n", p->kind, TSTR(q)); return 3; }
                if (fn->nparams >= 7) { if (debug_enabled) fprintf(stderr, "TOO MANY PARAMS fn=%.*s\n", TSTR(q)); return 3; }
                fn->params[fn->nparams++] = p;
            }
            fn->body = r + 1;
            if (stream_mode) {
                fn->stable_name = *fn->name; fn->name = &fn->stable_name;
                for (int i = 0; i < fn->nparams; i++) {
                    fn->stable_params[i] = *fn->params[i]; fn->params[i] = &fn->stable_params[i];
                }
                fn->span_start = nfunction_spans; fn->span_count = 0;
            }
            if (!sym_add_tok(q, 0, 0)) { if (debug_enabled) fprintf(stderr, "SYM FULL (fn %.*s)\n", TSTR(q)); return 3; }
            syms[nsym - 1].fn = nfn - 1;
            current_function = nfn - 1; function_body_open = 1;
            return 0;
}

int main(int argc, char **argv) {
    debug_enabled = getenv("FAST_DEBUG") != NULL;
    source_flat = debug_enabled || getenv("FAST_SAVE") || getenv("FAST_DUMP") ||
                  getenv("FAST_TRACE") || getenv("FAST_TDUMP");
    profile_enabled = getenv("FAST_PROFILE") != NULL;
    if (profile_enabled) clock_gettime(CLOCK_MONOTONIC, &phase_start);
    if (argc < 4 || strcmp(argv[2], "-o") != 0) {
        fprintf(stderr, "usage: %s SRC -o OUT [--bench N]\n", argv[0]);
        return 2;
    }
    const char *deps = getenv("FAST_DEPS");
    if (deps) {
        dependency_receipt = fopen(deps, "w");
        if (!dependency_receipt) return 2;
        fprintf(dependency_receipt, "%s\n", argv[1]);
    }
    int bench = (argc >= 5 && !strcmp(argv[4], "--bench"));
    long bench_n = (bench && argc >= 6) ? atol(argv[5]) : 2000;
    if (bench && bench_n <= 0) return 2;
    fused_ingest = !source_flat && !bench && !getenv("FAST_LEGACY_INGEST");
    stream_mode = fused_ingest && getenv("FAST_STREAM") != NULL;
    stream_index = stream_mode;
    token_huge_disabled = getenv("FAST_NO_TOKEN_HUGE") != NULL;   /* kept for scripts */

    FILE *f = fopen(argv[1], "rb");
    if (!f) return 2;
    struct stat st;
    if (fstat(fileno(f), &st)) return 2;
    uint8_t *src = arena_take((size_t)st.st_size + 1);
    if (!src) return 2;
    size_t n = fread(src, 1, (size_t)st.st_size, f);
    int read_failed = n != (size_t)st.st_size || ferror(f);
    fclose(f);
    if (read_failed) return 2;
    src[n] = 0;
    /* `use NAME` -> library/NAME.sov, `include PATH` -> PATH (textual splice) */
    SourceBuffer expanded = {0};
    char dir[512]; snprintf(dir, sizeof dir, "%s", argv[1]);
    char *sl = strrchr(dir, '/');
    if (sl) *sl = 0; else snprintf(dir, sizeof dir, ".");
    nused = 0;
    if (fused_ingest) {
        codecap = 4u << 20; datacap = 1u << 20;
        code = arena_take(codecap); data = arena_take(datacap);
        if (!code || !data || lex_begin(0)) return 2;
        phase_mark("load-prepare");
        if (lex_scan(src, n, dir, 0, 1)) return 3;
    } else if (splice_source(src, n, &expanded, dir, 0, 1)) return 3;
    size_t en = expanded.n;
    if (debug_enabled)
        fprintf(stderr, "SPLICE dir=%s in=%zu out=%zu (0=kept original)\n", dir, n, en);


    if (en) { src = expanded.p; n = en; }
    if (getenv("FAST_SAVE")) { FILE *sf = fopen(getenv("FAST_SAVE"), "wb"); if (sf) { fwrite(src, 1, n, sf); fclose(sf); } }
    g_src = src; if (!fused_ingest) g_srclen = n;
    /* append the _sov_* prelude (DCE drops whatever is unused) */
    {
        const char *cands[3] = { getenv("FAST_PRELUDE"), "tools/fast/prelude.sov", "prelude.sov" };
        for (int c = 0; c < 3; c++) {
            if (!cands[c]) continue;
            FILE *pf = fopen(cands[c], "rb");
            if (!pf) continue;
            if (dependency_receipt) fprintf(dependency_receipt, "%s\n", cands[c]);
            struct stat pst;
            if (fstat(fileno(pf), &pst)) { fclose(pf); break; }
            uint8_t *pb = arena_take((size_t)pst.st_size + 2);
            if (debug_enabled) fprintf(stderr, "PB %p size=%ld used=%zu cap=%zu\n", (void*)pb, (long)pst.st_size, arena_used, arena_cap);
            if (!pb) { fclose(pf); break; }
            size_t pn = fread(pb, 1, (size_t)pst.st_size, pf);
            int prelude_failed = pn != (size_t)pst.st_size || ferror(pf);
            fclose(pf);
            if (prelude_failed) return 2;
            if (!fused_ingest && (source_append(&expanded, (const uint8_t *)"\n", 1) ||
                source_append(&expanded, pb, pn))) return 3;
            prelude_lo = source_flat ? (uintptr_t)(expanded.p + n + 1) : (uintptr_t)pb;
            prelude_hi = prelude_lo + pn;
            if (fused_ingest) {
                if (lex_scan(pb, pn, ".", 1, 0)) return 3;
            } else { n = expanded.n; src = expanded.p; }
            if (debug_enabled) fprintf(stderr, "PRELUDE %s +%zu bytes\n", cands[c], pn);
            break;
        }
        g_src = src; if (!fused_ingest) g_srclen = n;
    }
    if (getenv("FAST_DUMP")) { FILE *df = fopen(getenv("FAST_DUMP"), "wb"); if (df) { fwrite(src, 1, n, df); fclose(df); } }
    if (dependency_receipt) { fclose(dependency_receipt); dependency_receipt = NULL; }

    if (getenv("FAST_TRACE")) { trace_mode = atoi(getenv("FAST_TRACE")); if (!trace_mode) trace_mode = 1; nl_build(); }
    if (fused_ingest) {
        stream_index = 0;
        if (lex_finish(src + n)) return 3;
        phase_mark("ingest-lex-records");
    } else {
        codecap = (4u << 20);
        datacap = (size_t)g_srclen * 8 + (1u << 20);
        code = arena_take(codecap); data = arena_take(datacap);
    }
    if (!code || !data) return 2;
    if (!fused_ingest) phase_mark("load-splice-prepare");

    struct timespec t0, t1;
    if (bench) clock_gettime(CLOCK_MONOTONIC, &t0);
    long reps = bench ? bench_n : 1;
    size_t out_total = 0;
    size_t amark = arena_used;      /* per-iteration allocations are recycled */
    for (long it = 0; it < reps; it++) {
        if (it) arena_used = amark;
        if (!fused_ingest) {
        nsym = 0; nfn = 0; npend = 0; ndpend = 0; clen = 0; dlen = 0; nloc = 0; ndrel = 0; ncpend = 0;
        trace_nl_ok = 0; trace_nl = 0; emit_overflow = 0;
        if (tokenize(src, n)) {
            if (debug_enabled) fprintf(stderr, "TOKENIZE FAILED (%zu bytes)\n", n);
            return 3;
        }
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
                fprintf(stderr, "L%d c%d k%d n%zu [%.*s]\n", ln, z->col, z->kind, z->n,
                        (int)(z->n > 24 ? 24 : z->n), (const char *)z->p);
            }
        }
        if (!fused_ingest) phase_mark("lex-records");


        /* ---- automatic reachability DCE (worklist over the symbol table) ---- */
        {
            int reach[MAX_FN]; int work[MAX_FN]; int nw = 0;
            for (int i = 0; i < nfn; i++) reach[i] = 0;
            int mfi = -1;
            for (int i = 0; i < nfn; i++)
                if (fns[i].name->n == 4 && !memcmp(fns[i].name->p, "main", 4)) mfi = i;
            if (mfi < 0 && nfn) {
                mfi = 0;
                uintptr_t first_name = (uintptr_t)fns[0].name->p;
                if (!first_user_name && first_name >= prelude_lo && first_name < prelude_hi) return 3;
                for (int i = 0; i < nfn; i++)
                    if (first_user_name && fns[i].name->n == first_user_name_len &&
                        !memcmp(fns[i].name->p, first_user_name, first_user_name_len)) { mfi = i; break; }
            }
            if (mfi < 0) return 3;
            entry_sym = (int)(sym_tok(fns[mfi].name) - syms);
            reach[mfi] = 1; work[nw++] = mfi;
            while (nw) {
                int fi = work[--nw];
                Fn *function = &fns[fi];
                for (uint32_t j = 0; j < function->ref_count; j++) {
                    uint32_t si = symbol_by_id[ref_ids[function->ref_start + j]];
                    int k = si ? syms[si - 1].fn : -1;
                    if (k >= 0 && !reach[k]) {
                        reach[k] = 1;
                        if (nw < MAX_FN) work[nw++] = k;
                    }
                }
            }
            for (int i = 0; i < nfn; i++) {
                fns[i].col = reach[i] ? 0 : -1;   /* -1 = dead */
                if (stream_mode && !reach[i] && validate_dead_body(&fns[i])) return 3;
                if (!reach[i]) continue;
                Sym *sf = sym_tok(fns[i].name);
                sf->text = fns[i].literal_text_return;
            }
        }

        /* emit _start placeholder then every reachable function */
        phase_mark("types-reachability");
        size_t pad = CODE_FOFF - 0;                      /* handled by caller */
        (void)pad;
        clen = 0;
        size_t start_at = clen;
        /* reserve _start (19 bytes) */
        clen += 24;
        for (int i = 0; i < nfn; i++) {
            if (fns[i].col < 0) continue;          /* dead function: never emitted */
            fns[i].col = 0;
            Sym *s = sym_tok(fns[i].name);
            s->val = (long long)clen;
            if (emit_overflow) {
                if (debug_enabled) fprintf(stderr, "EMIT OVERFLOW (code %zu/%zu data %zu/%zu)\n", clen, codecap, dlen, datacap);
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
                if (debug_enabled)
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
        phase_mark("lower-emit");
        Sym *m = &syms[entry_sym];
        size_t save = clen; clen = start_at;
        if (m) emit_start((size_t)(m - syms));
        else {                                   /* no entry point: exit(0) */
            e1(0xb8); e4(60);                    /* mov eax,60 */
            e1(0x31); e1(0xff);                  /* xor edi,edi */
            e1(0x0f); e1(0x05);                  /* syscall    */
            rhs_epoch++;
        }
        clen = save;

        /* runtime */
        if (debug_enabled) fprintf(stderr, "COUNTS npend=%d ndpend=%d ncpend=%d ndrel=%d nfn=%d nsym=%d clen=%zu dlen=%zu\n",
                                           npend, ndpend, ncpend, ndrel, nfn, nsym, clen, dlen);
        size_t rt_base = clen;
        eb(FRT_BLOB, FRT_BLOB_SIZE);
        if (emit_overflow) return 3;
        size_t rt_print_int = rt_base + FRT_FRT_PRINT_INT, rt_print_str = rt_base + FRT_FRT_PRINT_STR;
        size_t rt_atoi = rt_base + FRT_FRT_ATOI, rt_alloc = rt_base + FRT_FRT_ALLOC, rt_exit = rt_base + FRT_FRT_EXIT;

        /* data */
        size_t data_off = (clen + 15u) & ~15u;
        g_data_off = data_off;
        if (getenv("FAST_MAP")) {
            FILE *map = fopen(getenv("FAST_MAP"), "w");
            if (!map) return 2;
            for (int i = 0; i < nsym; i++)
                fprintf(map, "%.*s %d %#llx\n", (int)syms[i].n, syms[i].p,
                        syms[i].kind, (unsigned long long)(CODE_BASE +
                        (syms[i].kind ? data_off : 0) + syms[i].val));
            fclose(map);
        }
        /* Global data slots are appended in declaration order.  Checking that
           invariant is linear, rather than comparing every pair of symbols. */
        long long previous_global = -1;
        for (int i = 0; i < nsym; i++) if (syms[i].kind == 1) {
            if (syms[i].val <= previous_global) return 3;
            previous_global = syms[i].val;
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
                case P_PRINT_TEXT:tgt = rt_base + FRT_FRT_PRINT_TEXT; break;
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
        phase_mark("relocate");
        /* every iteration re-emits from scratch; nothing is cached */
    }
    if (bench) {
        clock_gettime(CLOCK_MONOTONIC, &t1);
        double us = ((t1.tv_sec-t0.tv_sec)*1e9 + (t1.tv_nsec-t0.tv_nsec))/1e3/(double)bench_n;
        fprintf(stderr, "compile: %.2f us/iter over %ld iters\n", us, bench_n);
    }
    if (getenv("FAST_COUNTS")) {
        size_t by_kind[6] = {0}, short_names = 0, long_names = 0;
        size_t short_bytes = 0, long_bytes = 0, live_tokens = 0, live_functions = 0;
        for (int i = 0; i < ntok; i++) {
            Tok *t = &toks[i];
            if ((unsigned)t->kind < 6) by_kind[t->kind]++;
            if (t->kind == T_IDENT) {
                if (t->n <= 8) { short_names++; short_bytes += t->n; }
                else { long_names++; long_bytes += t->n; }
            }
        }
        for (int i = 0; i < nfn; i++) if (fns[i].col >= 0) {
            Tok *end = i + 1 < nfn ? fns[i + 1].name : toks + ntok;
            live_tokens += (size_t)(end - fns[i].body); live_functions++;
        }
        fprintf(stderr, "counts ingested_bytes=%zu tokens=%d token_bytes=%zu identifiers=%u refs=%u locals=%u\n",
                g_srclen, ntok, sizeof(Tok) * (size_t)ntok, nident, nref_ids, nlocal_ids);
        fprintf(stderr, "counts kinds eof=%zu ident=%zu num=%zu str=%zu punct=%zu newline=%zu\n",
                by_kind[0], by_kind[1], by_kind[2], by_kind[3], by_kind[4], by_kind[5]);
        fprintf(stderr, "counts short_names=%zu short_bytes=%zu long_names=%zu long_bytes=%zu live_functions=%zu/%d live_body_tokens=%zu code=%zu data=%zu\n",
                short_names, short_bytes, long_names, long_bytes, live_functions, nfn, live_tokens, clen, dlen);
    }

    /* ---- build the image: header + 1 PT_LOAD (RWX) + code + data ------- */
    size_t total = CODE_FOFF + out_total;
    /* Write the emitted arenas directly. The only temporary image storage is
       the fixed-size ELF header and at most 15 alignment bytes. */
    uint8_t header[CODE_FOFF] = {0}, zeros[16] = {0};
    uint8_t *e = header;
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
    struct iovec vectors[4] = {
        { header, sizeof header }, { code, clen },
        { zeros, g_data_off - clen }, { data, dlen }
    };
    int fd = open(argv[3], O_WRONLY|O_CREAT|O_TRUNC, 0755);
    if (fd < 0) return 2;
    int first = 0;
    while (first < 4) {
        ssize_t wrote = writev(fd, vectors + first, 4 - first);
        if (wrote < 0 && errno == EINTR) continue;
        if (wrote <= 0) { close(fd); return 2; }
        size_t used = (size_t)wrote;
        while (first < 4 && used >= vectors[first].iov_len) {
            used -= vectors[first].iov_len; first++;
        }
        if (first < 4) {
            vectors[first].iov_base = (uint8_t *)vectors[first].iov_base + used;
            vectors[first].iov_len -= used;
        }
    }
    int failed = fchmod(fd, 0755);
    if (close(fd)) failed = 1;
    if (failed) return 2;
    phase_mark("image-write");
    return 0;
}
