#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C

root=seppia-orin-sm87
binary=$root/bin/seppia
archive=$root-linux-aarch64.tar.gz
sums=SHA256SUMS.txt

checksum() {
    local line
    line=$(sha256sum -- "$1")
    printf '%s  %s\n' "${line%% *}" "$1"
}

verify_package() (
    cd -- "$1"
    local manifest=$PWD/$sums work
    checksum "$archive" | cmp - "$archive.sha256"
    tar -xOzf "$archive" -- "$sums" | cmp - "$manifest"
    work=$(mktemp -d)
    trap 'rm -rf -- "$work"' EXIT
    mkdir -p -- "$work/$root/bin"
    tar -xOzf "$archive" -- "$binary" > "$work/$binary"
    cd -- "$work"
    checksum "$binary" | cmp - "$manifest"
)

pack() (
    local repo dist stage epoch
    repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
    mkdir -p -- "$2"
    dist=$(cd -- "$2" && pwd)
    epoch=$(git -C "$repo" show -s --format=%ct HEAD)
    stage=$(mktemp -d "$dist/.package.XXXXXX")
    trap 'rm -rf -- "$stage"' EXIT

    install -d -m 0755 "$stage/$root/bin" "$stage/$root/deploy" "$stage/$root/docs"
    chmod 0755 "$stage/$root"
    install -m 0755 -- "$1" "$stage/$binary"
    install -m 0644 -- "$repo/deploy/seppia-serve.service" "$stage/$root/deploy/"
    install -m 0644 -- "$repo/deploy/seppia-serve-quant-mind.service" "$stage/$root/deploy/"
    install -m 0644 -- "$repo/deploy/seppia-serve-swift.service" "$stage/$root/deploy/"
    install -m 0644 -- "$repo/deploy/seppia-serve-quant-mind-iq4.service" "$stage/$root/deploy/"
    install -m 0644 -- "$repo/docs/BENCH_V080.md" "$repo/docs/PORT_NOTES.md" "$stage/$root/docs/"
    install -m 0644 -- "$repo/docs/ORIN2_SCENARIOS.csv" "$stage/$root/docs/"
    install -d -m 0755 "$stage/$root/scripts"
    install -m 0644 -- "$repo/scripts/bench-scenarios.py" "$stage/$root/scripts/"
    install -m 0644 -- "$repo/BASE_COMMIT.txt" "$repo/README.md" "$repo/LICENSE" "$repo/THIRD_PARTY_NOTICES.txt" "$stage/$root/"

    cd -- "$stage"
    checksum "$binary" > "$sums"
    chmod 0644 "$sums"
    tar --format=gnu --sort=name --mtime="@$epoch" --owner=0 --group=0 --numeric-owner \
        -cf - -- "$root" "$sums" | gzip -n > "$archive"
    checksum "$archive" > "$archive.sha256"
    verify_package "$stage"
    mv -f -- "$archive" "$archive.sha256" "$sums" "$dist/"
)

case "${1:-}:$#" in
    pack:3) pack "$2" "$3" ;;
    verify:2) verify_package "$2" ;;
    *)
        printf 'Usage: %s pack <binary> <dist> | verify <dist>\n' "$0" >&2
        exit 2
        ;;
esac
