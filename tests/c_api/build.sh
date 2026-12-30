#!/bin/bash
# Builds our library with the C interface, and programs in C that use it. It works on Linux, on macOS, and on Windows with MinGW and
# Git's bash.
#
#   build.sh [--checked] OUTPUT_DIR
#
# OUTPUT_DIR/libutf8proc.a and .so   the library (.dylib on macOS, .dll on Windows)
# OUTPUT_DIR/driver and bench        those of tests/c_driver, with our library in place of utf8proc
# OUTPUT_DIR/upstream/NAME           utf8proc's own test programs, from commit f72a402, with our header and library
# OUTPUT_DIR/side_by_side            calls two shared libraries, and compares them
#
# --checked builds the library with checks for overflow and with debug assertions.
# The clone of utf8proc is in $UTF8PROC_REPO (~/src/utf8proc by default).
set -euo pipefail

commit=f72a402
repo=${UTF8PROC_REPO:-$HOME/src/utf8proc}
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$here/../..
profile=release
if [ "${1:-}" = --checked ]; then profile=checked; shift; fi
[ $# = 1 ] || { echo "usage: build.sh [--checked] OUTPUT_DIR" >&2; exit 2; }
mkdir -p "$1/upstream/test"
output=$(cd "$1" && pwd)

export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$output/cargo}
(cd "$root/rust" && cargo build --quiet --locked --profile "$profile" -p c_api -p driver)
exe=
system="-lpthread -ldl -lm"
case $(uname -s) in
  Darwin) built=libutf8proc.dylib ours=libutf8proc.dylib ;;
  MINGW*|MSYS*) built=utf8proc.dll ours=libutf8proc.dll exe=.exe system="-lkernel32 -lntdll -luserenv -lws2_32 -ldbghelp -lsynchronization" ;;
  *) built=libutf8proc.so ours=libutf8proc.so ;;
esac
cp "$CARGO_TARGET_DIR/$profile/libutf8proc.a" "$output/"
cp "$CARGO_TARGET_DIR/$profile/$built" "$output/$ours"
cp "$CARGO_TARGET_DIR/$profile/driver$exe" "$output/rust_driver$exe"

cc=${CC:-gcc}
include=$root/rust/c_api/include
flags="-O2 -g -std=c99 -Wall -Wextra -DUTF8PROC_STATIC -I $include"
libraries="$output/libutf8proc.a $system"
$cc $flags "$root/tests/c_driver/driver.c" $libraries -o "$output/driver"
$cc $flags "$root/tests/c_driver/bench.c" "$root/tests/c_driver/bench_utf8proc.c" $libraries -o "$output/bench"
$cc $flags "$here/side_by_side.c" $system -o "$output/side_by_side"
# The header has to work in C++ too.
echo '#include "utf8proc.h"
int main() { return utf8proc_version()[0] != 50; }' | ${CXX:-g++} -x c++ -Wall -Wextra -pedantic -DUTF8PROC_STATIC -I "$include" - -x none $libraries -o "$output/from_cxx"
"$output/from_cxx"

git -C "$repo" archive "$commit" test | tar -x -C "$output/upstream"
cp "$include/utf8proc.h" "$output/upstream/"
# misc.c expects that NFKC_Casefold keeps U+2065. That is a bug of this version (issue #383): the character is unassigned, but ignorable, and
# the standard removes it. So the right answer is the one that misc.c has for STRIPNA.
sed 's/^    utf8proc_uint8_t correct\[\] = {0x78, 0xe2, 0x81, 0xa5, 0xc3, 0xa8, 0x61, 0x00};.*/    utf8proc_uint8_t correct[] = {0x78, 0xc3, 0xa8, 0x61, 0x00};/' "$output/upstream/test/misc.c" > "$output/upstream/test/misc_corrected.c"
mv "$output/upstream/test/misc_corrected.c" "$output/upstream/test/misc.c"
names="case charwidth custom graphemetest iscase iterate maxdecomposition misc normtest printproperty valid"
[ -z "$exe" ] || names=${names/charwidth /}     # It calls wcwidth, which Windows doesn't have. utf8proc leaves it out there too.
for name in $names; do
  $cc $flags -DUNICODE_VERSION='"18.0.0"' "$output/upstream/test/$name.c" "$output/upstream/test/tests.c" $libraries -o "$output/upstream/$name"
done
