#!/usr/bin/env python3
"""Compares the case foldings of all code points with a plain reading of CaseFolding.txt, and with the C library:
compare.py DUMP [LIBUTF8PROC.so]

This shares nothing with the program that makes the tables."""
import ctypes, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
COUNT = 0x110100
right = {}
for line in open(os.path.join(ROOT, 'data/ucd/CaseFolding.txt'), encoding='utf-8'):
    fields = line.split('; ')
    if len(fields) > 3 and not line.startswith('#') and fields[1] in ('C', 'F'):
        right[int(fields[0], 16)] = [int(x, 16) for x in fields[2].split()]

found, end = {}, 0
for line in subprocess.run([sys.argv[1]], capture_output=True, text=True, check=True).stdout.splitlines():
    code, *codes = line.split()
    if code == 'end':
        end = int(codes[0])
    else:
        found[int(code)] = list(map(int, codes))
assert end == COUNT, end


def compare(name, fold, count):
    wrong = [code for code in range(count) if found.get(code, [code]) != fold(code)]
    for code in wrong[:10]:
        print(f'U+{code:04X}: {found.get(code, [code])}, not {fold(code)}')
    print(f'{name}: {count} numbers, {len(wrong)} different')
    return bool(wrong)


failed = compare('CaseFolding.txt', lambda code: right.get(code, [code]), COUNT)
print(len(found), 'fold,', sum(len(to) > 1 for to in found.values()), 'of them to more than one character')
if len(sys.argv) > 2:
    lib = ctypes.CDLL(sys.argv[2])
    out, last = (ctypes.c_int32 * 16)(), ctypes.c_int()
    CASEFOLD = 1 << 10

    def theirs(code):
        count = lib.utf8proc_decompose_char(ctypes.c_int32(code), out, 16, CASEFOLD, ctypes.byref(last))
        return list(out[:count])

    failed |= compare('the C library', theirs, 0x110000)
sys.exit(failed)
