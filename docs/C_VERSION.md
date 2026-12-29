# The C version

This is a first version, with five of the eight crates: `unicode`, `utf8`, `decomposition`, `composition` and `normalization`. `tools/to_c.py` makes the files in `c/` from the Rattle code, as C99 without anything else than the standard library. (The [C interface](C_API.md) is something else: that is for C programs too, but it is written in Rust.)

    tools/to_c.py                                # writes c/
    cc -O2 -c c/utf8proc_rt.c                    # the whole library
    tests/c_version/run.sh OUT                   # compares it with the Rust version

```c
#include "utf8proc_rt.h"

list_u32 out = {0};
if (!normalization_normalize((slice_u32){codes, length}, false, &out)) { /* no memory */ }
/* out.data, out.length */
list_u32_free(&out);
```

## What it looks like

The C code has the functions, names and comments of the Rattle code, statement by statement. The function `f` in the crate `c` is `c_f`. A list that a function owns is a `list_u32`, and a borrowed one is a `slice_u32`, or a `mut_u32` if it can change. `c/lists.h` with these types is written by hand.

## What the proofs say of it

They are about the Rattle code. If the script translates each expression right, they hold in C too: no index is wrong, nothing overflows, every loop ends, and the results are those of the Unicode Standard. Nothing checks the arguments, so they have to fit the contracts.

You have to trust the script (1,900 lines), `lists.h` and the C compiler. The script stops at everything that it doesn't know. Its first lines have the rules for the places where C is different: the order of evaluation, small numbers, and lists.

Memory is the one thing that the proofs don't cover, since they assume that there is enough. In C, each function that needs memory returns `false` if there isn't, and frees what it owns.

## Speed

Time divided by that of utf8proc, from UTF-8 to UTF-8, on the same computer as in [SPEED.md](SPEED.md):

| Text | NFC, gcc | NFC, clang | NFC, Rust | NFD, gcc | NFD, clang | NFD, Rust |
|---|---|---|---|---|---|---|
| Latin | 0.55 | 0.50 | 0.53 | 0.55 | 0.57 | 0.50 |
| Greek and Cyrillic | 0.65 | 0.58 | 0.64 | 0.59 | 0.59 | 0.56 |
| CJK | 0.57 | 0.52 | 0.52 | 0.48 | 0.50 | 0.44 |
| Hangul | 0.70 | 0.66 | 0.73 | 0.71 | 0.77 | 0.71 |
| Hindi | 0.72 | 0.66 | 0.71 | 0.61 | 0.62 | 0.57 |
| Emoji | 0.75 | 0.66 | 0.68 | 0.58 | 0.57 | 0.49 |
| Random code points | 0.61 | 0.62 | 0.56 | 0.54 | 0.54 | 0.43 |

## How it was tested

- **The same as Rust:** `trace.c` and `trace.rs` call every public function, with all code points, all pairs of bytes, and 60,000 random texts. Both print the same, with gcc and clang, in 32 bits, with the sanitizers for addresses, undefined behaviour and overflow, and with a check of every index (`to_c.py --checked`).
- **The script itself:** `constructs/src/lib.rt` has everything that the script can translate, in places where a mistake changes the result. It runs in Rust and in C.
- **No memory:** `no_memory.c` lets each request for memory fail in turn. Every function says so, and frees everything once.
- **Planted bugs:** 26 in the script and in `lists.h`. The tests or the script notice 23. The other three change no result.
