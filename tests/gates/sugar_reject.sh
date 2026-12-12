#!/bin/sh
# Regression: the removed surface shorthands must be rejected with a
# positioned diagnostic, and the same bytes inside a string must survive.
# Usage: tests/gates/sugar_reject.sh [compiler]
set -u
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
CC=${1:-$ROOT/compilers/linux/compiler}
D=$(mktemp -d "${TMPDIR:-/tmp}/sov-sugar.XXXXXX") || exit 2
trap 'rm -rf "$D"' EXIT HUP INT TERM
fail=0

check() { # name file expected-message
    "$CC" "$D/$2.sov" -o "$D/$2.bin" >"$D/$2.log" 2>&1
    rc=$?
    if [ "$rc" != 2 ]; then
        echo "FAIL $1: rc=$rc (want 2)"; fail=$((fail + 1)); return
    fi
    if ! grep -qF "$3" "$D/$2.log"; then
        echo "FAIL $1: missing message [$3]"; cat "$D/$2.log"; fail=$((fail + 1)); return
    fi
    if ! grep -qE ':[0-9]+:[0-9]+: error:' "$D/$2.log"; then
        echo "FAIL $1: no file:line:col"; cat "$D/$2.log"; fail=$((fail + 1)); return
    fi
    echo "ok $1"
}

cat >"$D/arrow.sov" <<'EOF'
main:
    if 1 -> print 7
    return 0
EOF
cat >"$D/semi.sov" <<'EOF'
main:
    x: 0;; x: 1
    return 0
EOF
cat >"$D/usecolon.sov" <<'EOF'
use:
    num
main:
    print 1
    return 0
EOF
cat >"$D/string.sov" <<'EOF'
main:
    print 'a -> b ;; c'
    return 0
EOF

check arrow arrow "removed syntax '->'"
check semi semi "removed syntax ';;'"
check usecolon usecolon "removed syntax 'use:'"

"$CC" "$D/string.sov" -o "$D/string.bin" >/dev/null 2>&1 || { echo "FAIL string: did not compile"; fail=$((fail + 1)); }
if [ -x "$D/string.bin" ]; then
    got=$("$D/string.bin")
    if [ "$got" = "a -> b ;; c" ]; then echo "ok string"; else echo "FAIL string: $got"; fail=$((fail + 1)); fi
fi

if [ "$fail" != 0 ]; then echo "sugar-reject: $fail failure(s)"; exit 1; fi
echo "sugar-reject: all checks passed"
