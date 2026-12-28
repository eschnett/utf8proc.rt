# utf8proc in Rattle

A translation of the C library [utf8proc](https://github.com/JuliaStrings/utf8proc) (2.12.0, Unicode 18) to Rattle, with proofs that it does what the Unicode Standard says. It is work in progress. Character properties (`unicode/`) and UTF-8 (`utf8/`) are done. See [PLAN.md](PLAN.md) for the rest, and [tests/README.md](tests/README.md) for the tests.

utf8proc is under the MIT license, and the Unicode data files are under the Unicode license. Both allow a translation that keeps their notices, which are in `third_party/` and `data/README.md`.

## Building

This needs a clone of Rattle, with its compiler built, and Bazel. `MODULE.bazel` says where the clone is. Then `bazel build //...` checks every proof, and `./dev.sh //unicode` checks one crate quickly and prints open goals. The first build takes some minutes longer, since it proves Rattle's own library too.
