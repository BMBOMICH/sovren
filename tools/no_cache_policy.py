#!/usr/bin/env python3
"""Conservative source review tripwire, not a semantic proof of no caching.

Flags additions/changes to cache-like definitions and sidecar literals against
an explicit upstream inventory. Removing an inventoried construct is allowed.
Canonical symbol/string interning and in-run memoisation of pure functions are
NOT translation-result caching: they are globals initialised to zero in every
fresh process and never persist across runs or edits. What is forbidden is any
persisted intermediate, artifact/state sidecar, prefix replay, serve/warm path
or cross-run reuse of a translation result.

Two independent checks run:
  1. inventory drift -- every flagged construct's comment-stripped body hash
     must match the reviewed, frozen baseline. A change requires an explicit
     re-review (--freeze-baseline) with written justification; it is never an
     automatic pass.
  2. sidecar scan   -- NO .sov file anywhere in the tree may contain a
     persisted-output sidecar literal in executable (non-comment) text.
"""
import argparse, datetime, hashlib, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOKEN = re.compile(r'\b\w*(?:cache|memo(?:iz\w*|(?=_|\b))|replay|prebuilt)\w*\b|\b(?:wid_last_\w+|ik_last_\w+|ml_cut_\w+)\b', re.I)
EXT = re.compile(r'\.(?:ac(?:\.bin)?|lsug|sug|plk|deepoc|state_o|state)\b|\.prebuilt\b')

# Written justification for each inherited construct. Re-freezing after a
# source edit is only legitimate after reading the diff and adding a note here.
REVIEW = {
    'tools/fast/native_core.sov::emit_simd_guard fallback': 'Reviewed 2026-12-09 for M02/M07: SIMD_AVX_CACHE selects a runtime CPU/OS capability byte in the current emitted process. emit_simd_guard emits only code and relocations. CPUID, OSXSAVE and XGETBV establish the byte at process startup before users or workers run. Shared ELF uses the call-boundary probe. No source translation result, file, sidecar or cross-process value is read or reused.',
    'tools/fast/native_core.sov::main argc argv': 'Reviewed 2026-12-09 for M02/M07: the added SIMD_AVX_CACHE branch allocates an initially zero data cell in this emitted image, emits its startup probe/store, and binds its relocation before the image is written. Initial data sealing includes that cell. This is runtime CPU/OS state local to a new process, not a saved compiler translation. The rest of the original main body and all existing tripwire rules remain subject to their original review and strict identity checks.',
    'tools/fast/native_core.sov::ips_ce id depth':
        'Reviewed 2026-11-27: bounded pure integer evaluation uses at most 64 '
        'anonymous arena frames and 2048 full-key entries. Every call-site evaluation '
        'advances an anonymous generation tag; only successful values are installed, '
        'and inputs/outputs remain small checked integers. It performs no file I/O, '
        'never opens or writes an artifact/sidecar and cannot reuse a result in a '
        'later process or generation. Unsupported effects/loads, backward edges, '
        'cycles and exhausted depth/step budgets preserve the original runtime call.',
    'compilers/shared/cx86_p1.sov::scutr s st':
        'word_id() memoises its last (s -> intern kid) pair in wid_last_s/wid_last_r. '
        'Both globals start at 0 in every fresh process. Pure in-run reuse of a pure '
        'function; no file I/O, no sidecar, no cross-run or cross-edit state. '
        'Reviewed 2026-11-28 for R6: E1 adds the zero-initialized symbol ID '
        'kid__sov_arr_sum to the globals following this task. The inventory '
        'includes those declarations in the scutr span. The symbol ID is '
        'ordinary process-local compiler dispatch state; the task body and '
        'wid_last pair are unchanged, with no I/O or persisted result.',
    'compilers/shared/cx86_p4.sov::try_stmt_inline var rhs':
        'ml_collect_cached(bf) memoises ml_collect() results per body pointer in '
        'process-local lists (mlc_fi/mlc_txt/mlc_m/...), allocated lazily inside the '
        'run. No persistence, no translation-result reuse across runs.',
    'compilers/shared/cx86_p7.sov::try_scaled_mem name argc argl':
        'ik_cached(nm) compares a call-name slice pointer with ik_nm_ptr and returns '
        'ik_nm_kid on a hit; the cut arena is append-only so pointer identity is exact. '
        'Single-run interning shortcut, no file I/O, no sidecar.',
    'compilers/shared/cx86_p1.sov::word_id s':
        'The wid_last_s/wid_last_r last-result pair itself: two globals initialised to 0 '
        'in the data section, written and read only inside word_id() during one compile. '
        'No persistence of any kind.',
    'compilers/shared/cx86_p1.sov::ik_cached nm':
        'Definition site of the in-run interning shortcut described above. Compares '
        'ik_nm_ptr, falls back to intern_kid(); no file I/O, no sidecar literals.',
    'compilers/shared/cx86_p4.sov::ml_collect_cached bf':
        'Definition site of the per-body ml_collect() memo described above. C.4/C.6 '
        'replaced its linear scan over mlc_fi with a direct-indexed O(1) table '
        '(mlc_tab[bf] = ci+1, 0 = absent) plus mlc_tab_ensure() doubling allocator. '
        'It is still the SAME pure in-run memo: one entry per body, appended only on a '
        'miss, hit restores the same mq_* globals. mlc_tab/mlc_tn are globals '
        'initialised to 0 in every fresh process and reset to 0 by build_inl_set(); '
        'the table is a heap array allocated inside the current run. No file I/O, no '
        'sidecar, no persisted intermediate, no prefix replay, no cross-run or '
        'cross-edit reuse of a translation result.',
    'compilers/shared/cx86_p6.sov::try_mem name argc m0 m1 m2 i2 v2':
        'Calls ik_cached(name) for the same single-run interning shortcut; the block '
        'contains no file I/O and no sidecar literals.',
    'compilers/shared/bsd_cx86.sov::scutr s st': 'Inherited scutr span; the cross-target shared copies carry the same in-run string intern/inline-memo state as cx86_p1, initialised to zero in each fresh process. No file I/O, sidecar, or cross-run translation reuse.',
    'compilers/shared/bsd_cx86.sov::ik_cached nm': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/bsd_cx86.sov::word_id s': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/bsd_cx86.sov::ml_collect_cached bf': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/bsd_cx86.sov::try_stmt_inline var rhs': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/bsd_cx86.sov::try_mem name argc m0 m1 m2 i2 v2': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/bsd_cx86.sov::try_scaled_mem name argc argl': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/carm2.sov::scutr s st': 'Inherited scutr span; the cross-target shared copies carry the same in-run string intern/inline-memo state as cx86_p1, initialised to zero in each fresh process. No file I/O, sidecar, or cross-run translation reuse.',
    'compilers/shared/carm2.sov::ik_cached nm': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/carm2.sov::word_id s': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/carm2.sov::ml_collect_cached bf': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/carm2_darwin.sov::scutr s st': 'Inherited scutr span; the cross-target shared copies carry the same in-run string intern/inline-memo state as cx86_p1, initialised to zero in each fresh process. No file I/O, sidecar, or cross-run translation reuse.',
    'compilers/shared/carm2_darwin.sov::ik_cached nm': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/carm2_darwin.sov::word_id s': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/carm2_darwin.sov::ml_collect_cached bf': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/darwin_cx86.sov::scutr s st': 'Inherited scutr span; the cross-target shared copies carry the same in-run string intern/inline-memo state as cx86_p1, initialised to zero in each fresh process. No file I/O, sidecar, or cross-run translation reuse.',
    'compilers/shared/darwin_cx86.sov::ik_cached nm': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/darwin_cx86.sov::word_id s': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/darwin_cx86.sov::ml_collect_cached bf': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/darwin_cx86.sov::try_stmt_inline var rhs': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/darwin_cx86.sov::try_mem name argc m0 m1 m2 i2 v2': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/darwin_cx86.sov::try_scaled_mem name argc argl': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/menuet_cx86.sov::scutr s st': 'Inherited scutr span; the cross-target shared copies carry the same in-run string intern/inline-memo state as cx86_p1, initialised to zero in each fresh process. No file I/O, sidecar, or cross-run translation reuse.',
    'compilers/shared/menuet_cx86.sov::ik_cached nm': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/menuet_cx86.sov::word_id s': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/menuet_cx86.sov::ml_collect_cached bf': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/menuet_cx86.sov::try_stmt_inline var rhs': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/menuet_cx86.sov::try_mem name argc m0 m1 m2 i2 v2': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/menuet_cx86.sov::try_scaled_mem name argc argl': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/sovrenos_cx86.sov::scutr s st': 'Inherited scutr span; the cross-target shared copies carry the same in-run string intern/inline-memo state as cx86_p1, initialised to zero in each fresh process. No file I/O, sidecar, or cross-run translation reuse.',
    'compilers/shared/sovrenos_cx86.sov::ik_cached nm': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/sovrenos_cx86.sov::word_id s': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/sovrenos_cx86.sov::ml_collect_cached bf': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/sovrenos_cx86.sov::try_stmt_inline var rhs': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/sovrenos_cx86.sov::try_mem name argc m0 m1 m2 i2 v2': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/sovrenos_cx86.sov::try_scaled_mem name argc argl': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/windows_cx86.sov::scutr s st': 'Inherited scutr span; the cross-target shared copies carry the same in-run string intern/inline-memo state as cx86_p1, initialised to zero in each fresh process. No file I/O, sidecar, or cross-run translation reuse.',
    'compilers/shared/windows_cx86.sov::ik_cached nm': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/windows_cx86.sov::word_id s': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/windows_cx86.sov::ml_collect_cached bf': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/windows_cx86.sov::try_stmt_inline var rhs': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/windows_cx86.sov::try_mem name argc m0 m1 m2 i2 v2': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
    'compilers/shared/windows_cx86.sov::try_scaled_mem name argc argl': 'Inherited cross-target shared-copy in-run interning/memoisation; all state is process-local and initialised in the current compile. No persistence, sidecar, prefix replay, or cross-run translation reuse.',
}


def inventory(root):
    result = {}
    files = [root / 'tools/fast/rt.sov', root / 'tools/fast/native_core.sov',
             *sorted((root / 'tools/fast').glob('core_driver*.sov')),
             *sorted((root / 'compilers/shared').glob('*.sov'))]
    for p in files:
        text = p.read_text()
        rel = str(p.relative_to(root))
        lines = text.splitlines(keepends=True)
        starts = [i for i, l in enumerate(lines)
                  if l and not l[0].isspace() and re.match(r'\w+(?:\s+\w+)*:\s*(?:#.*)?$', l.strip())]
        for j, start in enumerate(starts):
            stop = starts[j + 1] if j + 1 < len(starts) else len(lines)
            code = ''.join(l.split('#', 1)[0] for l in lines[start:stop])
            hits = TOKEN.findall(code)
            if hits:
                key = rel + '::' + lines[start].strip().split(':')[0]
                result[key] = {'sha256': hashlib.sha256(code.encode()).hexdigest(),
                               'tokens': sorted(set(hits))}
        # Strings are intentionally included: source spellings of persistent output
        # sidecars should require review even if they occur only in flag diagnostics.
        literals = sorted(set(EXT.findall('\n'.join(l.split('#', 1)[0] for l in lines))))
        if literals:
            result[rel + '::sidecar-literals'] = {'literals': literals}
    return result


def sidecar_scan(root):
    """No .sov file may mention a persisted sidecar in executable text."""
    hits = []
    for p in sorted(root.rglob('*.sov')):
        for i, l in enumerate(p.read_text(errors='replace').splitlines(), 1):
            code = l.split('#', 1)[0]
            if EXT.search(code):
                hits.append(f'{p.relative_to(root)}:{i}: {code.strip()[:120]}')
    return hits


def freeze(root, out):
    constructs = inventory(root)
    unexplained = sorted(k for k in constructs if '::sidecar-literals' not in k and k not in REVIEW)
    payload = {
        'schema': 1,
        'note': 'Existing upstream constructs: inventory, not endorsement of result caching. '
                'Changes require explicit review. In-run memoisation/interning is allowed; '
                'persisted intermediates and cross-run reuse are not.',
        'reviewed_at': datetime.datetime.now().isoformat(timespec='seconds'),
        'review_host': __import__('platform').node(),
        'review': REVIEW,
        'unexplained_constructs': unexplained,
        'constructs': constructs,
    }
    Path(out).write_text(json.dumps(payload, indent=2) + '\n')
    print(f'froze {len(constructs)} constructs -> {out}; unexplained={len(unexplained)}')
    if unexplained:
        for k in unexplained:
            print('  UNREVIEWED:', k)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--inventory-root')
    ap.add_argument('--baseline', default=str(ROOT / 'tools/no_cache_inventory.json'))
    ap.add_argument('--freeze-baseline', metavar='PATH',
                    help='after an explicit written review, re-freeze the inventory')
    a = ap.parse_args()
    target = Path(a.inventory_root) if a.inventory_root else ROOT
    if a.freeze_baseline:
        freeze(target, a.freeze_baseline)
        raise SystemExit()
    current = inventory(target)
    if a.inventory_root:
        print(json.dumps({'schema': 1,
                          'note': 'Existing upstream constructs: inventory, not endorsement of result caching.',
                          'constructs': current}, indent=2))
        raise SystemExit()
    baseline = json.loads(Path(a.baseline).read_text())['constructs']
    bad = [k for k, v in current.items() if baseline.get(k) != v]
    persistent = sidecar_scan(ROOT)
    if bad:
        print('NO-CACHE REVIEW REQUIRED: ' + ', '.join(bad))
    if persistent:
        print('PERSISTED-SIDECAR LITERALS FOUND:')
        for h in persistent:
            print('  ' + h)
    if bad or persistent:
        raise SystemExit(1)
    print(f'no-cache source tripwire OK ({len(current)} reviewed constructs unchanged; '
          f'no persisted sidecar literals in any .sov)')
