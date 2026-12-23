#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 ]]; then
    printf 'Usage: %s <new-upstream-directory>\n' "$0" >&2
    exit 2
fi

repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
target=$1
base_source=$(sed -n 's/^source=//p' "$repo/BASE_COMMIT.txt")
if [[ -z $base_source ]]; then
    printf '%s\n' 'BASE_COMMIT.txt must contain one source= line with the upstream Git URL' >&2
    exit 1
fi
base_commit=$(sed -n 's/^commit=//p' "$repo/BASE_COMMIT.txt")
if [[ ! $base_commit =~ ^[0-9a-f]{40}$ ]]; then
    printf '%s\n' 'BASE_COMMIT.txt must contain one commit= line with a full Git SHA' >&2
    exit 1
fi

expected=$(sed -n 's/^patch_sha256=//p' "$repo/BASE_COMMIT.txt")
[[ $expected =~ ^[0-9a-f]{64}$ ]]
actual=$(sha256sum < "$repo/patches/seppia-orin-sm87.patch")
[[ ${actual%% *} == "$expected" ]]
mkdir -- "$target"
git init -q -- "$target"
git -C "$target" fetch --depth 1 "$base_source" "$base_commit"
if [[ $(git -C "$target" rev-parse 'FETCH_HEAD^{commit}') != "$base_commit" ]]; then
    printf '%s\n' 'Fetched upstream commit does not match BASE_COMMIT.txt' >&2
    exit 1
fi
git -C "$target" checkout -q --detach "$base_commit"
git -C "$target" apply "$repo/patches/seppia-orin-sm87.patch"
