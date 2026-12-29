#!/usr/bin/env python3
"""Makes the table of characters that compose: composition/src/tables.rt and composition/lemmas/AllPairs.antt.

It is a hash table without collisions. A pair's hash gives a bucket, the bucket's number shifts the hash to a slot, and the slot has
both characters and the composite in one word. It isn't trusted, since proofs check that each pair is found and that each entry is
a pair."""
import os
from make_tables import rows
from ucd import characters, lines

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SLOTS, BUCKETS = 1024, 256


def pairs():
    data = characters()
    excluded = {int(fields[0], 16) for fields in lines('CompositionExclusions')}
    starter = lambda code: code not in data or data[code][3] == '0'
    found = []
    for code, fields in sorted(data.items()):
        parts = [int(part, 16) for part in fields[5].split()] if fields[5] and '<' not in fields[5] else []
        if len(parts) == 2 and code not in excluded and starter(code) and starter(parts[0]):
            found.append((code, *parts))
    return found


def place(found, one, other):
    """The shift of each bucket and the slots, or None if some bucket finds no place."""
    buckets = [[] for _ in range(BUCKETS)]
    for entry in found:
        mixed = (entry[1] * one + entry[2] * other) % 2 ** 32
        buckets[mixed >> 24].append((mixed >> 8, entry))
    slots, shifts = [None] * SLOTS, [0] * BUCKETS
    for number in sorted(range(BUCKETS), key=lambda n: -len(buckets[n])):
        for shift in range(SLOTS):
            wanted = [(mixed + shift) % SLOTS for mixed, _ in buckets[number]]
            if len(set(wanted)) == len(wanted) and all(slots[slot] is None for slot in wanted):
                break
        else:
            return None
        shifts[number] = shift
        for slot, (_, entry) in zip(wanted, buckets[number]):
            slots[slot] = entry
    return shifts, slots


def main():
    found = pairs()
    for attempt in range(1, 100000):
        one, other = (attempt * 0x9e3779b1 | 1) % 2 ** 32, (attempt * 0x85ebca77 | 1) % 2 ** 32
        placed = place(found, one, other)
        if placed:
            break
    shifts, slots = placed
    words = [0 if entry is None else entry[1] | entry[2] << 21 | entry[0] << 42 for entry in slots]
    with open(os.path.join(ROOT, 'composition/src/tables.rt'), 'w') as out:
        out.write('//! The characters that compose, made by tools/make_pairs.py.\n\n/// What the hash multiplies the first character by.\n'
                  f'pub(crate) const FIRST: u32 = {one:#x};\n/// What the hash multiplies the second character by.\n'
                  f'pub(crate) const SECOND: u32 = {other:#x};\n\n/// What to add to the slot, for each value of the hash\'s highest byte.\n'
                  f'pub(crate) static SHIFT: [u16; {BUCKETS}] = [\n{rows(map(str, shifts))}\n];\n\n/// The first character in the lowest 21 '
                  'bits, the second in the next 21, and the composite above.\n'
                  f'pub(crate) static SLOT: [u64; {SLOTS}] = [\n{rows(map(hex, words))}\n];\n')
    with open(os.path.join(ROOT, 'composition/lemmas/AllPairs.antt'), 'w') as out:
        out.write('-- The composites with the two characters that they map to, made by tools/make_pairs.py. Proofs check them.\n'
                  'from Prim.Native.Nat use ℕ\nfrom std.List use List, [], ◌∷◌\n\nunfoldable pub pairs : List (ℕ × ℕ × ℕ)\npairs =\n')
        for i in range(0, len(found), 5):
            out.write('    ' + ' '.join(f'({p}, {l}, {c}) ∷' for p, l, c in found[i:i + 5]) + '\n')
        out.write('    []\n\n-- The first characters, in ascending order\nunfoldable pub firsts : List ℕ\nfirsts =\n')
        firsts = sorted({l for _, l, _ in found})
        for i in range(0, len(firsts), 16):
            out.write('    ' + ' '.join(f'{l} ∷' for l in firsts[i:i + 16]) + '\n')
        out.write('    []\n\n-- The second characters, each with its combining class\nunfoldable pub seconds : List (ℕ × ℕ)\nseconds =\n')
        data = characters()
        seconds = [(c, int(data[c][3])) for c in sorted({c for _, _, c in found})]
        for i in range(0, len(seconds), 9):
            out.write('    ' + ' '.join(f'({c}, {k}) ∷' for c, k in seconds[i:i + 9]) + '\n')
        out.write('    []\n')
    print(f'{len(found)} pairs, attempt {attempt}, {2 * BUCKETS + 8 * SLOTS} bytes')


if __name__ == '__main__':
    main()
