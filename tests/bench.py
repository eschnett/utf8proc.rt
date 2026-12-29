#!/usr/bin/env python3
"""Measures how fast a library is, or compares two.

    bench.py BENCH [BENCH2] [--repeats N] [--megabytes X] [--keep FOLDER]

BENCH is the program that c_driver/build.sh makes, or rattle_bench for our
library.  Another library can link its own version of the functions in
c_driver/bench.h with c_driver/bench.c.  A program may leave out functions that
its library doesn't have.  They are shown as "-".
Everything is measured in two whole runs, to know the noise.  The table shows
the better time of the two, in nanoseconds per byte of UTF-8, and for `lookup`
per code point.
"""

import argparse
import os
import random
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from reference import utf8
from reference.normalization import Normalizer
from reference.ucd import CODE_POINTS, Ucd

FUNCTIONS = "decode nfc nfc_short nfd nfkc_casefold graphemes lookup".split()
SEED = 20261228


def words(rng, size, letters, weights=None, longest=9):
    """Words from an alphabet, with spaces and a few full stops, as code points for `size` bytes."""
    letters = [ord(c) if isinstance(c, str) else c for c in letters]
    result, length = [], 0
    while length < size:
        word = rng.choices(letters, weights, k=rng.randint(1, longest)) + ([0x2E, 0x20] if rng.random() < 0.1 else [0x20])
        result += word
        length += sum(1 if c < 0x80 else 2 if c < 0x800 else 3 if c < 0x10000 else 4 for c in word)
    return result


def hindi(rng, size):
    """Syllables: consonants joined by a virama, then maybe a vowel sign and an anusvara."""
    consonants = list(range(0x915, 0x93A))
    result = []
    while 2.8 * len(result) < size:
        for _ in range(rng.randint(1, 4)):
            result.append(rng.choice(consonants))
            while rng.random() < 0.15:
                result += [0x94D, rng.choice(consonants)]
            if rng.random() < 0.5:
                result.append(rng.choice([0x93E, 0x93F, 0x940, 0x941, 0x942, 0x947, 0x948, 0x94B]))
            if rng.random() < 0.08:
                result.append(0x902)
        result.append(0x20)
    return result


def emoji(rng, size):
    faces = list(range(0x1F600, 0x1F645))
    people = [0x1F468, 0x1F469, 0x1F467, 0x1F466]
    result = []
    while 3.9 * len(result) < size:
        kind = rng.random()
        if kind < 0.5:
            result.append(rng.choice(faces))
        elif kind < 0.65:
            result += [rng.choice([0x1F44B, 0x1F44D, 0x1F64F]), rng.randint(0x1F3FB, 0x1F3FF)]
        elif kind < 0.8:
            family = rng.choices(people, k=rng.randint(2, 4))
            result += [x for p in family for x in (p, 0x200D)][:-1]
        elif kind < 0.9:
            result += [rng.randint(0x1F1E6, 0x1F1FF), rng.randint(0x1F1E6, 0x1F1FF)]
        else:
            result += [0x2764, 0xFE0F]
    return result


def random_points(rng, size):
    result = []
    while 3.95 * len(result) < size:
        c = rng.randrange(CODE_POINTS)
        if utf8.is_scalar_value(c):
            result.append(c)
    return result


def make_texts(size):
    """The texts by name.  The seed is fixed, so they are always the same."""
    normalizer = Normalizer(Ucd())

    def rng(name):
        return random.Random(f"{SEED}/{name}")

    plain = "abcdefghijklmnopqrstuvwxyz"
    latin = plain + "ETAOIN" + "àáâäãåçèéêëìíîïñòóôöõøùúûüýÿœæßšžčřěůąęłńśźżőű"
    latin_weights = [10] * 26 + [2] * 6 + [1.2] * (len(latin) - 32)
    greek = [c for c in range(0x3B1, 0x3CF)] + [0x391, 0x3A3, 0x3AC, 0x3AD, 0x3AE, 0x3AF]
    cyrillic = list(range(0x430, 0x450)) + [0x410, 0x41F, 0x421, 0x451, 0x439]
    tests = {
        "ascii": lambda r, n: words(r, n, plain + "ETAOIN0123456789"),
        "latin": lambda r, n: words(r, n, latin, latin_weights),
        "greek+cyrillic": lambda r, n: [c for _ in range(200)
                                        for c in words(r, n / 200, r.choice([greek, cyrillic]))],
        "cjk": lambda r, n: words(r, n, list(range(0x4E00, 0x9FFF)) + [0x3001, 0x3002] * 500, longest=40),
        "hangul": lambda r, n: words(r, n, range(0xAC00, 0xD7A4), longest=5),
        "hindi": hindi,
        "emoji": emoji,
        "random": random_points,
    }
    result = {name: function(rng(name), size) for name, function in tests.items()}
    # One text from several scripts, in both forms.
    r = rng("mixed")
    mixed = []
    for _ in range(60):
        name = r.choice(["latin", "latin", "greek+cyrillic", "cjk", "hangul", "hindi"])
        mixed += tests[name](r, size / 60)
    result["mixed-nfc"] = normalizer.nfc(mixed)
    result["mixed-nfd"] = normalizer.nfd(mixed)
    return {name: utf8.encode(text) for name, text in result.items()}


def row(name, values):
    """A line of a table.  A value is None if there is none."""
    return f"{name:16}" + "".join(f"{'-':>15}" if v is None else f"{v:15.2f}" for v in values)


def measure(program, files, repeats):
    """{(text, function): (time per unit, result)}"""
    result = {}
    for name, path in files.items():
        output = subprocess.run([program, path, str(repeats)], check=True, capture_output=True, text=True).stdout
        for line in output.splitlines():
            function, time, length, count, value = line.split()
            units = int(count if function == "lookup" else length)
            result[name, function] = float(time) / units, value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("programs", nargs="+", metavar="BENCH", help="one or two programs")
    parser.add_argument("--repeats", type=int, default=15, help="runs of each function, of which the best counts")
    parser.add_argument("--megabytes", type=float, default=1)
    parser.add_argument("--keep", metavar="FOLDER", help="write the texts there and keep them")
    args = parser.parse_args()
    if len(args.programs) > 2:
        parser.error("at most two programs")
    programs = [os.path.abspath(p) for p in args.programs]

    with tempfile.TemporaryDirectory() as temporary:
        folder = args.keep or temporary
        os.makedirs(folder, exist_ok=True)
        files = {}
        for name, text in make_texts(int(args.megabytes * 1e6)).items():
            files[name] = os.path.join(folder, name + ".txt")
            with open(files[name], "wb") as f:
                f.write(text)

        # The programs take turns, so that a busy machine affects both.
        runs = [[measure(p, files, args.repeats) for p in programs] for _ in range(2)]

    best = []
    for k, program in enumerate(programs):
        first, second = runs[0][k], runs[1][k]
        best.append({key: min(first[key][0], second[key][0]) for key in first})
        print(f"{program}: ns per byte, lookup: ns per code point")
        print(f"{'':16}" + "".join(f"{f:>15}" for f in FUNCTIONS))
        for name in files:
            print(row(name, [best[k].get((name, f)) for f in FUNCTIONS]))
        spread = {key: abs(first[key][0] - second[key][0]) / best[k][key] for key in first}
        ordered = sorted(spread.values())
        worst = max(spread, key=spread.get)
        print(f"Spread between the two runs: median {100 * ordered[len(ordered) // 2]:.1f} %, "
              f"90 % of the numbers are within {100 * ordered[len(ordered) * 9 // 10]:.1f} %, "
              f"largest {100 * spread[worst]:.1f} % ({worst[1]}, {worst[0]})\n")

    status = 0
    if len(programs) == 2:
        shared = [key for key in runs[0][0] if key in runs[0][1]]
        print("Time of the second divided by the first")
        print(f"{'':16}" + "".join(f"{f:>15}" for f in FUNCTIONS))
        for name in files:
            print(row(name, [best[1][name, f] / best[0][name, f] if (name, f) in shared else None for f in FUNCTIONS]))
        for key in shared:
            values = [runs[0][k][key][1] for k in range(2)]
            if values[0] != values[1]:
                print(f"The results differ: {key[1]} on {key[0]}: {values[0]} and {values[1]}")
                status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
