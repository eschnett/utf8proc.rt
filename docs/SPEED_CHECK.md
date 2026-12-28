# The early speed check

On 2026-12-28 we timed three loops over 1 MB of text, in Rattle without proofs and in C over utf8proc: decoding each character, looking up two of its properties as well, and finding grapheme breaks as well. The table shows nanoseconds per character, C first. Each is the best of 60 runs. Both gave the same answers.

| Text | Decoding | Lookup | Breaks |
|---|---|---|---|
| ASCII | 2.14 / 0.61 | 4.14 / 2.20 | 11.58 / 7.34 |
| Latin with accents | 5.45 / 4.27 | 7.46 / 5.51 | 15.67 / 10.70 |
| Greek | 3.15 / 2.32 | 5.07 / 3.21 | 14.20 / 8.58 |
| CJK | 8.44 / 4.96 | 10.58 / 5.88 | 19.63 / 11.44 |
| Hangul | 8.46 / 6.37 | 10.55 / 7.23 | 19.87 / 13.28 |
| Hindi | 5.54 / 5.30 | 7.28 / 6.53 | 21.83 / 17.03 |
| Emoji | 9.68 / 7.85 | 11.36 / 8.80 | 25.81 / 20.80 |

C was built with `gcc -O2`, and Rattle with `o3` and `whole_program`. The Rattle code has the new table layout, with one byte per character of a page, and its decoder is inlined, while `utf8proc_iterate` is a call. So this compares the libraries as they would be used, and not the compilers. Such a build doesn't check indices, and neither will a proved one, since the proofs show that they are in bounds. Normalization isn't measured yet.
