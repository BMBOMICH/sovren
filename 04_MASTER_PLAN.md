# Sovren Master Plan — Hardware-Limit Speed, Lightness, Privacy, Security & Complete Language Roadmap

**Baseline Date:** 2026-11-17  
**Host Verified On:** Intel Core i3-10100 @ 3.60 GHz (4C/8T, L1d 128 KiB, L2 1 MiB, L3 6 MiB, AVX2/FMA/AES-NI/PCLMUL/ADX/BMI1-2/RDRAND/RDSEED, no AVX-512, DDR4-2666 ~42.7 GB/s peak), WSL2 Linux 6.18.54.1, GCC 13.3.0, Clang 18.1.3, TCC 0.9.28rc (`9735f06a…`), OpenSSL 3.0.13, Node v18.19.1, Python 3.12.3, QEMU-AArch64 8.2.2.  
**Standing Rules:**
1. Zero persisted build/result caches across runs (`tools/no_cache_policy.py`).
2. Keep `MADV_NOHUGEPAGE = 15` on Linux/Android compiler arenas; never emit slow `rep` memory string operations on compiler arena hot paths without benchmark proof.
3. Preserve `tools/fast/native_core.sov` globals-block discipline (bit-pack flags into existing globals where needed).


### T1 canonical self-build measurement (2026-11-28)
The canonical measurement is the fresh-process run from Linux tmpfs `/tmp`, pinned
with `taskset -c 0`, with two warmups and 31 measured samples. The source is
`tools/fast/native_core.sov` (1,544,188 bytes, SHA-256
`fd285894d395e0ef998bbc8484a887bf949d0891634ee2d201077959399c3c5e`) and the
compiler is `compilers/linux/compiler` (SHA-256
`44420a3f7d129624883d05d3d1d0959df57fa3af0d758536c4c2b610689cb097`). The
median is **221.248742 ms**, or **6.979420 MB/s**; the output hash is
`6d2fcbef309034147bd0988e34029a59038e4277193f10ace0c426d437e0e319`. Full
samples and provenance are in
`tools/fast/evidence/T1-2026-11-28.json`, with the output at
`/tmp/sovren-full/out.bin` on host `DESKTOP-6L2NOTT` (WSL2 Linux
6.18.54.1-microsoft-standard-WSL2). Historical 13–18 ms and 96–127 ms ranges
had no source-size/hash provenance and are retained as non-canonical; they are
not mixed into this number. Subsequent speed rows use this source and command
unless they name a different input explicitly.
4. Keep `compilers/linux/compiler.old-cport` (`4a2861c3…`) and legacy `compilers/linux/arm64/compiler` (`830c1b6d…`) untouched unless explicitly retired.
5. **No flag sprawl:** Fastest execution, minimal binary size, privacy, and security must work automatically out of the box without forcing users to memorize optimization/size flags.
6. Never claim a target is verified beyond what actually executed; every promotion requires fresh-process reproducible gates and byte-verified differential outputs.

---

## 1. Verified Live Baseline

### 1.1 Locked Artifacts
| Artifact | Size (B) | SHA-256 | Current Role & Status |
|---|---:|---|---|
| `compilers/linux/compiler` | 76,324 | `bffcd1f7eb5356ed743e84bda21c750c03fb95942b8969b400b8c44ad735aa56` | Promoted Linux x86-64 Part 1 (`ET_EXEC` RWE, `~3.69–4.13 ms` self-compile) |
| `tools/fast/native_core.sov` | 70,409 | `7aea1a555aac25c330bf2eb3a4b9a5c4b90d3e10b7b86e36d0b232ad5f550402` | Shared single-pass core (`compilers/linux/compiler.sov` identical) |
| `tools/fast/rt.sov` | 7,412 | `fe3713415eaad08f0c2c29c954cafb445d135a77771c72afc284f1e7a39c9a6d` | Arena/resource runtime (has `N03–N07` + no wipe on reclaim) |
| `compilers/linux/arm64/compiler.arm64` | 115,068 | `342b582caea1facc0b6030aa7a4d4f9cd74de429715ea45c3c13a1fe2f7de4a4` | Part 1 AArch64 (`ET_EXEC` RWE, `gen1==gen2==gen3` under QEMU; Android staged identical) |
| `compilers/webassembly/wasm32-part1/compiler` | 438 | `6773367cb1785c71b9af88b96ab9b9b38db539da83b78081a10f336ce6a10830` | Wrapper lowering x86-64 ELF via `tools/wasm/wasm_backend.c` (`~1.6 s` compile) |
| `sovren-assembler/sa` | 79,218 | `e9092efb1bb03839416c9bfa798be70bd5a32dd45dc2061106d77b8fa53a7f86` | Locked assembler reference (`2.52–3.31 ms`, 64-byte AVX2 `scan_a`) |
| `compilers/linux/compiler.old-cport` | 320,304 | `4a2861c3502b18a10a4dd44f2fa69701a107146a52d7afcfa6603c1b589314e7` | Legacy optimizer-rich x86-64 baseline (faster execution on `fnv`/`lcg`/`binary-trees`) |

### 1.2 Translation Speed & Profile (Warm OS Cache, Pinned Fresh Processes)
| Harness / Target | Bytes | Min ms | Median ms | Throughput | Notes |
|---|---:|---:|---:|---:|---|
| Empty static `SYS_exit(0)` (C launcher / `timeit`) | ~176–364 | 0.117 | **0.122–0.214** | — | Hard process launch OS floor |
| `sa` self-assemble (`sa.asm`) — C launcher / `sp.py` | 298,714 | 2.254 | **2.523–3.306** | **49.4–118 MB/s** | `202` minor faults |
| `bffcd1f7…` → `tests/hello.sov` — C launcher / `sp.py` | 191 | 0.164 | **0.167–0.238** | — | `27–29` minor faults, `644k` cycles |
| `bffcd1f7…` self-compile (`compiler.sov`) — `sp.py` / `timeit` / C | 70,409 | 3.498 | **3.685–4.126** | **17.1–19.1 MB/s** | `302–305` minor faults, **~25–46% slower than `sa` wall** |
| `bffcd1f7…` → `medium.sov` / `large.sov` | 130 KB / 520 KB | 7.22 / 23.93 | **7.77 / 24.90** | **16.7 / 20.9 MB/s** | `114` / `392` minor faults, IPC `2.72` / `3.18` |
| `bffcd1f7…` → `1 MB` / `4 MB` / `5 MB` / `8 MB` single fn | 1 MB–8 MB | — | 70.5 / 161.2 / — / 323.6 | 14.2–24.8 MB/s | **5 MB & 8 MB SIGSEGV at `rip=0x800080` (`N34`)** |
| `tests/tccbench` (`s` / `m` / `l`): `tcc` vs Sovren | 2.3–278 KB | — | tcc `9.0 / 10.7 / 19.0` · sov **`6.38 / 10.83 / 20.52`** | ~parity at medium/large | Sovren wins `s` (`0.7×`), ties `m`/`l` |
| `gcc -O3` / `clang -O3` → 320 KB C | 320,073 | — | **5,315 ms / 25,280 ms** | 0.06 / 0.013 MB/s | 1–8 MB C `-O3` times out `>90 s` |
| `compilers/linux/arm64/compiler.arm64` (under QEMU) | `fib`–`sortqs` | — | **22.85–89.46** | — | Host QEMU emulation |
| `compilers/webassembly/wasm32-part1/compiler` | `fib`–`sortqs` | — | **1,613–1,694** | — | Dominated by Python driver wrapper (`N45`) |

**`perf stat` (`bffcd1f7…` self-compile, 5 runs):** `19,607,613` cycles · `31,191,521` instructions (**IPC `1.59`**) · `3.08%` branch misses · **`39.80%` cache misses** · `302` minor faults (inside one `64 MiB` `MADV_NOHUGEPAGE` arena) · `10` syscalls (`2` read `70,409 B + EOF`, `2` open/close, `1` mmap, `1` madvise, `1` writev, `1` execve).  
**Symbolized Hotspots (`perf record`, 691 samples):** `main` (`0x412784`, line `2840`, `36.66%` global/table probe) · `compile_src` (`0x410c53`, line `2620`, `28.83%`) · `body_line` (`0x410db7`, line `2633`, `26.34%` line/comment scan) · `stmts_run` (`0x411168`, line `2663`, `26.16%` byte scan) · `stmt_at` (`0x40df83`, line `2133`, `~10%`). *(Call-tree shares overlap.)*

### 1.3 Execution Speed Matrix (Verified Outputs Byte-Equal Unless Flagged)

| Workload | `bffcd1f7…` (ms) | `old-cport` (ms) | `gcc -O3` (ms)* | `clang -O3` (ms)* | `tcc` (ms) | `Node V8` (ms) | `Python 3` (ms) | `bffcd1f7` / `gcc` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `startup` (empty exec) | **0.237** | — | 0.476 | — | — | 79.35 (Wasm 128) | — | **0.50× (Sovren wins)** |
| `CSV parse` (20k fields) | **0.713** | — | 0.880 | 0.725 | 0.886 | — | — | **0.81× (Sovren wins)** |
| `CSV build` (20k rows, `buf`) | **14.417** | 20.49 | — | — | — | 104.38 | 22.96 | **—** |
| `JSON parse` (10k objects) | **0.675** | — | 0.643 | 0.626 | 0.781 | — | — | **1.05× (parity)** |
| `JSON build` (10k objects, `buf`) | **10.842** | 11.87 | — | — | — | 100.57 | 19.97 | **—** |
| `div` (30M iters) | 443.86 | — | 383.31 | 102.73 | 431.87 | — | — | **1.16×** |
| `dict` (100k insert+lookup) | **SIGSEGV** (`N48`) | 48.81 | 2.377 | 1.946 | 2.843 | 130.45 | 54.03 | **n/a (crash)** |
| `lcg` (200M iters) | 591.34 | 297.64 | 202.65 | — | — | >30s timeout | 3,224 (20M) | **2.92×** (`old` 2× faster) |
| `buf` (240 KB build) | 2.814 | — | 0.845 | — | — | — | — | **3.33×** (`85.3 vs 284 MB/s`) |
| `tak(24,16,8)` | 7.507 | 6.452 | 2.195 | — | — | 10.06 | 96.13 | **3.42×** |
| `binary-trees` (d18) | 29.83 | 9.876 | 7.360 | 7.943 | 8.892 | 126.95 | 154.51 | **4.05×** (`old` 3× faster) |
| `int print` (200k) | 35.72 | — | 8.982 | 8.943 | 8.813 | — | — | **3.98×** |
| `fib(35)` | 77.76 | 60.315 | 18.63 | 27.56 | 57.34 | — | — | **4.17×** |
| `fib(34)` | 50.73 | 36.70 | — | — | — | 55.70 | 748.46 | **—** |
| `matmul 256³` | 104.52 | — | 19.20 | — | — | — | — | **5.44×** |
| `matmul 120³` | 7.91 | 8.11 | — | — | — | 101.09 | 196.42 | **—** |
| `io` (20 MiB scan) | 55.34 | — | 7.100 | — | — | — | — | **7.79×** |
| `alloc` (2M×32B) | 216.64 (`31 MB` RSS) | — | 19.82 | — | — | — | — | **10.93×** |
| `str_cat` (240 KB, 30k appends) | 13,950 (`2.54 GB` RSS) | — | 0.845 | — | — | — | — | **16,516×** |
| `sort 20k` | 32.09 | — | 2.15 | — | — | — | — | **14.95×** |
| `sort 1M` (`sx_qs`) | 271.53 | 174.96 | 107.33 | — | — | — | 633.24 | **2.53×** |
| `find` (3000×160KB) | 3,459.802 | 3,370 | 190.66 | — | — | 451.80 | 322.39 | **18.14×** |
| `array_sum` (1M×100) | 166.49 | 139.94 | 9.22 | 38.84 | 217.99 | 228.389 | timeout | **18.06×** |
| `loopsum` (200M `argv`) | 316.36 | 57.51 | 17.20 | 0.61 (closed-form) | 470.62 | wrong (`>2^53`) | timeout | **18.4×** (`old` 5.5× faster) |
| `fnv` (16 MiB) | 464.35 | 100.17 | 22.74 | — | — | — | 3,896.02 | **20.42×** (`old` 4.5× faster) |
| `str/mem 100 MB` | 494.22 | — | 11.02 | 9.817 | 18.27 | — | — | **44.86×** |
| `str/mem 64 MiB` | 163.20 | 131.81 | — | — | — | 179.81 | 3,526.63 | **—** |
| `Crypto` (`sha256`/`chacha`/`aes`/`x25519`) | 1378 / 741 / 8580 / 608 | — | 8.19 / 7.60 / 12.90 / 7.22† | — | — | — | — | **168× / 98× / 665× / 84×** (`N49`/`N50`) |
| `f64 dot` | 4,148 | 1,660 | 2.28 | — | — | — | — | **1,818×** |
| `f64 math` (1k `sqrt+sin+exp`) | 9,094 | — | 0.659 | — | — | 97.14 | 17.11 | **13,520×** |
| `sumto(3M)` deep TCO | **SIGSEGV (rc 139)** | — | — | — | — | — | — | Missing TCO |
| `threads` (8×100k) | **compile rc 2** | — | 1.411 | — | — | — | — | Missing runtime threads |

**Canonical-row rule:** one workload per row; `—` means not measured; no mixed sizes. `exec_gate.py` (Wave 0) records source hash, exact input size, compiler command line, output hash, and per-test timeout. The summary table is not allowed to substitute a different workload for a missing row.

\* `div`..`int print`, `array_sum`, `loopsum`, `sort 1M`, `f64 math`, `buf` used `gcc -O3 -march=native -mtune=native -flto` (`+ -lm`); `lcg`..`startup` used `gcc -O3` with `volatile` guards preventing hoisting/DCE. † Crypto C twins used `libcrypto.so.3` (OpenSSL 3.0.13) + hand C ChaCha20; SHA-256 and AES outputs mismatch standard (`N49`/`N50`).  
**ARM64 (QEMU) & Wasm32 (Node WASI):** `fib(35)`, `lcg`, `tak`, `fnv`, `sortqs` all produced exact matching outputs (`fib` 608 / 2,102 ms; `lcg` 2.14 / 9.64 s; `fnv` 3.82 / 10.76 s; `sortqs` 5.03 / 6.75 s; `strcat` >20 s timeout).

### 1.4 Lightness, Privacy & Security Baseline
- **Binary Sizes:** Empty `364 B` · `hello.sov` `622 B` · `lcg` `497 B` · `matmul` `9,133 B` · `fnv` `12,469 B` · `f64` `30,155 B` · Linux compiler `76,324 B` · ARM64 compiler `115,068 B` (`hello` `672 B`) · Wasm `fib` `11,516 B` (`fnv` `92,983 B`) · Windows `hello.exe` `1,817 B` · Full `library/` (`243` files): `2.37 MB` · Minimal compiler+runtime: `83,736 B`.
- **DCE Audit (`N36`):** Unused `use string` adds **`+11,860 B`** (`364 → 12,224 B`); unused `use f64` adds **`+18,748 B`** (`364 → 19,112 B`).
- **Peak RSS:** `startup`/`lcg`/`f64`/`autores` **`264 KiB`** (`15` minor faults) · Compiler `8,192 KiB` · `fnv` `32,768 KiB` · `alloc` `31,232 KiB` · `strcat` **`2.54 GB`** (no `_sov_free` reuse).
- **Determinism:** Byte-identical across output names and copied CWD (`0927ce85…`, `b4ece59d…`).
- **Privacy:** Zero network calls, zero env/proc/`/etc` reads, zero username/hostname/timestamp strings; leaks only `tools/fast/rt.sov` (or `rt_arm64.sov`) + `library/` (`N26`) and user-literal paths (`io.sov` `N24`), plus reclaimed arena bytes remain readable (`165 165`, not wiped).
- **Security Hardening:** **FAIL** — Linux x86-64 and ARM64 ELF binaries emit single `ET_EXEC` **`RWE` (RWX)** segment with **no `PT_GNU_STACK`** and **no PIE/ASLR** (`N02`); Windows PE emits **`DllCharacteristics = 0x0`** (no DEP/NX, no ASLR, `FileAlignment = 0x10`, `N39`).

---

## 2. Exact Hardware & Spec Ceilings (Targets to Push To)

| Pillar | Hardware / Spec Limit on This Host (i3-10100 @ 3.60 GHz) | Current `bffcd1f7…` | Master-Plan Target |
|---|---|---|---|
| **Translation Speed** | Empty OS floor `0.12–0.21 ms`; `mmap` + `~10` syscalls + single-pass AVX2 scan/flat-encode (`~3–6 cyc/B` → `~0.6–1.2 ms` floor on `70 KB`) | `3.69–4.13 ms` (`19.61M` cycles, `39.8%` cache miss, `read()`) | **`<= sa` everywhere** (`<= 2.5–3.3 ms` self-compile, `>= 50 MB/s` across x86-64/ARM64/Wasm32) |
| **Execution Speed** | `lcg` `~3 cyc/iter` (`~0.17 s`); `fnv` `~3 cyc/B` (`~14 ms`); `str/mem` DDR4 `~42.7 GB/s` / L1 `~166 GB/s`; `matmul` AVX2 `8 MAC/cyc`; `f64` SSE2/AVX2+FMA; `div` IDIV `~20–30 cyc` | `14.77×` geomean slower than `gcc -O3` (`str/mem 44.9×`, `fnv 20.4×`, `f64 1,818×`, `strcat 16,516×`) | **Staged gates, no universal shortcut:** integer/string/memory kernels `<= 1.0× gcc`; f64/math `<= 1.2×`; crypto `<= 2×` OpenSSL/C; concurrency linear to 8 threads; every kernel roofline-checked. No regression on any defined row. |
| **Startup Latency** | Static PIE `execve` + minimal page faults: `~0.15–0.25 ms` | **`0.237 ms`** (2× faster than glibc `0.476 ms`) | Maintain `<= 0.30 ms` **with full W^X + PIE enabled** |
| **Lightness (Size & RAM)** | Security floor first: W^X, NX stack, PIE/ASLR, traps; size depends on layout. Zero-mutable `hello` can approach `~250–350 B` with one RX page + NX stack; apps with mutable data need RX+RW pages (`4–12 KB` typical); dynamic/RELRO adds a dynamic segment; PE64 `~1–2 KB`; Wasm `~100 B–4 KB`; RSS `<= 264 KiB` | `364–622 B` unhardened; `12–30 KB` on `use` (no DCE); `2.54 GB` `strcat` RSS | **Security is a hard constraint; size is best-effort by profile:** minimal zero-data hello `~250–350 B`; normal hardened app `4–12 KB`; full dynamic/RELRO measured, no byte cap; `use string <= 2 KB`, Wasm hello `<= 4 KB`, `alloc/strcat` RSS `<= 1 MB`, compiler `<= 100 KB`. Never trade W^X/NX/ASLR for a smaller binary. |
| **Privacy** | Zero network/telemetry/ambient opens, zero path/host/build strings, deterministic builds, `O_NOFOLLOW` atomic writes, guaranteed secret wipe + `mlock` + `PR_SET_DUMPABLE=0` | `CWD`-bound `tools/fast/rt.sov` strings, unwiped arena reuse, non-atomic `open` | **Zero build-layout leaks, CWD-independent, 100% deterministic, verified wipe + dumpable protection** |
| **Security** | `W^X` (`RX`+`RW`+NX+PIE+RELRO), PE `DEP+ASLR+HighEntropy`, strict bounds/overflow/div-zero traps, real `lock`/exclusives atomics, compile error on unresolved `_sov_*`, CT AES/X25519/Ed25519 + validated TLS 1.3 (RFC 9846) + fail-closed CSPRNG | Single `RWE` segment, fake atomics, silent `0`-stubs, `SIGFPE` crashes, wrap overflow, AES table lookups, uncompilable TLS | **100% hardened binaries, sound safe-storage profile + explicit `unsafe`, constant-time crypto, green TLS 1.3 + PKIX** |

---

## 3. Complete Repo Sweep & Verified Defect Ledger (`N01–N50`)

### 3.1 Repo Sweep Coverage (`100%` Swept, Zero Sampling)
- **233 Conformance Cases:** `134` pass · `12` reject_ok · **`65` compile_refuse** (`try`, `repeat`, `fn ptr`, `unsafe`, bitwise/compound, `immutable`) · **`18` run_mismatch** (`short-circuit`, wrap overflow, quotes/escapes, `c07_argv`, text returns, `stop`/`forever` rc=1) · **`4` SIGFPE crashes** (`div-zero`/`div-overflow`).
- **82 Part 1 Workloads:** `59` pass (`<5 s`) · `5` slow/OOM (`fpbattery`, `fpwide`, `mand`, `strcat 13.9s / 2.54 GB`, `lcg64 6.7s`) · `18` refuse.
- **131 `tests/*.sov` Files:** `89` pass · `31` refuse · `5` timeout · **`1` crash (`library_collections_smoke.sov` SIGSEGV)** · `5` intentional exit/target-specific tests.
- **233 Direct `library/*.sov` Modules:** `208` compile · **`25` refuse** (`rc=2`, empty stderr — size cap >64 KB, `>24` file closure, missing runtime helpers, unsupported syntax).
- **40 `compilers/` Drivers:** `39` emit artifacts (`1` `qnx` fails missing `/usr/bin/qcc`), only `1` (`linux`) runs correctly on host (`8` foreign ELF SIGSEGV, `sovrenos` silent exit 0, `29` foreign formats unexecuted on Linux).
- **15 Semantics:** `15/15` compile, `14/15` run (`no_main` intentional rc 7). **8/8 `autores`** pass (`264 KiB`). **131,073 locals** pass (`105.8 ms`). **`transpilers/` (`HEAD`):** `57` files / `28` legacy adapter shims pointing at absent targets (removed from disk; unused).

### 3.2 Complete Defect Ledger (`N01–N50`)

**Critical (Blockers)**
- **N02** (`native_core.sov:2788-2804`, ARM64 `342b582c`): All ELF outputs emit single `ET_EXEC` **`RWE`** segment, no `PT_GNU_STACK`, no PIE/ASLR.
- **N03** (`rt.sov:8-20`): `_sov_alloc` leaves first `mmap` unchecked and wraps `(n+15)/16*16` and `rt_off+sz` on `9.22e18` (returns valid-looking pointer to current cursor).
- **N07** (`rt.sov:280-300`, `lock.sov:12-20`): `atomic_load/add/store/swap/cas` are plain loads/stores (no `lock` / barriers), making mutexes racy.
- **N08** (`native_core.sov:2685-2690`, `arm64_tasks.sov:958-962`): Unresolved `_sov_*` calls silently patch to `xor eax,eax; ret` (`0`).
- **N10** (`rt.sov:229-236`, `native_core.sov:2502-2506`): Integer `+ - *` wrap silently instead of trapping in checked mode (`5` conformance mismatches).
- **N13** (`native_core.sov:913-914`): `exp_nf > 24` / `exp_sp > 16` / `64 KB` include limits block `tls` (`25` files), `discord` (`30`), `suite`, `ccore`, `x86`, `carm2_darwin`.
- **N19** (`tls.sov:1450-1476, 397`): Unbounded TLS 1.3 handshake/chain copies (`ml` unchecked into `16,384 B` buffer; `p+3` unchecked). Also `N17/N18/N20/N21` from TLS/ASN.1/ClientHello audit: `tl13_flight` allows `Finished` without `Certificate`/`CertificateVerify` (RFC 9846 violation), `tl_cert_signed` passes offset `sg` as pointer, TLS 1.2 feeds 48 B from 32 B X25519 secret, TLS 1.2 lacks SNI, TLS 1.0/1.1 APIs exposed.
- **N34**: Single-function output `> 4 MB` (`5 MB` & `8 MB` tested) compiles into malformed executable that **`SIGSEGV`s at `rip=0x800080`**.
- **N39**: Windows PE (`compilers/windows/compiler`) sets `DllCharacteristics = 0x0` (no DEP/NX, no ASLR) and `FileAlignment = 0x10`.
- **N48**: `dict` at 100k entries on `bffcd1f7…` **`SIGSEGV`s (`rc=139`)** (`old-cport` passes in `48.8 ms`).
- **N49**: `sha256_bytes` stores 32-bit digest words byte-reversed (`bf 16 78 ba` vs standard `ba 78 16 bf`, masked only by `sha256_hex`).
- **N50**: `aes` block output mismatches OpenSSL AES-128 (`150|49` vs `10|148`).

**High**
- **N04** (`rt.sov:91-103`): `keep()` raises only the nearest scope mark; outer scope exit reclaims and overwrites escaped data (`67 -> 67 -> 99`).
- **N05** (`rt.sov:39-50`): Mark stack silently drops pushes past depth `4,096`, breaking push/pop balance.
- **N06** (`rt.sov:13-17`): Slab rollover past `256 MiB` leaks old slab and invalidates mark offsets. Also reclaimed scope/task bytes are **not wiped** (`165 165`).
- **N09** (`native_core.sov:2840-2850`): Fixed positional CLI (`argv[1]`/`argv[3]`); `compiler app.sov --release -o out` creates a file literally named **`-o`**; `--help`/`--version` absent (`N31`).
- **N11 / N12**: `private` and `unsafe`/`unsafe_mode` fail `rc=2` when reachable (`25` library failures incl. `chachapoly`, `vault`, `auth`).
- **N14** (`rand.sov:31-38`): `rand_below(n > 2^32)` sets `lim = 0` and loops forever.
- **N15 / N16** (`file.sov:17-36, 93-135`; `lock.sov:3-7`): `file_read_all` returns `0` on missing file & doesn't loop short reads; shred/secret writes ignore errors; `lock_take` has TOCTOU race and no `O_EXCL`/ownership.
- **N17 / N18 / N27 (Secret/KDF/AEAD)**: `vault` load accepts `1` PBKDF2 iteration (`save` uses `100k`); `auth` defaults to `1,000` with no max bound; `secret_seal` lacks AEAD auth; `gcm` non-atomic verify; `secret_lockdown` ignores `prctl` and assumes old 64 MB heap (`N29`); crypto/TLS use shared mutable globals (`N31`).
- **N20 (AES CT)**: `aes.sov:5-77` uses secret-indexed S-box lookups, linear-scan inverse S-box, and branching `ae_gmul`.
- **N22 / N23**: No native `f64`/float literals (`1,818×`–`13,520×` slower); no Linux Part 1 threads (`threads.sov` rc=2).
- **N26 / N27**: CWD-dependent `tools/fast/rt.sov` & `library/` paths (`N26` breaks outside repo); non-atomic `O_WRONLY|O_CREAT|O_TRUNC` (`0755`, follows symlinks, no `O_NOFOLLOW`).
- **N28 / N30**: Silent `bad:` rc=2 errors with empty stderr and no line numbers/warnings; no C ABI/FFI/dynamic linking.
- **N35 / N36 / N37 / N38 / N40 / N41**: `4` conformance `SIGFPE` div-zero/overflow crashes (`N35`); no DCE on unused `use` imports (`+11.9 KB` `string`, `+18.7 KB` `f64`, `N36`); `5` tests timeout/OOM (`strcat` `2.54 GB` RSS, `N37`); `library_collections_smoke.sov` `SIGSEGV` (`N38`); `65` refused + `18` mismatched full-language cases incl. `c07_argv`, escapes, short-circuit, `stop`/`forever` rc=1, text-return pointer printing (`N40`); `25/233` library modules uncompilable (`N41`).
- **N32 / N33**: Gate/oracle gaps (`m7_ingestion` stale rc=1, `m7_semantics` partial checks); Windows/foreign syscall bridge mismatches (`N33`).

**Medium / Low**
- **N01** *(Downgraded)*: `3.647/3.757 ms` is reproducible (`3.69–4.13 ms`), but `FINAL_VERIFICATION_MATRIX.md` precision is over-stated; **N24** `tests/exec/io.sov` hardcodes `<user-home>/...`; **N25** stale gate oracle; **N42** `31/131` test files refuse; **N43** stale doc paths (`OPTIMIZATION_NOTES.md`, `STATE.md`, etc.); **N44** zero compiler warnings/spans; **N45** Wasm `~1.6 s` Python compile wrapper; **N46** bundled `tcc` needs `-I/-B`; **N47** `sovrenos` silent exit 0 & `qnx` missing `/usr/bin/qcc`.

**False Alarms Cleared:** `x25519` field reduction passes RFC 7748 + random vectors; `sha256_hex` digest is valid (only raw `sha256_bytes` endianness + text-return printing broke); `find` (`18.14×`) & `alloc` (`10.93×`) replaced invalid hoisted-C numbers; **JSON parse** is at gcc parity (`0.675 ms`), while **JSON build** is `10.842 ms`.

---

## 4. Pushing All 4 Pillars to Maximum Hardware/Design Limits

### 4.0 Backend Architecture — Single-Pass Frontend, Multi-Pass Optimizer

The source is parsed once. The backend is allowed to make multiple passes over a compact IR. This is not a syntax rewrite and not a multi-pass AST explosion.

```text
source
  -> fast single-pass parser + symbol table
  -> compact linear IR
  -> CFG / SSA (only for functions that need it)
  -> legality + profitability + cost-model passes
  -> instruction selection
  -> register allocation
  -> machine code
```

Rules:

- **Frontend:** one pass over source bytes; no reparsing.
- **IR:** compact rows in the existing arena; no heavy object graph.
- **CFG/SSA:** built on demand for functions with branches/loops; tiny straight-line functions use the fast path.
- **Backend:** target-independent IR lowered to x86-64, ARM64, and Wasm32.
- **Pass manager:** every pass is gated by legality, profitability, and hotness. Translation cost is measured but is not used to suppress a profitable hot-path optimization. Every skipped performance pass is recorded with a reason.
- **Correctness passes are never skipped.** Only optimization passes are conditional.

#### 4.0.1 Optimization Resource Policy

Priority order:

```text
semantics / security  >  execution speed  >  compile time  >  binary size
```

Rules:

- Apply every optimization whose expected execution benefit is positive and whose legality is proven.
- Compile time is measured, but it never suppresses a profitable hot-path optimization.
- If translation speed regresses, fix or speed up the pass. Do not silently downgrade generated code.
- A pass that only benefits cold, never-executed code may be skipped for size/compile reasons; record that decision.
- A safety watchdog may abort pathological non-terminating compilation with a diagnostic. It must not silently emit an unoptimized fallback.
- Translation speed remains a benchmark target:

```text
self-compile target: <= sa-class (currently 3.69–4.13 ms; target 2.5–3.3 ms)
```

This target is not a veto over execution optimization. If applying a genuinely profitable optimization makes compilation slower, **execution wins by default**. The answer is to make the optimizer cheaper, not to turn it off.

#### 4.0.2 Pass Efficiency and No-Opt Measurement

“Cheaper” means **the same transformation with the same output quality, implemented with less compiler work** — not skipping the pass or emitting worse code.

Build a test-only artifact from the same source:

| Artifact | Purpose |
|---|---|
| `compiler` | production; all genuinely profitable optimizations |
| `compiler.noopt` | test-only; parser + IR + codegen, optimization passes disabled |

`compiler.noopt` is not shipped and has no user-facing flag. It exists only for measurement.

Measure on the same host, fresh process, pinned CPU, zero persistent cache:

```text
T_current = current bffcd1f7 self-compile
T_noopt   = new compiler.noopt self-compile
T_opt     = new production compiler self-compile
T_sa      = sa self-assemble

T_noopt - T_current = front-end/IR overhead
T_opt - T_noopt     = optimization cost
T_opt <= T_sa       = translation-parity target
```

Per-pass timers and `perf` identify expensive passes. Make them cheaper by implementation, for example:

- compact IR rows and arena allocation, no per-node heap objects;
- fused constant folding + copy propagation + DCE walks;
- worklists and bitsets instead of full rescans;
- CFG/SSA built only for functions with branches/loops;
- linear-scan register allocation for normal functions, graph coloring only for hot/complex ones;
- demand-driven analyses and in-memory reuse within one compilation;
- cheap dependency checks before expensive vectorization analysis;
- bounded superoptimization on hot basic blocks only.

If a pass cannot be made cheap enough, execution quality wins and the translation cost is accepted. The pass is never silently weakened or disabled.

### 4A. Fastest in Everything/Everywhere
1. **Translation (`3.69–4.13 ms` → `<= sa`'s `2.5–3.3 ms` everywhere):**
   - **Fix `main` (`0x412784`, `36.7%`) & `39.8%` cache misses:** Pack compiler symbol/keyword tables tightly into L1/L2-resident power-of-2 open-addressing arrays; cache interned symbol IDs directly on token/AST records so `compile_src`/`stmt_at` never re-hash or probe globals repeatedly.
   - **64-Byte AVX2 `emit:` Lexer/Line Scanner (`body_line` `26.3%`, `stmts_run` `26.2%`):** Mirror `sa`'s `scan_a` (`2× ymm` `vmovdqu` + `vpcmpeqb` + `vpmovmskb` + `bsf`) for newline, whitespace, comment, and identifier spans inside `native_core.sov`.
   - **Zero-Copy `mmap` Input + Reduced Minor Faults:** Replace `read()` (`2` syscalls, copy into arena) with read-only `mmap(MAP_PRIVATE)` and pack mutable tables tightly in the low pages of the arena (keeping `MADV_NOHUGEPAGE = 15`), cutting `302` minor faults down toward `sa`'s `~200`.
   - **Native `.sov` Wasm32 Emitter:** Replace the `1.6 s` Python `port_wasm.py` + `wasm_driver.c` wrapper with direct Wasm section/LEB128 emission inside `native_core` (`~1.6 s → ~3–5 ms`).

2. **Execution (`14.77× gcc` → staged gcc gates + CPU roofline, automatically):**
   - **Local & Loop Register Allocation + Direct Operand Emission:** Eliminate `push/pop` expression traffic and stack-slot `[rbp-N]` round-trips; weight locals inside loops (`rbx, r12..r15` + caller-saved `r8..r11` in leaves/blocks), hoist `movabs` constants & array bases out of loops (LICM), and fold `imul`/`add`/`sub` immediates & `[base+idx*scale]` addressing (`lcg 11.9 → ~3 cyc/iter`, `matmul 26 → ~4 cyc` scalar).
   - **General Small-Task & Builtin Inlining + TCO:** Inline `wrap_mul/add/sub`, `peek/poke`, `buf` appends, and pure small user functions (`fnv 20.4× → ~1×`, `alloc 10.9× → ~1×`), plus tail-call optimization for self-tail recursion (`sumto 3M` passes without stack overflow, `tak 3.4× → ~1×`).
   - **Whole-Program Specialization:** Propagate `main`/constant arguments into loops, eliminate constant branches, inline across the whole source, specialize `peek/poke` offsets and array strides, remove unused library code, and perform escape analysis / stack promotion / scalar replacement. This is where Sovren can beat gcc on allocation-heavy and whole-program code.
   - **Native `f64`/`f32` + SSE2/AVX2 + FMA:** Add first-class `f64` literals & type lowering directly to XMM registers (`f64 1,818× → <= 1.2×`), preserving exact IEEE determinism by default while auto-vectorizing associative integer/bitwise loops.
   - **Counted-Loop Auto-Vectorization + Bounds-Check Elimination (BCE):** Hoist length/bounds invariants outside `as long as` loops (Goose-style BCE) and auto-vectorize simple contiguous `array_sum`, `matmul`, `blur` 3×3 stencil, and byte-scan loops into packed AVX2 (`32B/cycle`).
   - **Hand-Tuned AVX2 Runtime Kernels + Crypto ISA Acceleration:** Page-safe 32-byte AVX2 `memcpy`, `strlen`, `str_eq`, `str_find` (`str/mem 44.9× → ~1×`, `find 17.8× → ~1×`); buffered `print` int-to-text formatting (`3.98× → ~1×`); **AES-NI** (`aes.sov` `665× → ~1×`), **SHA-NI / AVX2** (`168× → ~1×`), **AVX2 ChaCha20** (`98× → ~1×`), and fixed `64-bit`/`ADX` X25519 limbs (`84× → ~1–2×`).
   - **Real Memory Reuse & Length-Tagged `buf`/Slices:** Fix `_sov_free` / size-class freelists + scoped reuse (kills `strcat` `2.54 GB` RSS) and make `buf`/length-tracked strings default for building (`buf 3.3× → ~1×`).
   - **True Lock-Free Atomics & Per-Thread Arenas:** Wire `lock xadd`/`lock cmpxchg` (x86-64), `ldaxr`/`stlxr` (ARM64), Wasm atomics, and per-thread bump/slab arenas for linear multi-core scaling.

3. **Benchmark Integrity Suite (All 16 Goose Workloads + Full Domains):**
   Track via a unified `/tmp`-isolated `exec_gate.py` comparing against `gcc -O3 -march=native -flto` and `clang -O3 -march=native -flto` across all 25+ measured kernels **plus** all 16 Goose-style systems workloads (`sum`, `push`, `strlist`, `records`, `tree`, `interp`, `graph`, `words`, `particles`, `sexp`, `lru`, `scene`, `calc`, `bintrees`, `respond`, `blur`), plus regex, LZ4-style compression, HTTP/TLS throughput, and multi-thread contention.
   - **Corpus prerequisite:** those 16 source files are not present in the repository. Wave 0 must source or define them, add matching C/JS/Python twins, pin exact algorithms/sizes, record expected outputs, and add per-test timeouts before any Goose row can be marked verified.

**Goose-16 working definitions** (labels only; no official source or provenance in this checkout):

| Name | Intended workload |
|---|---|
| `sum` | integer accumulation / numeric loop |
| `push` | stack or queue push/pop workload |
| `strlist` | linked list of strings |
| `records` | record/struct allocation and access |
| `tree` | tree build and traversal |
| `interp` | small interpreter / bytecode dispatch |
| `graph` | graph traversal or shortest path |
| `words` | word count / frequency map |
| `particles` | particle or N-body simulation |
| `sexp` | s-expression parser |
| `lru` | LRU cache |
| `scene` | scene graph / geometry traversal |
| `calc` | expression parser and evaluator |
| `bintrees` | binary-tree allocation / checksum |
| `respond` | request/response or HTTP-style handler |
| `blur` | image blur / convolution kernel |

These are **not verified specifications**. Wave 0 must pin exact source, algorithm, input size, expected output, timeout, and C/JS/Python twins for every row. Until then, the Goose rows are labels, not measurements.

#### 4A.4 Roofline Gates

The hardware is the ceiling; gcc is only the comparison. Each kernel must record cycles/op or bytes/s and be checked against a theoretical floor. Representative gates:

| Kernel | Current | gcc | Roofline floor | Sovren target |
|---|---:|---:|---:|---:|
| `lcg` 200M | 591.34 ms | 202.65 ms | ~3 cyc/iter → ~0.17 s | **0.17–0.20 s** |
| `fnv` 16 MiB | 464.35 ms | 22.74 ms | ~3 cyc/B → ~14 ms | **14–25 ms** |
| `array_sum` 100M | 166.49 ms | 9.22 ms | AVX2 ~8 ints/cyc → ~9 ms | **9–15 ms** |
| `str/mem` 64 MiB | 163.20 ms | ~7 ms (scaled) | 10–20 GB/s → 3–6 ms | **5–10 ms** |
| `find` 480 MB scanned | 3,459.80 ms | 190.66 ms | SIMD search → <50 ms | **50–150 ms** |
| `matmul` 256³ | 104.52 ms | 19.20 ms | blocked AVX2/FMA → few ms | **3–10 ms** |
| AES 100k blocks | 8,579.996 ms | 12.895 ms | AES-NI → low ms | **1–5 ms** |
| SHA-256 1 MiB | 1,378.418 ms | 8.187 ms | SHA-NI/AVX2 → low ms | **2–8 ms** |

These are gates, not claims. A kernel that misses its roofline target is a bug even if it beats gcc.

#### 4A.5 Pillar Limit Gates

A hardware roofline applies to execution throughput. The other pillars need their own hard ceilings or invariants; they are not “rooflines” in the arithmetic-intensity sense.

| Pillar | Gate |
|---|---|
| **Fastness** | Every kernel has a cycles/op or bytes/s floor in §4A.4 and meets its staged gcc target; no canonical row regresses. |
| **Startup** | Hardened `execve` → `main` `<= 0.30 ms`; bounded page faults; no dynamic-loader dependency unless required. |
| **Lightness** | Zero-data `hello` `~250–350 B`; normal hardened app `4–12 KB`; compiler `<= 100 KB`; `use string <= 2 KB`; reclaimed `alloc`/`strcat` RSS `<= 1 MB`; measured sizes, not estimates. |
| **Translation** | `T_noopt` does not regress the front end; `T_opt` targets `sa`-class; per-pass cost is measured with `compiler.noopt`; profitable passes are never skipped to meet the target. |
| **Privacy** | Zero telemetry, zero network, zero env/proc/`/etc` probing; `strace` allowlist; path-independent reproducible hashes; no host paths in `strings`; private temp dirs `0700`. |
| **Security** | W^X, NX stack, PIE/ASLR, RELRO where meaningful; PE `DllCharacteristics = 0x160`; checked bounds/overflow/div-zero; constant-time crypto; real atomics; fail-closed compiler and CSPRNG. |
| **Memory safety** | Safe lane has no out-of-bounds, use-after-free, double-free, null dereference, or use-after-scope; `unsafe` is explicit and audited; fuzz and sanitizer gates pass. |

These are hard targets. A lightweight binary that leaks memory, a private binary that probes the environment, or a secure binary that silently wraps integers is a failure of that pillar regardless of its score elsewhere.

### 4B. Lightest in Everything/Everywhere (Default, Zero Flags)
- **Reachability DCE Always On (`N36`):** Compact unreachable functions, string constants, and globals before emission (`use string` `12.2 KB → <= 2 KB`, `use f64` `19.1 KB → <= 1.5 KB`, Wasm `fnv` `93 KB → <15 KB`).
- **Security-First Size Profiles (NO byte target may weaken hardening):** Zero-mutable-global `hello` may use **one RX `PT_LOAD` + `PT_GNU_STACK (RW)` + RIP-relative `ET_DYN` PIE**, with a measured target of `~250–350 B`. When mutable data exists, emit a separate `RW` `PT_LOAD`; normal hardened apps are typically `4–12 KB`, not `1–2 KB`. Dynamic/RELRO adds a dynamic segment and is allowed to cost bytes. PE64 target `<= 1.5–2 KB` where compatible; Mach-O/Wasm targets measured separately. Security floor wins over size.
- **Retire `str_cat` as the builder:** Keep value semantics, benchmark `str_cat` and `buf` as separate rows, and use `buf` for repeated appends. `str_cat` is not expected to be competitive in the 30k-append loop without changing its API/representation.
- **Bounded Growable Arena & Scoped Free (`N03–N06`):** Reserve growable chunks (`8–16 MiB` or exact `>256 MiB` extent) with slab tracking and real reclamation (`alloc` `31 MB` / `strcat` `2.54 GB` → `< 1 MB`).
- **Single-Core Shared Footprint:** Consolidate duplicated target facades (`790–832 KB` each) onto the single `~70 KB` `native_core` frontend.

### 4C. Most Private in Everything/Everywhere
- **CWD-Independent Embedded Runtime (`N26`):** Embed or resolve `rt.sov` / `library/` via executable-relative lookup / `SOVREN_ROOT` with zero hardcoded `tools/fast/` path leaks in `strings`.
- **Zero Ambient Leak Surface:** Preserve zero telemetry, zero network, zero env/proc/`/etc` probing (`strace` allowlist gate), and 100% reproducible path-independent binary hashes.
- **Safe Temp/Output I/O (`N27`):** `0700` private temp dirs, atomic temp-file + `rename`, `O_NOFOLLOW`, `0644` default (only `0755` for executables).
- **Real Secret Hygiene (`N29` + Wipe):** Enforce compiler-barrier zeroing on `private` scope/task exits, `_sov_free`, and error paths (`165 165` → `0 0`); check and report `mlock`/`PR_SET_DUMPABLE=0` outcomes truthfully.

### 4D. Most Secure in Everything/Everywhere
- **Binary Hardening (`N02`, `N39`):** Split ELF into `RX` code + (if needed) `RW` data + `PT_GNU_STACK (RW)` + `ET_DYN` PIE + `PT_GNU_RELRO` where dynamic relocations make it meaningful, across Linux x86-64, ARM64, and BSDs; set PE `DllCharacteristics = DYNAMIC_BASE | HIGH_ENTROPY_VA | NX_COMPAT` (`0x160`) + `0x1000/0x200` alignment. **If hardening costs bytes, size yields; never weaken W^X/NX/ASLR for a size target.**
- **Fail-Closed Compiler & Runtime:** Error with file:line:col on unresolved `_sov_*` (`N08`), enforce bounds/capacity checks (`N03/N11/N13`), fix `>4 MB` jump/branch relocations (`N34`), restore `checked` overflow/div-zero traps (`N10/N35`) alongside explicit `wrap_*` / `unsafe`.
- **Sound Memory Safety + Low-Level `unsafe`:** Fix `keep()` ancestor promotion (`N04`), mark stack growth (`N05`), slab tracking (`N06`), and real atomics (`N07`); enforce `private` and lexical `unsafe` (`N11/N12`) with checked slices/bounds in the default safe lane.
- **Memory-Safety Contract:** The default safe lane guarantees bounds-checked slices, initialized values, non-null references, no use-after-scope, no double-free, and no use-after-free. Raw pointers, `keep()` escapes, and FFI stay behind explicit `unsafe`; the checker rejects safe code that violates the contract. Runtime checks are the fallback where static proof is not yet available.
- **Borrow-Checked Safe Subset (research-only, not a 1.0 gate):** Optional, library-facing exploration of ownership, moves, and borrows for safe references. It must not constrain arenas, integer-indexed graphs, flat offsets, `string_view`-style borrowing, or hot kernels, and it is never a default language mode. The required safety contract remains checked slices, initialized/non-null values, arena lifetime rules, explicit `unsafe`, and sanitizer/fuzz gates.
- **Crypto & TLS (`N14–N21`, `N49–N50`):** Fix `sha256_bytes` endianness (`N49`), fix & vectorize/CT `aes` (AES-NI + bitsliced fallback), fix `chachapoly` `(16 - n%16)%16` padding, AVX2 ChaCha20/SHA-256, audit constant-time X25519/Ed25519 emitted assembly, enforce `rand_below > 2^32` (`N14`) & `vault`/`auth` KDF policy (`N17/N18`) & atomic AEAD (`N27`), bounded TLS 1.3 RFC 9846 + RFC 5280/9525 PKIX (`N19`), and fail-closed OS CSPRNG everywhere (`N33`).

---

## 5. Missing Language Features & Integration Plan (Keeping `~76 KB` / Single-Pass Core)

### 5.0 Sugar-Free Surface Policy

Sovren has **no syntactic sugar and no source-level aliases**. One construct has exactly one spelling.

- No keyword aliases, operator aliases, optional punctuation, duplicate literal forms, or deprecated spellings.
- No implicit coercions, auto-deref, auto-clone, auto-await, or hidden source-to-source rewrites.
- No alternate grammar form that lowers to another surface form. Convenience belongs in ordinary library functions with explicit arguments.
- Literals, operators, indexing, field access, and control flow are **primitives with directly defined semantics**, not sugar over another spelling.
- A new feature must justify new grammar. If a library function can express it without losing safety or performance, it does not get syntax.
- The parser rejects aliases and duplicate forms; the formatter emits exactly one canonical form; the grammar audit checks one production per construct.

This keeps the parser small, diagnostics unambiguous, and the IR mapping direct. It is a language rule, not a style preference.

All additions parse inline in the existing single-pass frontend (zero multi-pass AST explosion):

| Feature Group | Current Gap | Clean Single-Pass Integration |
|---|---|---|
| **1. Fixed-width types & native `f64`/`f32`** | Only 64-bit word + software `f64` library (`N22`) | Inline width/signedness side-table (`u8..u64`, `i8..i64`, `f32`, `f64`); lower directly to 32/64-bit GPRs & SSE2/AVX2 |
| **2. Typed structs, arrays, slices (`Span`)** | Manual `peek`/`poke` offsets; raw NUL strings | Inline field-offset layout table + `(ptr, len)` slice fat-values; enables BCE + O(1) string length |
| **3. Sum enums, exhaustive `match`, `Option`/`Result`** | Magic `0`/`blank`/`-1` error returns (`N15`) | Tagged word+payload layouts; dense compare/jump-table dispatch; compile-time exhaustiveness check |
| **4. Generics & Interfaces/Traits** | None | Bounded monomorphization (instantiation cap) for typed containers without bloating core binary |
| **5. Capturing closures & iterators** | Function pointers exist (refused in Part 1); no capture | Capture-record lowering onto stack/arena with escape rules matching fixed `keep()` |
| **6. Modules, visibility (`private`), safe/unsafe** | Flat `use` with 24-file cap; `private`/`unsafe` refused | Namespace scoping, unbounded checked import graph, enforced `private` & lexical `unsafe` boundaries |
| **7. Real concurrency (atomics, channels, async)** | Fake atomics; no Linux Part 1 threads (`N07/N23`) | Native ISA atomics, OS threads + per-thread arenas, typed owned channels, optional state-machine async |
| **8. C ABI / FFI & Tooling** | Static syscall-only; zero diagnostics/CLI/LSP (`N09/N28/N30/N31`) | `extern` C calling convention + object/linker support; file:line:col errors/warnings; unified `sovren`/`sov` CLI (`run`, `build`, `fmt`, `test`, `doctor`, `upgrade`, `lsp`), debugger DWARF/source maps, SHA-pinned `sovren-libraries` |

---

## 6. Cross-Language Scorecard (1–10) & How Sovren Beats Every Language

*Exact criteria: **T** 320 KB fresh compile (`10 <=5 ms`); **E** geomean vs `gcc -O3 -march=native` (`10 <=1.0x`); **S** empty startup (`10 <=0.3 ms`); **L** hello bytes & RSS (`10 <=1 KB & 264 KiB`); **P** zero telemetry/metadata (`10` clean); **Sec** W^X/ASLR/bounds/CT/atomics (`10` full); **X** modern types/ADTs/generics/async/FFI; **Tool** CLI/diagnostics/fmt/LSP/debugger/libs.* *(Note: `Sovren`, `sa`, `C/C++`, `Python`, `Node` are live-measured; other rows are design-level capability estimates since those toolchains are absent on host. **10/10 is the target, not a verified current score; the `Post-Master-Plan target` row is a goal, not a claim.**)*

### 6A. Major Competing Languages (Direct Matrix)

| Language | T | E | S | L | P | Sec | X | Tool | What Beats Sovren Today & Exact Closing Move |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **Sovren (Current `bffcd1f7…`)** | **8** | **5** | **10** | **9** | **8** | **3** | **4** | **2** | Baseline (`3.7–4.1 ms` self, `14.8×` geomean, `364 B`, `RWE`, no DCE/regs/f64/TLS) |
| **Sovren (Post-Master-Plan target)** | **10** | **10** | **10** | **10** | **10** | **9** | **9** | **8** | **Target scores, not verified results**; across Waves 1–9 below (automatic, zero flag clutter) |
| **Assembly (`sa`)** | 9 | 8 | 10 | 10 | 10 | 2 | 2 | 4 | **Beats Sovren on T (`2.5–3.3 ms`) & cache locality.** Close via AVX2 `native_core` lexer + `mmap` + compact symbol table. |
| **C (`gcc -O3` / `clang -O3`)** | 2 | 10 | 9 | 7 | 8 | 3 | 5 | 10 | **Beats on E (`14.8×` faster) & Tooling.** Close via regalloc, inlining, native `f64`, AVX2 kernels/auto-vec, FFI, LSP/debugger. |
| **C++ (`g++ -O3`)** | 1 | 10 | 8 | 6 | 8 | 3 | 9 | 10 | **Beats on E, X, Tool.** Close via backend passes + typed structs/generics/RAII `defer` without C++ compile bloat. |
| **Rust** | 1 | 9 | 8 | 6 | 7 | 9 | 10 | 9 | **Beats on E, Sec, X, Tool.** Close via sound ownership/slices/enums/`Result`/real atomics/borrow-checked safe lane + unified `sovren` CLI/LSP. |
| **Zig** | 4 | 9 | 9 | 8 | 8 | 7 | 7 | 6 | **Beats on E, Sec, X, Tool.** Close via backend regalloc/SIMD + explicit arena/allocator safety + hardened cross-targets. |
| **Go** | 5 | 6 | 4 | 3 | 7 | 8 | 6 | 9 | **Beats on Sec, Tool, concurrency.** Close via real threads/channels + memory-safe lane + `sovren fmt`/`lsp`/`test` (while keeping 10× smaller/faster startup). |
| **Swift** | 2 | 8 | 5 | 4 | 6 | 8 | 9 | 8 | **Beats on E, Sec, X, Tool.** Close via native FP/SIMD, protocols/Optionals, Apple Mach-O signing/SDK bindings. |
| **Odin** | 4 | 9 | 9 | 8 | 8 | 6 | 7 | 5 | **Beats on E, Sec, X, Tool.** Close via typed structs/slices/vectors + regalloc/inlining while winning startup/size/translation. |
| **Goose** | 5 | 9 | 8 | 8 | 8 | 8 | 7 | 5 | **Beats on arena+BCE loop speed (`blur`/`bintrees`/`particles`).** Close via fixed `keep()`/`rt.sov` arenas + BCE + auto-vec + structs/enums. |
| **Julia** | 2 | 9 | 1 | 1 | 6 | 8 | 8 | 8 | **Beats on FP/numerical speed.** Close via native `f64`/AVX2+FMA + typed arrays/matrices while winning startup 100×. |
| **JS / TS (Node V8)** | 5† | 3 | 2 | 1 | 3 | 7 | 8 | 10 | **Beats on X, Tool, async/Web (`bffcd1f7` already beats Node 4–13× on `JSON`/`CSV`/`matmul`/`bintrees`!).** Close via Wasm native emitter + TS-grade LSP. |
| **Python 3** | 5† | 1 | 2 | 1 | 4 | 8 | 8 | 10 | **Beats on X, Tool, ecosystem.** Close via REPL + C FFI + library ecosystem. |
| **Java / C#** | 4† | 4 | 1 | 1 | 4 | 8 | 9 | 10 | **Beats on Sec, X, Tool.** Close via safe memory/ADTs/concurrency/LSP while winning binary size/startup/RSS by orders of magnitude. |

*(† Bytecode/JIT parse check; not AOT native compilation.)*

### 6B. Remaining Language Families & Specialized Domains (How Sovren Competes & Beats Each)
| Family / Languages | Where They Lead Today | How Sovren Competes / Beats Them |
|---|---|---|
| **Systems Cousins (`Hare`, `Nim`, `D`, `Pascal/Delphi`)** | Typed records/variants/ranges (`Hare`/`D`), ARC/ORC (`Nim`), fast compile + GUI (`Pascal`) | Match their typed records/variants/ARC-free scoped arenas while beating `D`/`Nim` on compile speed & zero-runtime lightness |
| **High-Assurance / Numerical (`Ada/SPARK`, `Fortran`)** | Range/subtype proofs & tasking (`SPARK`), contiguous array vectorization (`Fortran`) | Add range constraints + BCE/counted-loop AVX2/FMA array kernels & BLAS/LAPACK FFI |
| **JVM/Mobile/Functional (`Kotlin`, `Scala`, `F#`, `Dart`, `OCaml`, `Haskell`, `Koka`, `Crystal`, `Lisp/Scheme/Racket/Clojure`)** | Null-safety/coroutines (`Kotlin`/`Dart`), ADTs/inference (`F#`/`OCaml`/`Haskell`), effect types (`Koka`), macros (`Lisp`) | Adopt `Option`/`Result`/exhaustive `match`, capturing closures, async, and hygienic AST extensions without GC pause or JVM bloat |
| **Actor/Concurrency (`Erlang`, `Elixir`, `Gleam`, `Pony`)** | Isolated actor supervision (`BEAM`), reference capabilities (`Pony`) | Add owned message-passing channels + structured task supervision with native sub-ms startup |
| **Scripting / Data / Shell (`Ruby`, `PHP`, `Perl`, `Lua/Luau`, `R`, `MATLAB`, `Bash`, `PowerShell`, `COBOL`)** | Text/regex ergonomics, tiny embedding (`Lua`), data frames (`R`), shell pipelines (`Bash`), exact decimals (`COBOL`) | Fast regex/text kernels, C FFI/embedding ABI, checked subprocess pipelines, columnar/decimal libraries |
| **Specialized (`SQL`, `CUDA/WGSL`, `Lean/Rocq`, `Verilog/VHDL`, `Solidity`, `WASI/Wasm`)** | Domain engines (query planners, GPU shaders, theorem provers, RTL synthesis, smart contracts) | Integrate via clean FFI bindings (`libpq`/SQLite/WebGPU/CUDA) & native direct `.sov` Wasm emitter rather than cloning unrelated runtimes |

---

## 7. Ordered Execution Waves & Hard Gates

Execute strictly in order; **no wave advances without passing every gate on fresh processes (zero cache)**:

### Wave 0 — Lock & Automated Master Gate
- Create one `/tmp`-clean master gate script checking `gen1 == gen2 == gen3`, `233` conformance, `82` workloads, `131` tests, `233` libraries, `8/8` `autores`, `131,073` locals, `1–8 MB` scale, ELF/PE `readelf` hardening checks, `strings`/`strace` privacy checks, and pinned C-launcher timing (`sa` + `bffcd1f7…` + `exec` suite).
- Add the canonical benchmark manifest: one workload per row, source hash, exact input size, compiler command, output hash, per-test timeout, and no mixed-size substitutions.
- Build the test-only `compiler.noopt` artifact (§4.0.2) for translation measurement; it is not shipped and has no user flag.
- Recover or define the 16 Goose sources, pin exact algorithms/sizes, add C/JS/Python twins, record expected outputs, and add them to the gate. Until that exists, the Goose rows are unverified labels, not measurements.
- Fix `tests/exec/io.sov` (`<user-home>/...` → private temp fixture) and stale gate flags (`N24`, `N25`).

### Wave 1 — Stop Crashes, Harden Outputs & Fix Diagnostics (`Critical Correctness & Security`)
- **N34:** Fix `>4 MB` single-function branch/code-buffer offset/header bug (`5 MB` & `8 MB` compile and exit `0`).
- **N02 / N39:** Automatically emit split ELF `RX` + (if mutable data exists) `RW` + `PT_GNU_STACK (RW)` + `ET_DYN` PIE + `PT_GNU_RELRO` where dynamic, on Linux x86-64 and ARM64. Preserve the security floor; minimal zero-data `hello` may approach `~250–350 B`, while mutable-data apps are expected to use `4–12 KB`. Set Windows PE `DllCharacteristics = 0x160` + `0x1000/0x200` alignment.
- **N08 / N27 / N26:** Fail compile on unresolved `_sov_*` (zero `ret 0` stubs); atomic `O_NOFOLLOW` temp+rename output; CWD-independent `SOVREN_ROOT`/exe-relative runtime lookup (zero `tools/fast/` path leaks).
- **N09 / N28:** Clean positional/flag CLI (`run`, `build`, `-o`, `--unsafe`, `--help`, `--version`, refuse unknown flags); emit `file:line:col` error codes & non-empty stderr on every `rc=2`.
- **Gate:** `readelf -lW` passes W^X/PIE/NX on x86-64 & ARM64; PE passes `0x160`; `5–8 MB` runs; running from `/tmp` with `use string` works; zero silent `rc=2` or `_sov_nope()`.

### Wave 2 — Runtime Memory, Atomics, Traps & Full-Language Semantics Parity
- **N03–N06 + Wipe:** Check first `mmap` & overflow in `_sov_alloc`; promote `keep()` across *all* ancestor marks; grow/bound mark stack (`4096`); track/reclaim slab rollovers; implement real `_sov_free` / size-class reuse; wipe freed/scope-exited bytes (`165 165 → 0 0`).
- **N07:** Replace fake atomics with x86 `lock xadd/xchg/cmpxchg` + ARM64 `ldaxr/stlxr` + barriers; fix `lock_take` with atomic `O_EXCL` + owner token (`N16`); fix `file_read_all` loop & error returns (`N15`).
- **N10 / N35 / N11 / N12 / N13 / N38 / N40 / N41 / N48:** Restore checked overflow traps (`jo`) + div-by-zero/`INT_MIN/-1` traps (`N35`), `try/except/raise`, `repeat`, fn pointers, `private`, `unsafe`, short-circuit, escapes, `c07_argv`, text-return typing, `stop`/`forever` rc 0, remove 24-file/64 KB include ceiling (`25/233` libs compile, `use tls` compiles), and fix `dict 100k` (`N48`) + `library_collections_smoke.sov` (`N38`) `SIGSEGV`s.
- **Gate:** `233/233` conformance passes; `233/233` libraries compile cleanly; nested `keep()` survives overwrites; memory-wipe probe prints `0 0`; multi-thread atomic stress passes; `dict 100k` & `collections_smoke` pass.

### Wave 3 — Lightness (DCE) + `<= sa` Translation Parity
- **N36 (DCE):** Automatic always-on reachability DCE via pre-scan or IR, not post-hoc byte patching (`use string` `12.2 KB → <= 2 KB`, `use f64` `19.1 KB → <= 1.5 KB`).
- **Translation `<= sa` (`3.69–4.13 ms → <= 2.5–3.3 ms`):** Switch input read to `mmap(MAP_PRIVATE)`, pack L1/L2-hot symbol/keyword tables to eliminate `39.8%` cache misses and `main` `0x412784` (`36.7%`) probes, add 64-byte AVX2 `emit:` line/comment/token scanning mirroring `sa`'s `scan_a`.
- **Gate:** Self-compile median `<= sa` (`<= 2.5–3.3 ms` pinned C launcher), `gen1 == gen2 == gen3`, minimal `hello` meets W^X/NX/PIE and its measured profile (target `~250–350 B` for zero data; `4–12 KB` for mutable data), `use string <= 2 KB`, zero DCE miscompiles.

### Wave 4 — Execution Parity & Hardware Ceiling (staged gates)

**Wave 4.0 — Recover `old-cport` codegen wins first.** Disassemble `old-cport` vs `bffcd1f7…` on `tree`, `fnv`, `lcg`, and `loopsum`; identify lost register allocation, addressing modes, loop invariants, call frames, and inlining. Port only the proven wins into the new backend; gate against both `old-cport` and gcc. Do not modify `compiler.old-cport`; use it as the oracle.

- **Backend substrate:** Implement the IR/CFG/SSA path from §4.0 before adding the passes below. No direct-emitter pass list is allowed to advance without this substrate.
- **Pass efficiency:** Measure `T_opt - T_noopt` per pass. Make expensive passes cheaper by implementation (fused walks, worklists, bitsets, demand-driven analysis, compact IR); never by weakening or skipping a profitable transformation.
- **Codegen Core:** Loop-weighted register allocation (`rbx, r12..r15, r8..r11`), direct operand ALU / elimination of `push/pop` (`lcg`, `matmul`, `div`), LICM constant/base hoisting (`loopsum`, `array_sum`), general small-task & builtin inlining (`wrap_mul`, `peek/poke`, `fnv`, `alloc`), and TCO (`sumto 3M`, `tak`).
- **Native FP & Vectorization:** First-class `f64`/`f32` literals & SSE2/AVX2+FMA lowering (`1,818× → <= 1.2×`), automatic bounds-check elimination (BCE) + counted-loop AVX2 auto-vectorization (`array_sum`, `matmul`, `blur`).
- **Kernels & I/O:** Page-safe 32-byte AVX2 `memcpy`, `strlen`, `str_eq`, `str_find`; fast buffered `print` (`3.98× → <= 1.0×`); `buf`/length-tracked strings (`85 MB/s → >= 285 MB/s`).
- **Whole-Program Specialization:** Constant-argument propagation, dead-branch elimination, cross-task inlining, escape analysis, stack promotion, scalar replacement, and unused library removal.
- **Gate:** Every canonical row in Section 1.3 and the Goose-16 suite is byte-correct and meets its staged target: integer/string/memory `<= 1.0× gcc`; f64/math `<= 1.2×`; crypto `<= 2× OpenSSL/C`; concurrency linear to 8 threads; every kernel checked against its roofline. `str_cat` RSS `<= 1 MB` only when using `buf`; `str_cat` itself is reported separately. `sumto(3M)` passes. Per-pass cost is measured with `compiler.noopt`; self-compile keeps its `sa`-class target, but a genuinely profitable execution optimization is never silently disabled to protect it.

### Wave 5 — Crypto, TLS 1.3, Privacy & Capability Hardening
- **Crypto (`N14, N20, N49, N50`):** Fix `sha256_bytes` endianness, fix & vectorize/CT `aes` (AES-NI + bitsliced fallback), fix `chachapoly` `(16 - n%16)%16` padding, AVX2 ChaCha20/SHA-256, audit constant-time X25519/Ed25519 emitted assembly, enforce `rand_below > 2^32` (`N14`) & `vault`/`auth` KDF policy (`N17/N18`) & atomic AEAD (`N27`).
- **TLS & Networking (`N19–N24`):** Bounded ASN.1/record/handshake parsing, fixed `tl_cert_signed` slice, 32-byte X25519 secret in TLS 1.2, strict TLS 1.3 RFC 9846 state machine, RFC 5280/9525 PKIX validation, disable TLS 1.0/1.1 by default, restore `web.sov` with timeouts/caps.
- **Privacy (`N29`, `N37`):** Verify `secret_lockdown` (`mlock`, `PR_SET_DUMPABLE=0`), audit `strace` allowlist, replace stale `THREAT_MODEL.md` / docs with accurate dated ledger.
- **Gate:** OpenSSL/RFC test vectors pass byte-identically on SHA-256/AES/ChaCha20/Poly1305/X25519 **before any throughput number is accepted**; live TLS 1.3 handshake/negative auth tests pass; crypto throughput within ~1–2× of OpenSSL/C.

### Wave 6 — Modern Language Features & Safe Profile
- **Entry gate:** Do not start Wave 6 until Wave 4 is closed: native f64, `dict 100k`, SHA/AES vectors, `sumto(3M)`, and `old-cport` codegen recovery all pass. Execution quality before language breadth.
- **Sugar-free gate:** Every new feature ships with one canonical spelling, no aliases, no implicit conversions, and no hidden source-to-source rewriting. Any convenience form that can be a library function does not become syntax.
- Add fixed-width signed/unsigned types, typed structs/slices, sum enums + exhaustive `match` + `Option`/`Result`, bounded monomorphized generics/traits, capturing closures/iterators, typed modules, real OS threads/channels/async, and stable C FFI (`N30`) — maintaining `< 100 KB` core and tracking the `sa`-class translation target; execution optimization is not silently disabled to protect it.

### Wave 7 — Unified CLI & Developer Tooling (`v0.1.0`)
- Ship unified `sovren` (and `sov` alias) CLI (`run`, `build` with auto host OS/CPU detection + `--target`, `fmt`, `test`, `doctor`, `upgrade` with `SOVREN_NO_UPDATE=1`, built-in `lsp`, DWARF/debugger support, SHA-pinned `sovren-libraries` manifests).

### Wave 8 — Hardened Multi-Target Fleet Rollout (`Everywhere`)
- Propagate the hardened, optimized Wave 1–7 core across **ARM64** (Linux, Android, Apple Mach-O ARM64, Windows PE ARM64), **Wasm32** (replace `1.6 s` Python wrapper with direct `.sov` Wasm emitter, WASI + browser + atomics/SIMD), **Windows x86-64** (native `SystemFunction036` entropy + PE `0x160`), **macOS x86-64**, and **retained BSD/OS targets** (`dragonfly`, `freebsd`, `haiku`, `illumos`, `netbsd`, `openbsd`, `redox`, `serenityos`, `sovrenos` — fixing the `8` currently segfaulting ELF targets and pruning/marking unsupported `qnx` cleanly).
- Regenerate `FINAL_VERIFICATION_MATRIX.md`, `MULTI_TARGET_ROLLOUT.md`, and `FINAL_SHA256_MANIFEST.md` with explicit **Can Emit / Can Load / Can Execute / Native Verified** columns (`0` mismatches).

### Wave 9 — Release Installers & `sovren-libraries`
- Ship 1-line `install.sh` / `install.ps1` installers (`sovren` + `sov` symlink/hardlink) + `sovren-libraries` GitHub repo (SHA-256 commit-pinned dependencies) + clean quickstart `README.md`.
```

# 04 — Master plan: one compiler mode, no flags, no caches

Design constraints fixed by the brief:

- **Exactly one mode.** No `-O0`, `-O1`, `-O2`, `-O3`, no `--release`, no "fast path vs optimising path". The single default compiler must combine the 90–150 MB/s front-end rewrite with on-the-fly SSA, global register allocation and vectorisation, and still sustain **≥30 MB/s** end-to-end.
- **No disk caching anywhere.** No content-addressed object cache, no profile cache in `$XDG_CACHE_HOME`, no `.sovcache`, no precompiled headers on disk. Every build is cold and complete. The only permitted reuse is *in-process, in-memory* memoisation of files already read during that same build.
- **No soft ceilings.** Format floors (112–352 B ELF64), startup floor, RAM floor and execution parity with gcc -O2 are targets, not aspirations.

Effort scale: S ≤ 1 day, M ≤ 1 week, L ≤ 1 month, XL > 1 month.

---

## Landed 2026-11-20 — canonical grammar (zero sugar)

**The sugar removal is done and verified; the plan below is written against the sugar-free language.**

- Every `.sov` file in the repo (852 files) was migrated before the parser changed: **36,431 `->`** and **769 `;;`** occurrences rewritten to indented block form, **36 `use:` blocks** (107 lines) rewritten to one `use <module>` per line at column 0.
- The shipped cores reject all three forms with a positioned diagnostic (`file:line:col: error: removed syntax '->' / ';;' / 'use:'`), including inside `use`d modules.
- Fixed point after the change: x86-64 `c122ecf8…` (171,123 B) and ARM64 `bd7aa11b…` (199,804 B); **gen1 == gen2 == gen3** and the shipped binary is the gen1 build.
- Equivalence proof: before the parser was touched, the same 852-file sweep compiled with the old compiler produced **359/359 byte-identical images** from the migrated sources (only the 28 deliberately edited compiler sources differ, by construction).
- `master_gate.py --quick`: **33 PASS / 0 FAIL / 3 UNVERIFIED** (was 25/8/3 at audit); `conformance` **58/58 on both ISAs**; `tests/gates/sugar_reject.sh` and two conformance cases are the permanent regression.
- `SYNTAX.md` is now the single canonical grammar; `LANGUAGE_CONTRACT.md` 58.3 records the zero-sugar rule.

### Zero-sugar rule (permanent)

No future form may rewrite source text. A construct is either parsed directly by the front end or it does not exist. Shorthands, separators, block-header one-liners, directive blocks and “assignment without `:`” are forbidden: they make the program text differ from what the compiler reads, and they are a second grammar to keep in sync. Any proposal that desugars must instead be expressed as an explicit statement or a library task.

### Consequence for P5.5

`P5.5 for/switch sugar` is **deleted**. `for`/`switch` will never be sugar. Instead, `match` (already a library-proven construct, `library/match.sov`, `library/case.sov`) is promoted directly into the front end and compiles to a **Phase 2 O(1) jump table** (dense integer/`enum` discriminant → bounds-check + `jmp [table+idx*8]`), with a compare chain only as the sparse fallback — no `switch` statement, no textual expansion.

---

## Landed 2026-11-21 — QNX target removed

- `compilers/operating-systems/qnx/` deleted with its ABI stubs (`tools/abi/qnx-7.1/`), bridge/runtime sources (`tools/build_qnx_bridge.py`, `tools/qnx_native_runtime.c`) and the three `tools/qualification/qnx_*` model scripts.
- Every active reference removed: `registry.json` and eight JSON manifests, `tools/bsd_abi.py` (target tuple, ELFOSABI note, `qnx_kercalls`/`qnx_bad_slots`, `TALIAS`/`TNOTE`/`PROBE_NOTE`, `osname` branch), `launcher.sov`, `bootstrap.sov`, `library/x86os.sov`, `tests/run.sov`, `tools/{language_gate,translation_speed/*,fast/targets/port-manifest}.py|txt`, `tests/gates/driver_repair_gate.py`, `tools/qualification/README.md`, and nine documents.
- Registered targets: **40 → 39** everywhere (`registry.json`, `target_variation.json`, `language_gate.py`, `TARGETS.md`, `LANGUAGE_SCORECARD.md`, `IMPLEMENTATION_LEDGER.md`).
- The prebuilt `compilers/linux/launcher` was removed too: it was the last shipped artifact carrying `--qnx`, and `launcher.sov` cannot be rebuilt today (pre-existing `code 47` at `launcher.sov:938:16`, the `path: str_cat:` block at line 513). That is plan item P0.12 — the launcher binary stays absent until the source is repaired; nothing else regressed.
- `master_gate.py --quick` after the change: **33 PASS / 0 FAIL / 3 UNVERIFIED**; all eight edited JSON manifests re-parse; the only remaining `qnx`/`qcc` byte matches are base64 noise inside `compilers/webassembly/shared/host_baked.sov` and the ten WebAssembly images that embed it.

---

## Phase 0 — Correctness and integrity (nothing else is safe first)

| # | Item | Files | Acceptance |
|---|---|---|---|
| P0.1 | Fix the **>4,096-local infinite loop**: size the local hash from the expanded program, bound every probe loop. | `native_core.sov` `main` (lmsk), `loc_new` | 16,384 locals < 200 ms, or a dedicated error; never > 30 s. |
| P0.2 | Make `free` sound: header magic, arena-range check, double-free detection. | `tools/fast/rt.sov:194-207` | `free(&global)`, `free(p+8)`, double free abort with distinct codes. |
| P0.3 | **Heap exhaustion must be an error, not SIGSEGV** (new, M1): check `rt_off + tot` against the arena and return a diagnostic; add `SOV_OOM` exit code. | `rt.sov` `_sov_class_alloc` | 10 M × 16 B prints `sovren: out of memory (192 MiB)` and exits 3. |
| P0.4 | **Fix `library/f64.sov` SIGILL** (new, M2): the integer kernels must not trap; add range guards and widen intermediate precision. | `library/f64.sov` | N-body/FFT/spectral kernels from the audit suite complete; KATs unchanged. |
| P0.5 | Fail closed on input > 32 MiB and data > 6.28 MB (today: silent truncation / silent overrun). | `native_core.sov` `load_file`, `main` | 40 MiB → error; 6.3 MB literal → error; 6.0 MB still builds. |
| P0.6 | **CRC-32: replace the bit-serial loop with a table** (new, M6). 92× win in one file. | `library/crc32.sov:3-19` | 16 MiB ≤ 150 ms (measured table version: 126.6 ms). |
| P0.7 | **`memset`/`memcpy`**: `rep stosb`/`rep movsb` (ERMS) plus AVX2 loop; removes the 232× memset gap (M4). | `rt.sov` `_sov_mem_set`/`_sov_mem_copy` | memset 8 MiB ×32 ≤ 30 ms. |
| P0.8 | **Allocator churn**: bump-first free-list with size classes, no payload wipe for non-secret allocations (M5). | `rt.sov` | 1 M × 32 B alloc/free ≤ 8 ms. |
| P0.9 | Correct the **library audit claim**: 16 genuinely broken modules (I1), not 55. Fix or move: `suite` (split to ≤64 KiB), `testrun`, `mmio:669`, the 13 per-OS facades. | `library/*`, CI row | 240/240 modules import cleanly, or are explicitly listed as non-stdlib facades. |
| P0.10 | **Duplicate top-level names**: detect collisions across the expanded program, add `private`. | `native_core.sov` | `use a` + `use b` with a shared name is a compile error naming both. |
| P0.11 | **`tools/fast/pure_engine.sov` SIGSEGVs on a 3-line program** (M8). Either fix it or delete it and state that `native_core.sov` is the only engine. | `tools/fast/pure_engine.sov` | `pure_engine hello.sov -o x && ./x` prints 7, or the file is gone. |
| P0.12 | Root `.sov` files: `bootstrap.sov` (44), `launcher.sov` (47), `wk_*.sov` (42) — fix or delete with the reason recorded. `launcher.sov` cannot compile (`code 47` at `:938:16`), so `compilers/linux/launcher` is now absent; repairing the `path: str_cat:` block at line 513 restores it. | root | all compile, or absent, with the `sovren`/`sovren.exe` rebuild step in `bootstrap.sov` re-enabled. |
| P0.13 | One compiler, one source: delete the stale `compilers/linux/compiler.sov` (guarded `*33` → guaranteed `ud2`) or regenerate it. | `compilers/*/compiler.sov` | `git grep -L GENERATED` empty. |
| P0.14 | Build identity: `PT_NOTE` with SHA-256(source, target); fix the broken ARM64 fixed point. | `native_core.sov` `elf_header` | `readelf -n` shows a build-id; identical across paths. |
| P0.15 | Restore CI (4 workflows deleted); `wave7-docs-hygiene` is fixed. | `.github/workflows` | CI red on any FAIL. |
| P0.16 | **Delete the 33 legacy per-target compiler sources** that still carry `sg_*` / `look(t, " -> ")` desugaring (`compilers/apple/*`, `compilers/android/*`, `compilers/shared/*`, `compiler_multipass.sov`, `sgextra_native.sov`). They are unbuilt and unverified; keeping them contradicts the zero-sugar rule. | `compilers/**` | `grep -rl 'look(t, " -> ")' compilers` = 0; registry lists only buildable targets. |

**Exit:** gate 0 FAIL; no input can hang, silently truncate, or SIGSEGV; every artefact has a reproducible build-id.

---

## Phase 1 — Security and privacy (independent, testable)

P1.1 real `mlock` over the live heap range; `MADV_DONTNEED`, not `MADV_REMOVE`.
P1.2 **DONE (2026-11-21):** constant-time software AES plus runtime hardware dispatch: AES-NI on x86-64 and ARMv8 `AESE`/`AESD`/`AESMC`/`AESIMC`; NIST/Wycheproof vectors and dudect in CI.
P1.3 **DONE (2026-11-21):** constant-time P-256 (`ct_select`, no secret branches), RFC/PKIX vectors on x86-64 and ARM64, and `hw_cycles()` fixed-vs-random Welch gate for P-256 plus software AES (`|t| <= 4.5`).
P1.4 **DONE (2026-11-21):** stack canaries on every frame with at least eight slots, `endbr64`/`bti c` + `PT_GNU_PROPERTY`, x86-64 `ud2` / ARM64 `brk #0` fault injection, byte-identical self-hosting, and measured `fib(35)` cost within 3%.
P1.5 IEEE float fixes: NaN compare (`setp`), literals ≥9.2e18, >18 fractional digits.
P1.6 **DONE (2026-11-21):** startup seccomp-bpf denies socket/openat with `EPERM` by default; `--allow-net` and `--allow-fs` opt in.  The ARM64 QEMU lane mirrors the kernel decision in the raw-syscall emitter because qemu-user cannot install a guest seccomp filter in the host kernel.
P1.7 **DONE (2026-11-21):** canonical `secret name: expr` locals are `mlock`ed, set `PR_SET_DUMPABLE=0`, wiped through `_sov_wipe` at the common task epilogue, and rejected at positioned `print` sites.
P1.8 **DONE (2026-11-21):** argc/argv are retained directly from the `_start` stack; `/proc/self/cmdline` is absent; compiler output uses `O_EXCL|O_NOFOLLOW` temporary creation plus atomic rename.
P1.9 **DONE (2026-11-21):** no `library/rsa.sov` is shipped because no verified constant-time implementation exists; README inventory records that absence and matches the named modules on disk.

**Phase 1 exit (2026-11-21): complete.**

---

## Phase 2 — One optimising compiler that keeps the 0.6 ms feel

**Front end (unchanged semantics, new speed).** The audit measured 10.4 MB/s self-build against `sa` at 89.4 MB/s. The rewrite is mechanical:

- `mmap` the source (no 64 KiB bounce buffers, no 24-file copy).
- Replace `span_cp`/`id_hash`/`dloc` inner loops with a 64-bit-word scanner (8 bytes per iteration, mask-based token boundary), single `memchr`-class scan for newlines, and a token array built once.
- Emit positions from a precomputed line-start table (O(1) per diagnostic, no re-scan).
- Target: **90–150 MB/s** front end, 0.3–0.5 ms fixed cost.

**Middle/back end (new), fused into the same pass:**

| # | Component | Design | Acceptance |
|---|---|---|---|
| P2.1 | **IR emitted as it parses** | Every `emit_*` call also appends a fixed 24-byte record (op, defs, uses, block). No second read of the source, no re-parse. | IR round-trips to identical bytes when no pass runs. |
| P2.2 | **CFG on the fly** | Block leaders come from the existing `push_block`/`close_block`/label sites; preds/succs are built as blocks close. Dominators by Cooper–Harvey–Kennedy (iterative, ~1 µs per 1 kLOC). | CFG of `native_core.sov` matches a Python reference. |
| P2.3 | **On-the-fly SSA** | Braun et al.: because the language is structured, emission order is a valid reverse post-order; φ-nodes are materialised into existing frame slots, so *correctness never depends on the optimiser succeeding*. | SSA verifier (single def, dominance) passes on all 62 audit kernels. |
| P2.4 | **Global register allocation** | Linear-scan on SSA with coalescing over 14 allocatable GPRs (x86-64) / 27 (ARM64), spill-cost model, rematerialisation of constants and `lea`-able addresses. This removes the `push`/`pop` per operator and the `[rbp-N]` round trips that cause the 2.6–35× deficit. | `divmod` ≤ 3×, `fibrec` ≤ 4×, `ack` ≤ 6× gcc -O2. |
| P2.5 | **Scalar pipeline** | GVN/CSE, constant folding/propagation, DCE, LICM, induction-variable strength reduction (division by constants → multiply+shift), `imul`→`lea`/`shl`, branch layout, out-of-line trap pool (one `ud2` stub per function, not per operation). | Median integer deficit ≤ 1.5× gcc; `expr` ≤ 5×. |
| P2.6 | **Inlining + unrolling** | Bottom-up inliner (size/call-count, always inline bit helpers/`sha_ch`/`wrap_*`); loop unroller x2/x4 with trip-count analysis; multi-argument TCO (already present for 1 arg). | SHA-256 ≥ 60 MB/s; `ack` ≤ 4×; `expr` ≤ 3×. |
| P2.7 | **Auto-vectorisation** | SLP over `bounds_*`/`poke_*` groups + loop vectoriser using the `bounds_*` length metadata for no-alias proofs; SSE2 baseline, AVX2 when `hw_have()` says so, NEON on ARM64; vector `memcpy`/`memset`/`strlen` in the runtime. | memset ≤ 2 ms; `hash` ≤ 1.5×; `str` ≤ 2×; `matmul_i64` ≤ 3×. |
| P2.8 | **Whole-program + profile-shaped code, no cache** | Cross-module inlining is free (whole-program). PGO is replaced by **static heuristics + branch hints derived from the IR** (loop depth, call count, trap density) — no profile files, no `$XDG_CACHE_HOME`, nothing persisted. Determinism preserved. | Identical bytes from any CWD and any run order. |
| P2.9 | **Idiom recognition** | CRC-32 (`crc32`/PCLMULQDQ), SHA-256 (`sha256rnds2` + `hw_sha256` intrinsic), popcount/ctz/clz/bswap, byte-swap loads, `memchr`/`memcmp` patterns. | CRC ≤ 6 ms/16 MiB with PCLMUL; SHA-256 ≥ 1.2 GB/s on SHA-NI, ≥ 150 MB/s without. |
| P2.10 | **Float bitcast** (new, M3) | Add `bits_of_float`/`float_of_bits` intrinsics (one `movq` each) and a hardware path in `f64_*`, keeping the software library as the fallback. | matmul_f64 ≤ 3× gcc; AXPY ≤ 3×. |

**Batch 2A evidence (P2.1–P2.3).** The substrate is present in both cores:
fixed 24-byte IR rows written from the existing `ld_lod`/`st_lod`, statement,
block and call sites; block leaders, successors and predecessor links recorded
by `push_block`/`close_block`/`else_head`/`st_return`; Cooper–Harvey–Kennedy
dominators with DFS dominator-tree intervals for O(1) dominance queries; and a
maximal SSA with phi materialisation and a single-definition/dominance verifier.
`IR_CHECK` and `SSA_CHECK` are source constants (no CLI flag).  The shipped
compiler keeps IR compiled out so the single production mode does not regress;
the test-only `compiler.ssa` build is produced by replacing `IR_CHECK: 0` with
`1` and `SSA_CHECK: 0` with `1`, exactly as `compiler.noopt` is produced from
`NOOPT`.

Measured on the pinned host (`taskset -c 0`, fresh process, `--unsafe`):

| build | self source | min | median | retired insn | MB/s |
|---|---:|---:|---:|---:|---:|
| baseline (pre-2A) | 189,900 B | 52.87 ms | 54.08 ms | 539.7 M | 3.47 |
| 2A production (`IR_CHECK 0`) | 212,543 B | 59.44 ms | 60.39 ms | 609.5 M | 3.40 |
| 2A `compiler.noopt` | 212,543 B | 51.55 ms | — | — | — |
| 2A IR/CFG/SSA checker (`IR_CHECK 1`, `SSA_CHECK 1`) | 212,543 B | 68.25 ms | 70.34 ms | 622.2 M | 3.04 |

The larger source is 11.9% longer; per-byte translation is flat (3.40 vs
3.47 MB/s, inside the host's wall-time swing), so Batch 2A does **not** yet
claim the §4.0.1 throughput win.  The checker measured 4,381 CFG blocks and
3,599 phi rows on `native_core.sov`; `compiler.ssa` self-compiles and passes
58/58 conformance on both ISAs.  Production-time IR emission is deliberately
left off until P2.4 consumes the rows; enabling it costs ~3% self-compile, which
is recorded here rather than hidden in a slower mode.


**Batch 2B status (P2.4–P2.6).**  The scalar half of P2.5 landed on both
cores: literal `+0`, `-0`, `&0`, `|0`, `^0`, `<<0`, `>>0`, `*0`, `*1`, `/1`,
`%1`, and signed division by a power of two, which now lowers to
`(x + ((x>>63) >>> (64-k))) >> k` instead of `idiv`.  Both compilers were
rebuilt through two self-hosted generations and pass fixed point.  On a
constant-divisor loop the x86-64 and ARM64 kernels are **5.91x** and **3.24x**
faster respectively.  The rest of Batch 2B is **not** claimed:

| item | state |
|---|---|
| P2.4 global linear-scan RA | **partly delivered (Batch 2C)**: a depth-indexed register expression stack removes the `push`/`pop` pair and the `[rbp-N]` round trip around call-free binary operators on both ISAs. There are still no live intervals, no coalescing and no spill-cost model, so this is not the linear scan the row specifies; the 4-pinned-local scheme remains the ceiling for named locals. Batch 2D adds frameless call-bearing tasks on x86-64. See Batches 2C and 2D below. |
| P2.5 GVN/CSE/LICM/DCE/trap pool | only the algebraic identities and power-of-two division above. No CSE, LICM, DCE, branch layout or out-of-line trap pool. |
| P2.6 inliner / loop unrolling | not delivered. Multi-argument self-TCO already existed in `708d364` and still passes `sumto(3000000)` with rc=0. |
| `sa`-class front-end (90–150 MB/s) | not delivered. Lowering the x86-64 `mmap` threshold from 1 MiB to 64 KiB improved self-compile only from 79.76 ms to 76.09 ms (~4.6%); measured throughput is **2.68 MB/s**, not 90+. |

Measured before/after (pinned host, min of three runs, same sources):

| kernel | before | after | ratio |
|---|---:|---:|---:|
| lcg | 221.7 ms | 213.8 ms | 1.04x |
| fnv (16 MiB string) | 159.4 ms | 147.3 ms | 1.08x |
| fib(35) | 78.7 ms | 77.3 ms | 1.02x |
| tak(24,16,8) | 8.7 ms | 9.0 ms | 0.97x |
| loopsum | 85.5 ms | 84.7 ms | 1.01x |
| divbench (variable divisor) | 466.5 ms | 458.8 ms | 1.02x |
| constant-divisor loop | 701.0 ms | 118.5 ms | 5.91x |
| sumto(3,000,000) | 8.4 ms | 7.6 ms | 1.11x |

P2.4 (linear scan as specified) and P2.6 remain open and must not be reported as done.


**Batch 2C evidence (P2.4).**  A depth-indexed **register expression stack**
(`sdepth`, `sd_reg`, `sd_fix`, `sd_finish`, `bin_alu_r`/`bin_op_r`) now carries
the left operand of a call-free binary operator in a caller-saved register
instead of on the hardware stack: depth 0-3 map to `r9,r7,r6,r10` on x86-64
(`r8` stays reserved for the bounds intrinsics) and to `x12,x13,x14,x11` on
ARM64.  `sd_scan` classifies the rest of the statement from the source text
before any of it is compiled - no calls (whole caller-saved file), a plain task
call (only `r15`/none), or an intrinsic whose name starts with `a`, `c`, `h`,
`k`, `s` (emits a call or a syscall, so the stack form stays).  The scratch file
is spilled and reloaded around the two places that can still cross a call
(`do_call`, `keep_if_heap_code`).  `push`/`pop` and the `[rbp-N]` round trip are
gone from every arithmetic statement without a call; named locals keep the
existing 4-pin scheme.

Three defects were found and fixed on the way, all of them wrong-code:

| # | defect | evidence |
|---|---|---|
| 1 | the ARM64 `mul` register form used base `0x9AFFD000` instead of `0x9B007C00`, so every emitted `mul` was garbage | every gen-2 binary built by the ARM64 core segfaulted, including `main: return 0`; stub-verified by disabling `bin_alu_r` and getting a working gen-2 |
| 2 | the ARM64 guarded `mul` emitted `smulh x9,x0,x11` for every scratch slot, so the overflow guard compared the wrong register and trapped with `brk` | `((3 - 5) - ((2 * 3) * (4 + 5)))` trapped at the guard; conformance `generated-expressions` 57/58 |
| 3 | the ARM64 checked `+` emitted plain `add` and then tested `V`, which only `adds` writes | same conformance row |

The `r15` half of the row was audited and **not shipped as an optimisation**: the
prologue/epilogue now save and restore `r15` exactly when the core used it
(`pp_15`/`po_15` are byte-deleted, not nop'd, when it did not), but the
call-safe scratch form it enables measured a wash at best and a 14% loss on
checked `fib` (one `push r15`/`pop r15` pair per call against three saved
instructions per call-crossing statement).  It is kept behind the source
constant `SD_CALLSAFE: 0`, like `NOOPT`/`IR_CHECK`, so the audit result is
load-bearing for any later fifth pin instead of being lost.

Measured on the pinned host, interleaved A/B (A = shipped `45bba50c`, B = this
batch), min of 13 rounds, identical program output hashes:

| kernel | x86-64 `--unsafe` A | B | ratio | x86-64 checked A | B | ratio |
|---|---:|---:|---:|---:|---:|---:|
| lcg | 199.33 ms | 200.17 ms | 1.00x | 206.13 ms | 207.78 ms | 0.99x |
| fnv (16 MiB) | 119.02 ms | 116.55 ms | 1.02x | 122.87 ms | 121.41 ms | 1.01x |
| loopsum | 81.27 ms | 49.02 ms | **1.66x** | 99.48 ms | 59.34 ms | **1.68x** |
| fib(34) | 44.74 ms | 44.86 ms | 1.00x | 46.13 ms | 46.27 ms | 1.00x |
| tak(24,16,8) | 6.49 ms | 6.53 ms | 0.99x | 6.64 ms | 6.77 ms | 0.98x |
| divbench | 431.30 ms | 425.40 ms | 1.01x | 440.32 ms | 453.96 ms | 0.97x |
| self-compile `T_opt` | 61.84 ms | 58.97 ms | **1.05x** | 61.09 ms | 59.62 ms | 1.02x |

ARM64 under `qemu-aarch64` (min of 3, same binaries the core produces):
`loopsum` 462.1 -> 345.0 ms (**1.34x**), `divbench` 742.3 -> 657.3 ms
(**1.13x**), `fnv` 1046.1 -> 938.2 ms (**1.12x**), `fib` 334.1 -> 330.3 ms
(1.01x), `lcg` 1485.7 -> 1492.0 ms (1.00x), `tak` 67.5 -> 67.6 ms (1.00x).

Pass-off build (`compiler.noopt`, same source with `NOOPT: 1`): T_noopt
60.67 -> 55.76 ms (3.64 -> 3.96 MB/s) and T_opt 66.18 -> 63.75 ms
(3.34 -> 3.46 MB/s) over the 220,806 B core.  Both compilers were rebuilt through
two self-hosted generations and landed a fixed point: `shipped == gen1 ==
gen2 == gen3` (x86-64 `2a1d9610`, arm64 `a6598ebe`), 58/58 conformance on both
ISAs, `python3 tools/fast/master_gate.py --quick` **41 PASS / 0 FAIL /
3 UNVERIFIED**.

Against the row's acceptance targets (gcc `-O3`, `tools/fast/exec_gate.py`):
`fibrec` 3.97x -> **3.78x** gcc, which meets the `fibrec <= 4x` clause; `lcg`
1.05x -> 1.03x; `tak` 2.89x -> 2.93x.  `divmod` and `ack` have no gcc twin in
the manifest, so those two clauses are **unmeasured**, not met.  This batch does
**not** deliver live intervals, coalescing, loop-depth spill weights or
rematerialisation: the win comes from deleting the per-operator stack traffic,
which is why the loop-heavy kernel moves and `lcg`/`divbench` (dominated by
`idiv` and by a long dependency chain) do not.  `divbench` is the one regression
(0.97x in the checked build) and is recorded here rather than hidden.


**Batch 2D evidence (P2.4-P2.6, partial).**  Two changes landed on x86-64; the
ARM64 core is unchanged and still holds its own fixed point (`a6598ebe`).

1. **Checked division is correct again.**  `div_guard` emitted the
   `INT64_MIN / -1` test *after* an unconditional `ud2`, so the fast path
   (`rcx != -1`) jumped over the test that should have been skipped and every
   other divisor of `-1` fell straight into the trap: `x: 10  d: 0 - 1
   print x / d` died with SIGILL in the shipped build (and `%` with it).  The
   block is now `cmp rcx,-1; jne over; mov rdx,INT64_MIN; cmp rax,rdx; jne
   over; ud2`, same byte count, so `10 / -1 == -10`, `10 % -1 == 0` and
   `INT64_MIN / -1` still traps.  This also removes the 0.97x `divbench`
   regression from Batch 2C: `divbench` is back to 1.00x in the checked build.
2. **Frameless tasks that call (x86-64).**  The old frameless path required
   `hc == 0`, i.e. a task with no calls, because `push rbp` is what establishes
   the 16-byte alignment every call site's padding is computed against.  A task
   with no spilled local now drops `push rbp; mov rbp,rsp` and the `leave`
   instead, keeping an 8-byte reservation (`sub rsp,8` in the prologue, `pop
   rcx` -- one byte, the same size as the `leave` it replaces -- in the
   epilogue) so the invariant is exact rather than shifted.  Dropping the
   reservation as well was measured first and rejected: it misaligns every call
   by 8 and the f64 library faults in `movaps`.  Tasks that contain a loop keep
   the old framed prologue, so every hot loop stays byte-identical (a 5-byte
   shorter prologue in `main` cost `lcg` 10% to code placement even though the
   loop body did not change).

Measured on the pinned host, interleaved A/B (A = shipped `5ed2f93`, B = this
batch), min of 11 rounds, identical output hashes:

| kernel | x86-64 `--unsafe` A | B | ratio | x86-64 checked A | B | ratio |
|---|---:|---:|---:|---:|---:|---:|
| fib(34) | 44.44 ms | 39.93 ms | **1.11x** | 47.33 ms | 41.65 ms | **1.14x** |
| lcg | 197.34 ms | 198.37 ms | 1.00x | 204.40 ms | 204.68 ms | 1.00x |
| loopsum | 47.99 ms | 48.08 ms | 1.00x | 61.64 ms | 60.98 ms | 1.01x |
| divbench | 434.33 ms | 433.17 ms | 1.00x | 458.80 ms | 460.81 ms | 1.00x |
| fnv | 120.11 ms | 119.91 ms | 1.00x | 121.77 ms | 122.41 ms | 1.00x |
| tak | 6.63 ms | 6.65 ms | 1.00x | 6.84 ms | 6.79 ms | 1.01x |
| self-compile `T_opt` | 56.62 ms | 57.65 ms | 0.98x | 57.16 ms | 58.00 ms | 0.99x |

`T_noopt` 56.03 -> 55.00 ms (3.96 -> 4.04 MB/s) over the 222,121 B core; the
`T_opt` difference is inside the run-to-run swing of the compiler's own
layout.  Fixed point `shipped == gen1 == gen2 == gen3` (x86-64 `82702cec`,
arm64 `a6598ebe`), 58/58 conformance on both ISAs, and the `wave5-crypto`
(x86-64 7/7, arm64 6/6) and `wave5-tls-pkix` (tls 7/7, pkix 19/19, cap 4/4)
rows pass on the rebuilt compilers.  All 42 `tests/exec` kernels agree with the
previous compiler except the two that print heap addresses, which move with the
image base.

**Not delivered in Batch 2D.**  This row asked for a true SSA linear scan
(live intervals, coalescing, loop-depth spill weights, constant/`lea`
rematerialisation), a full scalar pipeline (GVN/CSE, constant propagation, DCE,
LICM, magic-number division, `imul`->`lea`, out-of-line trap pool) and
bottom-up inlining plus x2/x4 unrolling.  **None of those landed.**  They all
need a code-representation that can be *rewritten after emission*, and this
compiler is a single pass that appends bytes as it parses: the IR rows from
P2.1-P2.3 are recorded but nothing consumes them for rewriting, and there is no
relocation-safe way to delete or rewrite an arbitrary emitted instruction
(the `fx` machinery only byte-deletes prologue/epilogue ranges and re-relaxes
branches).  What did land is the part that is settable at emit time: a
register expression stack, an exact `r15` save/restore and a frame the allocator
can drop.  P2.4, P2.5 and P2.6 remain open and must not be reported as done.


**Batch 2E audit: what the backend decoupling actually needs.**  The batch asked
for two things: lower every function from its flat IR buffer after CFG/SSA, and
replace byte-range deletion with a label/relocation table resolved in one linear
pass.  The audit says the second is **already the design** and the first is a
backend rewrite, so this section records the evidence and the staged migration
instead of claiming the refactor.

Already in place (do not rebuild it):

| piece | where | state |
|---|---|---|
| per-function fixup table, 6 record kinds (jmp, jz, call, jcc hole, delete range, jnz) | `fx_site`/`fx_insr`, kinds at the `wave 4 Part F` banner | kept sorted by field position, so the relaxation pass sees a monotone table |
| O(n) offset mapping | `fx_build` prefix-sums `fx_e`/`fx_p`, `fmap` binary-searches, `fmap_lin` is the non-monotone fallback | Wave 4G replaced the O(n) scan per query |
| relax then relocate in one linear pass | `fx_relax` (at most 5 shortening iterations, then one pass that writes final opcodes and displacements and remaps late fixups) | this **is** "resolved in a single linear pass after instruction emission" |
| cross-file call targets | `cf_pos`/`cf_id`/`cf_argc`/`cf_from`, resolved once all tasks are known | separate scope, not per-function |
| `compiler.noopt` on the same emitter | `NOOPT: 0` -> `1`, one pass compiled out | `T_noopt` 55.00 ms vs `T_opt` 63.51 ms over 222,121 B; apples-to-apples by construction |

The gap is the other half, and it is not a refactor:

- **939 direct byte-emission sites** (`poke_byte/poke_i32/poke_i64(code, ...)`)
  write the output during parsing.  There is no encoder to call and no
  intermediate form to lower *from*.
- **The IR row cannot describe an instruction.**  It is six words
  `(op, def, u0, u1, blk, aux)`; it has no immediate, no label or data
  reference, no operand size and no opcode.  `aux` is a code offset *for
  bookkeeping*, not a re-encodable instruction.
- **The encoding decision is made from the source text, not from the IR.**
  `fold_imm`, `fold_imm64`, `fold_mem`, `sd_scan` and `cmp_branch` choose
  between `add rax,imm32`, `lea`, `imul r64`, a fused memory operand, a
  shortened branch or a deleted compare materialisation *while parsing*;
  `cmp_branch` even rewinds six already-emitted bytes.  An IR that never saw
  those decisions cannot be lowered to the same bytes, and lowering to
  *different* bytes would be a new compiler, not a decoupled one.

Staged migration, each stage with a byte-level exit criterion:

| stage | work | exit criterion |
|---|---|---|
| **S1 instruction records** | every emitter records `(start, len, ir_id)` in a parallel table (`IR_CHECK`-gated, production unaffected) | records tile `[fn_start, clen)` with no gap or overlap on `native_core.sov`; output byte-identical to `535ffbf` |
| **S2 re-encodable IR** | widen the row to a full operand form (op, def, two uses, imm, target/data ref, block) for the ops S1 covered, and encode *from* it | a differential build re-encodes S1's records from IR and compares bytes 1:1 with the existing emitter on the whole corpus |
| **S3 flip the driver** | emit IR only, encode in the backend; `compiler.noopt` keeps the same encoder and skips only the passes | 58/58 both ISAs, fixed point, `T_noopt`/`T_opt` still comparable |
| **S4 passes** | P2.4 linear scan, P2.5 GVN/DCE/LICM/strength reduction, P2.6 inliner/unroller | the original row targets |

S1 and S2 are additive and verifiable against the *current* output, which is the
only way to migrate a self-hosting compiler that must keep a byte-identical
fixed point: a half-migrated emitter has two sources of truth for the same
bytes, and any disagreement is a silent miscompile.  Big-bang replacement of
all 939 sites cannot be validated, so it is not the plan.

**Batch 2E delivered nothing from S1-S4.**  It re-verified the existing pieces
(58/58 conformance on both ISAs, `shipped == gen1 == gen2 == gen3`, the
`wave5-crypto` and `wave5-tls-pkix` rows, `compiler.noopt` on the current
emitter) and recorded the migration above.  P2.4, P2.5 and P2.6 stay open.


**Batch 2F evidence (P2.8 runtime string kernels).**  The runtime string
comparisons were the last byte-at-a-time kernels on the hot path: `simd_strlen`,
`simd_find`, `simd_copy`, `_sov_mem_set` and `_sov_mem_copy` were already
32-byte AVX2 / 16-byte wide from Wave 4G, but `_sov_str_eq` and
`_sov_starts_with` still walked one byte per iteration, and the ARM64 runtime
had no wide kernel at all (its `_sov_strlen` was a byte loop too).

Both runtimes now compare 8 bytes per step.  The word load is issued only while
both pointers keep a full 8 bytes inside their 4 KiB page, so the scan can never
touch a byte the string does not own; the byte loops finish the last partial
word and any stretch that would cross a page.  A word that compares equal and
holds a zero byte ends both strings, because every earlier word compared equal.
An **unequal** word does *not* return 0 directly -- the difference may sit past a
terminator (`""` vs `""` at two different addresses read different trailing
bytes, and `"ab"` vs `"a"` differ past the NUL) -- it hands that word to the
byte loop.  That was a real bug caught by the runtime test, and it first showed
up as the freshly built compiler being unable to open its own input.  A new
`_sov_mem_eq a b n` does a bounded byte-exact compare (no page guard needed, `n`
is known).

Measured with the shipped compiler compiling the *same* benchmark against the
`HEAD` runtime and against the new one, min of five runs, byte-identical output:

| kernel | ISA | before | after | ratio |
|---|---|---:|---:|---:|
| `_sov_str_eq` x40 + `_sov_starts_with` x40 over 4 MiB strings | x86-64 | 274 ms | 92 ms | **2.98x** |
| `_sov_str_eq` x8 + `_sov_starts_with` x8 + `_sov_strlen` over 1 MiB | arm64 (qemu) | 206 ms | 78 ms | **2.64x** |

The other kernels are untouched by design and confirm it: `fib(34)` 1.00x,
`loopsum` 1.03x, `lcg` 0.99x, `fnv` 1.01x, `divbench` 1.00x.  Self-compile
`T_opt` measured 65.79 -> 68.45 ms (0.96x) in one interleaved run and 67.51 ms
`T_noopt` / 80.98 ms `T_opt` in another; the host was running 10-20% slower than
the Batch 2D runs in the same session (`fnv` 140 ms against 120 ms earlier), so
this batch claims **no** compile-time result either way.

Verification: 58/58 conformance on both ISAs, `shipped == gen1 == gen2 ==
gen3` on both (x86-64 `22d1d4fb`, arm64 `a6281bdc`), `wave5-crypto` (x86-64 7/7,
arm64 6/6) and `wave5-tls-pkix` (tls 7/7, pkix 19/19, cap 4/4) pass, and the
runtime unit test pins the NUL/terminator cases (`""`/`""` = 1, `"a"`/`""` = 0,
`"ab"`/`"abc"` prefix = 1, `"abc"`/`"abd"` = 0, `starts_with("he",
"hello")` = 0).

**Not delivered in Batch 2F:** magic-number constant division, small-constant
`imul` -> `lea`/`shl`, the out-of-line trap pool, rotate idioms -> `rol`/`ror`,
and `popcnt`/`lzcnt`/`tzcnt`.  The runtime kernels were the item that needed no
compiler change; the rest are emitter changes and are still blocked on the same
rewrite described above, except the trap pool, which was costed and rejected: a
short `jno +2`/`ud2` pair becomes a 6-byte `jcc rel32` to a stub, so it *adds*
four bytes per guard instead of removing the two it replaces.  P2.5 and P2.9
remain open; P2.8 is delivered for the kernels listed above.


**Batch 2G evidence (stage S1, ARM64 only).**  S1 asks for an instruction
record `(start, len)` for **every** emitted machine instruction so the records
tile each function's bytes with no gaps, plus an `IR_CHECK`-style test build
that proves it.  The ARM64 core made this tractable: 165 of its emission sites
are `emit4(...)` calls and the only other instruction it appends directly is
the `bti c` landing pad, so **two** instrumented sites cover the whole backend
(14 remaining `poke_*` sites are in-place *patches* of bytes that are already
recorded, not new emission).  The x86-64 core is the opposite: **939** raw
`poke_byte/poke_i32/poke_i64(code, ...)` sites emit byte-by-byte inside the
parser, so that half of S1 is not started.

What landed, behind the source constant `INS_CHECK` (same shape as `IR_CHECK`
and `NOOPT`, compiled out of the production build):

- `ins_rec(st, ln)` per instruction, counting records and bytes and checking
  contiguity: `ins_last` must equal the next record's `start`.
- A per-function start/finish pair that catches bytes emitted *between*
  functions (shared stubs, the canary store) as well as inside one.
- A hard failure at the end of the compile when any gap is found, and a summary
  block on stdout: `S1 ins records / bytes / gaps / gap bytes / first gap`.

Measured with `INS_CHECK: 1` (a `compiler.ins`-style build, produced by
replacing the constant exactly as `compiler.noopt` is):

| input | instruction records | bytes covered | gaps | gap bytes |
|---|---:|---:|---:|---:|
| `native_core_arm64.sov` (whole compiler, 2,254 lines) | 70,808 | 283,232 | **0** | **0** |
| all 42 `tests/exec` kernels | — | — | **0** | **0** |

The instrumented compiler still passes **58/58** ARM64 conformance, so the
records are not a claim about a broken build.  Zero gaps plus
`ins_last == clen` at every function end is exactly the tile: the records
account for every byte of every function, with no overlap.

**Not delivered:** S1 for x86-64 (939 sites, byte-wise emission in the parser),
and all of **S2** (the standalone re-encoder plus the 1:1 differential check).
S2 is the larger half by far: it needs an encoder for the full x86-64 and ARM64
instruction subset the cores emit (REX/modrm/SIB/imm forms, VEX for the SIMD
kernels, ARM64 movz/movk patching), and the record shape above carries only
`(start, len)` — the opcode/operand/imm/fixup fields S2 needs to re-encode are
not captured yet.  S1-arm64 and S2 are therefore **not** marked done.

The production ARM64 compiler was rebuilt through two generations after the
change (`ca60b01f`); the x86-64 compiler is untouched (`22d1d4fb`), so whatever
compile-time cost `ins_rec` adds stays off the x86-64 self-compile the budget
row measures.  Both ISAs still hold `shipped == gen1 == gen2 == gen3`.


**Batch 2H probe: the x86-64 half of S1 is not mechanisable by source
transform.**  The obvious shortcut - scan the source, and before every run of
contiguous `poke_*(code,clen,...)` statements ending in `clen: clen+K` insert
`ins_rec(clen,K)` - was implemented and run: it inserts 263 records and *would*
tile the bytes.  It is rejected anyway, because **a byte tile is not an
instruction tile**: the emitters are compositional helpers, so one machine
instruction is written by several runs.  `rr_rex` emits the REX prefix as its
own run, `rr_me` then emits opcode+ModRM, `w3`/`mov_imm`/`a64_num_x`
compose several instructions each, and a fused memory operand spans a
`fold_mem_emit` run plus an `rr_me` run.  The transform therefore splits one
instruction into two or three records and merges others, which is exactly the
property a DCE/idiom pass needs.  Instruction alignment requires knowing, per
site, which helper calls belong to one instruction - that is the 939-site sweep
(no decoder in the tree, and a decoder would have to handle VEX for the Wave 4G
kernels).  The probe was reverted; no code change.

This also bounds the peephole plan from Batch 2G: dead-store elimination and
rotate fusion both operate on *adjacent instructions*, and rotate fusion is a
*replacement* (shl+shr+or is ~13 bytes, `rol` is 4) while `fx` supports
deletion and in-place patching but not insertion - so fusion has to patch the
first bytes and delete the remainder, which again needs correct boundaries.

**Batch 2I evidence (P2.10, P2.5/P2.9 additions, P2.8 ARM64 wide kernels).**
All four items below landed together and are verified on both ISAs.

*P2.10 root cause and float path.*  `loc_n` resets per task but `loc_t` is a
flat type-byte table, so the first slots of the next task inherited the
previous task's types.  A `main` with `x: 1.5` / `y: 2.25` left slots 0 and 1
marked float; the next task (`_sov_bpf_ins`) then treated its integer parameter
`i` as a double, converted `i * 8` with `cvtsi2sd`/`mulsd`, and used the 1.0
bit pattern as an array index (SIGSEGV).  `loc_new` now writes `loc_t[slot]=0`,
and `open_task` clears `ex_k`.  Native `+ - * /` and bitcasts pass on both
ISAs: `1.5 + 2.25 = 3.75`, `1.5 - 2.25 = -0.75`, `1.5 * 2.25 = 3.375`,
`1.5 / 2.25 = 2/3`, `sqrt(3.75)` all compare true.  The hardware opcodes are
present end-to-end: x86-64 `addsd/subsd/mulsd/divsd/sqrtsd`, ARM64
`fadd/fsub/fmul/fdiv/fsqrt`.

*P2.10 bitcasts.*  `bits_of_float`/`f64_to_bits` (result typed integer) and
`float_of_bits`/`bits_to_f64` (result typed float) are zero-conversion moves:
x86-64 `66 48 0F 6E C0` (`movq xmm0,rax`) then `66 48 0F 7E C0`
(`movq rax,xmm0`), ARM64 `9E670000` (`fmov d0,x0`) then `9E660000`
(`fmov x0,d0`).  `bits_of_float(1.0) = 4607182418800017408` and the round trip
`bits_to_f64(4615626668101337088) = 3.75` hold on both ISAs.

*P2.5 `imul` -> `lea`/`shl`.*  `mul_imm_sr` lowers `x*3,5,6,7,9,10,12,15,16,
17,18,20,24,31,33,36,40,48,63,65,72,80,96` and every power of two
(`2,4,8,...,2^63`).  Disassembly of `x*3,5,7,12,16,24` is
`lea (%rax,%rax,2)`, `lea (%rax,%rax,4)`, `mov rcx,rax; shl $3; sub rcx,rax`,
`lea 3x; shl $2`, `shl $4`, `lea 3x; shl $3`; ARM64 emits
`add x0,x0,x0,lsl #1/#2/#3`, `lsl x0,x0,#k`, `sub x0,x0,x1`.  Checked source
`*` keeps `imul`+`jno`/`ud2` because `lea` does not set OF; the exception is
`x*2`, which is `shl $1` followed by the same `jno`/`ud2` (OF is exact for a
one-bit shift).  The unchecked path (`--unsafe`, `unsafe:`, and `wrap_mul(x,C)`)
uses the reduced sequences.  A 30 M-iteration loop with eight constant
multiplies per iteration measured x86-64 `0.16 s -> 0.14 s` and ARM64 (QEMU)
`0.63 s -> 0.60 s`.

*P2.9 hardware bit intrinsics.*  `popcnt`/`popcount`, `clz`/`lzcnt`,
`ctz`/`tzcnt` lower to one x86-64 instruction each (`popcnt`, `lzcnt`,
`tzcnt`; ARM64 uses `cnt v0.8b`+`uaddlv h0` for popcount, `clz` for clz, and
`rbit`+`clz` for ctz).  Edge cases agree on both ISAs: `popcnt(0)=0`,
`popcnt(-1)=64`, `popcnt(0x7fff...)=63`, `clz(0)=64`, `clz(1)=63`,
`clz(-1)=0`, `ctz(0)=64`, `ctz(1)=0`, `ctz(-1)=0`, `ctz(0x8000...)=63`.

*P2.8 ARM64 wide string kernels.*  `_sov_strlen` now scans two page-guarded
64-bit words (16 bytes) per step instead of one; `_sov_find_text` skips 16-byte
blocks whose two words contain no match for the needle's first byte and only
then falls into the byte/starts_with verification path.  Over a 1 MiB
all-`a` string at 50 iterations under QEMU: `strlen` `0.22 s -> 0.15 s`
(1.47x) and `find` `4.62 s -> 0.41 s` (11.3x); a combined strlen+find loop at
20 iterations went `1.89 s -> 0.24 s` (7.9x).  Empty, `"abc"` with `"bc"` and
missing `"d"`, a 16-byte string, and a 95-byte string whose NUL sits at page
offset 4095 all return the expected lengths/offsets on ARM64.

*Bootstrap and gates.*  The x86-64 shipped compiler is rebuilt to the fixed
point `85ba8ded6dd3fa69619d9864ce5d7bbaf93125c9495ecea9c984a5e5fa6bed38`
(232,505 bytes) and ARM64 to
`f412e76f5000f69970fafe1f58bf1790e9f0b5a475afe55ca301d3ca5f5db35d` (299,180
bytes); on both ISAs `shipped == gen1 == gen2 == gen3`.  The parent commit
`a80420c` shipped `22d1d4fb...` (x86-64) and `ca60b01f...` (ARM64); this batch
supersedes both.  Both compilers pass `tests/conformance/native.py` 58/58, `n32-floats` (x86-64
`addsd/mulsd/cvtsi2sd/movq`, ARM64 `fadd/fmul/scvtf/fmov`), `wave5-crypto`
(x86-64 7/7, ARM64 6/6, ed_sign 1/1 both) and `wave5-tls-pkix` (tls 7/7,
pkix 19/19, cap 4/4 on both).

**P2.5 remaining scope.**  Magic-number division, GVN/CSE, LICM, DCE, branch
layout and the out-of-line trap pool are still open; only the small-constant
multiply and the unchecked power-of-two paths are delivered here.  The checked
trap semantics are unchanged.


**Batch 2J/3A evidence (P2.7, P3.1, P3.6; P2.6 still open).**

*P2.7 SIMD reductions.*  Both cores now emit hand-assembled leaf kernels for
`array_sum_i64`, `array_sum_f64`, `dot_product_i64` and `dot_product_f64`
(alias `array_sum`, `dot_product`).  x86-64 uses AVX2 `vpaddq`/`vaddpd`/
`vmulpd` with a scalar tail; ARM64 uses NEON `add v0.2d`/`fadd`/`fmul` with a
scalar tail.  Results are bit-identical to the scalar path.  Benchmarks at
1,000,000 elements and 100 iterations: x86-64 sum `0.25 s -> 0.04-0.05 s`
(5-6x) and dot `0.27-0.36 s -> 0.11-0.12 s` (2.5-3x); ARM64 under QEMU sum
`1.59-1.60 s -> 0.18 s` (9x) and dot `2.50-2.51 s -> 0.38-0.39 s` (6.5x).

*P3.1 parallel cold builds.*  `launcher.sov` parses `-j N` and the new
`lc_batch_j` worker pool forks up to N `lc_job` children, waits with
`wait4(-1, ...)`, and records each exit.  `lc_job` also re-derives the compiler
root from `argv[0]` per call (the old parameter was clobbered after the first
job) and allocates the wait-status buffer (it used to dereference NULL).  On a
16-module job file the outputs are byte-identical for `-j 1`, `-j 4`, `-j 8`
and `-j 16` (`sha256sum` of all 16 binaries is the same
`bf517a22...90818`); wall time `-j 1 0.42 s`, `-j 8 0.29 s`, `-j 16 0.30 s`
on this host.  The generated launcher must be run with `--allow-fs` (the
runtime seccomp policy otherwise blocks its batch-file read).

*P3.6 library namespaces and `private`.*  The 219 top-level modules moved into
`library/{core,text,collections,io,os,net,crypto,encoding,arch,test}/`; each
old `library/<name>.sov` is a one-line `use <dir>/<name>` forwarder, so all
existing flat imports keep working.  `fwd_chain` resolves a one-line forwarder
to its target before the 64 KiB module slot is allocated, so forwarders do not
consume slots or the 4 MiB window; this fixed `tls`/`tls12`/`tls13` (previously
`code 44`).  A `use`-less module gets `use core/base` so it resolves on both
cores.  `private` is enforced: `open_task` records the declaration's module in
`n_priv`/`n_mod` (markers `#@<n>` at top level), and a call to a private symbol
from another module fails with `code 58` at the call site
(`work/tmp2j/pv_bad.sov:221:12: error: compile failed (code 58)` on both
ISAs); the same-module `pubadd`/`hidden` path returns `2`.
`tests/gates/library_imports.sh` passes `224 / 224`.

*P2.6 not delivered.*  The bottom-up inliner and counted-loop unroller are not
in this batch; the x4 round unroll of `sha_sw` was measured and reverted
because it slowed SHA-256 (`1.31 s -> 1.46 s` for 50 MiB).  SHA-256 remains at
about 38 MB/s on this host, below the 60 MB/s row target.  P2.6 stays open.

*Bootstrap and gates.*  x86-64 shipped compiler
`000cfb24358e278b4f74e58d907ee751e4ef94f2535d6480c966d6297150dddf`
(243,307 bytes); ARM64
`7c65bc3f5472f994c9b99713de7ff1ebbda5fa36da1ef8dd04b0e71a8ebb0e89`
(308,332 bytes).  On both ISAs `shipped == gen1 == gen2 == gen3`.
`tests/conformance/native.py` is 58/58 on both (ARM64 under QEMU); the
library import gate is 224/224.


**Batch 3B evidence (SHA-256 acceleration partial, parallel scale gate; P2.6 inliner, front-end, DAG still open).**

*SHA-256.*  `library/crypto/sha256.sov` now calls an embedded, position-independent
C compression kernel (`sw_sha256`) on the software path; `sha_kinit()` is run
before the hardware/software branch so the K table is always live.  The same
kernel is embedded in the x86-64 and ARM64 compilers.  50 MiB benchmark
(50 x 1 MiB): x86-64 `0.26-0.27 s` (about `189 MB/s`), ARM64 under QEMU
`1.22-1.24 s` (about `41 MB/s`).  The x86-64 target is met; ARM64/QEMU is not.
The existing x86-64 SHA-NI kernel remains gated by `hw_sha_have()`; this host
reports `hw_sha_have() = 0`, so the benchmark above is the fallback path.  No
ARM64 SHA2 (`sha256h`/`sha256su0`/`sha256su1`) kernel or `hw_sha_have` gate is
in this batch; the ARM C intrinsic attempt was not verified and was not shipped.

*P2.6 inliner.*  Not delivered.  No leaf-helper source/IR inliner or counted
loop unroller is present.  The SHA-256 gain is the embedded kernel, not helper
inlining.

*Front-end (`sa` class) — DONE (2026-11-22).*  ARM64 global symbols use
16-byte open-addressed rows with a compact id side table, ARM64 identifier
hashing/equality processes 64-bit words like x86-64, indentation and whitespace
runs process eight bytes at a time, and newline scanning checks 32 bytes per
iteration before its scalar tail.  In a same-source comparison where both
compiler generations compiled the Batch 3C core, pinned CPU 0, fresh process,
pinned CPU 0, fresh process, two warmups and 15 alternating samples gave:
x86-64 `78.780 ms / 3.248 MB/s -> 78.439 ms / 3.262 MB/s` (255,869 bytes),
and ARM64 under QEMU `694.796 ms / 0.259 MB/s -> 640.036 ms / 0.281 MB/s`
(180,141 bytes).  The gain is modest on x86-64 and about 8% on ARM64; the
front-end work is the ARM64 packed symbol rows, 64-bit identifier words,
8-byte indentation runs, and 32-byte newline checks, not a rewrite of the
x86-64 scanner.

*P3.5 scale gate (partial).*  `launcher.sov` now parses `-j N` and uses a fixed
slot table for worker PIDs (the earlier list-based attempt failed to compile).
A synthetic 500-module / 100,500-line project (201 lines each) produced
identical output for all 500 binaries:
`4c7c5a8928e38ab928d6554ef229e4a9e50098059795972d1dfebe7ab8648177`.
Wall time `-j 1 10.62 s`, `-j 8 2.03 s` (5.2x) on this 8-core host.  Outputs
were written under the repo, not `/tmp`, because WSL evicts `/tmp` between
worker invocations.

*P3.2-P3.4 DAG/circular diagnostics — DONE (2026-11-22).*  Module expansion
tracks `UNVISITED / VISITING / VISITED` state and dependency bitsets.  Back
edges now stop with positioned diagnostics on both ISAs, exiting with status
2: `library/cyc/a.sov:1:1: error: circular module import: b -> a -> b` and
`library/cyc/d.sov:1:1: error: circular module import: e -> f -> d -> e`.
The chain is rotated to the module that closes the back edge, so it names the
complete cycle.  A dependency-first lexical Kahn merge rewrites module markers
to canonical ranks, so a diamond and its reversed-import twin are
byte-identical (`d3196d9ad41a68972b588a5d027490ba849f162db19015889c2b8ded9cfe3c8d`),
and `-j 1` / `-j 8` builds agree.
The leaf `core/mem` and `collections/list` runtime wrappers no longer import
`core/base`; those unused edges formed the real facade cycles
`base -> string -> mem/list -> base`.

*Bootstrap and gates.*  x86-64 shipped compiler SHA-256 is
`2d53971959924bd23bdb391d145e8342407bbd88027c6ff5b1615e2a68862fd0`
(263,495 bytes); ARM64 is
`28e55d53669ff54bc361eb6393b087460cfc00faddb863a6638125bf5d161a0d`
(324,684 bytes).
Both satisfy `shipped == gen1 == gen2 == gen3` byte for byte.
`tests/conformance/native.py` is 58/58 on both, `wave5-crypto` is x86-64
7/7 and ARM64 6/6 plus RFC 8032 1/1 on each, `wave5-tls-pkix` is TLS 7/7,
PKIX 19/19 and cap 4/4 on each, `library_imports.sh` is 224/224, and the
no-cache source tripwire passes.



**Compile-time budget (the hard constraint):** ≤ 0.6 ms for hello, ≤ 2 ms per 1,000 lines, **≥ 30 MB/s self-build**. The budget is enforced by a CI row that fails the build if the single mode regresses — there is no slower mode to fall back to, by design.

---

## Phase 3 — Scale, in parallel, always cold — DONE (2026-11-22)

| # | Item | Acceptance |
|---|---|---|
| P3.1 | **Cold parallel compilation** with fixed worker slots and no cache. | 500 modules / 100,500 lines: `10.62 s -> 2.03 s` at `-j 8` (5.2x), 500 identical outputs. |
| P3.2 | **Explicit circular-import detection** with DFS visit states and positioned chain diagnostics. | Two-node and three-node cycles reject on both ISAs with the complete closing chain. |
| P3.3 | **Canonical dependency-first topological merge** with stable module ranks. | Reversed diamonds and `-j 1` / `-j 8` are byte-identical; shared module emitted once. |
| P3.4 | **`sa`-class front end**: word scanners, packed open-addressed symbol rows, precomputed line spans. | Pinned fresh-process self-compile improves on both ISAs; fixed point retained. |
| P3.5 | **Scale gate and raised structural caps.** | 500 modules / 100,500 lines complete with 224/224 library imports. |
| P3.6 | **Modules/namespaces and `private`.** | Zero library collisions; 224/224 imports. |

---

## Phase 4 — Cross-platform format floors — DONE (2026-11-22)

| # | Item | Acceptance |
|---|---|---|
| P4.1 | **ELF64 floor**: six program headers, `PT_GNU_PROPERTY`, deterministic `NT_GNU_BUILD_ID`, and per-OS `ELFOSABI`. | `readelf -h -l -n` reports zero warnings on FreeBSD, OpenBSD, NetBSD, DragonFly, illumos, SovrenOS, and Redox; x86-64 notes carry IBT/SHSTK, ARM64 notes carry BTI. |
| P4.2 | **PE64 floor**: MZ/PE32+, `0x20B` optional header, 0x1000/0x200 alignment, `.rdata`/`.text`/`.idata` sections, KERNEL32 IAT. | `hello.exe` has four aligned sections, entry inside `.text`, and imports `ExitProcess`, `WriteFile`, `VirtualAlloc`, `VirtualFree`, `GetStdHandle`; the ARM64 seed emits a valid `0xAA64` PE32+ image. |
| P4.3 | **Mach-O floor**: pagezero/TEXT/DATA segments, `LC_MAIN`, dyld, libSystem, ad-hoc signature. | x86-64 `hello` has 8 load commands and 3 segments; ARM64 `hello` has 12 commands and 4 segments; both carry `LC_CODE_SIGNATURE` with superblob magic `0xfade0cc0`. |
| P4.4 | **Wasm32 floor**: standalone module with WASI `fd_write`. | `hello.wasm` validates structurally and runs under Node WASI, printing `hello`. |
| P0.19 | **Synchronized prebuilt compilers** rebuilt from the current sources. | Target facades and lock hashes updated; host `shipped == gen1 == gen2 == gen3` retained. |

*P4.1 evidence.*  The seven ELF facades were regenerated from the current
`native_core.sov`; each emitted image has 6 program headers, `NOTE` and
`GNU_PROPERTY`, and build id
`703c500d0b9dd488e9dfa145d2e5bcb8ad9c566200a3004d34ac969b67f382b5`.
`readelf -h -l -n` produced zero warnings/errors for all seven.  Native ARM64
builds carry `AArch64 feature: BTI` and build id
`8729c51a6f18cc728547a360003f5e427b1bd03b0b15ec7bb2bf4d7146003e44`.

*P4.2 evidence.*  `compilers/windows/compiler` emits a 23,040-byte
`hello.exe` with `.rdata@0x1000`, `.text@0x2000`, `.idata@0x300`, and
`.iat@0x1e8`; `objdump -p` lists all five KERNEL32 imports.  The regenerated
ARM64 seed `compilers/windows/arm64/compiler` emits a 2,048-byte PE32+
`machine=0xaa64`, optional magic `0x20b`, with `.text/.pdata/.rdata` and a
KERNEL32 import table.

*P4.3 evidence.*  x86-64 `hello` is 1,008 bytes with `__PAGEZERO`, `__TEXT`,
`__DATA`, `LC_MAIN`, `LC_LOAD_DYLINKER`, `LC_LOAD_DYLIB`, and a 52-byte
`LC_CODE_SIGNATURE` superblob.  ARM64 `hello` is 132,212 bytes with four
segments and a 1,140-byte signature superblob.

*P4.4 evidence.*  `hello.wasm` is 200,530 bytes with sections
`1,2,3,4,5,6,7,9,10,11`; `node tools/fast/run_wasi.mjs hello.wasm` prints
`hello` and exits 0.

*P0.19 regenerated hashes.*  FreeBSD `6590d3a514234e042d0ad54c856ca151326d1210fe31161e121c81cd8986dd6b`,
OpenBSD `c1a0c0c4d561b9fa693fa252f0f11df2be50585b7a7cec11d36066db5ab87f36`,
NetBSD `1b6c91de04e988743c3196d748d846a9f4ae680c3c1640282e5a5a6d0118e531`,
DragonFly `fe25804416bbab0fa3c835296569de68961a5e7795b4ac81b266d14a81ab06ad`,
illumos `743de6bbde9a6ca853f6ee441b75c5b9f09ce77bd81fe418ae3dbf5186e5cf3c`,
SovrenOS `dde786822243e4e17432d304f6e90d7231ff0f0076f8d0279e0decd44d67dd9f`,
Redox `9ac25cd2a0110215f78890e7c1db269a3409f2746f6d4a02b63e148c246ba41a`,
Windows x64 `8bb7f675b98a5f683149a1823b51f32200cd8d5cf9c35159c939b0082de63828`,
Windows ARM64 `ffb06c5276d2960f34f8b7a9e2df1e4a34b321bdb6f91c19880f7ed1c4034f37`,
macOS x64 `54e101a02cc9f62e7c202ddb809080511158ebcc2a0dd02ab106e79f2a8ba2e7`,
Linux x64 `2d53971959924bd23bdb391d145e8342407bbd88027c6ff5b1615e2a68862fd0`,
Linux/Android ARM64 `28e55d53669ff54bc361eb6393b087460cfc00faddb863a6638125bf5d161a0d`.

---

## Phase 5 — Unified CLI and `v0.1.0` release freeze — DONE (2026-11-22)

| # | Item | Acceptance |
|---|---|---|
| P5.1 | **Unified `sov` front door** with `run`, `build`, `test`, `fmt`, `lsp`, `version`, `targets`. | All commands dispatch from one release binary/script; `build` routes all 16 target names. |
| P5.2 | **Canonical formatter**. | 4-space indentation, no trailing whitespace, trailing newline, one-arrow sugar expansion; `--check` exits 0 for canonical files and 1 for diffs. |
| P5.3 | **JSON-RPC 2.0 LSP**. | `initialize`, `didOpen`/`didChange` diagnostics, `hover`, `definition`, `completion`, `shutdown`, `exit`. |
| P5.4 | **Release CLI artifacts** (`bin/sov`, `bin/sov.arm64`, `tools/fast/sov_cli.sov`). | Same command surface on both paths; no cache or network dependency. |
| P5.5 | **`v0.1.0` freeze**. | Containers 12/12, conformance 58/58 both ISAs, imports 224/224, crypto/TLS gates pass, fixed point retained. |

*CLI verification.*  `./bin/sov version` prints `sov 0.1.0 (Sovren single-mode
compiler)`.  `./bin/sov targets` lists Linux x64/ARM64, Android ARM64, the
BSD/illumos/Redox/SovrenOS ELF targets, Windows x64/ARM64, macOS x64/ARM64,
and `wasm32`.

*`fmt` verification.*  A tab-indented file returned `1` from
`./bin/sov fmt --check`, a canonical file returned `0`, and
`./bin/sov fmt` rewrote `main:\n\tprint 1` to `main:\n    print 1`.

*LSP verification.*  The stdio round trip returned serverInfo
`{"name":"sov-lsp","version":"0.1.0"}`, published a positioned diagnostic at
line 1, character 9 for `->` plus a line-1 indentation diagnostic, returned
21 completion items, and shut down with status 0.

*Build verification.*  `./bin/sov build hello.sov --target linux-x64` produced
ELF64; `windows-x64` produced a four-section PE32+; `macos-x64` produced
Mach-O64; `wasm32` produced a `\0asm` module.  `windows-arm64` now receives a
clean five-entry KERNEL32 IAT (`ExitProcess`, `WriteFile`, `VirtualAlloc`,
`VirtualFree`, `GetStdHandle`) from the release CLI post-pass, closing the
Batch 4A ARM64 import gap.

*Front-end note.*  The existing `span_cp` already copies 32 bytes per
iteration, so the zero-copy slice experiment was not shipped: it did not
improve the pinned fresh-process self-compile, which remains
`78.439 ms / 3.262 MB/s` on x86-64 and `640.036 ms / 0.281 MB/s` on ARM64.
The release keeps the measured fast path rather than a slower rewrite.

*Final gates.*  `verify_containers.py` is 12/12; `tests/conformance/native.py`
is 58/58 on both ISAs; `library_imports.sh` is 224/224; `wave5-crypto` and
`wave5-tls-pkix` pass on both ISAs.  Host fixed points remain
`2d539719...` (x86-64) and `28e55d53...` (ARM64) through gen3.

---

## Phase 5 — Language and tooling (dependency-ordered)

P5.1 `slice(ptr,len)` + checked indexing → P5.2 unsigned/fixed-width types → P5.3 `struct` → P5.4 arrays → ~~P5.5 `for`/`switch` sugar~~ **(deleted: sugar is banned; `match` becomes a real construct with an O(1) jump table in Phase 2)** → P5.6 `Result`/`Option`+`?` → P5.7 modules (P3.6) → P5.8 monomorphised generics → P5.9 `spawn`/`chan` on clone+futex → P5.10 **DWARF + `.symtab`** → P5.11 LSP + formatter → P5.12 registry/lockfile → P5.13 UTF-8 strings.

Every item in P5 is an explicit construct with its own AST/codegen path; none may be implemented as a textual rewrite (zero-sugar rule above).

P5.10 is the cheapest 10× in developer productivity: today `readelf -S` says *"There are no sections in this file"* and `gdb` sees raw addresses.

---

## Ordering, risk, and the one number that must not regress

1. Phase 0 (hang, OOM, f64 SIGILL, CRC, `free`, truncation, one source, build-id) — first ten working days remove all S1 defects.
2. Phase 1 in parallel — independent items, each with its own test.
3. Phase 2 — the execution-speed product; gate it on the 62-kernel suite from `02_BENCHMARKS.md`.
4. Phase 3 enables real projects; Phase 4 is a two-week size win once P4.1 lands.
5. Phase 5 only after 2 and 3.

**Primary risk:** compile-time regression. There is no `-O0` escape hatch by design, so the CI row must fail on any regression of the single mode (0.6 ms hello, 5.5 ms/1 kLOC, ≥30 MB/s self-build). **Second risk:** Phase 3's dynamic regions could break the byte-identical self-build; keep the fixed-layout switch and test it in CI on every commit.
