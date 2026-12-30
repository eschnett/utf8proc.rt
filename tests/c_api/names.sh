#!/bin/bash
# Looks at the names that make our shared library take the place of utf8proc's: names.sh OURS THEIRS
# These are the name that the library has for programs that are linked with it, and those of its functions.
set -euo pipefail
[ $# = 2 ] || { echo "usage: names.sh OURS THEIRS" >&2; exit 2; }

case $(uname -s) in
  Darwin)
    expected="@rpath/libutf8proc.3.dylib (compatibility version 3.0.0, current version 3.3.0)"
    name=$(otool -L "$1" | sed -n '2s/^[[:space:]]*//p')
    exports() { nm -gU "$1" | awk '{print substr($NF, 2)}'; } ;;
  MINGW*|MSYS*)
    expected=libutf8proc.dll
    name=$(objdump -p "$1" | tr -d '\r' | awk '/^Name[ \t]/ && !n++ {print $NF}')
    exports() { objdump -p "$1" | tr -d '\r' | awk '/^\[Ordinal\/Name Pointer\] Table/ {table = 1; next} NF == 0 {table = 0} table && $1 ~ /^\[/ {print $NF}'; } ;;
  *)
    expected=libutf8proc.so.3
    name=$(readelf -d "$1" | sed -n 's/.*(SONAME).*\[\(.*\)\]/\1/p')
    exports() { nm -D --defined-only "$1" | awk '{print $NF}'; } ;;
esac

echo "name: $name"
[ "$name" = "$expected" ] || { echo "FAILED: the name should be $expected"; exit 1; }
theirs=$(exports "$2" | grep ^utf8proc_ | sort)
ours=$(exports "$1" | sort)
echo "names of functions and data: $(echo "$ours" | wc -l)"
[ -n "$theirs" ] && diff <(echo "$theirs") <(echo "$ours") || { echo "FAILED: the names aren't those of utf8proc"; exit 1; }
echo "all right"
