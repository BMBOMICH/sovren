#!/bin/sh
# Regression: the counted-loop closed form (`P2.7`).  A loop of the shape
#     as long as iv <= rest / acc: acc + iv / iv: iv + 1
# must produce the series result for every trip count - including zero, one,
# negative (already-finished: the induction variable must not move), a start
# offset, and `<` instead of `<=`.  Shapes that are *not* the recognised form
# must keep their loop semantics, and a trip count only a closed form survives
# must finish in milliseconds.
# Usage: tests/gates/loop_closed_form.sh [compiler]
set -u
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
CC=${1:-$ROOT/compilers/linux/compiler}
D=$(mktemp -d "${TMPDIR:-/tmp}/sov-loopcf.XXXXXX") || exit 2
trap 'rm -rf "$D"' EXIT HUP INT TERM
fail=0

# name | expected stdout (exact) | source
case_body() {
    cat >"$D/$1.sov"
}

check() { # name expected
    "$CC" "$D/$1.sov" -o "$D/$1.bin" >"$D/$1.log" 2>&1
    rc=$?
    if [ "$rc" != 0 ]; then
        echo "FAIL $1: compile rc=$rc"; cat "$D/$1.log"; fail=$((fail + 1)); return
    fi
    got=$("$D/$1.bin")
    if [ "$got" != "$2" ]; then
        echo "FAIL $1: got [$got] want [$2]"; fail=$((fail + 1)); return
    fi
    echo "ok   $1"
}

case_body le_basic <<'EOF'
main:
    n: 10
    s: 0
    i: 1
    as long as i <= n
        s: s + i
        i: i + 1
    print s
    print i
EOF

case_body le_zero <<'EOF'
main:
    n: 0
    s: 0
    i: 1
    as long as i <= n
        s: s + i
        i: i + 1
    print s
    print i
EOF

case_body le_neg <<'EOF'
main:
    n: 10
    s: 0 - 100
    i: 1
    as long as i <= n
        s: s + i
        i: i + 1
    print s
    print i
EOF

case_body lt_basic <<'EOF'
main:
    n: 10
    s: 0
    i: 1
    as long as i < n
        s: s + i
        i: i + 1
    print s
    print i
EOF

case_body le_start <<'EOF'
main:
    n: 10
    s: 0
    i: 3
    as long as i <= n
        s: s + i
        i: i + 1
    print s
    print i
EOF

case_body hi_skip <<'EOF'
main:
    n: 2
    s: 0
    i: 5
    as long as i <= n
        s: s + i
        i: i + 1
    print s
    print i
EOF

case_body le_one <<'EOF'
main:
    n: 1
    s: 0
    i: 1
    as long as i <= n
        s: s + i
        i: i + 1
    print s
    print i
EOF

case_body desc <<'EOF'
main:
    s: 0
    i: 5
    as long as i > 0
        s: s + i
        i: i - 1
    print s
    print i
EOF

case_body three <<'EOF'
main:
    n: 10
    s: 0
    i: 1
    as long as i <= n
        s: s + i
        i: i + 1
        s: s + 0
    print s
    print i
EOF

case_body swapped <<'EOF'
main:
    n: 5
    s: 0
    i: 1
    as long as i <= n
        i: i + 1
        s: s + i
    print s
    print i
EOF

# 3e9 iterations: the rolling loop needs seconds, the closed form needs none.
case_body huge <<'EOF'
main:
    n: 3000000000
    s: 0
    i: 1
    as long as i <= n
        s: s + i
        i: i + 1
    print s
    print i
EOF

check le_basic "55
11"
check le_zero "0
1"
check le_neg "-45
11"
check lt_basic "45
10"
check le_start "52
11"
check hi_skip "0
5"
check le_one "1
2"
check desc "15
0"
check three "55
11"
check swapped "20
6"

"$CC" "$D/huge.sov" -o "$D/huge.bin" >"$D/huge.log" 2>&1 || { echo "FAIL huge: compile"; cat "$D/huge.log"; fail=$((fail + 1)); }
t0=$(date +%s%N)
got=$("$D/huge.bin")
t1=$(date +%s%N)
ms=$(( (t1 - t0) / 1000000 ))
if [ "$got" != "4500000001500000000
3000000001" ]; then
    echo "FAIL huge: got [$got]"; fail=$((fail + 1))
elif [ "$ms" -gt 300 ]; then
    echo "FAIL huge: took ${ms} ms (loop not collapsed)"; fail=$((fail + 1))
else
    echo "ok   huge (${ms} ms)"
fi

if [ "$fail" != 0 ]; then
    echo "loop_closed_form: $fail failure(s)"
    exit 1
fi
echo "loop_closed_form: 11/11 shapes"
