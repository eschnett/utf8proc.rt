# Unicode data

`ucd/` holds files of the Unicode Character Database 18.0.0, unchanged, from https://www.unicode.org/Public/18.0.0/ucd/ (two come from its folder `auxiliary`, and `emoji-data.txt` from `emoji`). `SHA256SUMS` has their checksums. They are under the Unicode license, in `UNICODE-LICENSE.txt`. So are the copies of their lines in `unicode/specs/Files/`.

`NormalizationTest.txt` and `GraphemeBreakTest.txt` are for tests only. Of `DerivedNormalizationProps.txt` the specs use the lines about NFKC_CF, for a theorem. The library is specified by the other seven.
