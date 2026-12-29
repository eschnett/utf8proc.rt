#!/usr/bin/env python3
"""Makes the tables of grapheme breaks: graphemes/src/tables.rt and graphemes/specs/States.antt.

A state is what the rules need to know of the text before a place: the last character's class, and whether the text ends with a
linker, with an emoji, with an emoji and a joiner, and with an odd number of regional indicators. The table has an entry for each
state and each kind of character: the next state, plus 128 if there is a break. It isn't trusted, since proofs check it."""
import os
from make_tables import BREAKS, CONJUNCTS, kinds, rows

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START = (None, False, False, False, False)

# utf8proc's numbers for the classes (UTF8PROC_BOUNDCLASS_...)
CLASS = {None: 0, 'Other': 1, 'CR': 2, 'LF': 3, 'Control': 4, 'Extend': 5, 'L': 6, 'V': 7, 'T': 8, 'LV': 9, 'LVT': 10, 'Regional_Indicator': 11,
         'SpacingMark': 12, 'Prepend': 13, 'ZWJ': 14}
EMOJI, JOINED_EMOJI = 19, 20


def after(state, kind):
    last, linker, emoji, joined, odd = state
    gcb, conjunct, pictographic = kind
    return (gcb, conjunct == 'Linker' or conjunct == 'Extend' and linker, pictographic or gcb == 'Extend' and emoji,
            gcb == 'ZWJ' and emoji, gcb == 'Regional_Indicator' and not odd)


def is_break(state, kind):
    last, linker, emoji, joined, odd = state
    gcb, conjunct, pictographic = kind
    control = ('Control', 'CR', 'LF')
    if last is None:
        return True
    if last == 'CR' and gcb == 'LF':
        return False
    if last in control or gcb in control:
        return True
    pairs = {'L': ('L', 'V', 'LV', 'LVT'), 'LV': ('V', 'T'), 'V': ('V', 'T'), 'LVT': ('T',), 'T': ('T',)}
    if gcb in pairs.get(last, ()) or gcb in ('Extend', 'ZWJ', 'SpacingMark') or last == 'Prepend':
        return False
    return not (linker and conjunct == 'Consonant' or joined and pictographic or odd and gcb == 'Regional_Indicator')


def number(state):
    """The state as utf8proc writes it: a class, plus 256 after a linker. utf8proc has the same number for some states that behave the
    same from then on. Here one of them has 0x300 more, so that each state has its own."""
    last, linker, emoji, joined, odd = state
    even = last == 'Regional_Indicator' and not odd
    first = EMOJI if emoji else JOINED_EMOJI if joined else 1 if even else CLASS[last]
    return first + (0x100 if linker else 0x300 if even or emoji and last == 'Extend' else 0)


def main():
    kind = kinds()
    states = [START]
    for state in states:
        for one in kind:
            if after(state, one) not in states:
                states.append(after(state, one))
    assert len(states) <= 128 and len(kind) <= 32
    table = []
    for state in states:
        row = [states.index(after(state, one)) + 128 * is_break(state, one) for one in kind]
        table += row + [128] * (32 - len(kind))
    numbers = [number(state) for state in states]
    assert len(set(numbers)) == len(numbers)
    # The state for each number, at (number >> 8) * 32 + (number & 31). The part above 255 is utf8proc's number for a conjunct class. If no
    # state has a number, the class alone counts, and what is no class either counts as the start.
    back = [next((numbers.index(n) for n in (high * 256 + low, low) if n in numbers), 0) for high in range(4) for low in range(32)]
    with open(os.path.join(ROOT, 'graphemes/src/tables.rt'), 'w') as out:
        out.write('//! The state machine, made by tools/make_breaks.py.\n\n/// For each state and each kind of character, the next state, '
                  f'plus 128 if there is a break.\npub(crate) static NEXT: [u8; {len(table)}] = [\n{rows(map(str, table))}\n];\n\n'
                  '/// The number of each state.\n'
                  f'pub(crate) static NUMBER: [u16; {len(numbers)}] = [\n{rows(map(str, numbers))}\n];\n\n'
                  '/// The state for each number, at its high byte times 32 plus its low byte.\n'
                  f'pub(crate) static STATE: [u8; {len(back)}] = [\n{rows(map(str, back))}\n];\n')
    boolean = lambda x: 'true' if x else 'false'
    name = lambda x: f'some GraphemeBreak.{BREAKS.get(x, x)}' if x else 'none'
    with open(os.path.join(ROOT, 'graphemes/specs/States.antt'), 'w') as out:
        out.write('-- The states of the state machine, made by tools/make_breaks.py. Each is what the rules need to know of the text before '
                  'a place.\nfrom Rattle.unicode.types use types-GraphemeBreak as GraphemeBreak\nfrom std.Bool use Bool, false, true\n'
                  'from std.List use List, [], ◌∷◌\nfrom std.Option use Option, none, some\n\n'
                  '-- The last character\'s class, and whether the text ends with a linker, with an emoji, with an emoji and a joiner, and with\n'
                  '-- an odd number of regional indicators\nabbrev pub Facts : Type 0\nFacts = Option GraphemeBreak × Bool × Bool × Bool × Bool\n\n'
                  'abbrev pub states : List Facts\nstates =\n')
        for last, *flags in states:
            out.write(f'    ({name(last)}, {", ".join(map(boolean, flags))}) ∷\n')
        out.write('    []\n')
    print(len(states), 'states', len(kind), 'kinds', len(table), 'bytes')


if __name__ == '__main__':
    main()
