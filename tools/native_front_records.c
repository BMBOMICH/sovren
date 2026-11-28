/* Owned physical spans -> compact decoding -> declarations -> shared facts.
 * Generated from native_cxread.c/native_c0parse.c; no cached translations. */
/* Native c0_parse: the single-pass parse loop of compile(), C port.
 * 1:1 mirror of compilers/linux/compiler.sov 10444..10671 (pcap alloc
 * through the final bodies/body_lns append) plus every helper it calls:
 * nind (cx86_p5:1854), strip=_sov_trim, strip_span (p6:1763), starts,
 * fd_is_task_hdr (p5:368), tname (p6:2154), tparams/tparams_g (p7:1896),
 * find_col/find_col_q (p4:5297), find_sep/find_sep_do (p4:5328),
 * repl/repl_do (p6:494, BOTH branches incl. the quote-aware machine),
 * fd_file_ln (p4:5292), i2s (p5:235, WITH trailing newline), str_cat,
 * zz_dup/gn_lookup/sg_lookup (blob-local hashes - the three program
 * lists are empty at loop entry, so "added earlier in this loop" is
 * the exact answer), fd_zz_g2 (raw-syscall probe of /tmp/sov_glog2,
 * cached per call) and the per-global /tmp/sov_g2.log writes
 * (open 1089/438, one write syscall per byte, close - like the source).
 * The source's bodies_buf/bodyln_buf allocations (10447-10450) are dead
 * (never read again) and are not reproduced.
 * The law block is transcribed verbatim; note it is unreachable for
 * space-indented lines (s stays raw there, so starts(s,"law ") is 0
 * whenever c0n0>0) - the interpreted loop has the identical structure.
 * Helpers behind the caller tbl (Sovren ABI: rdi,rsi,rdx,...; rax ret):
 *   1 print(a)        - `print a` (emit_print: runtime pointer/int split)
 *   2 print_int(a)    - same task as 1 (kept separate for harness markers)
 *   3 _sov_print(a)   - the runtime native
 *   4 set_err_line(a) - err_line := a
 *   5 err_where()
 *   6 _sov_heap_alloc(n)
 * tbl-as-cell layout (U* slots):
 *   0=count(6), 1..6=helpers, 7=arp, 8=are (written by fd_ar_grow),
 *   9=gen (reserved), 10=src_base, 11=kern_mode, 12=need_priv (in/out),
 *   13=had_err (in/out), 14=blank,
 *   20=names_buf, 21=params, 22=bodies, 23=body_lns, 24=task_lns,
 *   25=task_user, 26=glob_names, 27=sglob_names, 28=tops, 29=tops_lns,
 *   30=tops_users (published by the blob).
 * names_buf is pre-sized pcap=len+8 like the source (cap slot [0]=pcap,
 * count [8], data 16+i*8).  All other lists are growable arena lists
 * ([cap,len,data] - _sov_list_add compatible).  Bump arena: 16-aligned
 * fd_ar_get (the session-11 movdqa lesson); hashes keep load < 50% (the
 * session-11 STAB lesson: cap < (n+1)*2 sizing).
 * No external symbols, no relocations, no .rodata (fd_DEF_EQ/byte-literal
 * discipline), no statement-expression stack buffers.
 * Sovren comparisons are SIGNED: find results are -1; `t > 0 - 1` etc.
 */
#include <stdint.h>
typedef uint64_t U;
typedef long long S;
typedef U (*F1)(U);

enum {
    fd_H_PRINT = 1, fd_H_PRINTINT = 2, fd_H_SPRINT = 3,
    fd_H_SETERR = 4, fd_H_ERRWHERE = 5, fd_H_ALLOC = 6
};

#define LLEN(x) (*(U *)((x) + 8))
#define ELEM(x, i) (*(U *)((x) + 16 + (U)(i) * 8))
#define PB(s, i) (*(const unsigned char *)((s) + (U)(i)))

/* ---- raw syscalls (x86-64: 1=write 2=open 3=close) ---- */
static S fd_sys_open(U p, U f, U m)
{
    S r;
    __asm__ __volatile__("syscall"
                         : "=a"(r)
                         : "a"((U)2), "D"(p), "S"(f), "d"(m)
                         : "rcx", "r11", "memory");
    return r;
}
static S fd_sys_write(U fd, U buf, U n)
{
    S r;
    __asm__ __volatile__("syscall"
                         : "=a"(r)
                         : "a"((U)1), "D"(fd), "S"(buf), "d"(n)
                         : "rcx", "r11", "memory");
    return r;
}
static S fd_sys_close(U fd)
{
    S r;
    __asm__ __volatile__("syscall"
                         : "=a"(r)
                         : "a"((U)3), "D"(fd)
                         : "rcx", "r11", "memory");
    return r;
}

/* ---- context ---- */
typedef struct {
    U *h;    /* cap slots, one pointer each */
    U cap;
    U n;
    U *mem;  /* member list for rebuilds */
    U memcap;
} fd_HX;
typedef struct {
    U *tbl;
    U *arp; /* points at tbl[7] */
    U *are; /* points at tbl[8] */
    S src_base;
    U kern_mode;
    U need_priv;
    U had_err;
    U blank;
    S g2v; /* fd_zz_g2 probe cache (-1 = unknown) */
    /* blob-local membership hashes (answers are hash-independent) */
    fd_HX nh, gh, sh;
    U events_first,events_last;
    U span_raw,span_length,span_col,span_known;
} fd_C0;
static U fd_front_event(fd_C0 *c,U slot,U arg){
    if(slot==fd_H_ALLOC)return ((F1)c->tbl[slot])(arg);
    U p=((F1)c->tbl[fd_H_ALLOC])(24);
    *(U*)p=0;*(U*)(p+8)=slot;*(U*)(p+16)=arg;
    if(c->events_last)*(U*)c->events_last=p;else c->events_first=p;
    c->events_last=p;return 0;
}


static inline U fd_t1(U *t, U i, U a) { return ((F1)t[i])(a); }

/* ---- persistent bump arena (1 MiB chunks; 16-aligned) ---- */
#define fd_AR_CHUNK 1048576
static U fd_ar_grow(fd_C0 *c, U n)
{
    U want = fd_AR_CHUNK;
    if (want < n)
        want = n;
    U p = fd_front_event(c, fd_H_ALLOC, want);
    *c->arp = p;
    *c->are = p + want;
    return p;
}
static U fd_ar_get(fd_C0 *c, U n)
{
    *c->arp = (*c->arp + 15) & ~(U)15;
    if (*c->arp + n > *c->are)
        fd_ar_grow(c, n);
    U p = *c->arp;
    *c->arp = p + n;
    return p;
}

/* ---- span model: [b, e) ---- */
typedef struct {
    const unsigned char *b;
    const unsigned char *e;
} fd_Sp;
static U fd_splen(fd_Sp s) { return (U)(s.e - s.b); }
static fd_Sp fd_sp_of(U p)
{
    fd_Sp r;
    r.b = (const unsigned char *)(void *)p;
    r.e = r.b;
    if (r.b) {
        while (r.e[0])
            r.e++;
    }
    return r;
}
static U fd_ar_str(fd_C0 *c, fd_Sp s)
{
    U n = fd_splen(s);
    U p = fd_ar_get(c, n + 1);
    U i = 0;
    while (i < n) {
        *(unsigned char *)(p + i) = s.b[i];
        i++;
    }
    *(unsigned char *)(p + n) = 0;
    return p;
}
static U fd_ar_cat2(fd_C0 *c, fd_Sp a, fd_Sp b)
{
    U na = fd_splen(a), nb = fd_splen(b);
    U p = fd_ar_get(c, na + nb + 1);
    U w = 0, i = 0;
    while (i < na) *(unsigned char *)(p + w++) = a.b[i++];
    i = 0;
    while (i < nb) *(unsigned char *)(p + w++) = b.b[i++];
    *(unsigned char *)(p + w) = 0;
    return p;
}
static U fd_ar_cat3(fd_C0 *c, fd_Sp a, fd_Sp b, fd_Sp d)
{
    U n = fd_splen(a) + fd_splen(b) + fd_splen(d);
    U p = fd_ar_get(c, n + 1);
    U w = 0, i = 0;
    while (i < fd_splen(a)) *(unsigned char *)(p + w++) = a.b[i++];
    i = 0;
    while (i < fd_splen(b)) *(unsigned char *)(p + w++) = b.b[i++];
    i = 0;
    while (i < fd_splen(d)) *(unsigned char *)(p + w++) = d.b[i++];
    *(unsigned char *)(p + w) = 0;
    return p;
}
static U fd_ar_cat4(fd_C0 *c, fd_Sp a, fd_Sp b, fd_Sp d, fd_Sp e)
{
    U n = fd_splen(a) + fd_splen(b) + fd_splen(d) + fd_splen(e);
    U p = fd_ar_get(c, n + 1);
    U w = 0, i = 0;
    while (i < fd_splen(a)) *(unsigned char *)(p + w++) = a.b[i++];
    i = 0;
    while (i < fd_splen(b)) *(unsigned char *)(p + w++) = b.b[i++];
    i = 0;
    while (i < fd_splen(d)) *(unsigned char *)(p + w++) = d.b[i++];
    i = 0;
    while (i < fd_splen(e)) *(unsigned char *)(p + w++) = e.b[i++];
    *(unsigned char *)(p + w) = 0;
    return p;
}
static U fd_ar_list(fd_C0 *c, U cap)
{
    U p = fd_ar_get(c, 16 + cap * 8);
    *(U *)(p) = cap;
    *(U *)(p + 8) = 0;
    return p;
}
static U fd_ladd(fd_C0 *c, U lst, U v)
{
    if (lst == 0)
        lst = fd_ar_list(c, 8);
    U n = LLEN(lst);
    U cap = *(U *)(lst);
    if (n >= cap) {
        U nc = cap * 2;
        if (nc < 8)
            nc = 8;
        U nl = fd_ar_list(c, nc);
        U i = 0;
        while (i < n) {
            ELEM(nl, i) = ELEM(lst, i);
            i++;
        }
        *(U *)(nl + 8) = n;
        lst = nl;
    }
    ELEM(lst, n) = v;
    *(U *)(lst + 8) = n + 1;
    return lst;
}

/* ---- string primitives, span forms ---- */
static S fd_span_cfind1(fd_Sp t, unsigned ch)
{
    U i = 0;
    while (t.b + i < t.e) {
        if (t.b[i] == ch)
            return (S)i;
        i++;
    }
    return (S)-1;
}
static int fd_span_eq(fd_Sp a, fd_Sp b)
{
    U n = fd_splen(a);
    if (n != fd_splen(b))
        return 0;
    U i = 0;
    while (i < n) {
        if (a.b[i] != b.b[i])
            return 0;
        i++;
    }
    return 1;
}
/* span-bounded needle find (signed -1 miss) */
static S fd_span_find(fd_Sp s, const unsigned char *nb, U nl)
{
    U n = fd_splen(s);
    if (nl == 0)
        return 0;
    if (n < nl)
        return (S)-1;
    U i = 0;
    while (i + nl <= n) {
        U j = 0;
        while (j < nl && s.b[i + j] == nb[j])
            j++;
        if (j == nl)
            return (S)i;
        i++;
    }
    return (S)-1;
}
/* strip = _sov_trim: both ends of {32,9,10,13} */
static int fd_is_ws(unsigned ch) { return ch == 32 || ch == 9 || ch == 10 || ch == 13; }
static fd_Sp fd_ss_trim(fd_Sp x)
{
    while (x.b < x.e && fd_is_ws(x.b[0]))
        x.b++;
    while (x.e > x.b && fd_is_ws(x.e[-1]))
        x.e--;
    return x;
}
static fd_Sp fd_sp_trim_line(U t)
{
    fd_Sp r;
    r.b = (const unsigned char *)(void *)t;
    r.e = r.b;
    if (r.b) {
        while (r.e[0])
            r.e++;
    }
    return fd_ss_trim(r);
}
/* strip_span (p6:1763) - value model */
static fd_Sp fd_sp_strip_span(U t)
{
    fd_Sp r;
    r.b = (const unsigned char *)(void *)t;
    r.e = r.b;
    if (t == 0)
        return r;
    U a = 0;
    while (PB(t, a) == 32)
        a++;
    if (PB(t, a) == 9)
        return fd_sp_trim_line(t);
    const unsigned char *s = (const unsigned char *)(void *)t + a;
    U n = 0;
    while (s[n])
        n++;
    r.b = s;
    r.e = s;
    if (n == 0)
        return r;
    if (s[n - 1] < 33)
        return fd_sp_trim_line(t);
    r.e = s + n;
    return r;
}
/* cut clamping (_sov_substring minus the s<4096 guard - never hit) */
static fd_Sp fd_ssp_cut(fd_Sp s, S a, S b)
{
    S n = (S)fd_splen(s);
    if (a < 0)
        a = 0;
    if (b > n)
        b = n;
    if (b < a)
        b = a;
    fd_Sp r;
    r.b = s.b + a;
    r.e = s.b + b;
    return r;
}
/* byte-literal prefix matchers (no .rodata) */
static int fd_pw_wipe(fd_Sp s) /* "wipe " */
{
    return fd_splen(s) >= 5 && s.b[0] == 'w' && s.b[1] == 'i' && s.b[2] == 'p' &&
           s.b[3] == 'e' && s.b[4] == ' ';
}
static int fd_pw_task(fd_Sp s) /* "task " */
{
    return fd_splen(s) >= 5 && s.b[0] == 't' && s.b[1] == 'a' && s.b[2] == 's' &&
           s.b[3] == 'k' && s.b[4] == ' ';
}
static int fd_pw_alias(fd_Sp s) /* "<-- " */
{
    return fd_splen(s) >= 4 && s.b[0] == '<' && s.b[1] == '-' && s.b[2] == '-' &&
           s.b[3] == ' ';
}
static int fd_pw_use(fd_Sp s) /* "use " */
{
    return fd_splen(s) >= 4 && s.b[0] == 'u' && s.b[1] == 's' && s.b[2] == 'e' &&
           s.b[3] == ' ';
}
static int fd_pw_law(fd_Sp s) /* "law " */
{
    return fd_splen(s) >= 4 && s.b[0] == 'l' && s.b[1] == 'a' && s.b[2] == 'w' &&
           s.b[3] == ' ';
}
static int fd_pw_hash(fd_Sp s) /* "#" */
{
    return fd_splen(s) >= 1 && s.b[0] == 35;
}
static S fd_find_with(fd_Sp s) /* " with " */
{
    U n = fd_splen(s);
    if (n < 6)
        return (S)-1;
    U i = 0;
    while (i + 6 <= n) {
        if (s.b[i] == ' ' && s.b[i + 1] == 'w' && s.b[i + 2] == 'i' &&
            s.b[i + 3] == 't' && s.b[i + 4] == 'h' && s.b[i + 5] == ' ')
            return (S)i;
        i++;
    }
    return (S)-1;
}
static S fd_find_sp(fd_Sp s) /* " " */
{
    U n = fd_splen(s);
    U i = 0;
    while (i < n) {
        if (s.b[i] == 32)
            return (S)i;
        i++;
    }
    return (S)-1;
}
#define fd_DEF_EQ(name, ...)                                                      \
    static int name(fd_Sp nm)                                                     \
    {                                                                          \
        char _c[] = {__VA_ARGS__}; /* stack-local: no .rodata, no relocs */      \
        if (fd_splen(nm) != sizeof(_c))                                           \
            return 0;                                                          \
        U _i = 0;                                                              \
        while (_i < sizeof(_c)) {                                              \
            if (nm.b[_i] != (unsigned char)_c[_i])                             \
                return 0;                                                      \
            _i++;                                                              \
        }                                                                      \
        return 1;                                                              \
    }
fd_DEF_EQ(fd_eq_private, 'p', 'r', 'i', 'v', 'a', 't', 'e')
fd_DEF_EQ(fd_d_heap_ptr, 'h', 'e', 'a', 'p', '_', 'p', 't', 'r')
fd_DEF_EQ(fd_d_heap_end, 'h', 'e', 'a', 'p', '_', 'e', 'n', 'd')
fd_DEF_EQ(fd_d_g_slide, 'g', '_', 's', 'l', 'i', 'd', 'e')
fd_DEF_EQ(fd_d_g_canary, 'g', '_', 'c', 'a', 'n', 'a', 'r', 'y')
fd_DEF_EQ(fd_d_g_argc, 'g', '_', 'a', 'r', 'g', 'c')
fd_DEF_EQ(fd_d_g_argv, 'g', '_', 'a', 'r', 'g', 'v')
fd_DEF_EQ(fd_d_pie_walk, 'p', 'i', 'e', '_', 'w', 'a', 'l', 'k')
fd_DEF_EQ(fd_d_sc_write, 's', 'c', '_', 'w', 'r', 'i', 't', 'e')
fd_DEF_EQ(fd_d_sc_exit, 's', 'c', '_', 'e', 'x', 'i', 't')
fd_DEF_EQ(fd_d_sc_mmap, 's', 'c', '_', 'm', 'm', 'a', 'p')
fd_DEF_EQ(fd_d_mmap_flags, 'm', 'm', 'a', 'p', '_', 'f', 'l', 'a', 'g', 's')
fd_DEF_EQ(fd_d_sc_mincore, 's', 'c', '_', 'm', 'i', 'n', 'c', 'o', 'r', 'e')
fd_DEF_EQ(fd_d_sc_rand, 's', 'c', '_', 'r', 'a', 'n', 'd')
fd_DEF_EQ(fd_d_sc_nodump, 's', 'c', '_', 'n', 'o', 'd', 'u', 'm', 'p')
fd_DEF_EQ(fd_d_sc_sigact, 's', 'c', '_', 's', 'i', 'g', 'a', 'c', 't')
fd_DEF_EQ(fd_d_M32, 'M', '3', '2')
static int fd_dupok_name(fd_Sp gn)
{
    return fd_d_heap_ptr(gn) || fd_d_heap_end(gn) || fd_d_g_slide(gn) ||
           fd_d_g_canary(gn) || fd_d_g_argc(gn) || fd_d_g_argv(gn) || fd_d_pie_walk(gn) ||
           fd_d_sc_write(gn) || fd_d_sc_exit(gn) || fd_d_sc_mmap(gn) ||
           fd_d_mmap_flags(gn) || fd_d_sc_mincore(gn) || fd_d_sc_rand(gn) ||
           fd_d_sc_nodump(gn) || fd_d_sc_sigact(gn) || fd_d_M32(gn);
}

/* ---- i2s (p5:235): "digits\n" WITH trailing newline ---- */
static U fd_b_i2s(fd_C0 *c, S n)
{
    char buf[24];
    U i = 0;
    S v = n;
    if (v != 0) {
        while (v != 0) {
            S d = v % 10;
            if (d < 0)
                d = -d;
            buf[i++] = (char)(48 + d);
            v = v / 10;
        }
    } else {
        buf[i++] = '0';
    }
    U need = i + 2; /* optional '-' + digits + '\n' */
    U p = fd_ar_get(c, need + 1);
    U w = 0;
    if (n < 0)
        *(unsigned char *)(p + w++) = '-';
    while (i > 0)
        *(unsigned char *)(p + w++) = (unsigned char)buf[--i];
    *(unsigned char *)(p + w++) = '\n';
    *(unsigned char *)(p + w) = 0;
    return p;
}

/* ---- find_col / find_col_q (p4:5297) ---- */
static S fd_b_find_col_q(fd_Sp t)
{
    U n = fd_splen(t);
    U i = 0;
    U ins = 0;
    while (i < n) {
        unsigned b = t.b[i];
        if (ins) {
            if (b == 92)
                i++;
            else if (b == 34)
                ins = 0;
        } else {
            if (b == 34)
                ins = 1;
            else if (b == 58)
                return (S)i;
        }
        i++;
    }
    return (S)-1;
}
static S fd_b_find_col(fd_Sp t)
{
    if (fd_span_cfind1(t, 34) < 0)
        return fd_span_cfind1(t, 58);
    return fd_b_find_col_q(t);
}

/* ---- find_sep / find_sep_do (p4:5328): " := " outside quotes ---- */
static int fd_sep4_at(fd_Sp t, U i)
{
    return t.b[i] == ' ' && t.b[i + 1] == ':' && t.b[i + 2] == '=' &&
           t.b[i + 3] == ' ';
}
static S fd_b_find_sep(fd_Sp t)
{
    /* pre-gate: ":=" anywhere (behavior-neutral, mirrors the source) */
    U n = fd_splen(t);
    {
        U i = 0;
        int hit = 0;
        while (i + 2 <= n) {
            if (t.b[i] == ':' && t.b[i + 1] == '=') {
                hit = 1;
                break;
            }
            i++;
        }
        if (!hit)
            return (S)-1;
    }
    S nn = (S)n;
    S i = 0;
    U ins = 0;
    while (i < nn - 3) {
        unsigned b = t.b[i];
        if (ins) {
            if (b == 92)
                i++;
            else if (b == 34)
                ins = 0;
        } else {
            if (b == 34)
                ins = 1;
        }
        if (ins == 0) {
            if (fd_sep4_at(t, (U)i))
                return i;
        }
        i++;
    }
    return (S)-1;
}

/* ---- repl / repl_do (p6:494): BOTH branches, exact quote machine ---- */
static int fd_sp_match(fd_Sp t, U p, const unsigned char *ob, U ol)
{
    U j = 0;
    while (j < ol) {
        if (t.b[p + j] != ob[j])
            return 0;
        j++;
    }
    return 1;
}
static U fd_b_repl(fd_C0 *c, fd_Sp text, const unsigned char *ob, U ol,
                const unsigned char *nb, U nl)
{
    if (fd_span_find(text, ob, ol) < 0)
        return fd_ar_str(c, text);
    S n = (S)fd_splen(text);
    U o = ol, gn = nl;
    if (o > 0 && fd_span_cfind1(text, 34) < 0) {
        /* fast path (no quotes): count with the skip scan */
        U hits = 0;
        S p = 0;
        while (p + (S)o <= n) {
            if (fd_sp_match(text, (U)p, ob, o)) {
                hits++;
                p += (S)o;
            } else {
                p++;
            }
        }
        U r = fd_ar_get(c, (U)(n) + hits * gn + 8 + 1);
        U j = 0;
        p = 0;
        while (p < n) {
            U m = 0;
            if (p + (S)o <= n && fd_sp_match(text, (U)p, ob, o))
                m = 1;
            if (m) {
                U k = 0;
                while (k < gn) {
                    *(unsigned char *)(r + j) = nb[k];
                    j++;
                    k++;
                }
                p += (S)o;
            } else {
                *(unsigned char *)(r + j) = text.b[p];
                j++;
                p++;
            }
        }
        *(unsigned char *)(r + j) = 0;
        return r;
    }
    /* quote-aware path.  NOTE: every call site in this loop has
     * new-length <= old-length (" "->"_", ","->" ", " and "->" "), so
     * the source's n+gn+8 buffer is always sufficient (the interpreted
     * compiler carries the same sizing). */
    U r = fd_ar_get(c, (U)(n) + gn + 8 + 1);
    S p = 0;
    U j = 0;
    U ins = 0;
    while (p < n) {
        unsigned b = text.b[p];
        if (ins) {
            if (b == 92) {
                *(unsigned char *)(r + j) = b;
                j++;
                p++;
                if (p < n) {
                    *(unsigned char *)(r + j) = text.b[p];
                    j++;
                    p++;
                }
            } else {
                *(unsigned char *)(r + j) = b;
                j++;
                p++;
                if (b == 34)
                    ins = 0;
            }
        } else {
            if (b == 34) {
                ins = 1;
                *(unsigned char *)(r + j) = b;
                j++;
                p++;
            } else {
                U m = 0;
                if (p + (S)o <= n && fd_sp_match(text, (U)p, ob, o))
                    m = 1;
                if (m) {
                    U k = 0;
                    while (k < gn) {
                        *(unsigned char *)(r + j) = nb[k];
                        j++;
                        k++;
                    }
                    p += (S)o;
                } else {
                    *(unsigned char *)(r + j) = b;
                    j++;
                    p++;
                }
            }
        }
    }
    *(unsigned char *)(r + j) = 0;
    return r;
}

/* ---- nind (p5:1854) with the tab error path ---- */
static U fd_b_nind(fd_C0 *c, U line)
{
    U cnt = 0;
    U i = 0;
    for (;;) {
        unsigned b = PB(line, i);
        if (b == 0)
            return cnt;
        if (b == 9) {
            fd_front_event(c, fd_H_PRINT, 1); /* Error: tab indent, use spaces */
            fd_front_event(c, fd_H_SPRINT, line);
            fd_front_event(c, fd_H_ERRWHERE, 0);
            c->had_err = 1;
            return cnt;
        }
        if (b != 32)
            return cnt;
        cnt++;
        i++;
    }
}

/* ---- fd_is_task_hdr (p5:368) ---- */
static int fd_is_task_hdr(fd_Sp s)
{
    U n = fd_splen(s);
    if (n < 2)
        return 0;
    if (s.b[0] == 35)
        return 0;
    if (s.b[n - 1] == 58)
        return 1;
    return 0;
}

/* ---- tname (p6:2154): returns a NUL-terminated arena string ---- */
static U fd_b_tname(fd_C0 *c, fd_Sp line)
{
    fd_Sp s = fd_ss_trim(line); /* strip(line): line is already a trimmed span; idempotent */
    if (fd_is_task_hdr(s)) {
        fd_Sp s2 = fd_ss_trim(fd_ssp_cut(s, 0, (S)fd_splen(s) - 1));
        if (fd_pw_task(s2))
            s2 = fd_ss_trim(fd_ssp_cut(s2, 5, (S)fd_splen(s2)));
        S wp = fd_find_with(s2);
        if (wp > -1) {
            unsigned char ob[] = {' '};
            unsigned char nb[] = {'_'};
            return fd_b_repl(c, fd_ss_trim(fd_ssp_cut(s2, 0, wp)), ob, 1, nb, 1);
        }
        S sp = fd_find_sp(s2);
        if (sp > -1)
            return fd_ar_str(c, fd_ss_trim(fd_ssp_cut(s2, 0, sp)));
        return fd_ar_str(c, s2);
    }
    fd_Sp rest = fd_ss_trim(fd_ssp_cut(line, 5, (S)fd_splen(line)));
    S wp = fd_find_with(rest);
    unsigned char ob[] = {' '};
    unsigned char nb[] = {'_'};
    if (wp > -1)
        return fd_b_repl(c, fd_ss_trim(fd_ssp_cut(rest, 0, wp)), ob, 1, nb, 1);
    S sp = fd_find_sp(rest);
    if (sp > -1)
        return fd_b_repl(c, fd_ss_trim(fd_ssp_cut(rest, 0, sp)), ob, 1, nb, 1);
    return fd_b_repl(c, rest, ob, 1, nb, 1);
}

/* ---- tparams header branch (p7:1896); the non-header branch is
 * unreachable from this loop's only call site (the caller verified
 * fd_is_task_hdr on the same stripped line; _sov_trim is idempotent). ---- */
static U fd_b_tparams(fd_C0 *c, fd_Sp line)
{
    U lst = fd_ar_list(c, 8);
    fd_Sp s = fd_ss_trim(line); /* strip(line): idempotent on the trimmed span */
    if (!fd_is_task_hdr(s))
        return lst;
    fd_Sp s2 = fd_ss_trim(fd_ssp_cut(s, 0, (S)fd_splen(s) - 1));
    if (fd_pw_task(s2))
        s2 = fd_ss_trim(fd_ssp_cut(s2, 5, (S)fd_splen(s2)));
    S wp = fd_find_with(s2);
    fd_Sp p3;
    if (wp > -1) {
        p3 = fd_ss_trim(fd_ssp_cut(s2, wp + 6, (S)fd_splen(s2)));
    } else {
        S sp = fd_find_sp(s2);
        if (sp < 0)
            return lst;
        p3 = fd_ss_trim(fd_ssp_cut(s2, sp + 1, (S)fd_splen(s2)));
    }
    unsigned char cb[] = {','};
    unsigned char sb[] = {' '};
    unsigned char ab[] = {' ', 'a', 'n', 'd', ' '};
    U p = fd_b_repl(c, p3, cb, 1, sb, 1);
    p = fd_b_repl(c, fd_sp_of(p), ab, 5, sb, 1);
    fd_Sp ps = fd_sp_of(p);
    U n = fd_splen(ps);
    U start = 0;
    U i = 0;
    while (i < n) {
        if (ps.b[i] == 32) {
            fd_Sp one = fd_ss_trim(fd_ssp_cut(ps, (S)start, (S)i));
            if (fd_splen(one) > 0)
                lst = fd_ladd(c, lst, fd_ar_str(c, one));
            start = i + 1;
        }
        i++;
    }
    fd_Sp one = fd_ss_trim(fd_ssp_cut(ps, (S)start, (S)n));
    if (fd_splen(one) > 0)
        lst = fd_ladd(c, lst, fd_ar_str(c, one));
    return lst;
}

/* ---- blob-local membership hashes ---- */
static U fd_hash_bytes(const unsigned char *b, U n)
{
    U h = 1469598103934665603ULL;
    U i = 0;
    while (i < n) {
        h ^= b[i];
        h *= 1099511628211ULL;
        i++;
    }
    return h;
}
static int fd_hx_has(fd_C0 *c, fd_HX *x, U s)
{
    (void)c;
    if (x->cap == 0)
        return 0;
    fd_Sp v = fd_sp_of(s);
    U hh = fd_hash_bytes(v.b, fd_splen(v));
    U sl = hh & (x->cap - 1);
    while (x->h[sl] != 0) {
        if (x->h[sl] == s)
            return 1;
        fd_Sp w = fd_sp_of(x->h[sl]);
        if (fd_span_eq(v, w))
            return 1;
        sl = (sl + 1) & (x->cap - 1);
    }
    return 0;
}
static void fd_hx_rebuild(fd_C0 *c, fd_HX *x, U ncap)
{
    while (ncap < (x->n + 1) * 2)
        ncap *= 2;
    U *h = (U *)(void *)fd_ar_get(c, ncap * 8);
    U q = 0;
    while (q < ncap) {
        h[q] = 0;
        q++;
    }
    U i = 0;
    while (i < x->n) {
        U m = x->mem[i];
        fd_Sp v = fd_sp_of(m);
        U hh = fd_hash_bytes(v.b, fd_splen(v));
        U sl = hh & (ncap - 1);
        while (h[sl] != 0)
            sl = (sl + 1) & (ncap - 1);
        h[sl] = m;
        i++;
    }
    x->h = h;
    x->cap = ncap;
}
static void fd_hx_ins(fd_C0 *c, fd_HX *x, U s)
{
    if (x->cap < (x->n + 1) * 2)
        fd_hx_rebuild(c, x, x->cap ? x->cap * 2 : 16);
    if (x->n >= x->memcap) {
        U nc = x->memcap ? x->memcap * 2 : 16;
        U *m = (U *)(void *)fd_ar_get(c, nc * 8);
        U i = 0;
        while (i < x->n) {
            m[i] = x->mem[i];
            i++;
        }
        x->mem = m;
        x->memcap = nc;
    }
    fd_Sp v = fd_sp_of(s);
    U hh = fd_hash_bytes(v.b, fd_splen(v));
    U sl = hh & (x->cap - 1);
    while (x->h[sl] != 0)
        sl = (sl + 1) & (x->cap - 1);
    x->h[sl] = s;
    x->mem[x->n] = s;
    x->n++;
}

/* ---- fd_zz_g2 probe + per-global log write (raw syscalls) ----
 * Paths are per-byte stores (no initializer: a 16-byte initialized local
 * would become a .rodata template + PC32 relocation - the gate forbids
 * relocations, and objcopy -j .text would drop the bytes). */
static void fd_path_glog2(char *d)
{
    d[0] = '/'; d[1] = 't'; d[2] = 'm'; d[3] = 'p'; d[4] = '/';
    d[5] = 's'; d[6] = 'o'; d[7] = 'v'; d[8] = '_'; d[9] = 'g';
    d[10] = 'l'; d[11] = 'o'; d[12] = 'g'; d[13] = '2'; d[14] = 0;
}
static void fd_path_g2log(char *d)
{
    d[0] = '/'; d[1] = 't'; d[2] = 'm'; d[3] = 'p'; d[4] = '/';
    d[5] = 's'; d[6] = 'o'; d[7] = 'v'; d[8] = '_'; d[9] = 'g';
    d[10] = '2'; d[11] = '.'; d[12] = 'l'; d[13] = 'o'; d[14] = 'g';
    d[15] = 0;
}
static S fd_zz_g2(fd_C0 *c)
{
    if (c->g2v < 0) {
        char path[15];
        fd_path_glog2(path);
        S fd = fd_sys_open((U)(void *)path, 0, 0);
        c->g2v = 0;
        if (fd > 2) {
            fd_sys_close((U)fd);
            c->g2v = 1;
        }
    }
    return c->g2v;
}
static void fd_g2_write_name(fd_C0 *c, U gn)
{
    char path[16];
    fd_path_g2log(path);
    char nl = '\n';
    S fd = fd_sys_open((U)(void *)path, 1089, 438);
    U k = 0;
    while (PB(gn, k)) {
        fd_sys_write((U)fd, gn + k, 1);
        k++;
    }
    fd_sys_write((U)fd, (U)(void *)&nl, 1);
    fd_sys_close((U)fd);
}

static S fd_file_ln(fd_C0 *c, U li)
{
    S n = (S)li + 1;
    if (n > c->src_base)
        return n - c->src_base;
    return n;
}


#include "native_decl_facts.h"
static U fd_df_make(fd_C0 *c,U raw,fd_Sp original,U indent){
    fd_Sp line=fd_ss_trim(original);
    U text=(U)line.b;
    if(line.e!=original.e)text=fd_ar_str(c,line);
    DFRow *r=(DFRow*)fd_ar_get(c,sizeof(DFRow));
    r->raw=raw;r->line=text;r->length=fd_splen(line);r->indent=indent;
    if(c->span_known && raw==c->span_raw){
        r->colon=c->span_col==(U)-1?(U)-1:c->span_col-(U)(line.b-(const unsigned char*)raw);
    }else r->colon=(U)fd_b_find_col(line);
    fd_Sp effective=line;
    if(fd_splen(line)>=10 && line.b[0]=='i' && line.b[1]=='m' && line.b[2]=='m' &&
       line.b[3]=='u' && line.b[4]=='t' && line.b[5]=='a' && line.b[6]=='b' &&
       line.b[7]=='l' && line.b[8]=='e' && line.b[9]==' '){
        effective.b+=10;effective=fd_ss_trim(effective);
    }
    r->type_line=text+(U)(effective.b-line.b);r->type_length=fd_splen(effective);
    r->type_colon=effective.b==line.b?r->colon:(U)fd_b_find_col(effective);
    return (U)r;
}
/* ---- the loop ---- */

typedef struct {
    fd_C0 parser;
    U params, bodies, body_lns, task_lns, task_user, glob_names, sglob_names, tops, tops_lns, tops_users, in_t, cur, cur_ln, names_buf, names_n, li, facts, cur_facts;
    U raw_line,raw_length,raw_indent,raw_visual,raw_col,raw_marks,raw_info,raw_lead,raw_tail;
    U physical_lines,generated_lines;
} fd_FrontState;
static void fd_front_init(fd_FrontState *st,U tbl){
    fd_C0 *c=&st->parser;
    c->events_first=c->events_last=0;c->span_known=0;
    st->raw_line=0;st->physical_lines=0;st->generated_lines=0;
    c->tbl = (U *)(void *)tbl;
    c->arp = c->tbl + 7;
    c->are = c->tbl + 8;
    c->src_base = (S)c->tbl[10];
    c->kern_mode = c->tbl[11];
    c->need_priv = c->tbl[12];
    c->had_err = c->tbl[13];
    c->blank = c->tbl[14];
    c->g2v = -1;
    c->nh.h = 0; c->nh.cap = 0; c->nh.n = 0; c->nh.mem = 0; c->nh.memcap = 0;
    c->gh.h = 0; c->gh.cap = 0; c->gh.n = 0; c->gh.mem = 0; c->gh.memcap = 0;
    c->sh.h = 0; c->sh.cap = 0; c->sh.n = 0; c->sh.mem = 0; c->sh.memcap = 0;

    st->params = fd_ar_list(c, 8);
    st->bodies = fd_ar_list(c, 8);
    st->body_lns = fd_ar_list(c, 8);
    st->task_lns = fd_ar_list(c, 8);
    st->task_user = fd_ar_list(c, 8);
    st->glob_names = fd_ar_list(c, 8);
    st->sglob_names = fd_ar_list(c, 8);
    st->tops = fd_ar_list(c, 8);
    st->tops_lns = fd_ar_list(c, 8);
    st->tops_users = fd_ar_list(c, 8);
    st->in_t = 0;
    st->facts =fd_ar_list(c,8),st->cur_facts=fd_ar_list(c,8);
    st->cur = fd_ar_list(c, 8);
    st->cur_ln = fd_ar_list(c, 8);
    /* st->names_buf: pre-sized pcap = len + 8 (the source contract) */
    st->names_buf =fd_ar_list(c,8);
    st->names_n = 0;

    st->li = 0;

}
static void fd_front_line(fd_FrontState *st,U raw){
    fd_C0 *c=&st->parser;
    if(raw!=st->raw_line)st->generated_lines++;
        /* A column-zero comment changes no parser state. Preserve its
         * source-line position while avoiding scans for spans/colons. */
        if (raw && PB(raw, 0) == '#') {
            st->li++;
            return;
        }
        U c0n0;
        fd_Sp s;
        if(raw==st->raw_line){
            c0n0=PB(raw,st->raw_indent)==9?fd_b_nind(c,raw):st->raw_indent;
            s.b=(const unsigned char*)raw;s.e=s.b+st->raw_length;
        }else{
            c0n0=fd_b_nind(c,raw);s=fd_sp_of(raw);
        }
        c->span_raw=raw;c->span_length=fd_splen(s);c->span_col=(U)-1;
        c->span_known=raw==st->raw_line;
        if(c->span_known)c->span_col=st->raw_col;
        U th = 0;
        if (c0n0 == 0) {
            s = fd_ss_trim(s);
            if (c->need_priv == 0) {
                if (fd_eq_private(s))
                    c->need_priv = 1;
                else if (fd_pw_wipe(s))
                    c->need_priv = 1;
            }
            if (fd_is_task_hdr(s))
                th = 1;
        }
        if (th == 1) {
            if (st->in_t == 1) {
                st->bodies = fd_ladd(c, st->bodies, st->cur);
                st->facts = fd_ladd(c, st->facts, st->cur_facts);
                st->body_lns = fd_ladd(c, st->body_lns, st->cur_ln);
            }
            U tn = fd_b_tname(c, s);
            if (fd_hx_has(c, &c->nh, tn)) { /* zz_dup */
                fd_front_event(c, fd_H_PRINT, 2); /* Error: two with the same name */
                fd_front_event(c, fd_H_SPRINT, tn);
                fd_front_event(c, fd_H_SETERR, (U)fd_file_ln(c, st->li));
                fd_front_event(c, fd_H_ERRWHERE, 0);
                c->had_err = 1;
            }
            fd_hx_ins(c, &c->nh, tn);
            st->names_buf=fd_ladd(c,st->names_buf,tn);
            st->names_n++;
            /* st->params: tparams_g(th, s); th is 1 here */
            U tpl = fd_b_tparams(c, s);
            if (LLEN(tpl) > 7) {
                fd_front_event(c, fd_H_PRINT, 3); /* Error: too many parameters (7 max) */
                fd_front_event(c, fd_H_SPRINT, fd_b_tname(c, s));
                c->had_err = 1;
            }
            st->params = fd_ladd(c, st->params, tpl);
            U tu = 0;
            if ((S)st->li + 1 > c->src_base)
                tu = 1;
            st->task_user = fd_ladd(c, st->task_user, tu);
            st->task_lns = fd_ladd(c, st->task_lns, (U)fd_file_ln(c, st->li));
            st->cur = fd_ar_list(c, 8);
            st->cur_facts = fd_ar_list(c,8);
            st->cur_ln = fd_ar_list(c, 8);
            st->in_t = 1;
        } else {
            if (c0n0 == 0) {
                /* top-level non-header line: globals */
                U gok = 0;
                S gc = fd_b_find_col(s);
                if (fd_pw_hash(s)) {
                    gok = 0;
                    gc = -1;
                }
                if (gc > 0) {
                    if (gc < (S)fd_splen(s) - 1)
                        gok = 1;
                }
                if (gok == 1) {
                    U gn = c->blank;
                    if (fd_pw_alias(s)) {
                        fd_Sp rest = fd_ssp_cut(s, 4, (S)fd_splen(s));
                        S t = fd_b_find_sep(rest);
                        if (t > -1) {
                            unsigned char ob[] = {' '};
                            unsigned char nb[] = {'_'};
                            gn = fd_b_repl(c, fd_ss_trim(fd_ssp_cut(rest, 0, t)),
                                       ob, 1, nb, 1);
                        }
                    }
                    if (!fd_pw_alias(s)) { /* `if not` on starts(s,"<-- ") */
                        unsigned char ob[] = {' '};
                        unsigned char nb[] = {'_'};
                        gn = fd_b_repl(c, fd_ss_trim(fd_ssp_cut(s, 0, gc)),
                                   ob, 1, nb, 1);
                    }
                    if (gn && fd_splen(fd_sp_of(gn)) > 0) {
                        if (!fd_hx_has(c, &c->gh, gn)) { /* gn_lookup == -1 */
                            st->glob_names = fd_ladd(c, st->glob_names, gn);
                            fd_hx_ins(c, &c->gh, gn);
                            if (fd_zz_g2(c) == 1)
                                fd_g2_write_name(c, gn);
                            fd_Sp sgin9 = fd_ss_trim(
                                fd_ssp_cut(s, gc + 1, (S)fd_splen(s)));
                            if (sgin9.b < sgin9.e && sgin9.b[0] == 34) {
                                if (!fd_hx_has(c, &c->sh, gn)) {
                                    st->sglob_names = fd_ladd(c, st->sglob_names, gn);
                                    fd_hx_ins(c, &c->sh, gn);
                                }
                            }
                        } else {
                            U dupok = 1;
                            if (fd_dupok_name(fd_sp_of(gn)))
                                dupok = 0;
                            if (dupok == 1) {
                                fd_front_event(c, fd_H_PRINT, 4); /* Error: duplicate top-level definition */
                                fd_front_event(c, fd_H_SPRINT, gn);
                                fd_front_event(c, fd_H_SPRINT,
                                   fd_ar_str(c, fd_sp_trim_line(raw)));
                                S fln = fd_file_ln(c, st->li);
                                fd_front_event(c, fd_H_SETERR, (U)fln);
                                fd_front_event(c, fd_H_PRINTINT, (U)fln);
                                c->had_err = 1;
                            }
                        }
                        /* sa check (inside `if length(gn) > 0`) */
                        U sa = 0;
                        if (gc + 1 < (S)fd_splen(s)) {
                            fd_Sp grhs = fd_ss_trim(fd_ssp_cut(s, gc + 1, (S)fd_splen(s)));
                            unsigned char ob[] = {' '};
                            unsigned char nb[] = {'_'};
                            U gr = fd_b_repl(c, grhs, ob, 1, nb, 1);
                            if (fd_span_eq(fd_sp_of(gr), fd_sp_of(gn)))
                                sa = 1;
                        }
                        if (sa == 0) {
                            st->tops = fd_ladd(c, st->tops, raw);
                            st->tops_lns = fd_ladd(c, st->tops_lns, (U)fd_file_ln(c, st->li));
                            if ((S)st->li + 1 > c->src_base)
                                st->tops_users = fd_ladd(c, st->tops_users, 1);
                            else
                                st->tops_users = fd_ladd(c, st->tops_users, 0);
                        }
                    }
                }
                if (gok == 0) {
                    if (fd_splen(s) > 0) {
                        if (st->in_t == 1) {
                            if (fd_pw_use(s) == 0) {
                                if (fd_pw_hash(s) == 0) {
                                    fd_front_event(c, fd_H_PRINT, 5); /* Error: a statement inside a task must be indented */
                                    fd_front_event(c, fd_H_SPRINT, fd_ar_str(c, s));
                                    S fln = fd_file_ln(c, st->li);
                                    fd_front_event(c, fd_H_SETERR, (U)fln);
                                    fd_front_event(c, fd_H_PRINTINT, (U)fln);
                                    c->had_err = 1;
                                }
                            }
                        }
                    }
                }
            } else {
                /* indented line */
                if (c->need_priv == 0) {
                    unsigned pwb = PB(raw, c0n0);
                    U pwh = 0;
                    if (pwb == 112 || pwb == 119 || pwb == 9)
                        pwh = 1;
                    if (pwh == 1) {
                        fd_Sp pnl2 = fd_sp_strip_span(raw);
                        if (fd_eq_private(pnl2))
                            c->need_priv = 1;
                        else if (fd_pw_wipe(pnl2))
                            c->need_priv = 1;
                    }
                }
                if (st->in_t == 1) {
                    S law_handled = 0;
                    if (fd_pw_law(s)) { /* s == raw span here (dead in practice:
                                      * c0n0>0 implies s.b[0]==' ') */
                        law_handled = 1;
                        fd_Sp law_body = fd_ss_trim(fd_ssp_cut(s, 4, (S)fd_splen(s)));
                        U law_bln = fd_splen(law_body);
                        fd_Sp law_name;
                        {
                            unsigned char un[] = {'u', 'n', 'n', 'a', 'm', 'e', 'd'};
                            law_name.b = un;
                            law_name.e = un + 7;
                        }
                        fd_Sp law_cond = law_body;
                        if (law_bln > 0 && law_body.b[0] == 34) {
                            U law_q2 = 0;
                            U law_qi = 1;
                            while (law_qi < law_bln) {
                                if (law_body.b[law_qi] == 34) {
                                    if (law_q2 == 0)
                                        law_q2 = law_qi;
                                }
                                law_qi++;
                            }
                            if (law_q2 > 0) {
                                law_name = fd_ssp_cut(law_body, 1, (S)law_q2);
                                law_cond = fd_ss_trim(fd_ssp_cut(
                                    law_body, (S)(law_q2 + 1), (S)law_bln));
                            }
                        }
                        S law_sp = -1;
                        U law_ci = 0;
                        while (law_ci < law_bln) {
                            if (law_body.b[law_ci] == 32) {
                                if (law_sp < 0)
                                    law_sp = (S)law_ci;
                            }
                            law_ci++;
                        }
                        if (law_sp > 0) {
                            law_name = fd_ssp_cut(law_body, 0, law_sp);
                            law_cond = fd_ss_trim(
                                fd_ssp_cut(law_body, law_sp, (S)law_bln));
                        }
                        if (fd_splen(law_cond) == 0) {
                            fd_front_event(c, fd_H_PRINT, 6); /* Error: law expects a name and a condition */
                            law_handled = -1;
                        }
                        fd_Sp law_ind = fd_ssp_cut(fd_sp_of(raw), 0,
                                             (S)(fd_splen(fd_sp_of(raw)) - fd_splen(s)));
                        S law_ln = fd_file_ln(c, st->li);
                        st->cur = fd_ladd(c, st->cur, fd_ar_str(c, law_ind));
                        st->cur_ln = fd_ladd(c, st->cur_ln, (U)law_ln);
                        { /* ind + "if " + cond + " is 0" */
                            unsigned char a[] = {'i', 'f', ' '};
                            unsigned char b[] = {' ', 'i', 's', ' ', '0'};
                            fd_Sp sa_, sb_;
                            sa_.b = a; sa_.e = a + 3;
                            sb_.b = b; sb_.e = b + 5;
                            st->cur = fd_ladd(c, st->cur,
                                       fd_ar_cat4(c, law_ind, sa_, law_cond, sb_));
                        }
                        st->cur_ln = fd_ladd(c, st->cur_ln, (U)law_ln);
                        { /* ind + "    print \"" + "LAW VIOLATED: " + name + "\""
                           * (split at 11/14 bytes: >=16-byte initialized locals
                           * become .rodata templates + relocations) */
                            unsigned char a[] = {' ', ' ', ' ', ' ', 'p', 'r',
                                        'i', 'n', 't', ' ', '"'};
                            unsigned char b[] = {'L', 'A', 'W', ' ', 'V', 'I',
                                        'O', 'L', 'A', 'T', 'E', 'D', ':', ' '};
                            unsigned char q[] = {'"'};
                            fd_Sp sa_, sb_, sq_;
                            sa_.b = a; sa_.e = a + 11;
                            sb_.b = b; sb_.e = b + 14;
                            sq_.b = q; sq_.e = q + 1;
                            st->cur = fd_ladd(c, st->cur,
                                       fd_ar_cat3(c, fd_sp_of(fd_ar_cat3(c, law_ind, sa_, sb_)),
                                               law_name, sq_));
                        }
                        st->cur_ln = fd_ladd(c, st->cur_ln, (U)law_ln);
                        { /* ind + "    print " + i2s(ln) */
                            unsigned char a[] = {' ', ' ', ' ', ' ', 'p', 'r',
                                        'i', 'n', 't', ' '};
                            fd_Sp sa_;
                            sa_.b = a; sa_.e = a + 10;
                            st->cur = fd_ladd(c, st->cur, fd_ar_cat3(c, law_ind, sa_,
                                                        fd_sp_of(fd_b_i2s(c, law_ln))));
                        }
                        st->cur_ln = fd_ladd(c, st->cur_ln, (U)law_ln);
                        if (c->kern_mode == 1) {
                            { /* ind + "    as long as" + " 1 is 1" (split 14/7) */
                                unsigned char a[] = {' ', ' ', ' ', ' ', 'a', 's', ' ',
                                            'l', 'o', 'n', 'g', ' ', 'a', 's'};
                                unsigned char b[] = {' ', '1', ' ', 'i', 's', ' ', '1'};
                                fd_Sp sa_, sb_;
                                sa_.b = a; sa_.e = a + 14;
                                sb_.b = b; sb_.e = b + 7;
                                st->cur = fd_ladd(c, st->cur, fd_ar_cat3(c, law_ind, sa_, sb_));
                            }
                            st->cur_ln = fd_ladd(c, st->cur_ln, (U)law_ln);
                            { /* ind + "        hlt()" */
                                unsigned char a[] = {' ', ' ', ' ', ' ', ' ', ' ', ' ',
                                            ' ', 'h', 'l', 't', '(', ')'};
                                fd_Sp sa_;
                                sa_.b = a; sa_.e = a + 13;
                                st->cur = fd_ladd(c, st->cur, fd_ar_cat2(c, law_ind, sa_));
                            }
                            st->cur_ln = fd_ladd(c, st->cur_ln, (U)law_ln);
                        }
                        if (c->kern_mode == 0) {
                            { /* ind + "    sys_exit(" + "232)" (split 13/4) */
                                unsigned char a[] = {' ', ' ', ' ', ' ', 's', 'y', 's',
                                            '_', 'e', 'x', 'i', 't', '('};
                                unsigned char b[] = {'2', '3', '2', ')'};
                                fd_Sp sa_, sb_;
                                sa_.b = a; sa_.e = a + 13;
                                sb_.b = b; sb_.e = b + 4;
                                st->cur = fd_ladd(c, st->cur, fd_ar_cat3(c, law_ind, sa_, sb_));
                            }
                            st->cur_ln = fd_ladd(c, st->cur_ln, (U)law_ln);
                        }
                        /* starts(cut(raw,0,len(raw)-len(s)), "        ")
                         * sets dummy_dp - a no-op in the source; skipped */
                    }
                    if (law_handled == 0) {
                        st->cur = fd_ladd(c, st->cur, raw);
                        if(LLEN(ELEM(st->params,st->names_n-1))) st->cur_facts=fd_ladd(c,st->cur_facts,fd_df_make(c,raw,s,c0n0));
                        st->cur_ln = fd_ladd(c, st->cur_ln, (U)fd_file_ln(c, st->li));
                    }
                }
            }
        }

    st->li++;
}
static U fd_front_finish(fd_FrontState *st){
    fd_C0 *c=&st->parser;
    if (st->in_t == 1) {
        st->bodies = fd_ladd(c, st->bodies, st->cur);
        st->facts = fd_ladd(c, st->facts, st->cur_facts);
        st->body_lns = fd_ladd(c, st->body_lns, st->cur_ln);
    }

    DFHeader *fh=(DFHeader*)fd_ar_get(c,sizeof(DFHeader));
    fh->magic=DF_MAGIC;fh->names=st->names_buf;fh->params=st->params;fh->bodies=st->bodies;fh->rows=st->facts;
    U return_facts=fd_ar_list(c,st->names_n+1);
    for(U f=0;f<st->names_n;f++){
        U fr=f<LLEN(st->facts)?ELEM(st->facts,f):0;
        return_facts=fd_ladd(c,return_facts,(U)df_ret_scan(fr,ELEM(st->bodies,f),ELEM(st->params,f)));
    }
    fh->returns=return_facts;c->tbl[31]=(U)fh;c->tbl[9]=2;
    /* publish */
    c->tbl[20] = st->names_buf;
    c->tbl[21] = st->params;
    c->tbl[22] = st->bodies;
    c->tbl[23] = st->body_lns;
    c->tbl[24] = st->task_lns;
    c->tbl[25] = st->task_user;
    c->tbl[26] = st->glob_names;
    c->tbl[27] = st->sglob_names;
    c->tbl[28] = st->tops;
    c->tbl[29] = st->tops_lns;
    c->tbl[30] = st->tops_users;
    c->tbl[12] = c->need_priv;
    c->tbl[13] = c->had_err;

    c->tbl[16]=st->physical_lines;c->tbl[17]=st->generated_lines;c->tbl[18]=st->li;
    for(U p=c->events_first;p;p=*(U*)p)
        ((F1)c->tbl[*(U*)(p+8)])(*(U*)(p+16));
    return 1;
}

static U front_record_push(fd_FrontState *st,U line){fd_front_line(st,line);return 0;}

#undef LLEN
#undef ELEM
#undef PB
/* Native cx_read: the compact-form reader, C port with fused scanners
 * (C1 attack, first blob).  Byte-exact mirror of the interpreted cx_read in
 * compiler.sov: same two loops, same quote/block state machine, same helper
 * calls in the same left-to-right order.  The per-line leaf scanners
 * (sg_marks/sg_sqok/sg_ind/sg_trim/cx_info/cx_probe/look/find_col/sg_stmt/
 * sg_unparen/sg_bare/sg_word/sg_num/sg_thresh/sg_qend/_sov_str_eq/digitb)
 * are fused as static C mirrors so a line costs one pass instead of a chain
 * of indirect calls; the allocating helpers (lines_of, sg_cuts, sg_exp_push,
 * u2_conv, sg_sq2, sg_cat*, str_cat, cut, strip, sg_lists, sg_one, sg_cmp,
 * sg_toks, sg_pad3, sg_ph, sg_sub, sg_sp, sg_digits, print, fail) stay
 * table calls with the Sovren ABI (args rdi,rsi,rdx,rcx,r8,r9,r10; rax).
 * The interpreted body stays the portable reference for every other build;
 * this blob is planted only for the self-hosted compiler (nat_gate).
 * Table layout mirrors cx_tbl_init in compiler.sov: slot n at byte n*8,
 * slot 0 = slot count.  Needles/messages are stack-built byte arrays, so the
 * blob carries no .rodata and no relocations.
 * Lists are [cap@0][len@8][elems@16]; strings are NUL-terminated with
 * length(x) = x<4096 ? 0 : strlen(x), matching the runtime tasks.
 * No external symbols, no relocations, no static mutable state.
 */
#include <stdint.h>
typedef uint64_t U;
typedef U (*F0)(void);
typedef U (*F1)(U);
typedef U (*F2)(U,U);
typedef U (*F3)(U,U,U);
typedef U (*F4)(U,U,U,U);
typedef U (*F5)(U,U,U,U,U);

enum {
 T_LINES=1, T_LNEW=2, T_LADD=3, T_ALLOC=4, T_SQ2=5, T_CAT4=6, T_CAT5=7,
 T_TOKS=8, T_STRCAT=9, T_PAD3=10, T_PH=11, T_SUB=12, T_CUT=13, T_STRIP=14,
 T_LISTS=15, T_ONE=16, T_CMP=17, T_SP=18, T_DIGITS=19, T_PRINT=20, T_FAIL=21
};

static inline U t0(U *t, U i){ return ((F0)t[i])(); }
static inline U t1(U *t, U i, U a){ return ((F1)t[i])(a); }
static inline U t2(U *t, U i, U a, U b){ return ((F2)t[i])(a,b); }
static inline U t3(U *t, U i, U a, U b, U c){ return ((F3)t[i])(a,b,c); }
static inline U t4(U *t, U i, U a, U b, U c, U d){ return ((F4)t[i])(a,b,c,d); }
static inline U t5(U *t, U i, U a, U b, U c, U d, U e){ return ((F5)t[i])(a,b,c,d,e); }

#define MISS ((U)-1)
#define LLEN(x) (*(U*)((x)+8))
#define ELEM(x,i) (*(U*)((x)+16+(U)(i)*8))
#define PB(s,i) (*(const unsigned char*)((s)+(U)(i)))

static inline U xstrlen(const unsigned char *s){ U n=0; while (s[n]) n++; return n; }
static inline U slen(U s){ return s<4096 ? 0 : xstrlen((const unsigned char*)s); }

/* cfind1: first index of byte ch in the NUL-terminated t, else -1 */
static U cfind1(const unsigned char *t, unsigned ch){
    if (!t) return MISS;
    for (U i=0; t[i]; i++) if (t[i]==ch) return i;
    return MISS;
}
/* look: _sov_find_text semantics - first occurrence of NUL-terminated needle,
 * else -1; empty needle answers 0; the verify mismatches at the haystack NUL */
static U xf_look(const unsigned char *s, const unsigned char *nd){
    if (!nd) return MISS;
    U nl=0; while (nd[nl]) nl++;
    if (nl==0) return 0;
    if (!s) return MISS;
    for (U i=0; s[i]; i++){
        if (s[i]==nd[0]){
            U j=1;
            while (j<nl && s[i+j] && s[i+j]==nd[j]) j++;
            if (j==nl) return i;
        }
    }
    return MISS;
}
/* _sov_str_eq: null==null 1, mixed null 0, else content equality */
static int xstreq(const unsigned char *a, const unsigned char *b){
    if (!a && !b) return 1;
    if (!a || !b) return 0;
    U i=0;
    while (a[i]==b[i]){ if (!a[i]) return 1; i++; }
    return 0;
}
/* sg_marks: bit0 ";;", bit1 '>', bit2 apostrophe - one pass, same answer
 * as cfind1(62)+cfind1(39)+look(";;") (each bit is an existence test) */
static U marks(const unsigned char *l){
    U mk=0; int prev=0;
    for (U i=0; l[i]; i++){
        unsigned b=l[i];
        if (b==62) mk|=2;
        if (b==39) mk|=4;
        if (b==59){ if (prev) mk|=1; prev=1; } else prev=0;
    }
    return mk;
}
/* sg_sqok: quote/escape/comment-aware apostrophe-squash admissibility */
static U sqok(const unsigned char *l){
    U n=xstrlen(l), k=0, dq=0, sq=0;
    while (k<n){
        unsigned b=l[k];
        if (b==92){ k++; }
        else {
            if (dq==1){ if (b==34) dq=0; }
            else {
                if (sq==1){ if (b==39) sq=0; }
                else {
                    if (b==35) k=n;
                    if (b!=35){
                        if (b==34) dq=1;
                        if (b==39) sq=1;
                    }
                }
            }
        }
        k++;
    }
    if (dq==1) return 0;
    if (sq==1) return 0;
    return 1;
}
/* sg_ind: leading blanks (32=+1, 9=+4) */
static U ind_of(const unsigned char *l){
    U n=0, k=0, ln=xstrlen(l);
    while (k<ln){
        unsigned b=l[k];
        if (b==32) n++;
        if (b==9) n+=4;
        if (b!=32 && b!=9) k=ln;
        k++;
    }
    return n;
}
/* bump arena for the blob's fresh strings: they flow into the line list
 * and live for the whole compile (cx_read runs once per compile), matching
 * the cut_arena lifetime model. Grown via the table's _sov_heap_alloc. */
#define AR_CHUNK 1048576
/* an oversized request (a line/statement list growth past 1 MiB, e.g.
 * the 131k-line vars4m shape needs 16+131072*8 bytes) must get its own
 * chunk of the full size: the old fixed-AR_CHUNK allocation left the
 * object's tail past the chunk end and the element writes walked off
 * into the allocator's guard page (the >65536-live-locals wall). */
static U ar_grow(U *tbl, U *arp, U *are, U n){
    U want = AR_CHUNK;
    if (want < n)
        want = n;
    U p = t1(tbl, T_ALLOC, want);
    *arp = p; *are = p + want;
    return p;
}
static inline U ar_get(U *tbl, U *arp, U *are, U n){
    if (*arp + n > *are) ar_grow(tbl, arp, are, n);
    U p = *arp; *arp = p + n; return p;
}
/* copy s[a..b) into the arena, NUL-terminated */
static U ar_slice(U s, U a, U b, U *tbl, U *arp, U *are){
    U n = b - a;
    U d = ar_get(tbl, arp, are, n + 1);
    for (U i = 0; i < n; i++) *(unsigned char*)(d + i) = *(const unsigned char*)(s + a + i);
    *(unsigned char*)(d + n) = 0;
    return d;
}
/* cat of up to five pieces into one arena string (sg_cat2/4/5 content) */
static U ar_cat(U *tbl, U *arp, U *are, U a, U la, U b, U lb, U c, U lc, U d, U ld, U e, U le){
    U buf = ar_get(tbl, arp, are, la + lb + lc + ld + le + 1);
    U w = 0;
    const unsigned char *ps[5]; U ls[5]; U np = 0;
    if (la) { ps[np]=(const unsigned char*)a; ls[np]=la; np++; }
    if (lb) { ps[np]=(const unsigned char*)b; ls[np]=lb; np++; }
    if (lc) { ps[np]=(const unsigned char*)c; ls[np]=lc; np++; }
    if (ld) { ps[np]=(const unsigned char*)d; ls[np]=ld; np++; }
    if (le) { ps[np]=(const unsigned char*)e; ls[np]=le; np++; }
    for (U k = 0; k < np; k++){
        for (U i = 0; i < ls[k]; i++) *(unsigned char*)(buf + w + i) = ps[k][i];
        w += ls[k];
    }
    *(unsigned char*)(buf + w) = 0;
    return buf;
}
/* sg_sp content: n spaces, NUL-terminated (arena); "" for n<1 */
static U spc(U n, U *tbl, U *arp, U *are){
    U buf = ar_get(tbl, arp, are, n + 1);
    for (U i = 0; i < n; i++) *(unsigned char*)(buf + i) = 32;
    *(unsigned char*)(buf + n) = 0;
    return buf;
}

/* inline _sov_list_add: fast path in place, grow via a fresh 2x copy
 * (content-identical list; the mmap-extend trick is _sov_list_add_slow's
 * private optimization and is not observable through the list contents) */
static inline U ladd(U lst, U item, U *tbl, U *arp, U *are){
    if (lst){
        U ln = *(U*)(lst + 8);
        U cap = *(U*)(lst);
        if (ln < cap){
            *(U*)(lst + 16 + ln * 8) = item;
            *(U*)(lst + 8) = ln + 1;
            return lst;
        }
    }
    /* slow path: grow (cap*2 like _sov_list_add_slow; empty lists get the
     * _sov_list_new shape, cap 24) */
    U cap = 24, len = 0;
    if (lst){ cap = *(U*)(lst); len = *(U*)(lst + 8); if (cap < 24) cap = 24; }
    U nc = cap * 2;
    U b = ar_get(tbl, arp, are, 16 + nc * 8);
    *(U*)(b) = nc;
    *(U*)(b + 8) = len;
    for (U i = 0; i < len; i++) *(U*)(b + 16 + i * 8) = *(U*)(lst + 16 + i * 8);
    *(U*)(b + 16 + len * 8) = item;
    *(U*)(b + 8) = len + 1;
    return b;
}
/* inline _sov_list_new ([cap=24][len=0], same as the runtime task) */
static inline U lnew(U *tbl, U *arp, U *are){
    U b = ar_get(tbl, arp, are, 208);
    *(U*)(b) = 24;
    *(U*)(b + 8) = 0;
    return b;
}
/* cut: cut_full content - interior pointer when b==length(t), arena copy
 * when both bounds are interior (same answer as the runtime task) */
static U cutf(U t, U a, U b, U *tbl, U *arp, U *are){
    U tn = slen(t);
    if (b == tn){
        if (a != MISS){
            if (a <= b) return t + a;
        }
    }
    if (a != MISS){
        if (b >= a){
            if (b <= tn){
                return ar_slice(t, a, b, tbl, arp, are);
            }
        }
    }
    return t3(tbl, T_CUT, t, a, b);
}
/* strip: _sov_trim content - strips leading/trailing " \t\n\r"; identity
 * or interior pointer when clean, arena copy when trimmed at either end */
static U stripf(U t, U *tbl, U *arp, U *are){
    if (t == 0) return 0;
    U n = slen(t);
    const unsigned char *s = (const unsigned char*)t;
    U a = 0;
    while (a < n){
        unsigned c = s[a];
        if (c == 32 || c == 9 || c == 10 || c == 13) a++;
        else break;
    }
    U b = n;
    while (b > a){
        unsigned c = s[b-1];
        if (c == 32 || c == 9 || c == 10 || c == 13) b--;
        else break;
    }
    if (a == 0 && b == n) return t;
    return ar_slice(t, a, b, tbl, arp, are);
}
/* sg_toks: space-separated pieces (arena copies via cutf content) */
static U toksf(U t, U *tbl, U *arp, U *are){
    U out = lnew(tbl, arp, are);
    U n = slen(t);
    const unsigned char *s = (const unsigned char*)t;
    U i = 0, st = MISS;
    while (i < n){
        unsigned c = s[i];
        if (c == 32){
            if (st != MISS){
                out = ladd(out, cutf(t, st, i, tbl, arp, are), tbl, arp, are);
                st = MISS;
            }
        } else {
            if (st == MISS) st = i;
        }
        i++;
    }
    if (st != MISS) out = ladd(out, cutf(t, st, n, tbl, arp, are), tbl, arp, are);
    return out;
}

/* sg_trim: strip bytes < 33 at both ends; interior pointer when the tail is
 * clean, cut() (allocating) only when trailing bytes need removal */
static U triml(U l, U *tbl, U *arp, U *are){
    U n=slen(l), t0=0;
    while (t0<n && PB(l,t0)<33) t0++;
    if (t0==n) return l+t0;
    U t1=n;
    while (t1>t0 && PB(l,t1-1)<33) t1--;
    if (t1==n) return l+t0;
    return cutf(l,t0,t1,tbl,arp,are);
}
/* cx_info: bits 1 last58, 2 " = " at/after indent, 4 first ": ", 8 second,
 * 16 " != ", 32 " isnt ", 64 first trimmed byte is a digit */
static U cxinfo(const unsigned char *l){
    U r=0, n=xstrlen(l);
    long long e=(long long)n-1; int e58=0;
    while (e>-1){
        if (e58==0){
            unsigned eb=l[e];
            if (eb>32){ e58=1; if (eb==58) r|=1; }
            else e--;
        }
        if (e58==1) e=-1;
    }
    U lead=0;
    while (lead<n && l[lead]<33) lead++;
    if (lead<n){
        unsigned fb=l[lead];
        if (fb>47 && fb<58) r|=64;
    }
    for (U i=0;i<n;i++){
        unsigned c=l[i];
        if (c==58){
            if (PB(l,i+1)==32){
                if ((r&4)==4) r|=8;
                else r|=4;
            }
        }
        if (c==61){
            if (i>lead){
                if (PB(l,i-1)==32 && PB(l,i+1)==32) r|=2;
            }
        }
        if (c==33){
            if (i>0){
                if (PB(l,i-1)==32 && PB(l,i+1)==61 && PB(l,i+2)==32) r|=16;
            }
        }
        if (c==105){
            if (i>0){
                if (PB(l,i-1)==32 && PB(l,i+1)==115 && PB(l,i+2)==110 && PB(l,i+3)==116 && PB(l,i+4)==32) r|=32;
            }
        }
    }
    return r;
}
/* cx_probe: bits 1 first ": ", 2 second, 4 " != ", 8 " isnt " */
static U cxprobe(const unsigned char *l){
    U r=0, n=xstrlen(l);
    for (U i=0;i<n;i++){
        unsigned c=l[i];
        if (c==58){
            if (PB(l,i+1)==32){
                if ((r&1)==1) r|=2;
                else r|=1;
            }
        }
        if (c==33){
            if (i>0){
                if (PB(l,i-1)==32 && PB(l,i+1)==61 && PB(l,i+2)==32) r|=4;
            }
        }
        if (c==105){
            if (i>0){
                if (PB(l,i-1)==32 && PB(l,i+1)==115 && PB(l,i+2)==110 && PB(l,i+3)==116 && PB(l,i+4)==32) r|=8;
            }
        }
    }
    return r;
}
/* find_col / find_col_q: first ':' outside double quotes, else -1 */
static U findcol_q(const unsigned char *t){
    U n=xstrlen(t), i=0, ins=0;
    while (i<n){
        unsigned b=t[i];
        if (ins==1){
            if (b==92) i++;
            else { if (b==34) ins=0; }
        } else {
            if (b==34) ins=1;
            else { if (b==58) return i; }
        }
        i++;
    }
    return MISS;
}
static U findcol(const unsigned char *t){
    if (cfind1(t,34)==MISS) return cfind1(t,58);
    return findcol_q(t);
}
/* sg_stmt: 1 iff a ': ' occurs outside quotes before the last byte */
static U stmtl(const unsigned char *t){
    if (cfind1(t,58)==MISS) return 0;
    U ep=findcol(t);
    if (ep!=MISS){
        if (ep<xstrlen(t)-1){
            if (PB(t,ep+1)==32) return 1;
        }
    }
    return 0;
}
/* sg_unparen: cut "(x)" to "x" */
static U unparen(U t, U *tbl, U *arp, U *are){
    if (PB(t,0)!=40) return t;
    if (slen(t)>1){
        if (PB(t,slen(t)-1)==41) return cutf(t,1,slen(t)-1,tbl,arp,are);
    }
    return t;
}
/* sg_bare: 1 iff no space and nonempty */
static U bare(const unsigned char *t){
    if (PB(t,0)==0) return 0;
    for (U k=0;;k++){
        unsigned b=t[k];
        if (b==0) return 1;
        if (b==32) return 0;
    }
}
/* sg_word: first byte _/A-Z/a-z, all bytes word chars */
static U wordok(const unsigned char *t){
    unsigned c0=PB(t,0);
    if (c0==0) return 0;
    int ok0=(c0==95)||(c0>64&&c0<91)||(c0>96&&c0<123);
    if (!ok0) return 0;
    U tn=xstrlen(t);
    for (U k=0;k<tn;k++){
        unsigned b=t[k];
        int ok=(b==95)||(b>47&&b<58)||(b>64&&b<91)||(b>96&&b<123);
        if (!ok) return 0;
    }
    return 1;
}
/* sg_num: nonempty all-digits */
static U numok(const unsigned char *t){
    U n=xstrlen(t);
    if (n==0) return 0;
    for (U i=0;i<n;i++){
        unsigned b=t[i];
        if (b<48) return 0;
        if (b>57) return 0;
    }
    return 1;
}
/* sg_thresh: "blank", or optionally '-'-led digits */
static U thresh(const unsigned char *t, const unsigned char *blankw){
    if (xstreq(t,blankw)) return 1;
    U n=xstrlen(t);
    if (n==0) return 0;
    U k=0;
    if (PB(t,0)==45) k=1;
    if (k==n) return 0;
    U d=1;
    while (k<n){
        unsigned b=t[k];
        if (b<48) d=0;
        if (b>57) d=0;
        k++;
    }
    return d;
}
/* sg_qend: string-state after this line (1 = ends inside quotes) */
static U qend(const unsigned char *l, U inp){
    if (cfind1(l,34)==MISS) return inp;
    U ins=inp, i=0, n=xstrlen(l);
    while (i<n){
        unsigned b=l[i];
        if (b==92) i++;
        else { if (b==34) ins=1-ins; }
        i++;
    }
    return ins;
}
static inline int digitb(unsigned b){ return b>=48 && b<=57; }
/* _sov_starts_with: s null 0, p null 1, else prefix test (s may end first -> 0) */
static int sw_startswith(const unsigned char *s, const unsigned char *p){
    if (!s) return 0;
    if (!p) return 1;
    for (U i=0;;i++){
        unsigned cp=p[i];
        if (!cp) return 1;
        if (s[i]!=cp) return 0;
    }
}

/* sg_starts_at: does the prefix sit at offset a of t (scan only) */
static int starts_at(const unsigned char *t, U a, const unsigned char *p){
    for (U k=0;;k++){
        unsigned cp=p[k];
        if (!cp) return 1;
        if (t[a+k]!=cp) return 0;
    }
}
/* sg_seg: sp(ind) + s[a..b) in one allocation (spaces written inline,
 * matching sg_sp+memcpy content; the sg_sp intermediate alloc is gone) */
static U seg(U s, U a, U b, U ind, U *tbl, U *arp, U *are){
    U sn=b-a;
    U buf=ar_get(tbl,arp,are,ind+sn+1);
    for (U i=0;i<ind;i++) *(unsigned char*)(buf+i)=32;
    for (U i=0;i<sn;i++) *(unsigned char*)(buf+ind+i)=*(const unsigned char*)(s+a+i);
    *(unsigned char*)(buf+ind+sn)=0;
    return buf;
}
/* sg_cat2(sg_sp(ind), t) content: ind spaces + t in one arena string */
static U cat_sp(U ind, U t, U *tbl, U *arp, U *are){
    U tn=slen(t);
    U buf=ar_get(tbl,arp,are,ind+tn+1);
    for (U i=0;i<ind;i++) *(unsigned char*)(buf+i)=32;
    for (U i=0;i<tn;i++) *(unsigned char*)(buf+ind+i)=*(const unsigned char*)(t+i);
    *(unsigned char*)(buf+ind+tn)=0;
    return buf;
}
/* sg_exp_push: one line of the long form - arrow split, same verdict as the
 * interpreted body (header 'if '/'as long as ', non-empty halves; note the
 * source's `if b1 > b0` line has an empty body, so the k-probes gate on
 * a1 > ah alone, exactly as written) */
static U exp_push(U out, U l, U ind, U keep, U *tbl, U *arp, U *are,
                  const unsigned char *nd_arr, const unsigned char *nd_if,
                  const unsigned char *nd_al){
    const unsigned char *lc=(const unsigned char*)l;
    if (cfind1(lc,62)==MISS){
        if (keep==1) return ladd(out,l,tbl,arp,are);
        U t=l;
        if (PB(l,0)<33) t=triml(l,tbl,arp,are);
        U c2=cat_sp(ind,t,tbl,arp,are);
        return ladd(out,c2,tbl,arp,are);
    }
    U t=l;
    if (PB(l,0)<33) t=triml(l,tbl,arp,are);
    const unsigned char *tc=(const unsigned char*)t;
    U pp=xf_look(tc,nd_arr);
    if (pp!=MISS){
        U a0=0, ah=pp;
        while (a0<pp){ if (tc[a0]<33) a0++; else { ah=a0; a0=pp; } }
        U a1=pp, ad=0;
        while (!ad){ if (a1>ah){ if (tc[a1-1]<33) a1--; else ad=1; } else ad=1; }
        U b0=pp+4, bn=slen(t), bh=b0;
        while (bh<bn){ if (tc[bh]<33) bh++; else { b0=bh; bh=bn; } }
        U b1=bn; ad=0;
        while (!ad){ if (b1>b0){ if (tc[b1-1]<33) b1--; else ad=1; } else ad=1; }
        if (a1>ah){
            int k1=starts_at(tc,ah,nd_if);
            int k2=0;
            if (k1==0) k2=starts_at(tc,ah,nd_al);
            if (k1==1 || k2==1){
                U g1=seg(t,ah,a1,ind,tbl,arp,are);
                out=ladd(out,g1,tbl,arp,are);
                U g2=seg(t,b0,b1,ind+4,tbl,arp,are);
                out=ladd(out,g2,tbl,arp,are);
                return out;
            }
        }
    }
    if (keep==1) return ladd(out,l,tbl,arp,are);
    U c2=cat_sp(ind,t,tbl,arp,are);
    return ladd(out,c2,tbl,arp,are);
}
/* u2_conv: chained one-liner arrows, one more split per piece */
static U u2conv(U c, U *tbl, U *arp, U *are,
                const unsigned char *nd_arr, const unsigned char *nd_if,
                const unsigned char *nd_al){
    U cn=LLEN(c);
    if (cn<2) return c;
    U cx=lnew(tbl,arp,are);
    for (U ck=0;ck<cn;ck++){
        U cp=ELEM(c,ck);
        if (cfind1((const unsigned char*)cp,62)!=MISS){
            U nl=lnew(tbl,arp,are);
            U ui=ind_of((const unsigned char*)cp);
            U ct=exp_push(nl,cp,ui,1,tbl,arp,are,nd_arr,nd_if,nd_al);
            if (LLEN(ct)==2){
                cx=ladd(cx,ELEM(ct,0),tbl,arp,are);
                cx=ladd(cx,ELEM(ct,1),tbl,arp,are);
            } else {
                cx=ladd(cx,cp,tbl,arp,are);
            }
        } else {
            cx=ladd(cx,cp,tbl,arp,are);
        }
    }
    return cx;
}
/* sg_cut_at: next unquoted ';;' at/after start (-1 none) */
static U cut_at(const unsigned char *l, U start){
    U n=xstrlen(l), k=start, dq=0, sq=0, go=0;
    while (k<n){
        unsigned b=l[k];
        go=1;
        if (b==92){ go=0; k++; }
        if (go==1){
            if (b==34){ if (dq==1) dq=0; else if (sq==0) dq=1; }
        }
        if (go==1){
            if (b==39){ if (sq==1) sq=0; else if (dq==0) sq=1; }
        }
        if (go==1){
            if (b==59){
                if (dq==0 && sq==0){
                    if (k+1<n){
                        if (l[k+1]==59) return k;
                    }
                }
            }
        }
        k++;
    }
    return MISS;
}
/* sg_cuts: split at unquoted ';;' (cut() arena pieces stay table calls) */
static U cuts(U l, U *tbl, U *arp, U *are){
    U out=lnew(tbl,arp,are);
    U n=slen(l);
    U start=0;
    U k=cut_at((const unsigned char*)l,start);
    while (k!=MISS){
        U cu=cutf(l,start,k,tbl,arp,are);
        out=ladd(out,cu,tbl,arp,are);
        start=k+2;
        k=cut_at((const unsigned char*)l,start);
    }
    U cu=cutf(l,start,n,tbl,arp,are);
    out=ladd(out,cu,tbl,arp,are);
    return out;
}

/* twin entry: rdi=source, rsi=cx_tbl (fn _sov_cx_read) */
static U front_records_native(const unsigned char *source, U *tbl,U parser_tbl)
{
    /* stack-built needles/messages: content identical to the interpreted
     * literals, no .rodata, no relocations */
    const unsigned char nd_apos[]={'\'',0};
    const unsigned char nd_eq[]={' ','=',' ',0};
    const unsigned char nd_arr[]={' ','-','>',' ',0};
    const unsigned char nd_if[]={'i','f',' ',0};
    const unsigned char nd_al[]={'a','s',' ','l','o','n','g',' ','a','s',' ',0};
    const unsigned char nd_cs[]={':',' ',0};
    const unsigned char nd_hash[]={'#',0};
    const unsigned char nd_usec[]={'u','s','e',':',0};
    const unsigned char nd_prtc[]={'p','r','i','n','t',':',0};
    const unsigned char nd_emc[]={'e','m','i','t',':',0};
    const unsigned char nd_e4c[]={'e','m','i','t','4',':',0};
    const unsigned char nd_e8c[]={'e','m','i','t','8',':',0};
    const unsigned char nd_uses[]={'u','s','e',' ',0};
    const unsigned char nd_prts[]={'p','r','i','n','t',' ',0};
    const unsigned char nd_ems[]={'e','m','i','t',0};
    const unsigned char nd_e4s[]={'e','m','i','t','4',0};
    const unsigned char nd_e8s[]={'e','m','i','t','8',0};
    const unsigned char nd_lp[]={'(',0};
    const unsigned char nd_rp[]={')',0};
    const unsigned char nd_cq[]={':',' ','"',0};
    const unsigned char nd_q[]={'"',0};
    const unsigned char nd_cm[]={',',' ',0};
    volatile const unsigned char nd_emp[]={0};
    const unsigned char nd_blank[]={'b','l','a','n','k',0};
    unsigned char nd_err[72];
    *(U*)(nd_err+0) = 0x61203a726f727245ULL;
    *(U*)(nd_err+8) = 0x672065756c617620ULL;
    *(U*)(nd_err+16) = 0x65656e2070756f72ULL;
    *(U*)(nd_err+24) = 0x6f206f7774207364ULL;
    *(U*)(nd_err+32) = 0x6e2065726f6d2072ULL;
    *(U*)(nd_err+40) = 0x7277203b73656d61ULL;
    *(U*)(nd_err+48) = 0x20656e6f20657469ULL;
    *(U*)(nd_err+56) = 0x72696420656d616eULL;
    *(U*)(nd_err+64) = 0x000000796c746365ULL;

    fd_FrontState parser;
    fd_front_init(&parser,parser_tbl);
    U source_len=slen((U)source),position=0;
    U owned=t1(tbl,T_ALLOC,source_len+8);
    U u_qskip=0; /* Apostrophe existence is carried by each physical record. */
    U arp = 0, are = 0;
    U out = lnew(tbl, &arp, &are);
    U sls = lnew(tbl, &arp, &are);
    U u2_scratch = 0;
    U ins = 0, blk = 0, bind = 0;
    U bval = 0, bfn = 0, bhd = 0, btgt = 0;
    U g3n = 0;

    while(position<source_len){
        U start=position,spaces=0,visual=0,space_run=1,visual_run=1,lead=(U)-1;
        U mk=0,info=0,quoted=0,escaped=0,col=(U)-1,arrow=0;
        while(position<source_len && source[position]!=10){
            unsigned b=source[position];U i=position-start;
            /* Identifiers and numeric atoms have no structural punctuation.
             * Scan their span once, rather than testing every character for
             * each compact-form marker and quote/colon rule. */
            if((b>=48&&b<=57)||(b>=65&&b<=90)||(b>=97&&b<=122)||b==95||b==46){
                if(space_run)space_run=0;if(visual_run)visual_run=0;
                if(lead==(U)-1){lead=i;if(b>=48&&b<=57)info|=64;}
                U token=position;
                do{
                    *(unsigned char*)(owned+position)=source[position];position++;
                    if(position>=source_len)break;
                    b=source[position];
                }while((b>=48&&b<=57)||(b>=65&&b<=90)||(b>=97&&b<=122)||b==95||b==46);
                U token_length=position-token;
                if(token_length==4 && token>start && source[token-1]==32 &&
                   source[token]==105 && source[token+1]==115 && source[token+2]==110 && source[token+3]==116 &&
                   source[position]==32)info|=32;
                info&=~(U)1;parser.raw_tail=position-start;
                escaped=0;
                continue;
            }
            *(unsigned char*)(owned+position)=b;
            if(space_run){if(b==32)spaces++;else space_run=0;}
            if(visual_run){if(b==32)visual++;else if(b==9)visual+=4;else visual_run=0;}
            if(lead==(U)-1 && b>32){lead=i;if(b>=48&&b<=57)info|=64;}
            if(b>32){info=(info&~(U)1)|(b==58);parser.raw_tail=i+1;}
            if(b==62){mk|=2;if(i>=2 && source[position-2]==32 && source[position-1]==45 && source[position+1]==32)arrow=1;}
            if(b==39)mk|=4;
            if(b==59 && i && source[position-1]==59)mk|=1;
            if(b==58 && source[position+1]==32){if(info&4)info|=8;else info|=4;}
            if(b==61 && lead!=(U)-1 && i>lead && source[position-1]==32 && source[position+1]==32)info|=2;
            if(b==33 && i && source[position-1]==32 && source[position+1]==61 && source[position+2]==32)info|=16;
            if(b==105 && i && source[position-1]==32 && source[position+1]==115 && source[position+2]==110 && source[position+3]==116 && source[position+4]==32)info|=32;
            if(escaped)escaped=0;
            else if(quoted){if(b==92)escaped=1;else if(b==34)quoted=0;}
            else if(b==34)quoted=1;
            else if(b==58 && col==(U)-1)col=i;
            position++;
        }
        *(unsigned char*)(owned+position)=0;
        if(position<source_len)position++;
        U q=owned+start;
        parser.raw_line=q;parser.raw_length=position-start;
        if(position && source[position-1]==10)parser.raw_length--;
        parser.raw_indent=spaces;parser.raw_visual=visual;parser.raw_col=col;
        parser.raw_marks=mk;parser.raw_info=info;parser.raw_lead=lead==(U)-1?parser.raw_length:lead;
        if(lead==(U)-1)parser.raw_tail=parser.raw_length;
        parser.physical_lines++;
        *(U*)(sls+8)=0;
        /* Canonical statements are declaration records immediately. A '>'
         * comparison without an arrow needs no expansion scratch or second
         * expansion attempt. Reserved/compact headers keep the decoder. */
        if(ins==0 && blk==0 && (mk&5)==0 && !arrow && (info&51)==0 &&
           (!(info&4) || !(info&72))){
            front_record_push(&parser,q);
            ins=qend((const unsigned char*)q,ins);
            continue;
        }
        U sq2v = q;
        U mkq=parser.raw_marks;
        if (u_qskip == 0) {
            if (mkq > 3) {
                U sok = sqok((const unsigned char*)q);
                if (sok == 1) {
                    sq2v = t1(tbl, T_SQ2, q);
                    if (!xstreq((const unsigned char*)sq2v, (const unsigned char*)q)) {
                        mkq = marks((const unsigned char*)sq2v);
                    }
                }
            }
        }
        U cxk = MISS;
        U e0 = LLEN(sls);
        if (ins == 1) {
            sls = ladd(sls, sq2v, tbl, &arp, &are);
        } else {
            U mk4 = mkq - 4 * (mkq / 4);
            U nsc = (mk4 - 2 * (mk4 / 2) == 0) ? 1 : 0;
            U nar = (mk4 < 2) ? 1 : 0;
            if (nsc == 1) {
                if (nar == 1) {
                    /* plain-line bypass: cx_info answers last58/" = "/probe
                     * for the whole line in one pass (blk==0 only) */
                    U cxfast = 0;
                    if (blk == 0) {
                        U cxi=sq2v==q?parser.raw_info:cxinfo((const unsigned char*)sq2v);
                        cxk = cxi;
                        if ((cxi & 51) == 0) {
                            if ((cxi & 4) == 0) cxfast = 1;
                            else if ((cxi & 72) == 0) cxfast = 1;
                        }
                    }
                    if (cxfast == 1) out = front_record_push(&parser,sq2v);
                    else sls = ladd(sls, sq2v, tbl, &arp, &are);
                } else {
                    /* u2_c recycled per line: len:=0 reseats the scratch */
                    if (u2_scratch == 0) u2_scratch = lnew(tbl, &arp, &are);
                    U u2_c = u2_scratch;
                    *(U*)(u2_c + 8) = 0;
                    u2_c = exp_push(u2_c, sq2v, ind_of((const unsigned char*)sq2v), 1, tbl, &arp, &are, nd_arr, nd_if, nd_al);
                    u2_c = u2conv(u2_c, tbl, &arp, &are, nd_arr, nd_if, nd_al);
                    U u2_n = LLEN(u2_c);
                    for (U u2_k = 0; u2_k < u2_n; u2_k++)
                        sls = ladd(sls, ELEM(u2_c, u2_k), tbl, &arp, &are);
                }
            }
            if (nsc == 0) {
                U np = 1;
                U ps = 0;
                if ((mkq & 1) == 1) {
                    ps = cuts(sq2v, tbl, &arp, &are);
                    np = LLEN(ps);
                }
                U uind = ind_of((const unsigned char*)sq2v);
                if (u2_scratch == 0) u2_scratch = lnew(tbl, &arp, &are);
                U u2_c = u2_scratch;
                *(U*)(u2_c + 8) = 0;
                if (np == 1) u2_c = exp_push(u2_c, sq2v, uind, 1, tbl, &arp, &are, nd_arr, nd_if, nd_al);
                if (np > 1) {
                    for (U pk = 0; pk < np; pk++)
                        u2_c = exp_push(u2_c, ELEM(ps, pk), uind, 0, tbl, &arp, &are, nd_arr, nd_if, nd_al);
                }
                if (nar == 0) u2_c = u2conv(u2_c, tbl, &arp, &are, nd_arr, nd_if, nd_al);
                U u2_n = LLEN(u2_c);
                for (U u2_k = 0; u2_k < u2_n; u2_k++)
                    sls = ladd(sls, ELEM(u2_c, u2_k), tbl, &arp, &are);
            }
        }
        U ne = LLEN(sls);
        for (U i = e0; i < ne; i++) {
            U l = ELEM(sls, i);
            U t = l;
            if (PB(l, 0) < 33) t = triml(l, tbl, &arp, &are);
            U ind=l==q?parser.raw_visual:ind_of((const unsigned char*)l);
            U last58 = 0;
            U lcxi = MISS;
            if (i == e0) lcxi = cxk;
            if (lcxi == MISS) {
                U cxtl = slen(t);
                if (cxtl > 0) {
                    if (PB(t, cxtl - 1) == 58) last58 = 1;
                }
            }
            if (lcxi != MISS) last58 = lcxi & 1;
            U eqp = MISS;
            if (lcxi == MISS) eqp = xf_look((const unsigned char*)t, nd_eq);
            if (lcxi != MISS) {
                if ((lcxi & 2) == 2) eqp = xf_look((const unsigned char*)t, nd_eq);
            }
            U done = 0;
            U bl_ok = 0;
            if (blk > 0) {
                U tn = unparen(t, tbl, &arp, &are);
                U stl = stmtl((const unsigned char*)t);
                if (slen(t) > 0) {
                    if (ind > bind) bl_ok = 1;
                }
                if (bl_ok == 1) {
                    if (sw_startswith((const unsigned char*)t, nd_hash) == 1) bl_ok = 0;
                }
                if (bl_ok == 1) {
                    if (stl == 0) {
                        if (blk == 1) { if (bare((const unsigned char*)tn) == 0) bl_ok = 0; }
                        if (blk == 3) { if (bare((const unsigned char*)tn) == 0) bl_ok = 0; }
                        if (blk == 5) { if (bare((const unsigned char*)tn) == 0) bl_ok = 0; }
                    }
                }
                if (bl_ok == 1) {
                    if (stl == 1) {
                        done = 1;
                        U c2 = cat_sp(ind, t, tbl, &arp, &are);
                        out = front_record_push(&parser,c2);
                    }
                }
                if (bl_ok == 1) {
                    if (stl == 0) {
                        done = 1;
                        if (blk == 1) {
                            U sp = spc(bind, tbl, &arp, &are);
                            U c4 = ar_cat(tbl, &arp, &are, sp, bind, (U)nd_uses, 4, tn, slen(tn), 0, 0, 0, 0);
                            out = front_record_push(&parser,c4);
                        }
                        if (blk == 2) {
                            U tv = toksf(tn, tbl, &arp, &are);
                            U tv_ok = 1;
                            U tv_ln = LLEN(tv);
                            for (U tz = 0; tz < tv_ln; tz++)
                                if (numok((const unsigned char*)ELEM(tv, tz)) == 0) tv_ok = 0;
                            if (tv_ok == 1) {
                                U tz_ln = LLEN(tv);
                                for (U tz = 0; tz < tz_ln; tz++) {
                                    U sp = spc(bind, tbl, &arp, &are);
                                    U tk = ELEM(tv, tz);
                                    U c5 = ar_cat(tbl, &arp, &are, sp, bind, bfn, slen(bfn), (U)nd_lp, 1, tk, slen(tk), 0, 0);
                                    U c5b = ar_cat(tbl, &arp, &are, c5, slen(c5), (U)nd_rp, 1, 0, 0, 0, 0, 0, 0);
                                    out = front_record_push(&parser,c5b);
                                }
                            }
                            if (tv_ok == 0) {
                                U sp = spc(bind, tbl, &arp, &are);
                                U c5 = ar_cat(tbl, &arp, &are, sp, bind, bfn, slen(bfn), (U)nd_lp, 1, tn, slen(tn), 0, 0);
                                U c5b = ar_cat(tbl, &arp, &are, c5, slen(c5), (U)nd_rp, 1, 0, 0, 0, 0, 0, 0);
                                out = front_record_push(&parser,c5b);
                            }
                        }
                        if (blk == 3) {
                            U sp = spc(bind, tbl, &arp, &are);
                            U c4 = ar_cat(tbl, &arp, &are, sp, bind, tn, slen(tn), (U)nd_cs, 2, bval, slen(bval), 0, 0);
                            out = front_record_push(&parser,c4);
                            g3n = g3n + 1;
                        }
                        if (blk == 4) {
                            U rv = t1(tbl, T_DIGITS, tn);
                            if (rv != MISS) {
                                U sp = spc(bind, tbl, &arp, &are);
                                U p3 = t1(tbl, T_PAD3, rv);
                                U x1 = ar_cat(tbl, &arp, &are, bfn, slen(bfn), p3, slen(p3), (U)nd_cq, 3, tn, slen(tn), 0, 0);
                                U x2 = ar_cat(tbl, &arp, &are, x1, slen(x1), (U)nd_q, 1, 0, 0, 0, 0, 0, 0);
                                U x5 = ar_cat(tbl, &arp, &are, sp, bind, x2, slen(x2), 0, 0, 0, 0, 0, 0);
                                out = front_record_push(&parser,x5);
                            }
                        }
                        if (blk == 5) {
                            U ph5 = t1(tbl, T_PH, bhd);
                            if (ph5 == 1) {
                                U sb = t2(tbl, T_SUB, bhd, tn);
                                U c2 = cat_sp(bind, sb, tbl, &arp, &are);
                                out = front_record_push(&parser,c2);
                            }
                            if (ph5 == 0) {
                                U sp = spc(bind, tbl, &arp, &are);
                                U c4 = ar_cat(tbl, &arp, &are, sp, bind, tn, slen(tn), (U)nd_cs, 2, bhd, slen(bhd), 0, 0);
                                out = front_record_push(&parser,c4);
                            }
                        }
                        if (blk == 7) {
                            U sp = spc(bind, tbl, &arp, &are);
                            U c4 = ar_cat(tbl, &arp, &are, sp, bind, (U)nd_prts, 6, tn, slen(tn), 0, 0, 0, 0);
                            out = front_record_push(&parser,c4);
                        }
                        if (blk == 6) {
                            U pp6 = xf_look((const unsigned char*)t, nd_arr);
                            U ea6 = t;
                            U eb6 = 0;
                            if (pp6 != MISS) {
                                ea6 = cutf(t, 0, pp6, tbl, &arp, &are);
                                eb6 = cutf(t, pp6 + 4, slen(t), tbl, &arp, &are);
                            }
                            U sp = spc(bind, tbl, &arp, &are);
                            U acc6 = ar_cat(tbl, &arp, &are, sp, bind, btgt, slen(btgt), (U)nd_cs, 2, bfn, slen(bfn), 0, 0);
                            U acc6b = ar_cat(tbl, &arp, &are, acc6, slen(acc6), (U)nd_lp, 1, 0, 0, 0, 0, 0, 0);
                            U y1 = ar_cat(tbl, &arp, &are, btgt, slen(btgt), (U)nd_cm, 2, ea6, slen(ea6), 0, 0, 0, 0);
                            U acc6c;
                            if (slen(eb6) > 0) {
                                U y2 = ar_cat(tbl, &arp, &are, y1, slen(y1), (U)nd_cm, 2, eb6, slen(eb6), 0, 0, 0, 0);
                                acc6c = ar_cat(tbl, &arp, &are, acc6b, slen(acc6b), y2, slen(y2), (U)nd_rp, 1, 0, 0, 0, 0);
                            } else {
                                acc6c = ar_cat(tbl, &arp, &are, acc6b, slen(acc6b), y1, slen(y1), (U)nd_rp, 1, 0, 0, 0, 0);
                            }
                            out = front_record_push(&parser,acc6c);
                        }
                    }
                }
            }
            if (bl_ok == 0) {
                if (blk == 3) {
                    if (g3n < 2) {
                        t1(tbl, T_PRINT, (U)nd_err);
                        t0(tbl, T_FAIL);
                    }
                }
                blk = 0;
                if (slen(t) == 0) {
                    done = 1;
                    out = front_record_push(&parser,l);
                }
                if (sw_startswith((const unsigned char*)t, nd_hash) == 1) {
                    done = 1;
                    out = front_record_push(&parser,l);
                }
            }
            if (done == 0) {
                if (last58 == 1) {
                    if (xstreq((const unsigned char*)t, nd_usec)) { done = 1; blk = 1; bind = ind; }
                    if (xstreq((const unsigned char*)t, nd_prtc)) { done = 1; blk = 7; bind = ind; }
                    if (xstreq((const unsigned char*)t, nd_emc)) { done = 1; blk = 2; bind = ind; bfn = (U)nd_ems; }
                    if (xstreq((const unsigned char*)t, nd_e4c)) { done = 1; blk = 2; bind = ind; bfn = (U)nd_e4s; }
                    if (xstreq((const unsigned char*)t, nd_e8c)) { done = 1; blk = 2; bind = ind; bfn = (U)nd_e8s; }
                    if (done == 0) {
                        if (slen(t) > 1) {
                            if (PB(t, slen(t) - 2) == 35) {
                                U hd9 = cutf(t, 0, slen(t) - 2, tbl, &arp, &are);
                                if (slen(hd9) > 0) {
                                    if (wordok((const unsigned char*)hd9) == 1) {
                                        if (PB(hd9, slen(hd9) - 1) == 95) {
                                            done = 1; blk = 4; bind = ind; bfn = hd9;
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
            if (done == 0) {
                U ep = MISS;
                if (last58 == 1) ep = findcol((const unsigned char*)t);
                if (ep != MISS) {
                    if (ep == slen(t) - 1) {
                        U cu = cutf(t, 0, ep, tbl, &arp, &are);
                        U hd = stripf(cu, tbl, &arp, &are);
                        if (numok((const unsigned char*)hd) == 1) {
                            done = 1;
                            out = front_record_push(&parser,l);
                        }
                        if (done == 0) {
                            if (thresh((const unsigned char*)hd, nd_blank) == 1) {
                                done = 1; blk = 3; bind = ind; bval = hd; g3n = 0;
                            }
                        }
                    }
                }
            }
            if (done == 0) {
                if (last58 == 1) {
                    U cu = cutf(t, 0, slen(t) - 1, tbl, &arp, &are);
                    U hd6 = stripf(cu, tbl, &arp, &are);
                    U q6 = xf_look((const unsigned char*)hd6, nd_cs);
                    if (q6 != MISS) {
                        U a1 = cutf(hd6, 0, q6, tbl, &arp, &are);
                        U lt6 = stripf(a1, tbl, &arp, &are);
                        U a2 = cutf(hd6, q6 + 2, slen(hd6), tbl, &arp, &are);
                        U rt6 = stripf(a2, tbl, &arp, &are);
                        if (wordok((const unsigned char*)lt6) == 1) {
                            if (wordok((const unsigned char*)rt6) == 1) {
                                done = 1; blk = 6; bind = ind; btgt = lt6; bfn = rt6;
                            }
                        }
                    }
                }
            }
            if (done == 0) {
                U ep5 = MISS;
                if (last58 == 1) ep5 = findcol((const unsigned char*)t);
                if (ep5 != MISS) {
                    if (ep5 == slen(t) - 1) {
                        U cu = cutf(t, 0, ep5, tbl, &arp, &are);
                        U hd5 = stripf(cu, tbl, &arp, &are);
                        if (slen(hd5) > 0) {
                            if (bare((const unsigned char*)hd5) == 1) {
                                if (PB(hd5, slen(hd5) - 1) == 41) {
                                    done = 1; blk = 5; bind = ind; bhd = hd5;
                                }
                            }
                        }
                    }
                }
            }
            if (done == 0) {
                if (eqp != MISS) {
                    U cu = cutf(t, 0, eqp, tbl, &arp, &are);
                    U hd2 = stripf(cu, tbl, &arp, &are);
                    if (wordok((const unsigned char*)hd2) == 1) {
                        done = 1;
                        U sp = spc(ind, tbl, &arp, &are);
                        U cu2 = cutf(t, eqp + 3, slen(t), tbl, &arp, &are);
                        U c4 = ar_cat(tbl, &arp, &are, sp, ind, hd2, slen(hd2), (U)nd_cs, 2, cu2, slen(cu2), 0, 0);
                        out = front_record_push(&parser,c4);
                    }
                }
            }
            if (done == 0) {
                if (sw_startswith((const unsigned char*)t, nd_hash) == 1) {
                    out = front_record_push(&parser,l);
                } else {
                    U cxp = 0;
                    if (lcxi == MISS) cxp = cxprobe((const unsigned char*)l);
                    if (lcxi != MISS) cxp = (lcxi & 60) / 4;
                    U cxplain = 0;
                    if (eqp == MISS) {
                        if ((cxp & 12) == 0) {
                            if ((cxp & 1) == 0) cxplain = 1;
                            else {
                                if ((cxp & 2) == 0) {
                                    U b0 = PB(t, 0);
                                    if (!digitb(b0)) cxplain = 1;
                                }
                            }
                        }
                    }
                    if (cxplain == 1) {
                        out = front_record_push(&parser,l);
                    } else {
                        if ((cxp & 1) == 0) {
                            U c = t1(tbl, T_CMP, l);
                            out = front_record_push(&parser,c);
                        } else {
                            U gen = t1(tbl, T_LISTS, l);
                            if (LLEN(gen) > 0) {
                                U gk_ln = LLEN(gen);
                                for (U gk = 0; gk < gk_ln; gk++) {
                                    U o = t1(tbl, T_ONE, ELEM(gen, gk));
                                    out = front_record_push(&parser,o);
                                }
                            }
                            if (LLEN(gen) == 0) {
                                U c = t1(tbl, T_CMP, l);
                                out = front_record_push(&parser,c);
                            }
                        }
                    }
                }
            }
        }
        ins = qend((const unsigned char*)sq2v, ins);
    }
    if (blk == 3) {
        if (g3n < 2) {
            t1(tbl, T_PRINT, (U)nd_err);
            t0(tbl, T_FAIL);
        }
    }
    return fd_front_finish(&parser);
}

#undef LLEN
#undef ELEM
#undef PB
/* Native c0_parse: the single-pass parse loop of compile(), C port.
 * 1:1 mirror of compilers/linux/compiler.sov 10444..10671 (pcap alloc
 * through the final bodies/body_lns append) plus every helper it calls:
 * nind (cx86_p5:1854), strip=_sov_trim, strip_span (p6:1763), starts,
 * op_is_task_hdr (p5:368), tname (p6:2154), tparams/tparams_g (p7:1896),
 * find_col/find_col_q (p4:5297), find_sep/find_sep_do (p4:5328),
 * repl/repl_do (p6:494, BOTH branches incl. the quote-aware machine),
 * op_file_ln (p4:5292), i2s (p5:235, WITH trailing newline), str_cat,
 * zz_dup/gn_lookup/sg_lookup (blob-local hashes - the three program
 * lists are empty at loop entry, so "added earlier in this loop" is
 * the exact answer), op_zz_g2 (raw-syscall probe of /tmp/sov_glog2,
 * cached per call) and the per-global /tmp/sov_g2.log writes
 * (open 1089/438, one write syscall per byte, close - like the source).
 * The source's bodies_buf/bodyln_buf allocations (10447-10450) are dead
 * (never read again) and are not reproduced.
 * The law block is transcribed verbatim; note it is unreachable for
 * space-indented lines (s stays raw there, so starts(s,"law ") is 0
 * whenever c0n0>0) - the interpreted loop has the identical structure.
 * Helpers behind the caller tbl (Sovren ABI: rdi,rsi,rdx,...; rax ret):
 *   1 print(a)        - `print a` (emit_print: runtime pointer/int split)
 *   2 print_int(a)    - same task as 1 (kept separate for harness markers)
 *   3 _sov_print(a)   - the runtime native
 *   4 set_err_line(a) - err_line := a
 *   5 err_where()
 *   6 _sov_heap_alloc(n)
 * tbl-as-cell layout (U* slots):
 *   0=count(6), 1..6=helpers, 7=arp, 8=are (written by op_ar_grow),
 *   9=gen (reserved), 10=src_base, 11=kern_mode, 12=need_priv (in/out),
 *   13=had_err (in/out), 14=blank,
 *   20=names_buf, 21=params, 22=bodies, 23=body_lns, 24=task_lns,
 *   25=task_user, 26=glob_names, 27=sglob_names, 28=tops, 29=tops_lns,
 *   30=tops_users (published by the blob).
 * names_buf is pre-sized pcap=len+8 like the source (cap slot [0]=pcap,
 * count [8], data 16+i*8).  All other lists are growable arena lists
 * ([cap,len,data] - _sov_list_add compatible).  Bump arena: 16-aligned
 * op_ar_get (the session-11 movdqa lesson); hashes keep load < 50% (the
 * session-11 STAB lesson: cap < (n+1)*2 sizing).
 * No external symbols, no relocations, no .rodata (op_DEF_EQ/byte-literal
 * discipline), no statement-expression stack buffers.
 * Sovren comparisons are SIGNED: find results are -1; `t > 0 - 1` etc.
 */
#include <stdint.h>
typedef uint64_t U;
typedef long long S;
typedef U (*F1)(U);

enum {
    op_H_PRINT = 1, op_H_PRINTINT = 2, op_H_SPRINT = 3,
    op_H_SETERR = 4, op_H_ERRWHERE = 5, op_H_ALLOC = 6
};

#define LLEN(x) (*(U *)((x) + 8))
#define ELEM(x, i) (*(U *)((x) + 16 + (U)(i) * 8))
#define PB(s, i) (*(const unsigned char *)((s) + (U)(i)))

/* ---- raw syscalls (x86-64: 1=write 2=open 3=close) ---- */
static S op_sys_open(U p, U f, U m)
{
    S r;
    __asm__ __volatile__("syscall"
                         : "=a"(r)
                         : "a"((U)2), "D"(p), "S"(f), "d"(m)
                         : "rcx", "r11", "memory");
    return r;
}
static S op_sys_write(U fd, U buf, U n)
{
    S r;
    __asm__ __volatile__("syscall"
                         : "=a"(r)
                         : "a"((U)1), "D"(fd), "S"(buf), "d"(n)
                         : "rcx", "r11", "memory");
    return r;
}
static S op_sys_close(U fd)
{
    S r;
    __asm__ __volatile__("syscall"
                         : "=a"(r)
                         : "a"((U)3), "D"(fd)
                         : "rcx", "r11", "memory");
    return r;
}

/* ---- context ---- */
typedef struct {
    U *h;    /* cap slots, one pointer each */
    U cap;
    U n;
    U *mem;  /* member list for rebuilds */
    U memcap;
} op_HX;
typedef struct {
    U *tbl;
    U *arp; /* points at tbl[7] */
    U *are; /* points at tbl[8] */
    S src_base;
    U kern_mode;
    U need_priv;
    U had_err;
    U blank;
    S g2v; /* op_zz_g2 probe cache (-1 = unknown) */
    /* blob-local membership hashes (answers are hash-independent) */
    op_HX nh, gh, sh;
} op_C0;

static inline U op_t1(U *t, U i, U a) { return ((F1)t[i])(a); }

/* ---- persistent bump arena (1 MiB chunks; 16-aligned) ---- */
#define op_AR_CHUNK 1048576
static U op_ar_grow(op_C0 *c, U n)
{
    U want = op_AR_CHUNK;
    if (want < n)
        want = n;
    U p = op_t1(c->tbl, op_H_ALLOC, want);
    *c->arp = p;
    *c->are = p + want;
    return p;
}
static U op_ar_get(op_C0 *c, U n)
{
    *c->arp = (*c->arp + 15) & ~(U)15;
    if (*c->arp + n > *c->are)
        op_ar_grow(c, n);
    U p = *c->arp;
    *c->arp = p + n;
    return p;
}

/* ---- span model: [b, e) ---- */
typedef struct {
    const unsigned char *b;
    const unsigned char *e;
} op_Sp;
static U op_splen(op_Sp s) { return (U)(s.e - s.b); }
static op_Sp op_sp_of(U p)
{
    op_Sp r;
    r.b = (const unsigned char *)(void *)p;
    r.e = r.b;
    if (r.b) {
        while (r.e[0])
            r.e++;
    }
    return r;
}
static U op_ar_str(op_C0 *c, op_Sp s)
{
    U n = op_splen(s);
    U p = op_ar_get(c, n + 1);
    U i = 0;
    while (i < n) {
        *(unsigned char *)(p + i) = s.b[i];
        i++;
    }
    *(unsigned char *)(p + n) = 0;
    return p;
}
static U op_ar_cat2(op_C0 *c, op_Sp a, op_Sp b)
{
    U na = op_splen(a), nb = op_splen(b);
    U p = op_ar_get(c, na + nb + 1);
    U w = 0, i = 0;
    while (i < na) *(unsigned char *)(p + w++) = a.b[i++];
    i = 0;
    while (i < nb) *(unsigned char *)(p + w++) = b.b[i++];
    *(unsigned char *)(p + w) = 0;
    return p;
}
static U op_ar_cat3(op_C0 *c, op_Sp a, op_Sp b, op_Sp d)
{
    U n = op_splen(a) + op_splen(b) + op_splen(d);
    U p = op_ar_get(c, n + 1);
    U w = 0, i = 0;
    while (i < op_splen(a)) *(unsigned char *)(p + w++) = a.b[i++];
    i = 0;
    while (i < op_splen(b)) *(unsigned char *)(p + w++) = b.b[i++];
    i = 0;
    while (i < op_splen(d)) *(unsigned char *)(p + w++) = d.b[i++];
    *(unsigned char *)(p + w) = 0;
    return p;
}
static U op_ar_cat4(op_C0 *c, op_Sp a, op_Sp b, op_Sp d, op_Sp e)
{
    U n = op_splen(a) + op_splen(b) + op_splen(d) + op_splen(e);
    U p = op_ar_get(c, n + 1);
    U w = 0, i = 0;
    while (i < op_splen(a)) *(unsigned char *)(p + w++) = a.b[i++];
    i = 0;
    while (i < op_splen(b)) *(unsigned char *)(p + w++) = b.b[i++];
    i = 0;
    while (i < op_splen(d)) *(unsigned char *)(p + w++) = d.b[i++];
    i = 0;
    while (i < op_splen(e)) *(unsigned char *)(p + w++) = e.b[i++];
    *(unsigned char *)(p + w) = 0;
    return p;
}
static U op_ar_list(op_C0 *c, U cap)
{
    U p = op_ar_get(c, 16 + cap * 8);
    *(U *)(p) = cap;
    *(U *)(p + 8) = 0;
    return p;
}
static U op_ladd(op_C0 *c, U lst, U v)
{
    if (lst == 0)
        lst = op_ar_list(c, 8);
    U n = LLEN(lst);
    U cap = *(U *)(lst);
    if (n >= cap) {
        U nc = cap * 2;
        if (nc < 8)
            nc = 8;
        U nl = op_ar_list(c, nc);
        U i = 0;
        while (i < n) {
            ELEM(nl, i) = ELEM(lst, i);
            i++;
        }
        *(U *)(nl + 8) = n;
        lst = nl;
    }
    ELEM(lst, n) = v;
    *(U *)(lst + 8) = n + 1;
    return lst;
}

/* ---- string primitives, span forms ---- */
static S op_span_cfind1(op_Sp t, unsigned ch)
{
    U i = 0;
    while (t.b + i < t.e) {
        if (t.b[i] == ch)
            return (S)i;
        i++;
    }
    return (S)-1;
}
static int op_span_eq(op_Sp a, op_Sp b)
{
    U n = op_splen(a);
    if (n != op_splen(b))
        return 0;
    U i = 0;
    while (i < n) {
        if (a.b[i] != b.b[i])
            return 0;
        i++;
    }
    return 1;
}
/* span-bounded needle find (signed -1 miss) */
static S op_span_find(op_Sp s, const unsigned char *nb, U nl)
{
    U n = op_splen(s);
    if (nl == 0)
        return 0;
    if (n < nl)
        return (S)-1;
    U i = 0;
    while (i + nl <= n) {
        U j = 0;
        while (j < nl && s.b[i + j] == nb[j])
            j++;
        if (j == nl)
            return (S)i;
        i++;
    }
    return (S)-1;
}
/* strip = _sov_trim: both ends of {32,9,10,13} */
static int op_is_ws(unsigned ch) { return ch == 32 || ch == 9 || ch == 10 || ch == 13; }
static op_Sp op_ss_trim(op_Sp x)
{
    while (x.b < x.e && op_is_ws(x.b[0]))
        x.b++;
    while (x.e > x.b && op_is_ws(x.e[-1]))
        x.e--;
    return x;
}
static op_Sp op_sp_trim_line(U t)
{
    op_Sp r;
    r.b = (const unsigned char *)(void *)t;
    r.e = r.b;
    if (r.b) {
        while (r.e[0])
            r.e++;
    }
    return op_ss_trim(r);
}
/* strip_span (p6:1763) - value model */
static op_Sp op_sp_strip_span(U t)
{
    op_Sp r;
    r.b = (const unsigned char *)(void *)t;
    r.e = r.b;
    if (t == 0)
        return r;
    U a = 0;
    while (PB(t, a) == 32)
        a++;
    if (PB(t, a) == 9)
        return op_sp_trim_line(t);
    const unsigned char *s = (const unsigned char *)(void *)t + a;
    U n = 0;
    while (s[n])
        n++;
    r.b = s;
    r.e = s;
    if (n == 0)
        return r;
    if (s[n - 1] < 33)
        return op_sp_trim_line(t);
    r.e = s + n;
    return r;
}
/* cut clamping (_sov_substring minus the s<4096 guard - never hit) */
static op_Sp op_ssp_cut(op_Sp s, S a, S b)
{
    S n = (S)op_splen(s);
    if (a < 0)
        a = 0;
    if (b > n)
        b = n;
    if (b < a)
        b = a;
    op_Sp r;
    r.b = s.b + a;
    r.e = s.b + b;
    return r;
}
/* byte-literal prefix matchers (no .rodata) */
static int op_pw_wipe(op_Sp s) /* "wipe " */
{
    return op_splen(s) >= 5 && s.b[0] == 'w' && s.b[1] == 'i' && s.b[2] == 'p' &&
           s.b[3] == 'e' && s.b[4] == ' ';
}
static int op_pw_task(op_Sp s) /* "task " */
{
    return op_splen(s) >= 5 && s.b[0] == 't' && s.b[1] == 'a' && s.b[2] == 's' &&
           s.b[3] == 'k' && s.b[4] == ' ';
}
static int op_pw_alias(op_Sp s) /* "<-- " */
{
    return op_splen(s) >= 4 && s.b[0] == '<' && s.b[1] == '-' && s.b[2] == '-' &&
           s.b[3] == ' ';
}
static int op_pw_use(op_Sp s) /* "use " */
{
    return op_splen(s) >= 4 && s.b[0] == 'u' && s.b[1] == 's' && s.b[2] == 'e' &&
           s.b[3] == ' ';
}
static int op_pw_law(op_Sp s) /* "law " */
{
    return op_splen(s) >= 4 && s.b[0] == 'l' && s.b[1] == 'a' && s.b[2] == 'w' &&
           s.b[3] == ' ';
}
static int op_pw_hash(op_Sp s) /* "#" */
{
    return op_splen(s) >= 1 && s.b[0] == 35;
}
static S op_find_with(op_Sp s) /* " with " */
{
    U n = op_splen(s);
    if (n < 6)
        return (S)-1;
    U i = 0;
    while (i + 6 <= n) {
        if (s.b[i] == ' ' && s.b[i + 1] == 'w' && s.b[i + 2] == 'i' &&
            s.b[i + 3] == 't' && s.b[i + 4] == 'h' && s.b[i + 5] == ' ')
            return (S)i;
        i++;
    }
    return (S)-1;
}
static S op_find_sp(op_Sp s) /* " " */
{
    U n = op_splen(s);
    U i = 0;
    while (i < n) {
        if (s.b[i] == 32)
            return (S)i;
        i++;
    }
    return (S)-1;
}
#define op_DEF_EQ(name, ...)                                                      \
    static int name(op_Sp nm)                                                     \
    {                                                                          \
        char _c[] = {__VA_ARGS__}; /* stack-local: no .rodata, no relocs */      \
        if (op_splen(nm) != sizeof(_c))                                           \
            return 0;                                                          \
        U _i = 0;                                                              \
        while (_i < sizeof(_c)) {                                              \
            if (nm.b[_i] != (unsigned char)_c[_i])                             \
                return 0;                                                      \
            _i++;                                                              \
        }                                                                      \
        return 1;                                                              \
    }
op_DEF_EQ(op_eq_private, 'p', 'r', 'i', 'v', 'a', 't', 'e')
op_DEF_EQ(op_d_heap_ptr, 'h', 'e', 'a', 'p', '_', 'p', 't', 'r')
op_DEF_EQ(op_d_heap_end, 'h', 'e', 'a', 'p', '_', 'e', 'n', 'd')
op_DEF_EQ(op_d_g_slide, 'g', '_', 's', 'l', 'i', 'd', 'e')
op_DEF_EQ(op_d_g_canary, 'g', '_', 'c', 'a', 'n', 'a', 'r', 'y')
op_DEF_EQ(op_d_g_argc, 'g', '_', 'a', 'r', 'g', 'c')
op_DEF_EQ(op_d_g_argv, 'g', '_', 'a', 'r', 'g', 'v')
op_DEF_EQ(op_d_pie_walk, 'p', 'i', 'e', '_', 'w', 'a', 'l', 'k')
op_DEF_EQ(op_d_sc_write, 's', 'c', '_', 'w', 'r', 'i', 't', 'e')
op_DEF_EQ(op_d_sc_exit, 's', 'c', '_', 'e', 'x', 'i', 't')
op_DEF_EQ(op_d_sc_mmap, 's', 'c', '_', 'm', 'm', 'a', 'p')
op_DEF_EQ(op_d_mmap_flags, 'm', 'm', 'a', 'p', '_', 'f', 'l', 'a', 'g', 's')
op_DEF_EQ(op_d_sc_mincore, 's', 'c', '_', 'm', 'i', 'n', 'c', 'o', 'r', 'e')
op_DEF_EQ(op_d_sc_rand, 's', 'c', '_', 'r', 'a', 'n', 'd')
op_DEF_EQ(op_d_sc_nodump, 's', 'c', '_', 'n', 'o', 'd', 'u', 'm', 'p')
op_DEF_EQ(op_d_sc_sigact, 's', 'c', '_', 's', 'i', 'g', 'a', 'c', 't')
op_DEF_EQ(op_d_M32, 'M', '3', '2')
static int op_dupok_name(op_Sp gn)
{
    return op_d_heap_ptr(gn) || op_d_heap_end(gn) || op_d_g_slide(gn) ||
           op_d_g_canary(gn) || op_d_g_argc(gn) || op_d_g_argv(gn) || op_d_pie_walk(gn) ||
           op_d_sc_write(gn) || op_d_sc_exit(gn) || op_d_sc_mmap(gn) ||
           op_d_mmap_flags(gn) || op_d_sc_mincore(gn) || op_d_sc_rand(gn) ||
           op_d_sc_nodump(gn) || op_d_sc_sigact(gn) || op_d_M32(gn);
}

/* ---- i2s (p5:235): "digits\n" WITH trailing newline ---- */
static U op_b_i2s(op_C0 *c, S n)
{
    char buf[24];
    U i = 0;
    S v = n;
    if (v != 0) {
        while (v != 0) {
            S d = v % 10;
            if (d < 0)
                d = -d;
            buf[i++] = (char)(48 + d);
            v = v / 10;
        }
    } else {
        buf[i++] = '0';
    }
    U need = i + 2; /* optional '-' + digits + '\n' */
    U p = op_ar_get(c, need + 1);
    U w = 0;
    if (n < 0)
        *(unsigned char *)(p + w++) = '-';
    while (i > 0)
        *(unsigned char *)(p + w++) = (unsigned char)buf[--i];
    *(unsigned char *)(p + w++) = '\n';
    *(unsigned char *)(p + w) = 0;
    return p;
}

/* ---- find_col / find_col_q (p4:5297) ---- */
static S op_b_find_col_q(op_Sp t)
{
    U n = op_splen(t);
    U i = 0;
    U ins = 0;
    while (i < n) {
        unsigned b = t.b[i];
        if (ins) {
            if (b == 92)
                i++;
            else if (b == 34)
                ins = 0;
        } else {
            if (b == 34)
                ins = 1;
            else if (b == 58)
                return (S)i;
        }
        i++;
    }
    return (S)-1;
}
static S op_b_find_col(op_Sp t)
{
    if (op_span_cfind1(t, 34) < 0)
        return op_span_cfind1(t, 58);
    return op_b_find_col_q(t);
}

/* ---- find_sep / find_sep_do (p4:5328): " := " outside quotes ---- */
static int op_sep4_at(op_Sp t, U i)
{
    return t.b[i] == ' ' && t.b[i + 1] == ':' && t.b[i + 2] == '=' &&
           t.b[i + 3] == ' ';
}
static S op_b_find_sep(op_Sp t)
{
    /* pre-gate: ":=" anywhere (behavior-neutral, mirrors the source) */
    U n = op_splen(t);
    {
        U i = 0;
        int hit = 0;
        while (i + 2 <= n) {
            if (t.b[i] == ':' && t.b[i + 1] == '=') {
                hit = 1;
                break;
            }
            i++;
        }
        if (!hit)
            return (S)-1;
    }
    S nn = (S)n;
    S i = 0;
    U ins = 0;
    while (i < nn - 3) {
        unsigned b = t.b[i];
        if (ins) {
            if (b == 92)
                i++;
            else if (b == 34)
                ins = 0;
        } else {
            if (b == 34)
                ins = 1;
        }
        if (ins == 0) {
            if (op_sep4_at(t, (U)i))
                return i;
        }
        i++;
    }
    return (S)-1;
}

/* ---- repl / repl_do (p6:494): BOTH branches, exact quote machine ---- */
static int op_sp_match(op_Sp t, U p, const unsigned char *ob, U ol)
{
    U j = 0;
    while (j < ol) {
        if (t.b[p + j] != ob[j])
            return 0;
        j++;
    }
    return 1;
}
static U op_b_repl(op_C0 *c, op_Sp text, const unsigned char *ob, U ol,
                const unsigned char *nb, U nl)
{
    if (op_span_find(text, ob, ol) < 0)
        return op_ar_str(c, text);
    S n = (S)op_splen(text);
    U o = ol, gn = nl;
    if (o > 0 && op_span_cfind1(text, 34) < 0) {
        /* fast path (no quotes): count with the skip scan */
        U hits = 0;
        S p = 0;
        while (p + (S)o <= n) {
            if (op_sp_match(text, (U)p, ob, o)) {
                hits++;
                p += (S)o;
            } else {
                p++;
            }
        }
        U r = op_ar_get(c, (U)(n) + hits * gn + 8 + 1);
        U j = 0;
        p = 0;
        while (p < n) {
            U m = 0;
            if (p + (S)o <= n && op_sp_match(text, (U)p, ob, o))
                m = 1;
            if (m) {
                U k = 0;
                while (k < gn) {
                    *(unsigned char *)(r + j) = nb[k];
                    j++;
                    k++;
                }
                p += (S)o;
            } else {
                *(unsigned char *)(r + j) = text.b[p];
                j++;
                p++;
            }
        }
        *(unsigned char *)(r + j) = 0;
        return r;
    }
    /* quote-aware path.  NOTE: every call site in this loop has
     * new-length <= old-length (" "->"_", ","->" ", " and "->" "), so
     * the source's n+gn+8 buffer is always sufficient (the interpreted
     * compiler carries the same sizing). */
    U r = op_ar_get(c, (U)(n) + gn + 8 + 1);
    S p = 0;
    U j = 0;
    U ins = 0;
    while (p < n) {
        unsigned b = text.b[p];
        if (ins) {
            if (b == 92) {
                *(unsigned char *)(r + j) = b;
                j++;
                p++;
                if (p < n) {
                    *(unsigned char *)(r + j) = text.b[p];
                    j++;
                    p++;
                }
            } else {
                *(unsigned char *)(r + j) = b;
                j++;
                p++;
                if (b == 34)
                    ins = 0;
            }
        } else {
            if (b == 34) {
                ins = 1;
                *(unsigned char *)(r + j) = b;
                j++;
                p++;
            } else {
                U m = 0;
                if (p + (S)o <= n && op_sp_match(text, (U)p, ob, o))
                    m = 1;
                if (m) {
                    U k = 0;
                    while (k < gn) {
                        *(unsigned char *)(r + j) = nb[k];
                        j++;
                        k++;
                    }
                    p += (S)o;
                } else {
                    *(unsigned char *)(r + j) = b;
                    j++;
                    p++;
                }
            }
        }
    }
    *(unsigned char *)(r + j) = 0;
    return r;
}

/* ---- nind (p5:1854) with the tab error path ---- */
static U op_b_nind(op_C0 *c, U line)
{
    U cnt = 0;
    U i = 0;
    for (;;) {
        unsigned b = PB(line, i);
        if (b == 0)
            return cnt;
        if (b == 9) {
            op_t1(c->tbl, op_H_PRINT, 1); /* Error: tab indent, use spaces */
            op_t1(c->tbl, op_H_SPRINT, line);
            op_t1(c->tbl, op_H_ERRWHERE, 0);
            c->had_err = 1;
            return cnt;
        }
        if (b != 32)
            return cnt;
        cnt++;
        i++;
    }
}

/* ---- op_is_task_hdr (p5:368) ---- */
static int op_is_task_hdr(op_Sp s)
{
    U n = op_splen(s);
    if (n < 2)
        return 0;
    if (s.b[0] == 35)
        return 0;
    if (s.b[n - 1] == 58)
        return 1;
    return 0;
}

/* ---- tname (p6:2154): returns a NUL-terminated arena string ---- */
static U op_b_tname(op_C0 *c, op_Sp line)
{
    op_Sp s = op_ss_trim(line); /* strip(line): line is already a trimmed span; idempotent */
    if (op_is_task_hdr(s)) {
        op_Sp s2 = op_ss_trim(op_ssp_cut(s, 0, (S)op_splen(s) - 1));
        if (op_pw_task(s2))
            s2 = op_ss_trim(op_ssp_cut(s2, 5, (S)op_splen(s2)));
        S wp = op_find_with(s2);
        if (wp > -1) {
            unsigned char ob[] = {' '};
            unsigned char nb[] = {'_'};
            return op_b_repl(c, op_ss_trim(op_ssp_cut(s2, 0, wp)), ob, 1, nb, 1);
        }
        S sp = op_find_sp(s2);
        if (sp > -1)
            return op_ar_str(c, op_ss_trim(op_ssp_cut(s2, 0, sp)));
        return op_ar_str(c, s2);
    }
    op_Sp rest = op_ss_trim(op_ssp_cut(line, 5, (S)op_splen(line)));
    S wp = op_find_with(rest);
    unsigned char ob[] = {' '};
    unsigned char nb[] = {'_'};
    if (wp > -1)
        return op_b_repl(c, op_ss_trim(op_ssp_cut(rest, 0, wp)), ob, 1, nb, 1);
    S sp = op_find_sp(rest);
    if (sp > -1)
        return op_b_repl(c, op_ss_trim(op_ssp_cut(rest, 0, sp)), ob, 1, nb, 1);
    return op_b_repl(c, rest, ob, 1, nb, 1);
}

/* ---- tparams header branch (p7:1896); the non-header branch is
 * unreachable from this loop's only call site (the caller verified
 * op_is_task_hdr on the same stripped line; _sov_trim is idempotent). ---- */
static U op_b_tparams(op_C0 *c, op_Sp line)
{
    U lst = op_ar_list(c, 8);
    op_Sp s = op_ss_trim(line); /* strip(line): idempotent on the trimmed span */
    if (!op_is_task_hdr(s))
        return lst;
    op_Sp s2 = op_ss_trim(op_ssp_cut(s, 0, (S)op_splen(s) - 1));
    if (op_pw_task(s2))
        s2 = op_ss_trim(op_ssp_cut(s2, 5, (S)op_splen(s2)));
    S wp = op_find_with(s2);
    op_Sp p3;
    if (wp > -1) {
        p3 = op_ss_trim(op_ssp_cut(s2, wp + 6, (S)op_splen(s2)));
    } else {
        S sp = op_find_sp(s2);
        if (sp < 0)
            return lst;
        p3 = op_ss_trim(op_ssp_cut(s2, sp + 1, (S)op_splen(s2)));
    }
    unsigned char cb[] = {','};
    unsigned char sb[] = {' '};
    unsigned char ab[] = {' ', 'a', 'n', 'd', ' '};
    U p = op_b_repl(c, p3, cb, 1, sb, 1);
    p = op_b_repl(c, op_sp_of(p), ab, 5, sb, 1);
    op_Sp ps = op_sp_of(p);
    U n = op_splen(ps);
    U start = 0;
    U i = 0;
    while (i < n) {
        if (ps.b[i] == 32) {
            op_Sp one = op_ss_trim(op_ssp_cut(ps, (S)start, (S)i));
            if (op_splen(one) > 0)
                lst = op_ladd(c, lst, op_ar_str(c, one));
            start = i + 1;
        }
        i++;
    }
    op_Sp one = op_ss_trim(op_ssp_cut(ps, (S)start, (S)n));
    if (op_splen(one) > 0)
        lst = op_ladd(c, lst, op_ar_str(c, one));
    return lst;
}

/* ---- blob-local membership hashes ---- */
static U op_hash_bytes(const unsigned char *b, U n)
{
    U h = 1469598103934665603ULL;
    U i = 0;
    while (i < n) {
        h ^= b[i];
        h *= 1099511628211ULL;
        i++;
    }
    return h;
}
static int op_hx_has(op_C0 *c, op_HX *x, U s)
{
    (void)c;
    if (x->cap == 0)
        return 0;
    op_Sp v = op_sp_of(s);
    U hh = op_hash_bytes(v.b, op_splen(v));
    U sl = hh & (x->cap - 1);
    while (x->h[sl] != 0) {
        if (x->h[sl] == s)
            return 1;
        op_Sp w = op_sp_of(x->h[sl]);
        if (op_span_eq(v, w))
            return 1;
        sl = (sl + 1) & (x->cap - 1);
    }
    return 0;
}
static void op_hx_rebuild(op_C0 *c, op_HX *x, U ncap)
{
    while (ncap < (x->n + 1) * 2)
        ncap *= 2;
    U *h = (U *)(void *)op_ar_get(c, ncap * 8);
    U q = 0;
    while (q < ncap) {
        h[q] = 0;
        q++;
    }
    U i = 0;
    while (i < x->n) {
        U m = x->mem[i];
        op_Sp v = op_sp_of(m);
        U hh = op_hash_bytes(v.b, op_splen(v));
        U sl = hh & (ncap - 1);
        while (h[sl] != 0)
            sl = (sl + 1) & (ncap - 1);
        h[sl] = m;
        i++;
    }
    x->h = h;
    x->cap = ncap;
}
static void op_hx_ins(op_C0 *c, op_HX *x, U s)
{
    if (x->cap < (x->n + 1) * 2)
        op_hx_rebuild(c, x, x->cap ? x->cap * 2 : 16);
    if (x->n >= x->memcap) {
        U nc = x->memcap ? x->memcap * 2 : 16;
        U *m = (U *)(void *)op_ar_get(c, nc * 8);
        U i = 0;
        while (i < x->n) {
            m[i] = x->mem[i];
            i++;
        }
        x->mem = m;
        x->memcap = nc;
    }
    op_Sp v = op_sp_of(s);
    U hh = op_hash_bytes(v.b, op_splen(v));
    U sl = hh & (x->cap - 1);
    while (x->h[sl] != 0)
        sl = (sl + 1) & (x->cap - 1);
    x->h[sl] = s;
    x->mem[x->n] = s;
    x->n++;
}

/* ---- op_zz_g2 probe + per-global log write (raw syscalls) ----
 * Paths are per-byte stores (no initializer: a 16-byte initialized local
 * would become a .rodata template + PC32 relocation - the gate forbids
 * relocations, and objcopy -j .text would drop the bytes). */
static void op_path_glog2(char *d)
{
    d[0] = '/'; d[1] = 't'; d[2] = 'm'; d[3] = 'p'; d[4] = '/';
    d[5] = 's'; d[6] = 'o'; d[7] = 'v'; d[8] = '_'; d[9] = 'g';
    d[10] = 'l'; d[11] = 'o'; d[12] = 'g'; d[13] = '2'; d[14] = 0;
}
static void op_path_g2log(char *d)
{
    d[0] = '/'; d[1] = 't'; d[2] = 'm'; d[3] = 'p'; d[4] = '/';
    d[5] = 's'; d[6] = 'o'; d[7] = 'v'; d[8] = '_'; d[9] = 'g';
    d[10] = '2'; d[11] = '.'; d[12] = 'l'; d[13] = 'o'; d[14] = 'g';
    d[15] = 0;
}
static S op_zz_g2(op_C0 *c)
{
    if (c->g2v < 0) {
        char path[15];
        op_path_glog2(path);
        S fd = op_sys_open((U)(void *)path, 0, 0);
        c->g2v = 0;
        if (fd > 2) {
            op_sys_close((U)fd);
            c->g2v = 1;
        }
    }
    return c->g2v;
}
static void op_g2_write_name(op_C0 *c, U gn)
{
    char path[16];
    op_path_g2log(path);
    char nl = '\n';
    S fd = op_sys_open((U)(void *)path, 1089, 438);
    U k = 0;
    while (PB(gn, k)) {
        op_sys_write((U)fd, gn + k, 1);
        k++;
    }
    op_sys_write((U)fd, (U)(void *)&nl, 1);
    op_sys_close((U)fd);
}

static S op_file_ln(op_C0 *c, U li)
{
    S n = (S)li + 1;
    if (n > c->src_base)
        return n - c->src_base;
    return n;
}


#include "native_decl_facts.h"
static U op_df_make(op_C0 *c,U raw,op_Sp original,U indent){
    op_Sp line=op_ss_trim(original);
    U text=(U)line.b;
    if(line.e!=original.e)text=op_ar_str(c,line);
    DFRow *r=(DFRow*)op_ar_get(c,sizeof(DFRow));
    r->raw=raw;r->line=text;r->length=op_splen(line);r->indent=indent;
    r->colon=(U)op_b_find_col(line);
    op_Sp effective=line;
    if(op_splen(line)>=10 && line.b[0]=='i' && line.b[1]=='m' && line.b[2]=='m' &&
       line.b[3]=='u' && line.b[4]=='t' && line.b[5]=='a' && line.b[6]=='b' &&
       line.b[7]=='l' && line.b[8]=='e' && line.b[9]==' '){
        effective.b+=10;effective=op_ss_trim(effective);
    }
    r->type_line=text+(U)(effective.b-line.b);r->type_length=op_splen(effective);
    r->type_colon=effective.b==line.b?r->colon:(U)op_b_find_col(effective);
    return (U)r;
}
/* ---- the loop ---- */
static U op__sov_c0_parse(U lns, U tbl)
{
    op_C0 c;
    c.tbl = (U *)(void *)tbl;
    c.arp = c.tbl + 7;
    c.are = c.tbl + 8;
    c.src_base = (S)c.tbl[10];
    c.kern_mode = c.tbl[11];
    c.need_priv = c.tbl[12];
    c.had_err = c.tbl[13];
    c.blank = c.tbl[14];
    c.g2v = -1;
    c.nh.h = 0; c.nh.cap = 0; c.nh.n = 0; c.nh.mem = 0; c.nh.memcap = 0;
    c.gh.h = 0; c.gh.cap = 0; c.gh.n = 0; c.gh.mem = 0; c.gh.memcap = 0;
    c.sh.h = 0; c.sh.cap = 0; c.sh.n = 0; c.sh.mem = 0; c.sh.memcap = 0;

    U ln_n = lns ? LLEN(lns) : 0;
    U params = op_ar_list(&c, 8);
    U bodies = op_ar_list(&c, 8);
    U body_lns = op_ar_list(&c, 8);
    U task_lns = op_ar_list(&c, 8);
    U task_user = op_ar_list(&c, 8);
    U glob_names = op_ar_list(&c, 8);
    U sglob_names = op_ar_list(&c, 8);
    U tops = op_ar_list(&c, 8);
    U tops_lns = op_ar_list(&c, 8);
    U tops_users = op_ar_list(&c, 8);
    U in_t = 0;
    U facts=op_ar_list(&c,8),cur_facts=op_ar_list(&c,8);
    U cur = op_ar_list(&c, 8);
    U cur_ln = op_ar_list(&c, 8);
    /* names_buf: pre-sized pcap = len + 8 (the source contract) */
    U pcap = ln_n + 8;
    U names_buf = op_ar_get(&c, 16 + pcap * 8);
    *(U *)(names_buf) = pcap;
    *(U *)(names_buf + 8) = 0;
    U names_n = 0;

    U li = 0;
    while (li < ln_n) {
        U raw = ELEM(lns, li);
        /* A column-zero comment changes no parser state. Preserve its
         * source-line position while avoiding scans for spans/colons. */
        if (raw && PB(raw, 0) == '#') {
            li++;
            continue;
        }
        U c0n0 = op_b_nind(&c, raw);
        op_Sp s = op_sp_of(raw);
        U th = 0;
        if (c0n0 == 0) {
            s = op_sp_trim_line(raw);
            if (c.need_priv == 0) {
                if (op_eq_private(s))
                    c.need_priv = 1;
                else if (op_pw_wipe(s))
                    c.need_priv = 1;
            }
            if (op_is_task_hdr(s))
                th = 1;
        }
        if (th == 1) {
            if (in_t == 1) {
                bodies = op_ladd(&c, bodies, cur);
                facts = op_ladd(&c, facts, cur_facts);
                body_lns = op_ladd(&c, body_lns, cur_ln);
            }
            U tn = op_b_tname(&c, s);
            if (op_hx_has(&c, &c.nh, tn)) { /* zz_dup */
                op_t1(c.tbl, op_H_PRINT, 2); /* Error: two with the same name */
                op_t1(c.tbl, op_H_SPRINT, tn);
                op_t1(c.tbl, op_H_SETERR, (U)op_file_ln(&c, li));
                op_t1(c.tbl, op_H_ERRWHERE, 0);
                c.had_err = 1;
            }
            op_hx_ins(&c, &c.nh, tn);
            ELEM(names_buf, names_n) = tn;
            names_n++;
            *(U *)(names_buf + 8) = names_n;
            /* params: tparams_g(th, s); th is 1 here */
            U tpl = op_b_tparams(&c, s);
            if (LLEN(tpl) > 7) {
                op_t1(c.tbl, op_H_PRINT, 3); /* Error: too many parameters (7 max) */
                op_t1(c.tbl, op_H_SPRINT, op_b_tname(&c, s));
                c.had_err = 1;
            }
            params = op_ladd(&c, params, tpl);
            U tu = 0;
            if ((S)li + 1 > c.src_base)
                tu = 1;
            task_user = op_ladd(&c, task_user, tu);
            task_lns = op_ladd(&c, task_lns, (U)op_file_ln(&c, li));
            cur = op_ar_list(&c, 8);
            cur_facts = op_ar_list(&c,8);
            cur_ln = op_ar_list(&c, 8);
            in_t = 1;
        } else {
            if (c0n0 == 0) {
                /* top-level non-header line: globals */
                U gok = 0;
                S gc = op_b_find_col(s);
                if (op_pw_hash(s)) {
                    gok = 0;
                    gc = -1;
                }
                if (gc > 0) {
                    if (gc < (S)op_splen(s) - 1)
                        gok = 1;
                }
                if (gok == 1) {
                    U gn = c.blank;
                    if (op_pw_alias(s)) {
                        op_Sp rest = op_ssp_cut(s, 4, (S)op_splen(s));
                        S t = op_b_find_sep(rest);
                        if (t > -1) {
                            unsigned char ob[] = {' '};
                            unsigned char nb[] = {'_'};
                            gn = op_b_repl(&c, op_ss_trim(op_ssp_cut(rest, 0, t)),
                                       ob, 1, nb, 1);
                        }
                    }
                    if (!op_pw_alias(s)) { /* `if not` on starts(s,"<-- ") */
                        unsigned char ob[] = {' '};
                        unsigned char nb[] = {'_'};
                        gn = op_b_repl(&c, op_ss_trim(op_ssp_cut(s, 0, gc)),
                                   ob, 1, nb, 1);
                    }
                    if (gn && op_splen(op_sp_of(gn)) > 0) {
                        if (!op_hx_has(&c, &c.gh, gn)) { /* gn_lookup == -1 */
                            glob_names = op_ladd(&c, glob_names, gn);
                            op_hx_ins(&c, &c.gh, gn);
                            if (op_zz_g2(&c) == 1)
                                op_g2_write_name(&c, gn);
                            op_Sp sgin9 = op_ss_trim(
                                op_ssp_cut(s, gc + 1, (S)op_splen(s)));
                            if (sgin9.b < sgin9.e && sgin9.b[0] == 34) {
                                if (!op_hx_has(&c, &c.sh, gn)) {
                                    sglob_names = op_ladd(&c, sglob_names, gn);
                                    op_hx_ins(&c, &c.sh, gn);
                                }
                            }
                        } else {
                            U dupok = 1;
                            if (op_dupok_name(op_sp_of(gn)))
                                dupok = 0;
                            if (dupok == 1) {
                                op_t1(c.tbl, op_H_PRINT, 4); /* Error: duplicate top-level definition */
                                op_t1(c.tbl, op_H_SPRINT, gn);
                                op_t1(c.tbl, op_H_SPRINT,
                                   op_ar_str(&c, op_sp_trim_line(raw)));
                                S fln = op_file_ln(&c, li);
                                op_t1(c.tbl, op_H_SETERR, (U)fln);
                                op_t1(c.tbl, op_H_PRINTINT, (U)fln);
                                c.had_err = 1;
                            }
                        }
                        /* sa check (inside `if length(gn) > 0`) */
                        U sa = 0;
                        if (gc + 1 < (S)op_splen(s)) {
                            op_Sp grhs = op_ss_trim(op_ssp_cut(s, gc + 1, (S)op_splen(s)));
                            unsigned char ob[] = {' '};
                            unsigned char nb[] = {'_'};
                            U gr = op_b_repl(&c, grhs, ob, 1, nb, 1);
                            if (op_span_eq(op_sp_of(gr), op_sp_of(gn)))
                                sa = 1;
                        }
                        if (sa == 0) {
                            tops = op_ladd(&c, tops, raw);
                            tops_lns = op_ladd(&c, tops_lns, (U)op_file_ln(&c, li));
                            if ((S)li + 1 > c.src_base)
                                tops_users = op_ladd(&c, tops_users, 1);
                            else
                                tops_users = op_ladd(&c, tops_users, 0);
                        }
                    }
                }
                if (gok == 0) {
                    if (op_splen(s) > 0) {
                        if (in_t == 1) {
                            if (op_pw_use(s) == 0) {
                                if (op_pw_hash(s) == 0) {
                                    op_t1(c.tbl, op_H_PRINT, 5); /* Error: a statement inside a task must be indented */
                                    op_t1(c.tbl, op_H_SPRINT, op_ar_str(&c, s));
                                    S fln = op_file_ln(&c, li);
                                    op_t1(c.tbl, op_H_SETERR, (U)fln);
                                    op_t1(c.tbl, op_H_PRINTINT, (U)fln);
                                    c.had_err = 1;
                                }
                            }
                        }
                    }
                }
            } else {
                /* indented line */
                if (c.need_priv == 0) {
                    unsigned pwb = PB(raw, c0n0);
                    U pwh = 0;
                    if (pwb == 112 || pwb == 119 || pwb == 9)
                        pwh = 1;
                    if (pwh == 1) {
                        op_Sp pnl2 = op_sp_strip_span(raw);
                        if (op_eq_private(pnl2))
                            c.need_priv = 1;
                        else if (op_pw_wipe(pnl2))
                            c.need_priv = 1;
                    }
                }
                if (in_t == 1) {
                    S law_handled = 0;
                    if (op_pw_law(s)) { /* s == raw span here (dead in practice:
                                      * c0n0>0 implies s.b[0]==' ') */
                        law_handled = 1;
                        op_Sp law_body = op_ss_trim(op_ssp_cut(s, 4, (S)op_splen(s)));
                        U law_bln = op_splen(law_body);
                        op_Sp law_name;
                        {
                            unsigned char un[] = {'u', 'n', 'n', 'a', 'm', 'e', 'd'};
                            law_name.b = un;
                            law_name.e = un + 7;
                        }
                        op_Sp law_cond = law_body;
                        if (law_bln > 0 && law_body.b[0] == 34) {
                            U law_q2 = 0;
                            U law_qi = 1;
                            while (law_qi < law_bln) {
                                if (law_body.b[law_qi] == 34) {
                                    if (law_q2 == 0)
                                        law_q2 = law_qi;
                                }
                                law_qi++;
                            }
                            if (law_q2 > 0) {
                                law_name = op_ssp_cut(law_body, 1, (S)law_q2);
                                law_cond = op_ss_trim(op_ssp_cut(
                                    law_body, (S)(law_q2 + 1), (S)law_bln));
                            }
                        }
                        S law_sp = -1;
                        U law_ci = 0;
                        while (law_ci < law_bln) {
                            if (law_body.b[law_ci] == 32) {
                                if (law_sp < 0)
                                    law_sp = (S)law_ci;
                            }
                            law_ci++;
                        }
                        if (law_sp > 0) {
                            law_name = op_ssp_cut(law_body, 0, law_sp);
                            law_cond = op_ss_trim(
                                op_ssp_cut(law_body, law_sp, (S)law_bln));
                        }
                        if (op_splen(law_cond) == 0) {
                            op_t1(c.tbl, op_H_PRINT, 6); /* Error: law expects a name and a condition */
                            law_handled = -1;
                        }
                        op_Sp law_ind = op_ssp_cut(op_sp_of(raw), 0,
                                             (S)(op_splen(op_sp_of(raw)) - op_splen(s)));
                        S law_ln = op_file_ln(&c, li);
                        cur = op_ladd(&c, cur, op_ar_str(&c, law_ind));
                        cur_ln = op_ladd(&c, cur_ln, (U)law_ln);
                        { /* ind + "if " + cond + " is 0" */
                            unsigned char a[] = {'i', 'f', ' '};
                            unsigned char b[] = {' ', 'i', 's', ' ', '0'};
                            op_Sp sa_, sb_;
                            sa_.b = a; sa_.e = a + 3;
                            sb_.b = b; sb_.e = b + 5;
                            cur = op_ladd(&c, cur,
                                       op_ar_cat4(&c, law_ind, sa_, law_cond, sb_));
                        }
                        cur_ln = op_ladd(&c, cur_ln, (U)law_ln);
                        { /* ind + "    print \"" + "LAW VIOLATED: " + name + "\""
                           * (split at 11/14 bytes: >=16-byte initialized locals
                           * become .rodata templates + relocations) */
                            unsigned char a[] = {' ', ' ', ' ', ' ', 'p', 'r',
                                        'i', 'n', 't', ' ', '"'};
                            unsigned char b[] = {'L', 'A', 'W', ' ', 'V', 'I',
                                        'O', 'L', 'A', 'T', 'E', 'D', ':', ' '};
                            unsigned char q[] = {'"'};
                            op_Sp sa_, sb_, sq_;
                            sa_.b = a; sa_.e = a + 11;
                            sb_.b = b; sb_.e = b + 14;
                            sq_.b = q; sq_.e = q + 1;
                            cur = op_ladd(&c, cur,
                                       op_ar_cat3(&c, op_sp_of(op_ar_cat3(&c, law_ind, sa_, sb_)),
                                               law_name, sq_));
                        }
                        cur_ln = op_ladd(&c, cur_ln, (U)law_ln);
                        { /* ind + "    print " + i2s(ln) */
                            unsigned char a[] = {' ', ' ', ' ', ' ', 'p', 'r',
                                        'i', 'n', 't', ' '};
                            op_Sp sa_;
                            sa_.b = a; sa_.e = a + 10;
                            cur = op_ladd(&c, cur, op_ar_cat3(&c, law_ind, sa_,
                                                        op_sp_of(op_b_i2s(&c, law_ln))));
                        }
                        cur_ln = op_ladd(&c, cur_ln, (U)law_ln);
                        if (c.kern_mode == 1) {
                            { /* ind + "    as long as" + " 1 is 1" (split 14/7) */
                                unsigned char a[] = {' ', ' ', ' ', ' ', 'a', 's', ' ',
                                            'l', 'o', 'n', 'g', ' ', 'a', 's'};
                                unsigned char b[] = {' ', '1', ' ', 'i', 's', ' ', '1'};
                                op_Sp sa_, sb_;
                                sa_.b = a; sa_.e = a + 14;
                                sb_.b = b; sb_.e = b + 7;
                                cur = op_ladd(&c, cur, op_ar_cat3(&c, law_ind, sa_, sb_));
                            }
                            cur_ln = op_ladd(&c, cur_ln, (U)law_ln);
                            { /* ind + "        hlt()" */
                                unsigned char a[] = {' ', ' ', ' ', ' ', ' ', ' ', ' ',
                                            ' ', 'h', 'l', 't', '(', ')'};
                                op_Sp sa_;
                                sa_.b = a; sa_.e = a + 13;
                                cur = op_ladd(&c, cur, op_ar_cat2(&c, law_ind, sa_));
                            }
                            cur_ln = op_ladd(&c, cur_ln, (U)law_ln);
                        }
                        if (c.kern_mode == 0) {
                            { /* ind + "    sys_exit(" + "232)" (split 13/4) */
                                unsigned char a[] = {' ', ' ', ' ', ' ', 's', 'y', 's',
                                            '_', 'e', 'x', 'i', 't', '('};
                                unsigned char b[] = {'2', '3', '2', ')'};
                                op_Sp sa_, sb_;
                                sa_.b = a; sa_.e = a + 13;
                                sb_.b = b; sb_.e = b + 4;
                                cur = op_ladd(&c, cur, op_ar_cat3(&c, law_ind, sa_, sb_));
                            }
                            cur_ln = op_ladd(&c, cur_ln, (U)law_ln);
                        }
                        /* starts(cut(raw,0,len(raw)-len(s)), "        ")
                         * sets dummy_dp - a no-op in the source; skipped */
                    }
                    if (law_handled == 0) {
                        cur = op_ladd(&c, cur, raw);
                        if(LLEN(ELEM(params,names_n-1))) cur_facts=op_ladd(&c,cur_facts,op_df_make(&c,raw,s,c0n0));
                        cur_ln = op_ladd(&c, cur_ln, (U)op_file_ln(&c, li));
                    }
                }
            }
        }
        li++;
    }
    if (in_t == 1) {
        bodies = op_ladd(&c, bodies, cur);
        facts = op_ladd(&c, facts, cur_facts);
        body_lns = op_ladd(&c, body_lns, cur_ln);
    }

    DFHeader *fh=(DFHeader*)op_ar_get(&c,sizeof(DFHeader));
    fh->magic=DF_MAGIC;fh->names=names_buf;fh->params=params;fh->bodies=bodies;fh->rows=facts;
    U return_facts=op_ar_list(&c,names_n+1);
    for(U f=0;f<names_n;f++){
        U fr=f<LLEN(facts)?ELEM(facts,f):0;
        return_facts=op_ladd(&c,return_facts,(U)df_ret_scan(fr,ELEM(bodies,f),ELEM(params,f)));
    }
    fh->returns=return_facts;c.tbl[31]=(U)fh;c.tbl[9]=2;
    /* publish */
    c.tbl[20] = names_buf;
    c.tbl[21] = params;
    c.tbl[22] = bodies;
    c.tbl[23] = body_lns;
    c.tbl[24] = task_lns;
    c.tbl[25] = task_user;
    c.tbl[26] = glob_names;
    c.tbl[27] = sglob_names;
    c.tbl[28] = tops;
    c.tbl[29] = tops_lns;
    c.tbl[30] = tops_users;
    c.tbl[12] = c.need_priv;
    c.tbl[13] = c.had_err;
    return 1;
}

U _sov_c0_parse(U lines,U table){
    U *t=(U*)table;
    if(t[9]==UINT64_C(5067184283696771121))return UINT64_C(5067204143524884529);
    if(t[9]==UINT64_C(5067204143524884529) && t[15])
        return front_records_native((const unsigned char*)lines,(U*)t[15],table);
    return op__sov_c0_parse(lines,table);
}
