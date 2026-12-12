;; WASI Preview 1 services for the full Sovren frontend. Unavailable OS
;; operations return ENOSYS. Virtual memory reservations use linear memory.
(import "wasi_snapshot_preview1" "fd_write" (func $fd_write (param i32 i32 i32 i32) (result i32)))
(import "wasi_snapshot_preview1" "fd_read" (func $fd_read (param i32 i32 i32 i32) (result i32)))
(import "wasi_snapshot_preview1" "fd_close" (func $fd_close (param i32) (result i32)))
(import "wasi_snapshot_preview1" "fd_seek" (func $fd_seek (param i32 i64 i32 i32) (result i32)))
(import "wasi_snapshot_preview1" "path_open" (func $path_open (param i32 i32 i32 i32 i32 i64 i64 i32 i32) (result i32)))
(import "wasi_snapshot_preview1" "fd_filestat_get" (func $fd_stat (param i32 i32) (result i32)))
(import "wasi_snapshot_preview1" "path_filestat_get" (func $path_stat (param i32 i32 i32 i32 i32) (result i32)))
(import "wasi_snapshot_preview1" "fd_sync" (func $fd_sync (param i32) (result i32)))
(import "wasi_snapshot_preview1" "fd_filestat_set_size" (func $fd_size (param i32 i64) (result i32)))
(import "wasi_snapshot_preview1" "path_create_directory" (func $mkdir (param i32 i32 i32) (result i32)))
(import "wasi_snapshot_preview1" "path_remove_directory" (func $rmdir (param i32 i32 i32) (result i32)))
(import "wasi_snapshot_preview1" "path_unlink_file" (func $unlink (param i32 i32 i32) (result i32)))
(import "wasi_snapshot_preview1" "path_rename" (func $rename (param i32 i32 i32 i32 i32 i32) (result i32)))
(import "wasi_snapshot_preview1" "clock_time_get" (func $clock (param i32 i64 i32) (result i32)))
(import "wasi_snapshot_preview1" "random_get" (func $random (param i32 i32) (result i32)))
(import "wasi_snapshot_preview1" "proc_exit" (func $exit (param i32)))
(import "wasi_snapshot_preview1" "args_sizes_get" (func $args_sizes (param i32 i32) (result i32)))
(import "wasi_snapshot_preview1" "args_get" (func $args_get (param i32 i32) (result i32)))
(import "wasi_snapshot_preview1" "fd_prestat_get" (func $prestat (param i32 i32) (result i32)))
(import "wasi_snapshot_preview1" "fd_prestat_dir_name" (func $prename (param i32 i32 i32) (result i32)))
(global $heap (mut i32) (i32.const 134217728))
(global $next_tid (mut i32) (i32.const 2))

(func $syscall (param $ctx i32) (param $n i64) (param $a i64) (param $b i64) (param $c i64) (param $d i64) (param $e i64) (param $f i64) (result i64)
 (local $tmp i32) (local $p i32) (local $q i32) (local $len i32) (local $flags i32) (local $err i32) (local $size i32) (local $end i32) (local $rights i64) (local $dir i32) (local $dir2 i32) (local $len2 i32)
 (local.set $tmp (i32.add (local.get $ctx) (i32.const 544)))
 (if (i32.or (i64.eq (local.get $n) (i64.const 60)) (i64.eq (local.get $n) (i64.const 231))) (then
  ;; CHILD_CLEARTID releases completion after the final guest instruction.
  (local.set $q (i32.load offset=176 (local.get $ctx)))
  (if (local.get $q) (then
   (drop (call $memcheck (i64.extend_i32_u (local.get $q)) (i64.const 4) (i32.const 2)))
   (i32.store (local.get $q) (i32.const 0))
   (local.set $p (i32.const 0))
   (block $cleared (loop $clearwake
    (br_if $cleared (i32.ge_u (local.get $p) (i32.sub (global.get $next_tid) (i32.const 1))))
    (local.set $len (i32.add (i32.const 67108864) (i32.mul (local.get $p) (i32.const 4096))))
    (if (i32.and (i32.eq (i32.load offset=140 (local.get $len)) (i32.const 1))
                 (i32.eq (i32.load offset=152 (local.get $len)) (local.get $q)))
     (then (i32.store offset=140 (local.get $len) (i32.const 0))))
    (local.set $p (i32.add (local.get $p) (i32.const 1))) (br $clearwake)))))
  (i32.store offset=140 (local.get $ctx) (i32.const 2))
  (i32.store offset=148 (local.get $ctx) (i32.wrap_i64 (local.get $a)))
  (if (i64.eq (local.get $n) (i64.const 231)) (then
   (i32.store (i32.const 67109012) (i32.wrap_i64 (local.get $a)))
   (local.set $p (i32.const 0))
   (block $allexited (loop $exitall
    (br_if $allexited (i32.ge_u (local.get $p) (i32.sub (global.get $next_tid) (i32.const 1))))
    (i32.store offset=140 (i32.add (i32.const 67108864) (i32.mul (local.get $p) (i32.const 4096))) (i32.const 2))
    (local.set $p (i32.add (local.get $p) (i32.const 1))) (br $exitall)))))
  (return (i64.const 0))))
 (if (i64.eq (local.get $n) (i64.const 186)) (then (return (i64.extend_i32_u (i32.load offset=144 (local.get $ctx))))))
 (if (i64.eq (local.get $n) (i64.const 39)) (then (return (i64.const 1))))
 (if (i64.eq (local.get $n) (i64.const 56)) (then
  (if (i64.eqz (i64.and (local.get $a) (i64.const 256))) (then (return (i64.const -38))))
  (local.set $p (global.get $next_tid))
  (if (i32.ge_u (local.get $p) (i32.const 64)) (then (return (i64.const -11))))
  (local.set $q (i32.add (i32.const 67108864) (i32.mul (i32.sub (local.get $p) (i32.const 1)) (i32.const 4096))))
  (memory.copy (local.get $q) (local.get $ctx) (i32.const 512))
  (i64.store (local.get $q) (i64.const 0))
  (i64.store offset=32 (local.get $q) (local.get $b))
  (i32.store offset=140 (local.get $q) (i32.const 0))
  (i32.store offset=144 (local.get $q) (local.get $p))
  (i32.store offset=148 (local.get $q) (i32.const 0))
  (i32.store offset=176 (local.get $q) (i32.const 0))
  (if (i64.ne (i64.and (local.get $a) (i64.const 1048576)) (i64.const 0)) (then
   (drop (call $memcheck (local.get $c) (i64.const 4) (i32.const 2)))
   (i32.store (i32.wrap_i64 (local.get $c)) (local.get $p))))
  (if (i64.ne (i64.and (local.get $a) (i64.const 16777216)) (i64.const 0)) (then
   (drop (call $memcheck (local.get $d) (i64.const 4) (i32.const 2)))
   (i32.store (i32.wrap_i64 (local.get $d)) (local.get $p))))
  (if (i64.ne (i64.and (local.get $a) (i64.const 2097152)) (i64.const 0)) (then
   (drop (call $memcheck (local.get $d) (i64.const 4) (i32.const 2)))
   (i32.store offset=176 (local.get $q) (i32.wrap_i64 (local.get $d)))))
  (global.set $next_tid (i32.add (local.get $p) (i32.const 1)))
  (return (i64.extend_i32_u (local.get $p)))))
 (if (i64.eq (local.get $n) (i64.const 202)) (then
  (drop (call $memcheck (local.get $a) (i64.const 4) (i32.const 1)))
  (local.set $flags (i32.and (i32.wrap_i64 (local.get $b)) (i32.const 127)))
  (if (i32.eqz (local.get $flags)) (then
   (if (i32.ne (i32.load (i32.wrap_i64 (local.get $a))) (i32.wrap_i64 (local.get $c))) (then (return (i64.const -11))))
   (i32.store offset=140 (local.get $ctx) (i32.const 1))
   (i32.store offset=152 (local.get $ctx) (i32.wrap_i64 (local.get $a)))
   (return (i64.const 0))))
  (if (i32.eq (local.get $flags) (i32.const 1)) (then
   (local.set $p (i32.const 0)) (local.set $len (i32.const 0))
   (block $woken (loop $wake
    (br_if $woken (i32.or (i32.ge_u (local.get $p) (i32.sub (global.get $next_tid) (i32.const 1))) (i32.ge_u (local.get $len) (i32.wrap_i64 (local.get $c)))))
    (local.set $q (i32.add (i32.const 67108864) (i32.mul (local.get $p) (i32.const 4096))))
    (if (i32.and (i32.eq (i32.load offset=140 (local.get $q)) (i32.const 1)) (i32.eq (i32.load offset=152 (local.get $q)) (i32.wrap_i64 (local.get $a))))
     (then (i32.store offset=140 (local.get $q) (i32.const 0)) (local.set $len (i32.add (local.get $len) (i32.const 1)))))
    (local.set $p (i32.add (local.get $p) (i32.const 1))) (br $wake)))
   (return (i64.extend_i32_u (local.get $len)))))
  (return (i64.const -38))))
 (if (i32.or (i64.eqz (local.get $n)) (i64.eq (local.get $n) (i64.const 1))) (then
  (if (i64.ne (local.get $c) (i64.const 0)) (then
   (drop (call $memcheck (local.get $b) (local.get $c)
    (if (result i32) (i64.eqz (local.get $n)) (then (i32.const 2)) (else (i32.const 1)))))))
  ;; The component stream adapter may return short transfers for regular
  ;; files. Accumulate them so the existing Sovren whole-file reader/writer
  ;; sees the complete transfer, with EOF and partial-error counts preserved.
  (local.set $len (i32.const 0))
  (block $transfer_done (loop $transfer_again
   (br_if $transfer_done (i32.ge_u (local.get $len) (i32.wrap_i64 (local.get $c))))
   (i32.store (local.get $tmp) (i32.add (i32.wrap_i64 (local.get $b)) (local.get $len)))
   (i32.store offset=4 (local.get $tmp) (i32.sub (i32.wrap_i64 (local.get $c)) (local.get $len)))
   (local.set $err (if (result i32) (i64.eqz (local.get $n))
    (then (call $fd_read (i32.wrap_i64 (local.get $a)) (local.get $tmp) (i32.const 1) (i32.add (local.get $tmp) (i32.const 8))))
    (else (call $fd_write (i32.wrap_i64 (local.get $a)) (local.get $tmp) (i32.const 1) (i32.add (local.get $tmp) (i32.const 8))))))
   (if (local.get $err) (then
    (if (i32.eqz (local.get $len)) (then (return (call $errno (local.get $err)))))
    (br $transfer_done)))
   (local.set $size (i32.load offset=8 (local.get $tmp)))
   (br_if $transfer_done (i32.eqz (local.get $size)))
   (local.set $len (i32.add (local.get $len) (local.get $size)))
   (br $transfer_again)))
  (return (i64.extend_i32_u (local.get $len)))))
 (if (i64.eq (local.get $n) (i64.const 3)) (then (return (call $errno (call $fd_close (i32.wrap_i64 (local.get $a)))))))
 (if (i64.eq (local.get $n) (i64.const 8)) (then
  (local.set $err (call $fd_seek (i32.wrap_i64 (local.get $a)) (local.get $b) (i32.wrap_i64 (local.get $c)) (local.get $tmp)))
  (if (local.get $err) (then (return (call $errno (local.get $err)))))
  (return (i64.load (local.get $tmp)))))
 (if (i64.eq (local.get $n) (i64.const 9)) (then
  ;; Anonymous mappings only. Exhaustion is reported, never wrapped.
  (if (i32.or (i64.eqz (i64.and (local.get $d) (i64.const 32))) (i64.ne (local.get $a) (i64.const 0))) (then (return (i64.const -38))))
  (if (i64.gt_u (local.get $b) (i64.const 2147483647)) (then (return (i64.const -12))))
  (if (i32.or (i64.eqz (local.get $b)) (i64.gt_u (local.get $c) (i64.const 3))) (then (return (i64.const -22))))
  (local.set $size (i32.and (i32.add (i32.wrap_i64 (local.get $b)) (i32.const 4095)) (i32.const -4096)))
  (local.set $p (global.get $heap))
  (local.set $end (i32.add (local.get $p) (local.get $size)))
  (if (i32.lt_u (local.get $end) (local.get $p)) (then (return (i64.const -12))))
  (if (i32.gt_u (i32.shr_u (i32.add (local.get $end) (i32.const 65535)) (i32.const 16)) (memory.size)) (then
   (if (i32.eq (memory.grow (i32.sub (i32.shr_u (i32.add (local.get $end) (i32.const 65535)) (i32.const 16)) (memory.size))) (i32.const -1)) (then (return (i64.const -12))))))
  (local.set $q (i32.shr_u (local.get $p) (i32.const 12)))
  (block $mapped (loop $map
   (br_if $mapped (i32.ge_u (local.get $q) (i32.shr_u (local.get $end) (i32.const 12))))
   (i32.store8 (i32.add (i32.const 83886080) (local.get $q)) (i32.or (i32.const 8) (i32.wrap_i64 (local.get $c))))
   (local.set $q (i32.add (local.get $q) (i32.const 1))) (br $map)))
  (global.set $heap (local.get $end))
  (return (i64.extend_i32_u (local.get $p)))))
 ;; Page permissions are enforced by the static guest memory guard.
 (if (i32.or (i64.eq (local.get $n) (i64.const 10)) (i64.eq (local.get $n) (i64.const 11))) (then
  (if (i32.or (i64.gt_u (local.get $a) (i64.const 4294967295))
       (i32.or (i64.eqz (local.get $b)) (i64.gt_u (local.get $b) (i64.const 2147483647)))) (then (return (i64.const -22))))
  (local.set $p (i32.wrap_i64 (local.get $a)))
  (if (i32.and (local.get $p) (i32.const 4095)) (then (return (i64.const -22))))
  (local.set $size (i32.and (i32.add (i32.wrap_i64 (local.get $b)) (i32.const 4095)) (i32.const -4096)))
  (local.set $end (i32.add (local.get $p) (local.get $size)))
  (if (i32.or (i32.le_u (local.get $end) (local.get $p)) (i32.gt_u (local.get $end) (global.get $heap))) (then (return (i64.const -12))))
  (if (i64.eq (local.get $n) (i64.const 11)) (then
   (if (i32.lt_u (local.get $p) (i32.const 134217728)) (then (return (i64.const -22))))))
  (if (i32.and (i64.eq (local.get $n) (i64.const 10)) (i64.gt_u (local.get $c) (i64.const 3))) (then (return (i64.const -22))))
  (local.set $q (i32.shr_u (local.get $p) (i32.const 12)))
  (block $valid (loop $validate
   (br_if $valid (i32.ge_u (local.get $q) (i32.shr_u (local.get $end) (i32.const 12))))
   (if (i32.eqz (i32.and (i32.load8_u (i32.add (i32.const 83886080) (local.get $q))) (i32.const 8))) (then (return (i64.const -12))))
   (local.set $q (i32.add (local.get $q) (i32.const 1))) (br $validate)))
  (local.set $q (i32.shr_u (local.get $p) (i32.const 12)))
  (block $protected (loop $protect
   (br_if $protected (i32.ge_u (local.get $q) (i32.shr_u (local.get $end) (i32.const 12))))
   (i32.store8 (i32.add (i32.const 83886080) (local.get $q))
    (if (result i32) (i64.eq (local.get $n) (i64.const 10))
     (then (i32.or (i32.const 8) (i32.wrap_i64 (local.get $c)))) (else (i32.const 0))))
   (local.set $q (i32.add (local.get $q) (i32.const 1))) (br $protect)))
  (if (i64.eq (local.get $n) (i64.const 11)) (then (memory.fill (local.get $p) (i32.const 0) (local.get $size))))
  (return (i64.const 0))))
 (if (i32.or (i64.eq (local.get $n) (i64.const 2)) (i64.eq (local.get $n) (i64.const 257))) (then
  (local.set $p (i32.wrap_i64 (select (local.get $a) (local.get $b) (i64.eq (local.get $n) (i64.const 2)))))
  (local.set $flags (i32.wrap_i64 (select (local.get $b) (local.get $c) (i64.eq (local.get $n) (i64.const 2)))))
  (local.set $dir (call $wresolve (local.get $p) (local.get $tmp)))
  (local.set $p (i32.load offset=208 (local.get $tmp)))
  (local.set $len (i32.load offset=212 (local.get $tmp)))
  (local.set $rights (i64.const 2097213))
  (if (i32.ne (i32.and (local.get $flags) (i32.const 3)) (i32.const 1)) (then (local.set $rights (i64.or (local.get $rights) (i64.const 2)))))
  (if (i32.ne (i32.and (local.get $flags) (i32.const 3)) (i32.const 0)) (then (local.set $rights (i64.or (local.get $rights) (i64.const 4194496)))))
  (local.set $err (call $path_open (local.get $dir) (i32.const 1) (local.get $p) (local.get $len)
   (i32.or (i32.or (i32.shr_u (i32.and (local.get $flags) (i32.const 64)) (i32.const 6)) (i32.shr_u (i32.and (local.get $flags) (i32.const 128)) (i32.const 5))) (i32.shr_u (i32.and (local.get $flags) (i32.const 512)) (i32.const 6)))
   (local.get $rights) (i64.const 0) (i32.or (i32.shr_u (i32.and (local.get $flags) (i32.const 1024)) (i32.const 10)) (i32.shr_u (i32.and (local.get $flags) (i32.const 2048)) (i32.const 9))) (local.get $tmp)))
  (if (local.get $err) (then (return (call $errno (local.get $err)))))
  (return (i64.extend_i32_u (i32.load (local.get $tmp))))))
 (if (i32.or (i64.eq (local.get $n) (i64.const 5)) (i32.or (i64.eq (local.get $n) (i64.const 4)) (i64.eq (local.get $n) (i64.const 6)))) (then
  (if (i64.eq (local.get $n) (i64.const 5))
   (then (local.set $err (call $fd_stat (i32.wrap_i64 (local.get $a)) (local.get $tmp))))
   (else (local.set $p (i32.wrap_i64 (local.get $a)))
    (local.set $dir (call $wresolve (local.get $p) (local.get $tmp)))
    (local.set $p (i32.load offset=208 (local.get $tmp)))
    (local.set $len (i32.load offset=212 (local.get $tmp)))
    (local.set $err (call $path_stat (local.get $dir) (i64.ne (local.get $n) (i64.const 6)) (local.get $p) (local.get $len) (local.get $tmp)))))
  (if (local.get $err) (then (return (call $errno (local.get $err)))))
  (drop (call $memcheck (local.get $b) (i64.const 144) (i32.const 2)))
  (call $stat_copy (local.get $tmp) (i32.wrap_i64 (local.get $b)))
  (return (i64.const 0))))
 (if (i32.or (i64.eq (local.get $n) (i64.const 74)) (i64.eq (local.get $n) (i64.const 75))) (then (return (call $errno (call $fd_sync (i32.wrap_i64 (local.get $a)))))))
 (if (i64.eq (local.get $n) (i64.const 77)) (then (return (call $errno (call $fd_size (i32.wrap_i64 (local.get $a)) (local.get $b))))))
 (if (i64.eq (local.get $n) (i64.const 79)) (then
  (if (i64.lt_u (local.get $b) (i64.const 2)) (then (return (i64.const -34))))
  (drop (call $memcheck (local.get $a) (i64.const 2) (i32.const 2)))
  (i32.store16 (i32.wrap_i64 (local.get $a)) (i32.const 47)) (return (i64.const 2))))
 (if (i32.or (i64.eq (local.get $n) (i64.const 83)) (i32.or (i64.eq (local.get $n) (i64.const 84)) (i64.eq (local.get $n) (i64.const 87)))) (then
  (local.set $p (i32.wrap_i64 (local.get $a)))
  (local.set $dir (call $wresolve (local.get $p) (local.get $tmp)))
  (local.set $p (i32.load offset=208 (local.get $tmp)))
  (local.set $len (i32.load offset=212 (local.get $tmp)))
  (if (i64.eq (local.get $n) (i64.const 83)) (then (return (call $errno (call $mkdir (local.get $dir) (local.get $p) (local.get $len))))))
  (if (i64.eq (local.get $n) (i64.const 84)) (then (return (call $errno (call $rmdir (local.get $dir) (local.get $p) (local.get $len))))))
  (return (call $errno (call $unlink (local.get $dir) (local.get $p) (local.get $len))))))
 (if (i64.eq (local.get $n) (i64.const 82)) (then
  (local.set $p (i32.wrap_i64 (local.get $a))) (local.set $q (i32.wrap_i64 (local.get $b)))
  (local.set $dir (call $wresolve (local.get $p) (local.get $tmp)))
  (local.set $p (i32.load offset=208 (local.get $tmp))) (local.set $len (i32.load offset=212 (local.get $tmp)))
  (local.set $dir2 (call $wresolve (local.get $q) (local.get $tmp)))
  (local.set $q (i32.load offset=208 (local.get $tmp))) (local.set $len2 (i32.load offset=212 (local.get $tmp)))
  (return (call $errno (call $rename (local.get $dir) (local.get $p) (local.get $len) (local.get $dir2) (local.get $q) (local.get $len2))))))
 (if (i64.eq (local.get $n) (i64.const 228)) (then
  (local.set $err (call $clock (i32.wrap_i64 (local.get $a)) (i64.const 1) (local.get $tmp)))
  (if (local.get $err) (then (return (call $errno (local.get $err)))))
  (drop (call $memcheck (local.get $b) (i64.const 16) (i32.const 2)))
  (i64.store (i32.wrap_i64 (local.get $b)) (i64.div_u (i64.load (local.get $tmp)) (i64.const 1000000000)))
  (i64.store offset=8 (i32.wrap_i64 (local.get $b)) (i64.rem_u (i64.load (local.get $tmp)) (i64.const 1000000000)))
  (return (i64.const 0))))
 ;; arch_prctl sets virtual per-context GS/FS bases; it never changes the host.
 (if (i64.eq (local.get $n) (i64.const 158)) (then
  (if (i64.eq (local.get $a) (i64.const 4097)) (then
   (i64.store offset=160 (local.get $ctx) (local.get $b)) (return (i64.const 0))))
  (if (i64.eq (local.get $a) (i64.const 4098)) (then
   (i64.store offset=168 (local.get $ctx) (local.get $b)) (return (i64.const 0))))
  (if (i64.eq (local.get $a) (i64.const 4099)) (then
   (drop (call $memcheck (local.get $b) (i64.const 8) (i32.const 2)))
   (i64.store (i32.wrap_i64 (local.get $b)) (i64.load offset=168 (local.get $ctx))) (return (i64.const 0))))
  (if (i64.eq (local.get $a) (i64.const 4100)) (then
   (drop (call $memcheck (local.get $b) (i64.const 8) (i32.const 2)))
   (i64.store (i32.wrap_i64 (local.get $b)) (i64.load offset=160 (local.get $ctx))) (return (i64.const 0))))
  (return (i64.const -22))))
 ;; These native startup controls have no host-process authority in WASI.
 ;; Capability enforcement remains the engine's imports/preopens; this does
 ;; not install a Linux seccomp filter or certify native kernel policy.
 (if (i64.eq (local.get $n) (i64.const 157)) (then
  (if (i32.or
       (i32.and (i64.eq (local.get $a) (i64.const 4)) (i64.eq (local.get $b) (i64.const 0)))
       (i32.or
        (i32.and (i64.eq (local.get $a) (i64.const 38)) (i64.eq (local.get $b) (i64.const 1)))
        (i32.and (i64.eq (local.get $a) (i64.const 22)) (i64.eq (local.get $b) (i64.const 2)))))
      (then (return (i64.const 0))))))
 (if (i64.eq (local.get $n) (i64.const 318)) (then
  (if (i64.ne (local.get $b) (i64.const 0)) (then
   (drop (call $memcheck (local.get $a) (local.get $b) (i32.const 2)))))
  (local.set $err (call $random (i32.wrap_i64 (local.get $a)) (i32.wrap_i64 (local.get $b))))
  (if (local.get $err) (then (return (call $errno (local.get $err)))))
  (return (local.get $b))))
 (i64.const -38))
