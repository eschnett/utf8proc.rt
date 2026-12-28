#!/usr/bin/env python3
"""Checks the model against Unicode's own test files.  No driver is needed."""

import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from reference import graphemes, library, testfiles, utf8
from reference.normalization import Normalizer
from reference.ucd import CODE_POINTS, Ucd, code_points, records

failures = 0


def report(name, cases, wrong):
    global failures
    failures += len(wrong)
    print(f"{name}: {cases} cases, {len(wrong)} wrong" + (f", first: {wrong[0]}" if wrong else ""))


def check_graphemes(ucd):
    wrong = []
    cases = testfiles.grapheme_break_test()
    for text, expected in cases:
        if [graphemes.is_break(ucd, text, i) for i in range(len(text) + 1)] != expected:
            wrong.append([hex(c) for c in text])
    report("GraphemeBreakTest.txt", len(cases), wrong)


def check_normalization(ucd, n):
    wrong = []
    rows, part1 = testfiles.normalization_test()
    for row in rows:
        c1, c2, c3, c4, c5 = map(list, row)
        # The conditions in the head of NormalizationTest.txt, rule 1.
        good = (all(n.nfc(x) == c2 for x in (c1, c2, c3)) and all(n.nfc(x) == c4 for x in (c4, c5))
                and all(n.nfd(x) == c3 for x in (c1, c2, c3)) and all(n.nfd(x) == c5 for x in (c4, c5))
                and all(n.nfkc(x) == c4 for x in (c1, c2, c3, c4, c5))
                and all(n.nfkd(x) == c5 for x in (c1, c2, c3, c4, c5)))
        if not good:
            wrong.append(row)
    report("NormalizationTest.txt, rule 1", len(rows), wrong)
    # Rule 2: every other assigned code point is its own normal form.  The
    # unassigned ones are too, by the stability policy.
    others = [c for c in range(CODE_POINTS) if c not in part1]
    wrong = [hex(c) for c in others if not n.nfc([c]) == n.nfd([c]) == n.nfkc([c]) == n.nfkd([c]) == [c]]
    report("NormalizationTest.txt, rule 2", len(others), wrong)


def check_derived_properties(ucd, n):
    listed = {"NFD_QC": {}, "NFC_QC": {}, "NFKD_QC": {}, "NFKC_QC": {}, "NFKC_CF": {},
              "Full_Composition_Exclusion": {}, "Changes_When_NFKC_Casefolded": {}}
    for lo, hi, fields in records("DerivedNormalizationProps.txt"):
        if fields[0] in listed:
            for c in range(lo, hi + 1):
                listed[fields[0]][c] = fields[1] if len(fields) > 1 else True

    def compare(name, function, default):
        wrong = [hex(c) for c in range(CODE_POINTS) if function(c) != listed[name].get(c, default)]
        report("DerivedNormalizationProps.txt, " + name, CODE_POINTS, wrong)

    compare("Full_Composition_Exclusion", lambda c: c in n.full_composition_exclusions, False)
    compare("NFD_QC", lambda c: "N" if n.nfd([c]) != [c] else "Y", "Y")
    compare("NFKD_QC", lambda c: "N" if n.nfkd([c]) != [c] else "Y", "Y")
    # UAX #15, section 9: "Maybe" is for characters that can compose with a previous one.  That includes a
    # composite whose decomposition starts with such a character (the end of section 9 explains why).
    seconds = {second for _, second in n.composites}
    seconds |= {c for c in n.canonical if n.nfd([c])[0] in seconds}
    compare("NFC_QC", lambda c: "N" if n.nfc([c]) != [c] else "M" if c in seconds else "Y", "Y")
    compare("NFKC_QC", lambda c: "N" if n.nfkc([c]) != [c] else "M" if c in seconds else "Y", "Y")
    listed["NFKC_CF"] = {c: code_points(text) for c, text in listed["NFKC_CF"].items()}
    wrong = [hex(c) for c in range(CODE_POINTS)
             if n.nfkc_casefold_character(c) != listed["NFKC_CF"].get(c, (c,))]
    report("DerivedNormalizationProps.txt, NFKC_Casefold", CODE_POINTS, wrong)
    compare("Changes_When_NFKC_Casefolded", lambda c: n.to_nfkc_casefold(n.nfd([c])) != [c], False)


def check_other(ucd, n, lib):
    """Two ways to say the same thing have to agree."""
    rng = random.Random(1)
    marks = [c for c in ucd.characters if ucd.combining_class(c)]
    wrong = []
    for _ in range(3000):
        text = [rng.choice(marks) if rng.random() < 0.8 else 0x61 for _ in range(rng.randrange(12))]
        if n.reorder(text) != n.reorder_by_exchange(text):
            wrong.append(text)
    report("reordering by sorting and by exchanges", 3000, wrong)

    options = library.COMPOSE | library.COMPAT | library.CASEFOLD | library.IGNORE
    wrong = [hex(c) for c in range(CODE_POINTS) if utf8.is_scalar_value(c)
             and lib.map(utf8.encode_one(c), options)[1] != utf8.encode(n.to_nfkc_casefold([c]))]
    report("NFKC_Casefold by the options of map and by rule R5", CODE_POINTS - 0x800, wrong)

    # The markers of a normalized text are where the breaks of the result are.
    interesting = sorted(set(ucd.gcb) | set(ucd.incb) | ucd.extended_pictographic | set(n.canonical))
    wrong = []
    for _ in range(20000):
        text = [rng.choice(interesting) for _ in range(rng.randrange(1, 7))]
        for option in (library.COMPOSE, library.DECOMPOSE):
            result = lib.map(utf8.encode(text), option | library.CHARBOUND)[1]
            parts = [utf8.decode(part)[0] for part in result.split(b"\xff")[1:]]
            flat = [c for part in parts for c in part]
            if lib.mark_clusters(flat) != [x for part in parts for x in [library.MARKER] + part]:
                wrong.append(([hex(c) for c in text], library.option_text(option)))
    report("markers and the breaks of the result", 40000, wrong)


def main():
    ucd = Ucd()
    n = Normalizer(ucd)
    check_graphemes(ucd)
    check_normalization(ucd, n)
    check_derived_properties(ucd, n)
    check_other(ucd, n, library.Library(ucd, n))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
