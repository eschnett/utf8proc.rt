# Rust, and the C interface

Rattle compiles only for a few machines. To use the library elsewhere there is a translation to Rust, and on top of that a C library with the interface of utf8proc.

| Folder | What it is |
|---|---|
| `rust/unicode` to `rust/mapping` | The eight crates in Rust, made by [tools/to_rust.py](../tools/to_rust.py). [API.md](API.md) describes them too. |
| `rust/c_api` | The C library, written by hand: [utf8proc.h](../rust/c_api/include/utf8proc.h) and the functions in it |
| `rust/driver` | A program for the tests |

## How the translation works

Rattle is Rust with contracts, so the script only removes the contracts, the `ghost` blocks and three attributes. It adds one line at the top of each file, and copies every other character. `tools/to_rust.py --check` tells whether `rust/` is up to date, and `--from FOLDER --to FOLDER` translates another project.

What the proofs say of the Rattle code carries over if the same text means the same in Rust. That is so by the design of Rattle, but nobody has proved it. You trust the Rust compiler in place of Rattle's. The proofs don't assume a 64-bit machine, so they hold for 32 bits too. The Rust crates have no `unsafe`.

In Rust, name the crates that you need by their paths, such as `mapping = { path = "utf8proc.rt/rust/mapping" }`.

## Building the C library

```bash
cd rust && cargo build --release -p c_api
```

This makes `libutf8proc.so` (or `.dylib`, `.dll`) and `libutf8proc.a` in `rust/target/release`. It needs no other packages. With `--target` it builds for another machine. The header is in `rust/c_api/include`. On Linux the shared library calls itself `libutf8proc.so.3`, as that of utf8proc 2.12 does, so programs that were linked with that one find it under this name. To link the static library, add `-lpthread -ldl -lm`.

## Which version it is

It has all functions of utf8proc 2.12 with the same types and the same struct, so programs need no change, and those that are compiled already work too. It calls itself **2.13.0**, since it adds two things:

- **The option `UTF8PROC_DECOMPOSE_FIRST`** decomposes the text before everything else. With it one call per text compares texts without regard to case as the standard defines it, see `decompose_first` in [API.md](API.md).
- **The error `UTF8PROC_ERROR_INVALIDARG`** (-6) is for arguments that make the C library crash.

The number is our own. If the utf8proc project releases a 2.13, that will be something else.

## What it checks

The proofs end where C begins. `rust/c_api` is a thin layer that isn't proved. It checks its arguments, calls the library and copies the result.

| Argument | What happens |
|---|---|
| A null pointer for a text, a buffer or `dstptr` | `INVALIDARG`. `utf8proc_NFC` and the like return a null pointer, and `utf8proc_encode_char` returns 0. A null text of length 0 is an empty text. |
| A pointer that isn't aligned for its type | `INVALIDARG`. For the state of grapheme breaks, it counts as a null pointer. |
| A negative length or buffer size | `INVALIDARG`. Only `utf8proc_iterate` allows a negative length, as before. |
| A number that is no character | It counts as unassigned, or passes through, as in utf8proc. |
| A state of grapheme breaks that no call has given | It counts as the start of a text. |
| More than the address space holds | `OVERFLOW` |

**What no library can check:** a pointer to the wrong place, a length or buffer size that is too large, a missing zero byte with `NULLTERM`, a function of yours that doesn't return, and memory that another thread changes during the call.

**When memory runs out,** `NOMEM` comes only if there is none for the final result. If there is none for a list in between, the program ends, as Rust programs do.

## What is different from utf8proc 2.12

Everything in [DIFFERENCES.md](DIFFERENCES.md) under "The C library doesn't do what the standard or its own documentation says" is right here. Of the choices, the C interface keeps those that utf8proc.h promises: it encodes surrogates in `utf8proc_encode_char` and `utf8proc_reencode`, refuses `STRIPMARK` without a form, and leaves GB9c out of grapheme breaks without a state. These differences are left:

- **`CHARBOUND` in `utf8proc_map`** marks the clusters of the text that comes out. The two steps `utf8proc_decompose` and `utf8proc_reencode` mark those before control characters are removed or replaced, as utf8proc does. Without `CHARBOUND` the two steps give exactly what `utf8proc_map` gives. That is proved for the functions behind them (`mapping/lemmas/TwoSteps.antt`).
- **The function of `utf8proc_map_custom`** is called once for each character, and not twice. So nothing goes wrong if it gives another result the second time. If it returns a surrogate, that is the error `NOTASSIGNED`.
- **With `REJECTNA`,** a text that isn't UTF-8 always gives `INVALIDUTF8`, even after an unassigned character.
- **`utf8proc_normalize_utf32` and `utf8proc_reencode`** put marks into the canonical order again if there is a form.
- **`utf8proc_property_t`:** `comb_index` and the five fields that end in `seqindex` are places in tables that the C library keeps to itself. Here they only tell whether there is something: 0 if so, and otherwise the same value as in C. All other fields have the same values, apart from the unassigned characters above.
- **The number in the state** of grapheme breaks can be another one. The numbers that utf8proc.h describes are understood too.

## Speed

Time of the C interface divided by that of utf8proc, measured with the same program:

| Text | decode | NFC | NFC, 16 bytes at a time | NFD | NFKC_Casefold | clusters |
|---|---|---|---|---|---|---|
| ASCII | 1.27 | 0.02 | 0.07 | 0.02 | 0.02 | 0.81 |
| Latin | 1.24 | 0.57 | 0.58 | 0.55 | 0.89 | 0.76 |
| Greek and Cyrillic | 1.00 | 0.60 | 0.70 | 0.58 | 0.90 | 0.79 |
| CJK | 0.83 | 0.55 | 0.77 | 0.48 | 0.85 | 0.74 |
| Hangul | 0.89 | 0.78 | 0.82 | 0.82 | 1.27 | 0.63 |
| Hindi | 1.09 | 0.74 | 0.90 | 0.64 | 1.07 | 0.54 |
| Emoji | 1.06 | 0.66 | 1.03 | 0.56 | 1.03 | 0.53 |
| Random code points | 0.78 | 0.53 | 0.91 | 0.42 | 1.12 | 0.76 |

On single characters, the lookup of a property takes as long as in C, `utf8proc_encode_char` about 0.5 ns longer, and `utf8proc_grapheme_break_stateful` 60% of the time. `utf8proc_decompose_char` takes 16 to 21 ns for a character that stays as it is, against 7 to 8 ns in C. For others, such as é or a Hangul syllable, it is slow: 80 to 165 ns against 8 to 29 ns, since it makes lists. Use `utf8proc_decompose` for texts.

The Rust version is slower than Rattle's own program ([SPEED.md](SPEED.md)), since it checks indices again.

## How it was tested

- **Our tests against the model and the C library:** no unexpected difference in 5 to 7 million cases for each of these: the Rust crates and the C interface on x86-64, both again with checks for overflow, and the Rust crates on 32-bit x86, and on 64-bit and 32-bit ARM in an emulator.
- **utf8proc's own test programs** pass with our library, with two exceptions that follow from the differences above. `misc` expects that NFKC_Casefold keeps an unassigned character that is ignorable (utf8proc's issue 383). `custom` expects an error if the caller's function gives another result the second time.
- **Side by side with utf8proc:** all fields and functions for all code points, single characters with 66 combinations of options, buffers of any size, lists of any numbers, and wrong arguments.
- **Miri** found no undefined behaviour in a call of every function, on x86-64, i686 and s390x, whose bytes are in the other order. There the struct has the bytes that a C compiler gives it.
- **Planted bugs:** 21 in the C layer and 9 in the short path for single characters. The tests notice 29 of them, and the compiler refuses one, a table with a place that doesn't exist.

[tests/README.md](../tests/README.md) says how to run them.
