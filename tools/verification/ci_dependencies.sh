#!/usr/bin/env bash
# Cache third-party distribution packages, never compiler output or gate results.
set -euo pipefail
packages=(qemu-user gcc clang binutils python3 python3-yaml python3-mpmath
          python3-cryptography strace util-linux nodejs libssl-dev
          gcc-aarch64-linux-gnu binutils-aarch64-linux-gnu libmpfr6 wabt valgrind)
missing=()
for package in "${packages[@]}"; do
  if ! dpkg-query -W -f='${db:Status-Status}' "$package" 2>/dev/null | grep -qx installed; then
    missing+=("$package")
  fi
done
if ((${#missing[@]} == 0)); then
  exit 0
fi
archives="${RUNNER_TEMP:-/tmp}/sovren-apt"
mkdir -p "$archives"
shopt -s nullglob
saved=("$archives"/*.deb)
if ((${#saved[@]})); then
  if ! sudo apt-get install --no-download -y --no-install-recommends \
      -o "Dir::Cache::archives=$archives" "${missing[@]}"; then
    sudo apt-get update -qq
    sudo apt-get install -y --no-install-recommends \
      -o "Dir::Cache::archives=$archives" -o APT::Keep-Downloaded-Packages=true "${missing[@]}"
  fi
else
  sudo apt-get update -qq
  sudo apt-get install -y --no-install-recommends \
    -o "Dir::Cache::archives=$archives" -o APT::Keep-Downloaded-Packages=true "${missing[@]}"
fi
sudo chmod -R a+rX "$archives"
sudo rm -f "$archives/lock"
sudo rmdir "$archives/partial" 2>/dev/null || true
