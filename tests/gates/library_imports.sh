#!/bin/bash
# P0.9 gate: every module in library/*.sov must import and compile cleanly.
# Modules that cannot be imported for a documented reason live in
# library/nonportable/ (see the README there).
set -u
R=$(cd "$(dirname "$0")/../.." && pwd)
C=${SOVREN_COMPILER:-$R/compilers/linux/compiler}
D=$(mktemp -d)
trap 'rm -rf "$D"' EXIT
cd "$R" || exit 1
ok=0
bad=0
fail=""
for f in library/*.sov; do
  m=$(basename "$f" .sov)
  printf 'use %s\n\nmain:\n    print 1\n' "$m" > "$D/u.sov"
  if out=$("$C" "$D/u.sov" -o "$D/u.bin" 2>&1); then
    ok=$((ok + 1))
  else
    bad=$((bad + 1))
    fail="$fail  $m :: $(echo "$out" | head -1)\n"
  fi
done
total=$((ok + bad))
echo "library imports: $ok / $total"
if [ "$bad" -gt 0 ]; then
  printf "$fail"
  exit 1
fi
if [ "$total" -lt 200 ]; then
  echo "library imports: unexpected module count $total (< 200)"
  exit 1
fi
exit 0
