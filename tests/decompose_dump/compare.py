#!/usr/bin/env python3
"""Compares the decompositions of all code points with a plain computation from UnicodeData.txt: compare.py DUMP

This follows the standard's definition by recursion and shares nothing with the program that makes the tables."""
import os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
COUNT = 0x110100
mapping = {}
for line in open(os.path.join(ROOT, 'data/ucd/UnicodeData.txt'), encoding='utf-8'):
    fields = line.split(';')
    *kind, codes = fields[5].rpartition('>')
    if codes:
        mapping[int(fields[0], 16)] = (bool(kind[0]), [int(x, 16) for x in codes.split()])


def full(code, compatibly):
    if 0xac00 <= code < 0xac00 + 11172:
        s = code - 0xac00
        return [0x1100 + s // 588, 0x1161 + s % 588 // 28] + ([0x11a7 + s % 28] if s % 28 else [])
    if code not in mapping or mapping[code][0] and not compatibly:
        return [code]
    return [x for part in mapping[code][1] for x in full(part, compatibly)]


found, ends = {'c': {}, 'k': {}}, {}
for line in subprocess.run([sys.argv[1]], capture_output=True, text=True, check=True).stdout.splitlines():
    name, code, *codes = line.split()
    if code == 'end':
        ends[name] = int(codes[0])
    else:
        found[name][int(code)] = list(map(int, codes))
assert ends == {'c': COUNT, 'k': COUNT}, ends
wrong = 0
for name, compatibly in (('c', False), ('k', True)):
    for code in range(COUNT):
        ours, right = found[name].get(code, [code]), full(code, compatibly)
        if ours != right:
            wrong += 1
            if wrong <= 10:
                print(f'{name} U+{code:04X}: {ours}, not {right}')
    print(f'{name}: {COUNT} numbers, {len(found[name])} that decompose')
print(wrong, 'wrong')
sys.exit(wrong != 0)
