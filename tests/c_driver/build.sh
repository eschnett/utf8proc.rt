#!/bin/bash
# Builds the test driver and the benchmark for the C library, and the library itself as OUTPUT_DIR/libutf8proc.so, on any system.
#
#   build.sh [--sanitize] [--library FOLDER] OUTPUT_DIR
#
# It compiles against commit f72a402 of utf8proc, which it copies out of the
# clone in $UTF8PROC_REPO (~/src/utf8proc by default), so later changes of the clone don't matter.
# --sanitize  uses the address and undefined-behaviour sanitizers.
# --library   compiles against the files in FOLDER instead, such as a copy with a planted bug.
set -euo pipefail

commit=f72a402
repo=${UTF8PROC_REPO:-$HOME/src/utf8proc}
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
flags="-O2 -g -std=c99 -Wall -Wextra -DUTF8PROC_STATIC"
library=
output=

while [ $# -gt 0 ]; do
  case $1 in
    --sanitize) flags="$flags -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer" ;;
    --library) library=${2:?--library needs a folder}; shift ;;
    -*) echo "build.sh: unknown option $1" >&2; exit 2 ;;
    *) [ -z "$output" ] || { echo "build.sh: more than one output folder" >&2; exit 2; }; output=$1 ;;
  esac
  shift
done
[ -n "$output" ] || { echo "usage: build.sh [--sanitize] [--library FOLDER] OUTPUT_DIR" >&2; exit 2; }
mkdir -p "$output"

if [ -z "$library" ]; then
  if ! git -C "$repo" cat-file -e "$commit^{commit}" 2>/dev/null; then
    echo "build.sh: $repo has no commit $commit" >&2
    exit 1
  fi
  library=$output/utf8proc
  mkdir -p "$library"
  git -C "$repo" archive "$commit" utf8proc.c utf8proc.h utf8proc_data.c LICENSE.md | tar -x -C "$library"
fi

cc=${CC:-gcc}
$cc $flags -I "$library" -c "$library/utf8proc.c" -o "$output/utf8proc.o"
$cc $flags -I "$library" "$here/driver.c" "$output/utf8proc.o" -o "$output/driver"
$cc $flags -I "$library" "$here/bench.c" "$here/bench_utf8proc.c" "$output/utf8proc.o" -o "$output/bench"
[[ $flags = *-fsanitize* ]] || $cc $flags -fPIC -shared -I "$library" "$library/utf8proc.c" -o "$output/libutf8proc.so"
echo "$output/driver"
