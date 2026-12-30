#!/bin/bash
# Runs utf8proc's own test programs with our library: upstream.sh OUTPUT_DIR, after build.sh OUTPUT_DIR
set -uo pipefail
[ $# = 1 ] || { echo "usage: upstream.sh OUTPUT_DIR" >&2; exit 2; }
programs=$(cd "$1/upstream" && pwd) || exit 2
data=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../data/ucd" && pwd)
failed=0

# iscase reads one property from each file. upstream's Makefile cuts them out of DerivedCoreProperties.txt.
for name in Lowercase Uppercase; do
  sed -n "/^# Derived Property: $name\$/,/^# Total code points:/p" "$data/DerivedCoreProperties.txt" | sed '/^# Derived Property:/d' > "$programs/$name.txt"
done

run() {
  local name=$1; shift
  if "$programs/$name" "$@" > "$programs/$name.log" 2>&1; then
    echo "passed  $name"
  else
    echo "FAILED  $name: $(tail -1 "$programs/$name.log")"
    failed=1
  fi
}
run normtest "$data/NormalizationTest.txt"
run graphemetest "$data/GraphemeBreakTest.txt"
run iscase "$programs/Lowercase.txt" "$programs/Uppercase.txt"
for name in case iterate maxdecomposition misc valid; do run $name; done
case $(uname -s) in
  MINGW*|MSYS*) echo "left out  charwidth, since Windows has no wcwidth" ;;
  *) run charwidth ;;
esac
run printproperty 41 e9 ac00 1f600 378 110000

# This one ends with a function that gives another result when it is called again for the same character, and expects an error, because utf8proc
# calls it twice. Ours calls it once, so nothing can go wrong. Everything before that has to pass.
"$programs/custom" 2>&1 | tr -d '\r' > "$programs/custom.log"
expected="FAILED: inconsistent custom_func must fail, not overflow the buffer (got 1)"
if grep -q "^map_custom tests SUCCEEDED" "$programs/custom.log" && grep -qxF "$expected" "$programs/custom.log"; then
  echo "passed  custom, except for the function that changes its mind (see docs/C_API.md)"
else
  echo "FAILED  custom: $(tail -1 "$programs/custom.log")"
  failed=1
fi
exit $failed
