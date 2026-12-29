# Speed compared with utf8proc

Measured on 2026-12-28 on a shared server with an Intel Xeon Silver 4214R, with `tests/bench.py` and the programs in `tests/utf8_speed/` and `tests/lookup_speed/`. C is utf8proc f72a402 with `gcc -O2`. Ours is built with `o3` and `whole_program`. Each number is the best of many runs.

## Time of ours divided by that of C

Texts of half a megabyte. `NFC, short` cuts them into pieces of about 16 bytes. That column is from 2026-12-29, when lists got enough room for short texts in advance. The others didn't change beyond the noise. All but `breaks` start from UTF-8, and the normalization forms go through `map`.

| Text | Decoding | NFC | NFC, short | NFD | NFKC_Casefold | Breaks |
|---|---|---|---|---|---|---|
| ASCII | 0.49 | < 0.01 | 0.03 | < 0.01 | < 0.01 | 0.24 |
| Latin | 0.62 | 0.40 | 0.43 | 0.37 | 0.66 | 0.24 |
| Greek and Cyrillic | 0.75 | 0.51 | 0.51 | 0.43 | 0.74 | 0.24 |
| CJK | 0.46 | 0.41 | 0.50 | 0.33 | 0.66 | 0.26 |
| Hangul | 0.57 | 0.56 | 0.53 | 0.49 | 1.01 | 0.18 |
| Hindi | 0.70 | 0.57 | 0.60 | 0.48 | 0.89 | 0.18 |
| Emoji | 0.87 | 0.51 | 0.68 | 0.45 | 0.85 | 0.18 |
| Random code points | 0.54 | 0.41 | 0.56 | 0.31 | 0.87 | 0.25 |

Two whole runs differ by 1.5% in the median, and by up to 11%.

A later change on 2026-12-29 made the Rust and C versions faster, but the normalization columns of this table 2 to 7% slower on average. The table doesn't have that yet.

## Encoding, ns for each character

| Text | C | Ours |
|---|---|---|
| ASCII | 1.72 | 0.86 |
| Latin | 4.56 | 4.34 |
| Greek | 2.00 | 1.43 |
| CJK, Hangul | 2.90 | 2.58 |
| Hindi | 3.99 | 3.22 |
| Emoji | 6.11 | 5.47 |

These depend on where the compiler puts the loop. The same instructions 16 bytes further on took 1.53 ns for CJK. The table has the slower of the two.

## Lookups

One property takes about 1.2 ns in both. Two properties of a character take less time than in C, and so does the upper case of most characters. The exception is the upper case of code points drawn at random from all of Unicode: 1.6 ns against 1.4 ns in C. For ASCII it is 0.9 against 4.1 ns, for Latin to Cyrillic 1.0 against 7.4 ns, and for CJK 1.0 against 1.2 ns.

## Why ours is faster

- Its tables are smaller. Characters with the same properties share a class of one byte.
- ASCII text is copied at once, if no option concerns controls, look-alikes or clusters. That is proved to give the same as all the steps.
- `utf8proc_map` goes through a text twice, first to find the length of the result.
- Grapheme breaks take one lookup in a table of states.
- A build with proofs has no checks for indices or overflow, since the proofs show that they can't fail.

The case folding of Hangul is level with C. Its syllables become up to three characters, which are looked at again to see if something still folds.
