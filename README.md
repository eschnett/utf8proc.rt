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

## Examples

Each of these is a small program in `examples/`. Run one with `bazel run //examples/normalize`.

| Example | What it shows |
|---|---|
| [normalize](examples/normalize/src/main.rt) | NFC and NFKC: `é` written in two ways becomes the same, and `ﬁne` becomes `fine` |
| [clusters](examples/clusters/src/main.rt) | Splitting a text into what a reader sees as characters, such as a flag or a family emoji |
| [clean](examples/clean/src/main.rt) | The options of `map`: cleaning up a line of text, and making `creme-brulee-no-7` of `Crème Brûlée No 7` with a rule of your own |
| [find_name](examples/find_name/src/main.rt) | Finding a name whatever its case: `STRASSE` finds `Straße` |
| [matching](examples/matching/src/lib.rt) | The function that `find_name` uses, with a contract and [its proof](examples/matching/proofs/Lib.antt) |

This is the heart of the first one:

```rust
/// NFC, or NFKC if it is `compatibly`. `None` if the text isn't UTF-8.
fn normalized(text: &str, compatibly: bool) -> Option<Vec<u8>> {
    let codes = utf8::decode_all(text.as_bytes())?;
    utf8::encode_all(&normalization::normalize(&codes, compatibly))
}
```

`matching` shows how to build on the proofs. Its contract is the definition of a caseless match in the Unicode Standard (D145), and its proof is short, because a theorem of `mapping` says that `map` gives just that form:

```rust
pub fn is_same_name(x: Vec<u32>, y: Vec<u32>) -> bool
    ensures { result ≡ true ↔ specs.IsCaselessMatch x y }
```

### In your own project

Name both this repository and Rattle in your `MODULE.bazel`, with the paths of your clones:

```python
bazel_dep(name = "utf8proc")
local_path_override(module_name = "utf8proc", path = "../utf8proc.rt")

bazel_dep(name = "rattle")
local_path_override(module_name = "rattle", path = "../rattle/rattle")
```

Then list the crates that you need in the `deps` of your target, such as `"@utf8proc//normalization"`, and call their functions by the crate's name, as in `normalization::normalize`.

## License

This library is under the MIT license, in [LICENSE](LICENSE). It is a translation of utf8proc, which is under the MIT license too: its notices are in [third_party/utf8proc-LICENSE.md](third_party/utf8proc-LICENSE.md). The Unicode data files, and the copies of their lines in `unicode/specs/Files/`, are under the Unicode license, in [data/UNICODE-LICENSE.txt](data/UNICODE-LICENSE.txt). Keep all three notices in copies.

## Building

This needs a clone of Rattle, with its compiler built, and Bazel. `MODULE.bazel` says where the clone is. Then `bazel build //...` checks every proof, and `./dev.sh //unicode` checks one crate quickly and prints open goals. The first build takes some minutes longer, since it proves Rattle's own library too.
