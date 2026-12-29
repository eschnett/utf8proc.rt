#!/usr/bin/env python3
"""Makes casing/src/tables.rt from CaseFolding.txt. It isn't trusted: proofs compare the tables with the file's text.

Each code point has a class, a byte, through a page for each 64 code points. The first classes add a number to it, and class 0
adds nothing. Each of the others has a sequence of two or three code points, with 21 bits for each and the first one lowest."""
import functools, os
from make_tables import static
from ucd import lines

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = 64


@functools.lru_cache(None)
def foldings():
    return {int(fields[0], 16): tuple(int(x, 16) for x in fields[2].split()) for fields in lines('CaseFolding') if fields[1] in ('C', 'F')}


def main():
    single = {code: to[0] - code for code, to in foldings().items() if len(to) == 1}
    several = {code: to for code, to in foldings().items() if len(to) > 1}
    shifts, sequences = list(dict.fromkeys([0, *single.values()])), list(dict.fromkeys(several.values()))
    assert len(shifts) + len(sequences) <= 256
    limit = max(foldings()) // PAGE * PAGE + PAGE
    classes = [0] * limit
    for code, shift in single.items():
        classes[code] = shifts.index(shift)
    for code, to in several.items():
        assert len(to) <= 3 and 0 not in to
        classes[code] = len(shifts) + sequences.index(to)
    pages = {}
    page = [pages.setdefault(tuple(classes[i:i + PAGE]), len(pages)) for i in range(0, limit, PAGE)]
    flat = [value for one in pages for value in one]
    parts = [
        '//! The tables, made by tools/make_folding.py.\n',
        static('PAGE', 'u8', page, 'The page of each 64 code points. Later code points stay.'),
        static('CLASS', 'u8', flat, 'The classes of each page.'),
        static('SHIFT', 'u32', [shift % 2 ** 32 for shift in shifts], 'What the first classes add to a code point, modulo 2^32.'),
        static('SEQUENCE', 'u64', [hex(sum(code << 21 * i for i, code in enumerate(to))) for to in sequences],
               'What the other classes make of it: two or three code points of 21 bits, the first one lowest.'),
    ]
    with open(os.path.join(ROOT, 'casing/src/tables.rt'), 'w') as out:
        out.write('\n'.join(parts))
    size = len(page) + len(flat) + 4 * len(shifts) + 8 * len(sequences)
    print(f'{len(foldings())} characters, limit {limit:#x}, {len(page)} pages, {len(pages)} different, {len(shifts)} shifts, '
          f'{len(sequences)} sequences, {size} bytes, {size / 1024:.1f} KiB')


if __name__ == '__main__':
    main()
