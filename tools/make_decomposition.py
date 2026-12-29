#!/usr/bin/env python3
"""Makes decomposition/src/tables.rt, decomposition/lemmas/AllEntries.antt and normalization/lemmas/AllClasses.antt from the Unicode files. It isn't trusted: proofs compare them with the files' text.

UNITS has the full decompositions, one code point in the low 21 bits of each unit. The first unit of an entry also has the
length of the canonical decomposition (bits 21 to 23, 0 if it is the character itself) and that of the compatibility one,
which comes after it (bits 24 to 31, 0 if it is the same). Equal entries share a place. PAGE has a page for each 64 code points,
and INDEX has the places of the pages. Proofs see at most 10,000 numbers of a static, so words hold two units or four places."""
import functools, os
from make_tables import static
from ucd import characters

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = 64


@functools.lru_cache(None)
def mappings():
    """What each character maps to, and whether that is a compatibility mapping."""
    found = {}
    for code, fields in characters().items():
        if fields[5]:
            found[code] = ('<' in fields[5], [int(x, 16) for x in fields[5].split('> ')[-1].split()])
    return found


def full(code, compatibly):
    only_compatibly, to = mappings().get(code, (True, None))
    if to is None or only_compatibly and not compatibly:
        return [code]
    return [last for part in to for last in full(part, compatibly)]


def rank(code):
    return 1 + max(map(rank, mappings()[code][1])) if code in mappings() else 0


def entries():
    """For each character with a mapping: the canonical decomposition, or [] if it is the character itself, and the
    compatibility one, or [] if it is the same as the canonical one."""
    for code in sorted(mappings()):
        assert not 0xac00 <= code < 0xd7a4
        canonical, compatible = full(code, False), full(code, True)
        yield code, [] if canonical == [code] else canonical, [] if canonical == compatible else compatible


def main():
    units, places, listed = [0], {}, []  # No entry is at place 0.
    for code, own, more in entries():
        assert own or more
        assert len(own) < 8 and len(more) < 256
        key = (tuple(own), tuple(more))
        if key not in places:
            places[key] = len(units)
            first, *others = own + more
            units += [first + (len(own) << 21) + (len(more) << 24), *others]
        listed.append((code, rank(code), places[key], own, more))
    units += [0] * (len(units) % 2)
    assert len(units) < 2 ** 16
    limit = listed[-1][0] // PAGE * PAGE + PAGE
    place = [0] * limit
    for code, _, at, _, _ in listed:
        place[code] = at
    pages = {}
    page = [pages.setdefault(tuple(place[i:i + PAGE]), len(pages)) for i in range(0, limit, PAGE)]
    assert len(pages) <= 256
    index = [value for one in pages for value in one]
    index_words = [sum(value << 16 * k for k, value in enumerate(index[i:i + 4])) for i in range(0, len(index), 4)]
    unit_words = [units[i] + (units[i + 1] << 32) for i in range(0, len(units), 2)]
    parts = [
        '//! The tables, made by tools/make_decomposition.py.\n',
        static('PAGE', 'u8', page, 'The page of each 64 code points. Later code points have no mapping.'),
        static('INDEX', 'u64', map(hex, index_words), 'The places in `UNITS` of each page, four in a word, the lowest bits first. 0 stands for no mapping.'),
        static('UNITS', 'u64', map(hex, unit_words), 'The decompositions, two units in a word, the lowest bits first.'),
    ]
    with open(os.path.join(ROOT, 'decomposition/src/tables.rt'), 'w') as out:
        out.write('\n'.join(parts))
    codes = lambda some: ''.join(f'{x:#x} ∷ ' for x in some) + '[]'
    with open(os.path.join(ROOT, 'decomposition/lemmas/AllEntries.antt'), 'w') as out:
        out.write('-- The characters with a mapping, made by tools/make_decomposition.py. Proofs check them.\n'
                  '-- The numbers are the code point, how deep its mappings nest, and the place in `UNITS`. Then come the full canonical\n'
                  '-- decomposition, or nothing if it is the character itself, and the compatibility one, or nothing if it is the same.\n'
                  'from Rattle.decomposition.specs.Lemmas.Entries use Entry\nfrom std.List use List, [], ◌∷◌\n\n'
                  'unfoldable pub all_entries : List Entry\nall_entries =\n')
        for code, depth, at, own, more in listed:
            out.write(f'    ({code:#x}, {depth}, {at}, {codes(own)}, {codes(more)}) ∷\n')
        out.write('    []\n')
    # The characters that are next to another one in a decomposition. Those that the file has only as a part of a range
    # are ideographs from U+4E00 to U+9FFF, for which a proof looks at that range.
    known = characters()
    beside = sorted({code for _, _, _, own, more in listed for part in (own, more) if len(part) > 1 for code in part
                     if not known[code][1].startswith('<')})
    with open(os.path.join(ROOT, 'normalization/lemmas/AllClasses.antt'), 'w') as out:
        out.write('-- The combining classes of the characters that are next to another one in a full decomposition, without those that\n'
                  '-- UnicodeData.txt has only as a part of a range. Made by tools/make_decomposition.py. Proofs check them.\n'
                  '-- The numbers are the code point and the class. The rest of an entry isn\'t used.\n'
                  'from Rattle.decomposition.specs.Lemmas.Entries use Entry\nfrom std.List use List, [], ◌∷◌\n\n'
                  'unfoldable pub all_classes : List Entry\nall_classes =\n')
        for i in range(0, len(beside), 5):
            out.write('    ' + ' '.join(f'({code:#x}, {known[code][3]}, 0, [], []) ∷' for code in beside[i:i + 5]) + '\n')
        out.write('    []\n')
    size = len(page) + 8 * len(index_words) + 8 * len(unit_words)
    print(f'{len(listed)} characters, {len(places)} entries, limit {limit:#x}, {len(page)} pages, {len(pages)} different, '
          f'{len(index_words)} index words, {len(units)} units in {len(unit_words)} words, {size / 1024:.1f} KiB')


if __name__ == '__main__':
    main()
