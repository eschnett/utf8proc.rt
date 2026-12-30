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

For other machines and languages there is the same library **in Rust**, translated from the Rattle files by a script, and **as a C library** with the interface of utf8proc 2.12 and a little more, so that it can take its place. [docs/C_API.md](docs/C_API.md) describes both. A translation **to C** itself has begun, with five of the crates ([docs/C_VERSION.md](docs/C_VERSION.md)).

[docs/API.md](docs/API.md) describes every function, with the names in the C library beside ours. See [PLAN.md](PLAN.md) for how it was made and which theorems connect it with the standard, [docs/DIFFERENCES.md](docs/DIFFERENCES.md) for where it differs from the C library, and [tests/README.md](tests/README.md) for the tests.

## What is proved

For every input, not only for tested ones:

- **Safety:** every function ends, without a panic, an overflow or an access outside of its data.
- **Properties:** each lookup gives what the Unicode files say of that character, or the standard's default. The proofs read the text of the files themselves, so nobody has to trust the programs that make the tables.
- **UTF-8:** decoding accepts exactly the well-formed texts, and encoding and decoding undo each other.
- **Grapheme clusters:** there is a break exactly where the rules of UAX #29 have one, in any text.
- **Normalization:** the results are NFC, NFD, NFKC and NFKD as chapter 3 of the standard defines them. Normalizing twice changes nothing, and canonically equivalent texts have the same result.
- **Case:** folding is the full folding of CaseFolding.txt. With the right options, `map` gives NFKC_Casefold, and the forms that the standard compares for a caseless match.
- **`map`:** each option does what its definition says, for every combination of options, and the result is always well-formed UTF-8 (apart from the 0xFF marks of `boundaries`).

The definitions are in the `specs/` folder of each crate, such as [normalization/specs/Lib.antt](normalization/specs/Lib.antt). They are what a reader has to check. The proofs also rest on Rattle's compiler and proof checker.

Not proved: the speed, that there is enough memory, that the Rust and C versions mean the same as the text that they are made from, and the thin layer of C functions. Where no standard says what is right, such as for the width of a character or for `lump`, the definitions follow utf8proc.

## Versions

This is version 1.0.0. From here on the version numbers promise a stable **C interface**: until 2.0.0, a program that uses the C library keeps working with later versions, without compiling it again. The Rattle, Rust and C-source versions carry the same number without that promise, so their functions may still change. The C library reports another version to programs, that of utf8proc whose interface it has ([docs/C_API.md](docs/C_API.md#which-version-it-is)).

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
