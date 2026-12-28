#!/usr/bin/env python3
"""Makes unicode/src/tables.rt from the Unicode files. It isn't trusted: proofs compare the tables with the files' text.

Each code point has a class, a byte. All code points of a class have the same small properties. PAGE has a page for each 256
code points, and WORDS has the classes of the pages, eight in each word, since proofs see at most 10,000 numbers of a static."""
import os
from ucd import COUNT, characters, members, ranges

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BREAKS = {'Regional_Indicator': 'RegionalIndicator', 'L': 'HangulL', 'V': 'HangulV', 'T': 'HangulT', 'LV': 'HangulLV', 'LVT': 'HangulLVT'}
CONJUNCTS = {'Extend': 'Extends'}


def width(code, category, wide):
    """utf8proc's choices, from the comments in its data_generator.jl."""
    if category == 'Cn' or code == 0xad:
        return 1
    if code in (0x2028, 0x2029) or category == 'Mn':
        return 0
    if wide in ('W', 'F'):
        return 2
    if wide in ('Na', 'H', 'A'):
        return 1
    return 0 if category in ('Mc', 'Me', 'Zl', 'Zp', 'Cc', 'Cf', 'Cs') else 1


def classes():
    data, breaks, wides = characters(), ranges('GraphemeBreakProperty'), ranges('EastAsianWidth')
    ignorable = members('DerivedCoreProperties', 'Default_Ignorable_Code_Point')
    conjuncts = members('DerivedCoreProperties', 'InCB')
    pictographic = members('emoji-data', 'Extended_Pictographic')
    ids, found = {}, []
    # Class 0 is that of an unassigned code point with no other property.
    for code in [0x378, *range(COUNT)]:
        fields = data.get(code)
        category, ccc, bidi, mirrored = (fields[2], int(fields[3]), fields[4], fields[9]) if fields else ('Cn', 0, '', 'N')
        wide = wides.get(code, 'N')
        key = (category, ccc, bidi, mirrored == 'Y', breaks.get(code, 'Other'), conjuncts[code][2] if code in conjuncts else 'NoConjunct',
               code in ignorable, code in pictographic, width(code, category, wide), wide == 'A')
        found.append(ids.setdefault(key, len(ids)))
    return found[1:], list(ids)


def rows(values, size=100):
    out, line = [], '   '
    for value in values:
        if len(line) + len(value) + 2 > 120:
            out.append(line)
            line = '   '
        line += f' {value},'
    return '\n'.join(out + [line])


def static(name, kind, values, comment):
    values = [str(value) for value in values]
    return f'/// {comment}\npub(crate) static {name}: [{kind}; {len(values)}] = [\n{rows(values)}\n];\n'


def main():
    found, ids = classes()
    assert len(ids) <= 256
    pages = {}
    page = [pages.setdefault(tuple(found[i:i + 256]), len(pages)) for i in range(0, COUNT, 256)]
    assert len(pages) <= 256
    flat = bytes(value for one in pages for value in one)
    words = [int.from_bytes(flat[i:i + 8], 'little') for i in range(0, len(flat), 8)]
    flag = lambda values: ['true' if value else 'false' for value in values]
    column = lambda n: [key[n] for key in ids]
    parts = [
        '//! The tables, made by tools/make_tables.py.\n\nuse crate::types::{Bidi, Category, Conjunct, GraphemeBreak};\n',
        static('PAGE', 'u8', page, 'The page of each 256 code points.'),
        static('WORDS', 'u64', [hex(word) for word in words], 'The classes of each page, eight in a word, the lowest byte first.'),
        static('CATEGORY', 'Category', [f'Category::{x}' for x in column(0)], 'The next ones have a value for each class.'),
        static('COMBINING_CLASS', 'u8', column(1), 'The canonical combining class.'),
        static('BIDI', 'Option<Bidi>', [f'Some(Bidi::{x})' if x else 'None' for x in column(2)], 'The bidirectional class.'),
        static('IS_MIRRORED', 'bool', flag(column(3)), 'Bidi_Mirrored.'),
        static('GRAPHEME_BREAK', 'GraphemeBreak', [f'GraphemeBreak::{BREAKS.get(x, x)}' for x in column(4)], 'Grapheme_Cluster_Break.'),
        static('CONJUNCT', 'Conjunct', [f'Conjunct::{CONJUNCTS.get(x, x)}' for x in column(5)], 'Indic_Conjunct_Break.'),
        static('IS_IGNORABLE', 'bool', flag(column(6)), 'Default_Ignorable_Code_Point.'),
        static('IS_PICTOGRAPHIC', 'bool', flag(column(7)), 'Extended_Pictographic.'),
        static('WIDTH', 'u8', column(8), 'The width in columns.'),
        static('IS_AMBIGUOUS', 'bool', flag(column(9)), 'Whether the East Asian width is ambiguous.'),
    ]
    with open(os.path.join(ROOT, 'unicode/src/tables.rt'), 'w') as out:
        out.write('\n'.join(parts))
    size = len(page) + 8 * len(words) + 10 * len(ids)
    print(f'{len(ids)} classes, {len(pages)} pages, {len(words)} words, {size / 1024:.1f} KiB')


if __name__ == '__main__':
    main()
