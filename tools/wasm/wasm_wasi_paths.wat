;; Resolve paths against actual WASI preopens, choosing the longest prefix.
(func $wresolve (param $p i32) (param $tmp i32) (result i32)
 (local $fd i32) (local $best i32) (local $bestlen i32) (local $n i32) (local $i i32) (local $match i32) (local $len i32)
 (local.set $fd (i32.const 3)) (local.set $best (i32.const 3))
 (local.set $len (call $wlen (local.get $p)))
 (i32.eq (i32.load8_u (local.get $p)) (i32.const 47))
 if
  block $done
  loop $again
   (br_if $done (i32.ge_u (local.get $fd) (i32.const 32)))
   (i32.eqz (call $prestat (local.get $fd) (i32.add (local.get $tmp) (i32.const 256))))
   if
    (local.set $n (i32.load offset=260 (local.get $tmp)))
    (i32.and (i32.and (i32.gt_u (local.get $n) (local.get $bestlen)) (i32.le_u (local.get $n) (local.get $len))) (i32.lt_u (local.get $n) (i32.const 1024)))
    if
     (i32.eqz (call $prename (local.get $fd) (i32.add (local.get $tmp) (i32.const 264)) (local.get $n)))
     if
      (local.set $i (i32.const 0)) (local.set $match (i32.const 1))
      (block $compared (loop $compare
       (br_if $compared (i32.ge_u (local.get $i) (local.get $n)))
       (if (i32.ne (i32.load8_u (i32.add (local.get $p) (local.get $i))) (i32.load8_u (i32.add (i32.add (local.get $tmp) (i32.const 264)) (local.get $i))))
        (then (local.set $match (i32.const 0)) (br $compared)))
       (local.set $i (i32.add (local.get $i) (i32.const 1))) (br $compare)))
      (if (i32.and (local.get $match) (i32.or (i32.eq (local.get $n) (i32.const 1)) (i32.or (i32.eq (local.get $n) (local.get $len)) (i32.eq (i32.load8_u (i32.add (local.get $p) (local.get $n))) (i32.const 47)))))
       (then (local.set $best (local.get $fd)) (local.set $bestlen (local.get $n))))
     end
    end
   end
   (local.set $fd (i32.add (local.get $fd) (i32.const 1))) (br $again)
  end
  end
  (if (i32.eqz (local.get $bestlen)) (then (local.set $bestlen (i32.const 1))))
  (local.set $p (i32.add (local.get $p) (local.get $bestlen)))
  (local.set $len (i32.sub (local.get $len) (local.get $bestlen)))
  (if (i32.eq (i32.load8_u (local.get $p)) (i32.const 47)) (then (local.set $p (i32.add (local.get $p) (i32.const 1))) (local.set $len (i32.sub (local.get $len) (i32.const 1)))))
 end
 (i32.store offset=208 (local.get $tmp) (local.get $p))
 (i32.store offset=212 (local.get $tmp) (local.get $len))
 (local.get $best))
