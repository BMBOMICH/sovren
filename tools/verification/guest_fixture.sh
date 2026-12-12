#!/bin/sh
# Fresh Linux driver builds, then four guest fixtures and native A/B/C.
set -eu
mode=$1
target=$2
case "$mode" in
 emit|check) exec python3 -B tools/verification/guest_fixture.py "$mode" "$target" ;;
 run)
  d=$(pwd)/guest-ci
  cd "$d"
  tar xf payload.tar
  sed "s|@ROOT@|$d|g" run.sh > guest-run.sh
  # Each native command records its own stdout, stderr and exact exit status.
  sh guest-run.sh > harness.out 2> harness.err
  test -f results/done.txt
  ;;
 *) exit 2 ;;
esac
