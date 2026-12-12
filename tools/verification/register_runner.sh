#!/usr/bin/env bash
set -euo pipefail
set +x

usage() {
    echo "usage: GH_REPOSITORY=OWNER/REPO RUNNER_ROOT=/path/to/actions-runner $0 {8-core|cet}" >&2
    exit 2
}

[[ $# -eq 1 ]] || usage
label=$1
case "$label" in
    8-core|cet) ;;
    *) usage ;;
esac

repo=${GH_REPOSITORY:-BMBOMICH/sovren}
runner_root=${RUNNER_ROOT:-$PWD}
runner_name=${RUNNER_NAME:-$(hostname)-$label}

[[ "$repo" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || usage
[[ -x "$runner_root/config.sh" && -x "$runner_root/run.sh" ]] || {
    echo "RUNNER_ROOT must contain the extracted GitHub Actions runner" >&2
    exit 2
}
[[ $(id -u) -ne 0 ]] || {
    echo "register the runner as a dedicated unprivileged user" >&2
    exit 2
}
command -v gh >/dev/null || {
    echo "GitHub CLI is required and must already be authenticated" >&2
    exit 2
}
gh auth status --hostname github.com >/dev/null

registration_token=$(gh api --method POST "repos/$repo/actions/runners/registration-token" --jq .token)
[[ -n "$registration_token" ]] || {
    echo "GitHub did not return a runner registration token" >&2
    exit 1
}
trap 'unset registration_token' EXIT

cd "$runner_root"
./config.sh \
    --url "https://github.com/$repo" \
    --token "$registration_token" \
    --name "$runner_name" \
    --labels "$label" \
    --unattended \
    --ephemeral \
    --disableupdate
unset registration_token
exec ./run.sh
