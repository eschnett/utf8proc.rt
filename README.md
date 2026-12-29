# utf8proc in Rattle

A translation of the C library [utf8proc](https://github.com/JuliaStrings/utf8proc) (2.12.0 and the four commits after it, up to f72a402; Unicode 18) to Rattle, with proofs that it does what the Unicode Standard says. Its tables take 137.5 KiB, against 335 KiB in C, and it is faster in almost all measurements ([docs/SPEED.md](docs/SPEED.md)). These are its crates:

| Crate | What it does |
|---|---|
| `unicode/` | Properties of characters, width, simple case mappings |
| `utf8/` | Decoding and encoding |
| `graphemes/` | Grapheme breaks |
| `decomposition/`, `composition/` | Decomposing a character, and composing two |
| `normalization/` | NFC, NFD, NFKC and NFKD |
| `casing/` | Case folding, upper and title case |
| `mapping/` | `map` with its options |

See [PLAN.md](PLAN.md) for how it was made and which theorems connect it with the standard, [docs/DIFFERENCES.md](docs/DIFFERENCES.md) for where it differs from the C library, and [tests/README.md](tests/README.md) for the tests.

## License

This library is under the MIT license, in [LICENSE](LICENSE). It is a translation of utf8proc, which is under the MIT license too: its notices are in [third_party/utf8proc-LICENSE.md](third_party/utf8proc-LICENSE.md). The Unicode data files, and the copies of their lines in `unicode/specs/Files/`, are under the Unicode license, in [data/UNICODE-LICENSE.txt](data/UNICODE-LICENSE.txt). Keep all three notices in copies.

## Building

This needs a clone of Rattle, with its compiler built, and Bazel. `MODULE.bazel` says where the clone is. Then `bazel build //...` checks every proof, and `./dev.sh //unicode` checks one crate quickly and prints open goals. The first build takes some minutes longer, since it proves Rattle's own library too.
