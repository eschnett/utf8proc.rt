# Where this library differs from utf8proc

Compared with utf8proc at commit f72a402, which is 2.12.0 and four commits. The tests know each of these (`tests/expected_differences.py`), and accept no others.

## The C library doesn't do what the standard or its own documentation says

| utf8proc | This library |
|---|---|
| Unassigned characters that Unicode calls ignorable or pictographic have lost these properties. This changes `IGNORE`, grapheme breaks and `CHARBOUND`. | They have the properties of the files. |
| `CHARBOUND` puts no mark before a Hangul syllable if there is a normalization form too. | Every cluster has its mark. |
| `STRIPCC` removes control characters after the marks were put in order. If a control character was between marks, the result isn't normalized. | Control characters go first, so the result is always ordered. |

Each of these is fixed, or has a fix proposed, in utf8proc after this version.

## Choices for `map`

| utf8proc | This library | Why |
|---|---|---|
| `CHARBOUND` finds the clusters before control characters are removed or replaced, and before the marks are put in order. | It marks the clusters of the text that comes out. | That is what the documentation describes. A reader who splits the result at its clusters gets the same places. |
| With `REJECTNA`, the first of two errors in the text counts. | A text that isn't UTF-8 always gives that error. | Whether a text is well-formed doesn't depend on the options. |
| `STRIPMARK` without a form is an error. | It is allowed, and removes the marks that are characters of their own. | It has a clear meaning. |
| `COMPOSE` with `DECOMPOSE` is an error. | The form is one value, so this can't be written. | |
| `NULLTERM` | There is no such option. | A slice has a length. |
| `STABLE` has no effect in this version. | There is no such option. | |
| A function of the caller changes each character first (`utf8proc_map_custom`). | The caller changes the characters between `utf8::decode_all` and `mapping::finish`. | It needs no function pointer, and the contract of `finish` says what happens to any list of characters. |
| `utf8proc_decompose` gives the characters before control characters are replaced and before the composition. | `mapping::map_codes` gives those after all steps. | |
| Texts can't be compared without regard to case in one call as the standard defines it (D145). `<03B1 0345 0301>` and `<03B1 0301 0345>` are canonically equivalent, but `CASEFOLD` makes them different. | With `decompose_first`, equivalent texts always have the same result, also with `fold` and a form. That is proved. | U+0345, the Greek iota below a letter, is a mark that folds to a letter, so the marks have to be in order before. |

## Other choices

| utf8proc | This library |
|---|---|
| It encodes surrogates in three bytes. | It refuses them. |
| Grapheme breaks without a state leave out GB9c. | They follow all rules for a text of these two characters. |

## Choices of utf8proc that are kept

- By default, case folding with a normalization form doesn't decompose the text first. NFKC_Casefold is defined like that. The standard's canonical caseless match (D145) and its match for identifiers (D147) do decompose it first, and `decompose_first` is for that. Its compatibility caseless match (D146) also puts the marks in order between two rounds of folding. The results differ if a mark follows U+037A. D146 takes three calls: `decompose_first` and `fold` with `Form::Decomposed`, then `compatibly` with the same form, then `compatibly` and `fold` with it. That is proved too.
- The upper and title case of ß is ẞ, in `casing::to_upper` and `to_title`. `unicode::uppercase` and `titlecase` have Unicode's simple mapping, which is ß itself.
- Unassigned characters have the width 1 and no bidi class.
- With `strip_controls`, a tab becomes a space, and a vertical tab is a line break. utf8proc's header says that a tab is treated as a line break, and that a vertical tab is removed.
- The characters that `lump` replaces, and the order in which the options apply: `ignore`, `strip_unassigned`, `lump` and `strip_marks`, then case folding, then the decomposition, and these again for what comes out.
