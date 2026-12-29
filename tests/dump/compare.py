#!/usr/bin/env python3
"""Compares the properties of all code points with those of the C library: compare.py DUMP LIBUTF8PROC.so

The C library's isupper and islower go by the case mappings, so Uppercase and Lowercase are compared with DerivedCoreProperties.txt.

Each kind of difference that is expected is counted, and any other is an error."""
import collections, ctypes, re, subprocess, sys
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
types = open(os.path.join(ROOT, 'unicode/src/types.rt')).read()
ENUMS = {m[1]: re.findall(r'\w+', m[2]) for m in re.finditer(r'pub enum (\w+) \{(.*?)\}', types, re.S)}


class Property(ctypes.Structure):
    _fields_ = [(n, ctypes.c_int16) for n in ('category', 'ccc', 'bidi', 'decomp_type')] + \
        [(n, ctypes.c_uint16) for n in ('decomp', 'casefold', 'upper', 'lower', 'title')] + \
        [('comb_index', ctypes.c_uint16, 10), ('comb_length', ctypes.c_uint16, 5), ('issecond', ctypes.c_uint16, 1)] + \
        [(n, ctypes.c_uint, w) for n, w in (('mirrored', 1), ('exclusion', 1), ('ignorable', 1), ('control', 1), ('width', 2),
                                            ('ambiguous', 1), ('pad', 1), ('boundclass', 6), ('conjunct', 2))]


lib = ctypes.CDLL(sys.argv[2])
lib.utf8proc_get_property.restype = ctypes.POINTER(Property)
for name in ('toupper', 'tolower', 'totitle', 'charwidth', 'charwidth_ambiguous'):
    getattr(lib, 'utf8proc_' + name).argtypes = [ctypes.c_int32]
# utf8proc's numbers of the classes
BREAK = dict(Other=1, CR=2, LF=3, Control=4, Extend=5, HangulL=6, HangulV=7, HangulT=8, HangulLV=9, HangulLVT=10,
             RegionalIndicator=11, SpacingMark=12, Prepend=13, ZWJ=14)
header = open(os.path.expanduser('~/src/utf8proc/utf8proc.h')).read()
C = {m[1]: int(m[2]) for m in re.finditer(r'UTF8PROC_(\w+)\s*=\s*(\d+)', header)}
CASE = {'Uppercase': set(), 'Lowercase': set()}
for line in open(os.path.join(ROOT, 'data/ucd/DerivedCoreProperties.txt'), encoding='utf-8'):
    codes, _, name = line.split('#')[0].partition(';')
    if name.strip() in CASE:
        first, _, last = codes.strip().partition('..')
        CASE[name.strip()].update(range(int(first, 16), int(last or first, 16) + 1))
rows, start, seen = [], 0, collections.Counter()
for line in subprocess.run([sys.argv[1]], capture_output=True, text=True, check=True).stdout.splitlines():
    last, *row = map(int, line.split())
    names = (ENUMS['Category'][row[0]], row[1], ENUMS['Bidi'][row[2] - 1] if row[2] else None, ENUMS['GraphemeBreak'][row[3]],
             ENUMS['Conjunct'][row[4]], row[5], row[6], *row[7:])
    for code in range(start, last + 1):
        cat, ccc, bidi, brk, conj, flags, width, up, low, title, tag = names
        p = lib.utf8proc_get_property(code)[0]
        ours = dict(category=C['CATEGORY_' + cat.upper()], ccc=ccc, bidi=C['BIDI_CLASS_' + bidi] if bidi else 0, mirrored=flags & 1,
                    ignorable=flags >> 1 & 1, ambiguous=flags >> 2 & 1, width=width, conjunct=dict(NoConjunct=0, Linker=1, Consonant=2, Extends=3)[conj],
                    boundclass=19 if flags & 8 else BREAK[brk], upper=(code + up) % 2**32, lower=(code + low) % 2**32, title=(code + title) % 2**32,
                    decomp_type=C['DECOMP_TYPE_' + ENUMS['MappingTag'][tag].upper()] if tag else 0, uppercase=flags >> 4 & 1, lowercase=flags >> 5 & 1)
        theirs = {k: getattr(p, k) for k in ours if k not in ('upper', 'lower', 'title', 'uppercase', 'lowercase')}
        theirs.update(upper=lib.utf8proc_toupper(code), lower=lib.utf8proc_tolower(code), title=lib.utf8proc_totitle(code),
                      uppercase=code in CASE['Uppercase'], lowercase=code in CASE['Lowercase'])
        for k in ours:
            if ours[k] != theirs[k]:
                if cat == 'Cn' and k in ('ignorable', 'boundclass'):
                    seen[f'{k} of an unassigned one, lost by utf8proc'] += 1
                elif code == 0xdf and k in ('upper', 'title'):
                    seen['the capital sharp s'] += 1
                else:
                    seen[f'UNEXPECTED {k}'] += 1
                    if seen[f'UNEXPECTED {k}'] <= 5:
                        print(f'U+{code:04X} {k}: ours {ours[k]}, not {theirs[k]}')
        if flags & 8 and brk != 'Other':
            seen['UNEXPECTED pictographic with a grapheme class'] += 1
    start = last + 1
print(start, 'code points')
for what, count in seen.items():
    print(count, what)
sys.exit(any(k.startswith('UNEXPECTED') for k in seen) or start != 0x110000)
