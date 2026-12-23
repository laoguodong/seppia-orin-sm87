#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C

if [[ $# != 1 ]]; then
    printf 'Usage: %s <seppia-binary>\n' "$0" >&2
    exit 2
fi

binary=$1
cuobjdump=${CUOBJDUMP:-/usr/local/cuda-12.2/bin/cuobjdump}
fail() {
    printf '%s\n' "$*" >&2
    exit 1
}

header=$(readelf -h -- "$binary")
grep -Eq '^[[:space:]]*Class:[[:space:]]+ELF64$' <<< "$header" ||
    fail 'Expected an ELF64 executable'
grep -Eq '^[[:space:]]*Machine:[[:space:]]+AArch64$' <<< "$header" ||
    fail 'Expected an AArch64 executable'

elf=$("$cuobjdump" --all-fatbin --list-elf "$binary")
cubins=0
while IFS= read -r entry; do
    [[ -z $entry ]] && continue
    if [[ ! $entry =~ ^[[:space:]]*ELF[[:space:]]+file[[:space:]]+[0-9]+:.*\.sm_87\.cubin[[:space:]]*$ ]]; then
        fail "Unexpected cuobjdump ELF entry: $entry"
    fi
    ((cubins += 1))
done <<< "$elf"
((cubins > 0)) || fail 'No sm_87 cubins found'

ptx=$("$cuobjdump" --all-fatbin --list-ptx "$binary" 2>&1) ||
    fail "cuobjdump PTX inspection failed: $ptx"
if [[ -n $ptx ]]; then
    [[ $ptx == "cuobjdump info    : No PTX file found to extract from '"*"'. You may try with -all option." &&
        $ptx != *$'\n'* ]] ||
        fail "Unexpected PTX listing: $ptx"
fi

symbols=$(objdump -T -- "$binary")
dynamic=$(readelf -d -- "$binary")
if [[ $symbols == *GLIBCXX_* || $dynamic == *'[libstdc++.so'* ]]; then
    fail 'Dynamic libstdc++ dependency detected'
fi
glibc=$(grep -oE 'GLIBC_[[:alnum:]_.]+' <<< "$symbols" | sort -Vu) ||
    fail 'No glibc ABI requirements found in the dynamic symbol table'
while IFS= read -r version; do
    [[ $version =~ ^GLIBC_[0-9]+(\.[0-9]+)+$ ]] ||
        fail "Unrecognized glibc ABI requirement: $version"
done <<< "$glibc"
max_glibc=${glibc##*$'\n'}
[[ $(printf '%s\n' "$max_glibc" GLIBC_2.31 | sort -V | tail -n 1) == GLIBC_2.31 ]] ||
    fail "Binary requires $max_glibc, above GLIBC_2.31"

res=$("$cuobjdump" --dump-resource-usage -- "$binary" 2>/dev/null || true)
local_spills=0
if [[ -n $res ]]; then
    spill_report=$(awk '
        /^[[:space:]]*Function[[:space:]]+[^[:space:]:]+:/ {
            fn = $2; sub(/:$/, "", fn); next
        }
        /REG:[0-9]+/ {
            reg = stack = smem = lmem = 0
            if (match($0, /REG:[0-9]+/)) reg = substr($0, RSTART + 4, RLENGTH - 4) + 0
            if (match($0, /STACK:[0-9]+/)) stack = substr($0, RSTART + 6, RLENGTH - 6) + 0
            if (match($0, /SHARED:[0-9]+/)) smem = substr($0, RSTART + 7, RLENGTH - 7) + 0
            if (match($0, /LOCAL:[0-9]+/)) lmem = substr($0, RSTART + 6, RLENGTH - 6) + 0
            if (lmem > 0) {
                printf "  LOCAL=%d STACK=%d REG=%d %s\n", lmem, stack, reg, fn
            }
        }
    ' <<< "$res")
    if [[ -n $spill_report ]]; then
        local_spills=$(wc -l <<< "$spill_report" | tr -d '[:space:]')
        printf 'WARN: %s sm_87 kernel(s) with non-zero LOCAL memory (possible register spill):\n%s\n'             "$local_spills" "$spill_report" >&2
        if [[ ${SEPPIA_FAIL_ON_LOCAL_SPILL:-0} == 1 ]]; then
            fail "Strict spill gate failed: $local_spills kernel(s) with LOCAL > 0"
        fi
    fi
fi

printf 'Gate OK: AArch64, 0 PTX, %s sm_87 cubins, max %s, 0 GLIBCXX, %s local-spill kernels\n'     "$cubins" "$max_glibc" "$local_spills"
