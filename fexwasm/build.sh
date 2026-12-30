#!/bin/bash
# Builds the PC test host against a FEX build tree: build.sh <fex source> <fex build> <out>
set -e
here=$(cd "$(dirname "$0")" && pwd)
src=$1 fex=$2 out=$3
mkdir -p "$out"
flags=$(python3 - "$fex" <<'PY'
import json, shlex, sys
c = next(c for c in json.load(open(sys.argv[1] + "/compile_commands.json")) if c["file"].endswith("/Interface/Core/Core.cpp"))
f = shlex.split(c["command"])
print(" ".join(shlex.quote(x) for x in f[1:f.index("-o")]))
PY
)
for f in emit translate runtime code test/host test/session; do
    o=$out/$(basename $f).o
    if [ ! -e "$o" ] || [ -n "$(find "$here" -newer "$o" \( -name '*.h' -o -name '*.inc' -o -path "$here/$f.cpp" \))" ]; then
        (cd "$fex" && eval clang++-18 $flags -I"$here" -c "$here/$f.cpp" -o "$o") &
        jobs="$jobs $!"
    fi
done
for j in $jobs; do wait $j; done
libs=$(find "$fex" -name libFEXCore.a -o -name libFEXCore_Base.a -o -name libJemallocLibs.a -o -name libfmt.a -o -name libcephes_128bit.a -o -name libsoftfloat_3e.a -o -name libxxhash.a)
for p in host session; do
clang++-18 -o "$out/$p" "$out"/{emit,translate,runtime,code,$p}.o -Wl,--gc-sections,--start-group $libs -Wl,--end-group -lpthread -ldl -latomic &
done
wait
