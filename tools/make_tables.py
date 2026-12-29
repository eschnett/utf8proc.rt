#!/usr/bin/env python3
"""Makes unicode/src/tables.rt and unicode/proofs/AllRuns.antt from the Unicode files. It isn't trusted: proofs compare the tables with the files' text.

Each code point has a class, a byte. All code points of a class have the same small properties. PAGE has a page for each 256
code points, and WORDS has the classes of the pages, eight in each word, since proofs see at most 10,000 numbers of a static."""
import functools, os
from ucd import COUNT, characters, members, ranges

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BREAKS = {'Regional_Indicator': 'RegionalIndicator', 'L': 'HangulL', 'V': 'HangulV', 'T': 'HangulT', 'LV': 'HangulLV', 'LVT': 'HangulLVT'}
CONJUNCTS = {'Extend': 'Extends'}
TAGS = ['font', 'noBreak', 'initial', 'medial', 'final', 'isolated', 'circle', 'super', 'sub', 'vertical', 'wide', 'narrow', 'small',
        'square', 'fraction', 'compat']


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


@functools.lru_cache(None)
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


@functools.lru_cache(None)
def kinds():
    """The combinations of grapheme class, conjunct class and Extended_Pictographic, in the order of their first class."""
    return list(dict.fromkeys(key[4:6] + (key[7],) for key in classes()[1]))


def runs(found):
    """Code points in a row with the same class. The second number tells what the width depends on besides the category."""
    wides = ranges('EastAsianWidth')
    group = {'N': 0, 'Na': 1, 'H': 1, 'A': 2, 'W': 3, 'F': 3}
    special = {0xad: 1, 0x2028: 2, 0x2029: 2}
    keys = [(found[code], group[wides.get(code, 'N')] + 4 * special.get(code, 0)) for code in range(COUNT)]
    out = [[code, keys[code]] for code in range(COUNT) if code == COUNT - 1 or keys[code] != keys[code + 1]]
    # The last run has all larger numbers of a u32 as well.
    assert keys[-1] == (0, 0)
    out[-1][0] = 2 ** 32 - 1
    return out


def cases():
    """The class of each code point by its simple case mappings and the properties Uppercase and Lowercase, and for each class
    what to add for each mapping modulo 2^32, and the two properties."""
    data, ids, found = characters(), {(0, 0, 0, False, False): 0}, []
    upper_ones, lower_ones = (members('DerivedCoreProperties', name) for name in ('Uppercase', 'Lowercase'))
    for code in range(COUNT):
        fields = data.get(code)
        upper, lower, title = (int(fields[n], 16) if fields and fields[n] else None for n in (12, 13, 14))
        title = title if title is not None else upper
        key = tuple((to - code) % 2 ** 32 if to is not None else 0 for to in (upper, lower, title))
        key += (code in upper_ones, code in lower_ones)
        found.append(ids.setdefault(key, len(ids)))
    return found, list(ids)


def tags():
    """The runs of code points whose compatibility mappings have the same tag: the last code point times 32, plus the number of
    the tag. None is from 0x20000 on."""
    data, limit = characters(), 0x20000
    tag = [0] * COUNT
    for code, fields in data.items():
        if fields[5].startswith('<'):
            tag[code] = 1 + TAGS.index(fields[5][1:].split('>')[0])
    assert not any(tag[limit:])
    return [code * 32 + tag[code] for code in range(limit) if code == limit - 1 or tag[code] != tag[code + 1]]


def split(found):
    """The page of each 256 code points, and the pages' classes."""
    pages = {}
    page = [pages.setdefault(tuple(found[i:i + 256]), len(pages)) for i in range(0, len(found), 256)]
    assert len(pages) <= 256
    return page, bytes(value for one in pages for value in one)


def rows(values):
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
    page, flat = split(found)
    words = [int.from_bytes(flat[i:i + 8], 'little') for i in range(0, len(flat), 8)]
    cased, shifts = cases()
    assert len(shifts) <= 256
    limit = max(i for i in range(COUNT) if cased[i]) // 256 * 256 + 256
    case_page, case_flat = split(cased[:limit])
    flag = lambda values: ['true' if value else 'false' for value in values]
    column = lambda n: [key[n] for key in ids]
    parts = [
        '//! The tables, made by tools/make_tables.py.\n\nuse crate::types::{Bidi, Category, Conjunct, GraphemeBreak, MappingTag};\n',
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
        static('KIND', 'u8', [kinds().index(key[4:6] + (key[7],)) for key in ids], 'The place of the three before in `specs.break_kinds`.'),
        static('WIDTH', 'u8', column(8), 'The width in columns.'),
        static('IS_AMBIGUOUS', 'bool', flag(column(9)), 'Whether the East Asian width is ambiguous.'),
    ]
    parts += [
        static('CASE_PAGE', 'u8', case_page, 'The same for case mappings. Later code points have none.'),
        static('CASE_CLASS', 'u8', case_flat, 'The classes of each page for case mappings.'),
        static('TO_UPPER', 'u32', [shift[0] for shift in shifts], 'What to add for the upper case, modulo 2^32.'),
        static('TO_LOWER', 'u32', [shift[1] for shift in shifts], 'What to add for the lower case, modulo 2^32.'),
        static('TO_TITLE', 'u32', [shift[2] for shift in shifts], 'What to add for the title case, modulo 2^32.'),
        static('IS_UPPERCASE', 'bool', flag([shift[3] for shift in shifts]), 'Uppercase.'),
        static('IS_LOWERCASE', 'bool', flag([shift[4] for shift in shifts]), 'Lowercase.'),
        static('TAG_RUN', 'u32', tags(), 'For each run of code points with the same tag, the last one times 32, plus the place of the tag in `TAG`.'),
        static('TAG', 'MappingTag', [f'MappingTag::{tag[0].upper() + tag[1:]}' for tag in ['noTag'] + TAGS], 'The tags of mappings.'),
    ]
    with open(os.path.join(ROOT, 'unicode/src/tables.rt'), 'w') as out:
        out.write('\n'.join(parts))
    lines = [f'({last}, ({one}, {more})) ∷' for last, (one, more) in runs(found)]
    with open(os.path.join(ROOT, 'unicode/proofs/AllRuns.antt'), 'w') as out:
        out.write('-- The runs of code points with the same class, made by tools/make_tables.py. Proofs check them.\n'
                  'from Rattle.unicode.crate.proofs.Runs use Run\nfrom std.List use List, [], ◌∷◌\n\n'
                  'unfoldable pub runs : List Run\nruns =\n')
        for i in range(0, len(lines), 5):
            out.write('    ' + ' '.join(lines[i:i + 5]) + '\n')
        out.write('    []\n\nunfoldable pub case_runs : List Run\ncase_runs =\n')
        ends = [code for code in range(COUNT) if code == COUNT - 1 or cased[code] != cased[code + 1]]
        lines = [f'({2 ** 32 - 1 if code == COUNT - 1 else code}, ({cased[code]}, 0)) ∷' for code in ends]
        for i in range(0, len(lines), 5):
            out.write('    ' + ' '.join(lines[i:i + 5]) + '\n')
        out.write('    []\n')
    with open(os.path.join(ROOT, 'unicode/specs/Kinds.antt'), 'w') as out:
        out.write('-- The combinations of grapheme class, conjunct class and Extended_Pictographic that occur, made by tools/make_tables.py.\n'
                  'from Rattle.unicode.types use types-Conjunct as Conjunct, types-GraphemeBreak as GraphemeBreak\n'
                  'from std.Bool use Bool, false, true\nfrom std.List use List, [], ◌∷◌\n\n'
                  'abbrev pub break_kinds : List (GraphemeBreak × Conjunct × Bool)\nbreak_kinds =\n')
        for one, conjunct, pictographic in kinds():
            out.write(f'    (GraphemeBreak.{BREAKS.get(one, one)}, Conjunct.{CONJUNCTS.get(conjunct, conjunct)}, '
                      f'{"true" if pictographic else "false"}) ∷\n')
        out.write('    []\n')
    size = len(page) + 8 * len(words) + 11 * len(ids)
    case_size = len(case_page) + len(case_flat) + 14 * len(shifts)
    print(f'{len(ids)} classes, {len(words)} words, {size / 1024:.1f} KiB')
    print(f'case: {len(shifts)} classes, limit {limit:#x}, {len(lines)} runs, {case_size / 1024:.1f} KiB')
    print(f'tags: {len(tags())} runs, {(4 * len(tags()) + 1 + len(TAGS)) / 1024:.1f} KiB')


if __name__ == '__main__':
    main()
