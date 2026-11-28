/* Portable definition of the identifier-run length.
 *
 * The C seed exists to generate and oracle the Sovren port; it is not the
 * shipped compiler.  The port replaces this byte loop with a 32-byte AVX2 scan
 * (tools/fast/port_runtime.sov: pc_idc_span + pc_scan_idc), the same way it
 * replaces memchr/memcmp with hand-written pc_ tasks.
 *
 * Living in an included header keeps it out of the port: port_source.py only
 * translates functions whose source location is fast_singlepass.c itself, so
 * the call below becomes `pc_idc_span(...)` in tools/fast/pure_engine.sov.
 *
 * Contract: returns the number of leading bytes in [0,n) that satisfy is_idc().
 * The caller only enters on an is_id0() byte, so the result is at least 1.
 */
static size_t idc_span(const uint8_t *p, size_t n) {
    size_t k = 0;
    while (k < n && is_idc(p[k])) k++;
    return k;
}
