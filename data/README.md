# Unicode data

`ucd/` holds files of the Unicode Character Database 18.0.0, unchanged, from https://www.unicode.org/Public/18.0.0/ucd/ (two come from its folder `auxiliary`, and `emoji-data.txt` from `emoji`). `SHA256SUMS` has their checksums. They are under the Unicode license, in `UNICODE-LICENSE.txt`. So are the copies of their lines in `unicode/specs/Files/`.

`DerivedNormalizationProps.txt`, `NormalizationTest.txt` and `GraphemeBreakTest.txt` are for tests only. The library is specified by the other seven.
