#!/usr/bin/env python3
"""Tests normalization: compare.py PROGRAM LIBUTF8PROC.so [FILE ...]

It uses Unicode's NormalizationTest.txt, and random texts against the C library. It times both on the files."""
import ctypes, os, random, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
lib = ctypes.CDLL(sys.argv[2])
lib.utf8proc_map.restype = ctypes.c_ssize_t
lib.utf8proc_map.argtypes = [ctypes.c_char_p, ctypes.c_ssize_t, ctypes.POINTER(ctypes.c_void_p), ctypes.c_uint]
lib.utf8proc_free.argtypes = [ctypes.c_void_p]
OPTIONS = {'d': 16, 'c': 8, 'D': 20, 'C': 12}


def ours(text, letter):
    return subprocess.run([sys.argv[1]], input=letter.encode() + b'\n' + text, capture_output=True, check=True).stdout


def theirs(text, letter):
    out = ctypes.c_void_p()
    size = lib.utf8proc_map(text, len(text), ctypes.byref(out), OPTIONS[letter])
    result = ctypes.string_at(out, size)
    lib.utf8proc_free(out)
    return result


rows = []
for line in open(os.path.join(ROOT, 'data/ucd/NormalizationTest.txt'), encoding='utf-8'):
    if line[0] not in '#@':
        rows.append([''.join(chr(int(c, 16)) for c in part.split()) for part in line.split(';')[:5]])
# columns: source, NFC, NFD, NFKC, NFKD
wrong = 0
for letter, wanted in (('c', (1, 1, 1, 3, 3)), ('d', (2, 2, 2, 4, 4)), ('C', (3,) * 5), ('D', (4,) * 5)):
    for source in range(5):
        # A line feed is a starter that nothing composes with. No source has one.
        got = ours('\n'.join(row[source] for row in rows).encode(), letter).decode().split('\n')
        wrong += sum(a != row[wanted[source]] for a, row in zip(got, rows)) + abs(len(got) - len(rows))
print(f'NormalizationTest: {len(rows)} lines, 20 cases each, {wrong} wrong')

seed = random.randrange(10 ** 6)
random.seed(seed)
marks = [c for c in range(0x300, 0x370)] + [0x5B0, 0x5B4, 0x64B, 0x651, 0xF71, 0xF72, 0xF74, 0x3099, 0x94D, 0x1D165, 0x1D16E, 0x345]
pools = [marks, range(0xC0, 0x250), range(0x1E00, 0x2000), list(range(0x1100, 0x1200)) + list(range(0xAC00, 0xAC40)),
         [0x9C7, 0x9BE, 0x9D7, 0xB47, 0xB3E, 0x1025, 0x102E, 0x11131, 0x11127, 0x113C2, 0x16D67, 0x16D63, 0x1611E, 0x1611F, 0x16129],
         range(0xF900, 0xFFFF), range(0x20, 0x7F), range(0x2F800, 0x2FA20)]
texts = [''.join(chr(random.choice(random.choice(pools[:2] if random.random() < .5 else pools))) for _ in range(random.randint(1, 12)))
         for _ in range(200000)]
wrong = 0
for letter in OPTIONS:
    whole = '\n'.join(texts).encode()
    got, want = ours(whole, letter).split(b'\n'), theirs(whole, letter).split(b'\n')
    wrong += sum(a != b for a, b in zip(got, want)) + abs(len(got) - len(want))
print(f'{len(texts)} random texts, 4 forms, {wrong} differ from the C library, seed {seed}')

for path in sys.argv[3:]:
    text = open(path, 'rb').read()
    mine = [int(x) for x in subprocess.run([sys.argv[1]], input=b't\n' + text, capture_output=True, check=True).stdout.split()]
    row = f'{os.path.basename(path):12}'
    for letter, nanoseconds in zip('dcDC', mine):
        least = 1e9
        for _ in range(10):
            start = time.perf_counter()
            theirs(text, letter)
            least = min(least, time.perf_counter() - start)
        row += f'  {letter} {least * 1e9 / len(text):6.2f} / {nanoseconds / len(text):5.2f}'
    print(row + '   ns/byte, C / ours')
