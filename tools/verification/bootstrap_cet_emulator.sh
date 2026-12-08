#!/bin/sh
# Build the architectural CET emulator used by the acceptance probe.
# No host kernel/hardware feature is required or reconfigured.
set -eu
revision=6433960d02bedd9717c6db8fbf008ca92b1915b8
prefix="${SOVREN_CET_PREFIX:-/tmp/sovren-cet-tools}"
build_dir=$(mktemp -d "${TMPDIR:-/tmp}/sovren-cet-build.XXXXXX")
trap 'rm -rf -- "$build_dir"' EXIT HUP INT TERM
git init -q "$build_dir/source"
git -C "$build_dir/source" remote add origin https://github.com/bochs-emu/Bochs.git
git -C "$build_dir/source" fetch -q --depth=1 origin "$revision"
git -C "$build_dir/source" checkout -q --detach FETCH_HEAD
test "$(git -C "$build_dir/source" rev-parse HEAD)" = "$revision"
cd "$build_dir/source/bochs"
./configure --prefix="$prefix" --with-nogui --enable-x86-64 --enable-cet \
    --enable-cpu-level=6 --disable-docbook --disable-readline --disable-pci \
    --disable-usb --disable-debugger > "$build_dir/configure.log" 2>&1 || {
    cat "$build_dir/configure.log"; exit 1;
}
make -j4 > "$build_dir/build.log" 2>&1 || {
    tail -100 "$build_dir/build.log"; exit 1;
}
install -D -m755 bochs "$prefix/bin/bochs"
printf '%s\n' "$revision" > "$prefix/revision"
sha256sum "$prefix/bin/bochs"
