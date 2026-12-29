#!/bin/bash
# Compares the C version with the Rust version, half a minute: run.sh OUTPUT_DIR
# It needs gcc and cargo, and uses clang too if there is one.
set -euo pipefail
[ $# = 1 ] || { echo "usage: run.sh OUTPUT_DIR" >&2; exit 2; }
mkdir -p "$1"
out=$(cd "$1" && pwd)
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$here/../..
cd "$here"
python3 "$root/tools/to_c.py" --check
CARGO_TARGET_DIR=$out/cargo cargo build --quiet --release
"$out/cargo/release/trace" > "$out/trace.rust" & "$out/cargo/release/constructs" > "$out/constructs.rust"
wait

mkdir -p "$out/c" "$out/checked" "$out/constructs"
cp "$root"/c/* "$out/c"
for folder in checked constructs; do cp "$root/c/lists.h" "$out/$folder"; done
python3 "$root/tools/to_c.py" --checked --to "$out/checked" > "$out/log"
python3 "$root/tools/to_c.py" --checked --from "$here" --to "$out/constructs" --crate constructs >> "$out/log"

flags="-std=c99 -g -Wall -Wextra -pedantic -Wconversion -Wshadow -Werror"
find="-fsanitize=address,undefined -fno-sanitize-recover=all"
test_() {   # name, folder, program, compiler and flags
    name=$1 folder=$2 program=$3
    shift 3
    "$@" -I "$out/$folder" -c "$out/$folder/utf8proc_rt.c" -o "$out/$name.o"
    "$@" -Wno-conversion -Wno-sign-conversion -I "$out/$folder" "$program.c" "$out/$name.o" -o "$out/$name"
    "$out/$name" > "$out/$name.txt"
    cmp "$out/$name.txt" "$out/$program.rust"
    echo "$name: the same as Rust"
}
no_memory() {   # name, folder, flags
    name=$1 folder=$2
    shift 2
    gcc $flags -Wno-conversion -O1 $find "$@" -I "$out/$folder" no_memory.c -o "$out/$name"
    "$out/$name" > "$out/$name.txt"
    echo "$name: all right"
}
jobs=()
run() { "$@" & jobs+=($!); }
run test_ gcc c trace gcc $flags -O2
run test_ index_checks checked trace gcc $flags -O2
run test_ sanitizers c trace gcc $flags -O1 $find
run test_ constructs_gcc constructs constructs gcc $flags -O2
run test_ constructs_sanitizers constructs constructs gcc $flags -O1 $find
run no_memory no_memory c
run no_memory no_memory_constructs constructs -DCONSTRUCTS
if command -v clang > /dev/null; then
    run test_ clang c trace clang $flags -O3
    run test_ constructs_clang constructs constructs clang $flags -O3
fi
failed=0
for job in "${jobs[@]}"; do wait "$job" || failed=1; done
[ $failed = 0 ] && echo "all right" || { echo "FAILED"; exit 1; }
