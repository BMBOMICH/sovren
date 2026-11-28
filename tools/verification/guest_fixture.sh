#!/bin/sh
# Run the newly emitted artifact in the selected OS, not a host interpreter.
set -eu
mode=$1
target=$2
d=guest-ci
case "$mode" in
    emit)
        case "$target" in
            dragonfly|haiku|redox|illumos|serenityos|freebsd|openbsd|netbsd) ;;
            *) echo "unknown guest target: $target" >&2; exit 2 ;;
        esac
        mkdir -p "$d"
        ulimit -v 1048576
        ulimit -c 0
        driver="compilers/operating-systems/$target/compiler"
        source=tools/verification/fixtures/ci-hello.sov
        rm -f "$d/hello" "$d/result.txt"
        sha256sum "$driver" "$source" > "$d/input-sha256.txt"
        timeout -k 2s 15s "$driver" "$source" -o "$d/hello"
        test -s "$d/hello"
        sha256sum "$d/hello" > "$d/image-sha256.txt"
        ;;
    run)
        uname -a > "$d/kernel.txt"
        test "$(uname -s)" = "$target"
        case $(uname -m) in x86_64|amd64|i86pc) ;; *) exit 2 ;; esac
        ulimit -c 0 2>/dev/null || :
        ulimit -v 1048576 2>/dev/null || :
        chmod +x "$d/hello"
        "$d/hello" > "$d/stdout.txt" 2> "$d/stderr.txt" &
        program=$!
        (sleep 15; kill -KILL "$program" 2>/dev/null || :) &
        watchdog=$!
        rc=0
        wait "$program" || rc=$?
        kill "$watchdog" 2>/dev/null || :
        printf '%s\n' "$rc" > "$d/exit.txt"
        test "$rc" = 0
        test ! -s "$d/stderr.txt"
        test "$(cat "$d/stdout.txt"; printf 'END')" = "$(printf '42\nEND')"
        printf '%s\n' "$target" > "$d/result.txt"
        ;;
    check)
        sha256sum -c "$d/image-sha256.txt"
        test "$(cat "$d/result.txt")" = "$target"
        test "$(cat "$d/exit.txt")" = 0
        test ! -s "$d/stderr.txt"
        printf '42\n' | cmp - "$d/stdout.txt"
        ;;
    *) exit 2 ;;
esac
