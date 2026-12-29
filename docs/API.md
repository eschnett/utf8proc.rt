# The API

Eight crates, from whole texts down to single characters. They are the same in Rattle and in [Rust](C_API.md), and [the C interface](C_API.md) has its own header. Most programs need only the first two or three sections.

| To | Use |
|---|---|
| normalize a text, fold its case or clean it up | [`mapping::map`](#mapping) |
| normalize a list of characters | [`normalization::normalize`](#normalization) |
| read or write UTF-8 | [`utf8`](#utf8) |
| split a text into what a reader sees as characters | [`graphemes`](#graphemes) |
| ask for a property of a character | [`unicode`](#unicode) |
| change the case of a character | [`casing`](#casing) |
| decompose one character, or compose two | [`decomposition`, `composition`](#decomposition-and-composition) |

[`examples/`](../examples) has complete programs. The last section lists the functions of [the C library](#coming-from-utf8proc) with ours.

## In general

- A **character** is a `u32`, its code point. The functions that take one accept any number. One above 0x10FFFF has the properties of an unassigned character.
- A **text** is a `&[u8]` in UTF-8, or a list of characters, `&[u32]` or `Vec<u32>`.
- No function panics, as long as its `requires` holds. Only `utf8::first`, `utf8::write`, `utf8::write_code_point`, `graphemes::mark`, and the methods of `unicode::Class` and `Breaker` have one. In a proved crate the compiler makes sure that it holds. For a `Class` from `unicode::class` and a `Breaker` from `Breaker::new` or `Breaker::resume` it always does.
- **Contracts:** each function's `ensures` in `src/lib.rt` says exactly what it does, in terms of the definitions in the crate's `specs/`. This page says the same in words.
- `compatibly` always means the compatibility decomposition (NFKD and NFKC), which loses formatting, instead of the canonical one (NFD and NFC).

## mapping

Does everything to a text in one call.

| Function | What it does |
|---|---|
| `map(text: &[u8], o: Options) -> Result<Vec<u8>, Error>` | Maps a text. |
| `finish(codes: Vec<u32>, o: Options) -> Result<Vec<u8>, Error>` | Maps characters, and writes the result as UTF-8. Use it to change characters by a rule of your own first: `utf8::decode_all`, your change, `finish`. |
| `map_codes(codes: Vec<u32>, o: Options) -> Vec<u32>` | Maps characters to characters. It ignores `reject_unassigned` and `boundaries`. |
| `has_unassigned(codes: &[u32]) -> bool` | Whether `reject_unassigned` would refuse these characters. |

`map` in separate steps, as the functions of utf8proc have them:

| Function | What it does |
|---|---|
| `decompose(codes: Vec<u32>, o: Options) -> Vec<u32>` | The first steps: all but `newlines`, `strip_controls` and the composition. With a form, the marks are in order. |
| `decompose_one(code: u32, o: Options) -> Vec<u32>` | The same as `decompose` for a single character. It is faster if there is a form and none of `fold`, `ignore`, `strip_unassigned`, `lump`, `strip_marks` and `decompose_first`. |
| `stays(code: u32, o: Options) -> bool` | A quick check for a single character: if it is true, `decompose` keeps the character. If not, that may still be so. |
| `renormalize(codes: Vec<u32>, o: Options) -> Vec<u32>` | The other steps. After `decompose` with the same options, this gives what `map_codes` gives. With `boundaries` there may be a `graphemes::MARK` before each cluster. |
| `write_loosely(codes: &[u32], boundaries: bool) -> Vec<u8>` | The bytes of any numbers: also of surrogates, and with `boundaries` 0xFF for a `MARK`. It leaves out other numbers. |

**`options::Options`** has these fields. The constant `Options::PLAIN` has all of them off, so alone it changes nothing. Name the ones you want, and take the others from it: `Options { fold: true, ..Options::PLAIN }`.

| Field | What it does |
|---|---|
| `form: Form` | `Form::Composed` for NFC, `Form::Decomposed` for NFD, or `Form::NoForm` |
| `compatibly: bool` | Makes the form NFKC or NFKD. Without a form it does nothing. |
| `fold: bool` | Folds the case. |
| `decompose_first: bool` | Decomposes the text canonically before anything else. Use it with `fold` to compare texts, see below. |
| `ignore: bool` | Removes characters that are ignorable by default, such as the soft hyphen. |
| `strip_unassigned: bool` | Removes unassigned characters. |
| `reject_unassigned: bool` | Gives `Error::Unassigned` if the text has any. |
| `strip_marks: bool` | Removes marks, such as accents. Those within a letter such as `é` are only removed with a form. |
| `strip_controls: bool` | Removes control characters. A tab becomes a space, and so does a line break, unless `newlines` says otherwise. |
| `lump: bool` | Replaces characters that look like an ASCII one, such as `–` and `’`, by that one. |
| `newlines: Newlines` | What LF, CR LF, CR and NEL become: `Kept`, `ToLineSeparator`, `ToParagraphSeparator` or `ToLineFeed` |
| `boundaries: bool` | Puts a byte 0xFF before each grapheme cluster. The result isn't UTF-8 then. |

The order in which they apply is fixed, and described above `Options` in [options.rt](../mapping/src/options.rt).

**`options::Error`** is `InvalidUtf8`, `Unassigned`, or `NotScalar`. The last one comes only from `finish`, if the mapped characters have a number that UTF-8 can't express, such as a surrogate.

Options for common tasks, with all others from `Options::PLAIN`:

| Task | Options |
|---|---|
| NFC, NFD | `form` |
| NFKC, NFKD | `form`, `compatibly` |
| NFKC_Casefold | `Form::Composed`, `compatibly`, `fold`, `ignore` |
| Comparing texts without regard to case (D145) | `Form::Decomposed`, `fold`, `decompose_first`, for both texts |
| Comparing identifiers (D147) | those of NFKC_Casefold, and `decompose_first`, for both texts |

```rust
let nfc = Options { form: Form::Composed, ..Options::PLAIN };
assert!(mapping::map("e\u{301}".as_bytes(), nfc) == Ok("é".as_bytes().to_vec()));

let loose = Options { fold: true, strip_marks: true, ..nfc };
assert!(mapping::map("Crème Brûlée".as_bytes(), loose) == Ok(b"creme brulee".to_vec()));
assert!(mapping::map(b"\xff", Options::PLAIN) == Err(Error::InvalidUtf8));
```

## normalization

| Function | What it does |
|---|---|
| `normalize(codes: &[u32], compatibly: bool) -> Vec<u32>` | NFC, or NFKC |
| `decompose(codes: &[u32], compatibly: bool) -> Vec<u32>` | NFD, or NFKD |
| `order(codes: &mut [u32])` | Puts marks into the canonical order. This is one step of the forms. |
| `compose(codes: &mut Vec<u32>)` | Composes characters. It gives NFC or NFKC only if the text is decomposed and in order. |

```rust
assert!(normalization::normalize(&[0x65, 0x301], false) == vec![0xe9]);
assert!(normalization::decompose(&[0xe9], false) == vec![0x65, 0x301]);
assert!(normalization::normalize(&[0xfb01], true) == vec![0x66, 0x69]);
```

## utf8

| Function | What it does |
|---|---|
| `decode_all(text: &[u8]) -> Option<Vec<u32>>` | The characters of a text, or `None` if it isn't well-formed |
| `encode_all(codes: &[u32]) -> Option<Vec<u8>>` | The text of some characters, or `None` if one of them is no scalar value |
| `first(text: &[u8], at: usize) -> Option<(u32, usize)>` | The character that starts at `at`, and its length in bytes. `None` if no well-formed one starts there. Requires `at < text.len()`. |
| `push(out: &mut Vec<u8>, code: u32) -> bool` | Appends a character. For a number that is no scalar value it does nothing, and gives `false`. |
| `write(out: &mut [u8], at: usize, code: u32) -> usize` | Writes a character at `at`, and gives its length, or 0 if it is no scalar value. Requires room for four bytes: `at + 4 <= out.len()`. |
| `size(code: u32) -> usize` | How many bytes a character takes, or 0 if it is no scalar value |
| `push_code_point`, `write_code_point` | Like `push` and `write`, but they write surrogates too, in three bytes, which isn't UTF-8. |

Scalar values are all code points but the surrogates, 0xD800 to 0xDFFF.

```rust
let text = "né".as_bytes();
assert!(utf8::decode_all(text) == Some(vec![0x6e, 0xe9]));
assert!(utf8::first(text, 1) == Some((0xe9, 2)));
assert!(utf8::first(text, 2) == None);
assert!(utf8::encode_all(&[0xd800]) == None);
assert!(utf8::size(0x1f600) == 4);
```

## graphemes

| Function | What it does |
|---|---|
| `Breaker::new() -> Breaker` | Starts before the first character of a text. |
| `Breaker::next(&mut self, code: u32) -> bool` | Reads the next character, and tells whether a cluster begins before it. |
| `Breaker::number(self) -> u32`, `Breaker::resume(number: u32) -> Breaker` | What it has read as a number, and a breaker that goes on from there. 0 is the start of a text. |
| `mark(codes: &[u32], breaker: &mut Breaker) -> Vec<u32>` | The characters with a `MARK`, which is 0xFFFFFFFF, before each that begins a cluster. The breaker goes on. |
| `breaks(codes: &[u32]) -> Vec<bool>` | The same for a whole text: one answer for each character. The first is always `true`. |
| `is_break_between(first: u32, second: u32) -> bool` | Whether there is a break between two characters if nothing is before them. In a text use one of the others, since the answer can depend on more than two. |

```rust
// Two flags, of two characters each
assert!(graphemes::breaks(&[0x1f1e8, 0x1f1e6, 0x1f1e9, 0x1f1ea]) == vec![true, false, true, false]);
```

## unicode

Each of these takes a code point.

| Function | Result | Property |
|---|---|---|
| `category` | `types::Category` | General category, such as `Category::Lu`. `Cn` is unassigned. |
| `combining_class` | `u8` | Canonical combining class, 0 for a starter |
| `bidi_class` | `Option<types::Bidi>` | Bidirectional class. `None` if the character is unassigned. |
| `is_mirrored` | `bool` | Bidi_Mirrored, as for brackets |
| `grapheme_break` | `types::GraphemeBreak` | Grapheme_Cluster_Break |
| `conjunct` | `types::Conjunct` | Indic_Conjunct_Break |
| `is_default_ignorable` | `bool` | Default_Ignorable_Code_Point |
| `is_pictographic` | `bool` | Extended_Pictographic |
| `width` | `u8` | Columns in a terminal: 0, 1 or 2. No standard defines this. These are utf8proc's rules. |
| `is_ambiguous` | `bool` | East_Asian_Width is `A`: some terminals use two columns, and `width` gives 1. |
| `uppercase`, `lowercase`, `titlecase` | `u32` | Simple case mapping. The character itself if it has none. For ß see `casing`. |
| `is_uppercase`, `is_lowercase` | `bool` | Uppercase and Lowercase |
| `mapping_tag` | `types::MappingTag` | Kind of its compatibility mapping, such as `MappingTag::Super`. `NoTag` if it has none. |

**`class(code: u32) -> Class`** looks a character up once, to read several properties. `Class` has the first ten of them as methods, without arguments, and `break_kind`, which only `graphemes` needs.

```rust
let class = unicode::class(0x301);
assert!(class.category() == Category::Mn && class.combining_class() == 230 && class.width() == 0);
assert!(unicode::uppercase(0xe9) == 0xc9);
assert!(unicode::mapping_tag(0xb2) == MappingTag::Super);
```

## casing

| Function | What it does |
|---|---|
| `fold(out: &mut Vec<u32>, code: u32)` | Appends the full case folding of a character: one to three characters |
| `is_folded(code: u32) -> bool` | A quick check. If it is `true`, `fold` keeps the character. The contract says nothing about `false`. |
| `to_upper(code: u32) -> u32`, `to_title(code: u32) -> u32` | `unicode::uppercase` and `titlecase`, except that ß becomes ẞ, as in utf8proc |

```rust
let mut folded: Vec<u32> = Vec::new();
casing::fold(&mut folded, 0xdf);
assert!(folded == vec![0x73, 0x73]);
assert!(casing::to_upper(0xdf) == 0x1e9e && unicode::uppercase(0xdf) == 0xdf);
```

## decomposition and composition

| Function | What it does |
|---|---|
| `decomposition::decompose(out: &mut Vec<u32>, code: u32, compatibly: bool)` | Appends the full decomposition of a character. Its marks are in the canonical order. |
| `decomposition::stays(code: u32) -> bool` | A quick check: if it is true, `decompose` keeps the character, with either `compatibly`. If not, that may still be so. |
| `composition::pair(l: u32, c: u32) -> Option<u32>` | The character that two compose to, if there is one. |

```rust
let mut parts: Vec<u32> = Vec::new();
decomposition::decompose(&mut parts, 0xd55c, false);
assert!(parts == vec![0x1112, 0x1161, 0x11ab]);
assert!(composition::pair(0x41, 0x30a) == Some(0xc5));
assert!(composition::pair(0x41, 0x41) == None);
```

## Theorems

For a proved crate that builds on this library. `examples/matching` uses the first of them.

| Theorem | Says that | In |
|---|---|---|
| `gives_canonical_casefold`, `gives_nfkc_casefold`, `gives_identifier_casefold` | `map` gives the forms of D145, toNFKC_Casefold and D147 | `Rattle.mapping.specs.Lemmas.Casefold` |
| `gives_compatibility_casefold` | three calls of `map` give the form of D146 | `Rattle.mapping.specs.Lemmas.Compatibility` |
| `one_mapped`, `equivalent_match` | `map` has one result, and with `decompose_first` equivalent texts have the same | `Rattle.mapping.specs.Lemmas.Match` |
| `one_decomposed`, `one_composed` | a text has only one form of each kind | `Rattle.normalization.specs.Lemmas.Twice` |
| `decomposed_twice`, `composed_twice` | normalizing twice changes nothing | the same |
| `equivalent_have_same_forms` | canonically equivalent texts have the same forms | `Rattle.normalization.specs.Lemmas.Equivalent` |
| `two_steps_make_the_whole` | without `boundaries`, `decompose` and then `renormalize` give what `map_codes` gives | `Rattle.mapping.specs.Lemmas.TwoSteps` |
| `composes_as_d117` | composing by mapping is composing as in D117 | `Rattle.normalization.specs.Lemmas.ByEquivalence` |

## Coming from utf8proc

| utf8proc | Here |
|---|---|
| `utf8proc_iterate` | `utf8::first` |
| `utf8proc_encode_char` | `utf8::push` or `utf8::write`, and for surrogates `push_code_point` or `write_code_point` |
| `utf8proc_codepoint_valid` | `utf8::size(code) != 0` |
| `utf8proc_get_property` | `unicode::class`, and the functions of `unicode` |
| `utf8proc_category`, `utf8proc_charwidth`, `utf8proc_charwidth_ambiguous` | `unicode::category`, `width`, `is_ambiguous` |
| `utf8proc_toupper`, `utf8proc_totitle`, `utf8proc_tolower` | `casing::to_upper`, `casing::to_title`, `unicode::lowercase` |
| `utf8proc_isupper`, `utf8proc_islower` | `unicode::is_uppercase`, `is_lowercase`. They follow Unicode's properties, and C's functions the case mappings. |
| `utf8proc_grapheme_break_stateful` | `graphemes::Breaker` |
| `utf8proc_grapheme_break` | `graphemes::is_break_between` |
| `utf8proc_map` | `mapping::map` |
| `utf8proc_map_custom` | `utf8::decode_all`, your change, `mapping::finish` |
| `utf8proc_decompose` | `mapping::decompose`, and `graphemes::mark` for `CHARBOUND` |
| `utf8proc_normalize_utf32` | `mapping::renormalize` |
| `utf8proc_reencode` | `mapping::renormalize`, and then `write_loosely` |
| `utf8proc_decompose_char` | `mapping::stays` and `mapping::decompose_one`, or `decomposition::decompose` or `casing::fold` |
| `utf8proc_NFC` and the like, `utf8proc_NFKC_Casefold` | `mapping::map` with the options above |

There is nothing for `utf8proc_category_string`, `utf8proc_errmsg`, `utf8proc_version` and `utf8proc_unicode_version`. The Unicode version is 18.0. `utf8proc_free` isn't needed.

[C_API.md](C_API.md) describes the library with exactly these C functions. [DIFFERENCES.md](DIFFERENCES.md) lists where the results differ, and why.
