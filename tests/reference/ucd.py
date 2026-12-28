"""Reads the files of the Unicode Character Database in data/ucd.

Every table here is a dictionary that holds only what a file lists.  The
functions of class Ucd add the default values for everything else.
"""

import os
import re

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "ucd")
CODE_POINTS = 0x110000

# utf8proc's numbers for the values of properties (utf8proc.h).
CATEGORY = {name: i for i, name in enumerate(
    "Cn Lu Ll Lt Lm Lo Mn Mc Me Nd Nl No Pc Pd Ps Pe Pi Pf Po Sm Sc Sk So Zs Zl Zp Cc Cf Cs Co".split())}
BIDI = {name: i + 1 for i, name in enumerate(
    "L LRE LRO R AL RLE RLO PDF EN ES ET AN CS NSM BN B S WS ON LRI RLI FSI PDI".split())}
DECOMPOSITION_TYPE = {name: i + 1 for i, name in enumerate(
    "font noBreak initial medial final isolated circle super sub vertical wide narrow small square fraction compat"
    .split())}
BOUNDCLASS = {"Other": 1, "CR": 2, "LF": 3, "Control": 4, "Extend": 5, "L": 6, "V": 7, "T": 8, "LV": 9, "LVT": 10,
              "Regional_Indicator": 11, "SpacingMark": 12, "Prepend": 13, "ZWJ": 14, "Extended_Pictographic": 19}
CONJUNCT = {"None": 0, "Linker": 1, "Consonant": 2, "Extend": 3}

# The defaults of Bidi_Class for unassigned code points.  They are the
# "@missing" lines of extracted/DerivedBidiClass.txt, which isn't in data/ucd.
# A later line overrides an earlier one.
BIDI_MISSING = [
    (0x0000, 0x10FFFF, "L"),
    (0x0590, 0x05FF, "R"), (0x0600, 0x07BF, "AL"), (0x07C0, 0x085F, "R"), (0x0860, 0x08FF, "AL"),
    (0x20A0, 0x20CF, "ET"), (0xFB1D, 0xFB4F, "R"), (0xFB50, 0xFDCF, "AL"), (0xFDF0, 0xFDFF, "AL"),
    (0xFE70, 0xFEFF, "AL"), (0x10800, 0x10CFF, "R"), (0x10D00, 0x10D3F, "AL"), (0x10D40, 0x10EBF, "R"),
    (0x10EC0, 0x10EFF, "AL"), (0x10F00, 0x10F2F, "R"), (0x10F30, 0x10F6F, "AL"), (0x10F70, 0x10FFF, "R"),
    (0x1E800, 0x1EC6F, "R"), (0x1EC70, 0x1ECBF, "AL"), (0x1ECC0, 0x1ECFF, "R"), (0x1ED00, 0x1ED4F, "AL"),
    (0x1ED50, 0x1EDFF, "R"), (0x1EE00, 0x1EEFF, "AL"), (0x1EF00, 0x1EFFF, "R"),
]


def lines(name):
    """The lines of a file without comments and empty lines."""
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            if line:
                yield line


def records(name):
    """The lines of a file that start with a code point or a range, as (first, last, other fields)."""
    for line in lines(name):
        fields = [f.strip() for f in line.split(";")]
        first, _, last = fields[0].partition("..")
        yield int(first, 16), int(last or first, 16), fields[1:]


def code_points(text):
    return tuple(int(x, 16) for x in text.split())


class Character:
    """One line of UnicodeData.txt."""

    def __init__(self, fields):
        self.category = fields[2]
        self.combining_class = int(fields[3])
        self.bidi_class = fields[4]
        tag, mapping = re.fullmatch(r"(?:<(\w+)> *)?(.*)", fields[5]).groups()
        self.decomposition_type = tag           # None for a canonical mapping, or if there is none
        self.decomposition = code_points(mapping) or None
        self.mirrored = fields[9] == "Y"
        self.upper, self.lower, self.title = (int(f, 16) if f else None for f in fields[12:15])


class Ucd:
    def __init__(self):
        self.characters = {}
        first = None
        for line in open(os.path.join(DATA, "UnicodeData.txt"), encoding="utf-8"):
            fields = line.rstrip("\n").split(";")
            code = int(fields[0], 16)
            character = Character(fields)
            if fields[1].endswith(", First>"):
                first = code
            elif fields[1].endswith(", Last>"):
                for c in range(first, code + 1):
                    self.characters[c] = character
            else:
                self.characters[code] = character

        def sets(name, wanted):
            result = {w: set() for w in wanted}
            for lo, hi, fields in records(name):
                key = "; ".join(fields)
                if key in result:
                    result[key].update(range(lo, hi + 1))
            return result

        def values(name):
            result = {}
            for lo, hi, fields in records(name):
                for c in range(lo, hi + 1):
                    result[c] = fields[0]
            return result

        core = sets("DerivedCoreProperties.txt", ["Default_Ignorable_Code_Point", "Uppercase", "Lowercase",
                                                  "InCB; Linker", "InCB; Consonant", "InCB; Extend"])
        self.default_ignorable = core["Default_Ignorable_Code_Point"]
        self.uppercase = core["Uppercase"]
        self.lowercase = core["Lowercase"]
        self.incb = {c: v for v in ("Linker", "Consonant", "Extend") for c in core["InCB; " + v]}
        self.gcb = values("GraphemeBreakProperty.txt")
        self.extended_pictographic = sets("emoji-data.txt", ["Extended_Pictographic"])["Extended_Pictographic"]
        self.east_asian_width = values("EastAsianWidth.txt")
        self.case_folding = {}
        for lo, _, fields in records("CaseFolding.txt"):
            if fields[0] in "CF":
                self.case_folding[lo] = code_points(fields[1])
        self.composition_exclusions = {lo for lo, _, _ in records("CompositionExclusions.txt")}

        # utf8proc keeps Extended_Pictographic in the same field as the
        # grapheme class.  That is possible only if no character has both.
        assert not self.extended_pictographic & self.gcb.keys()

    # The functions below give one property of any integer.  A number that
    # isn't a code point has the properties of an unassigned one (protocol).

    def assigned(self, c):
        return c in self.characters

    def category(self, c):
        # UAX #44, General_Category: unassigned code points have Cn.
        return self.characters[c].category if c in self.characters else "Cn"

    def combining_class(self, c):
        return self.characters[c].combining_class if c in self.characters else 0

    def bidi_class(self, c):
        if c in self.characters:
            return self.characters[c].bidi_class
        # DerivedBidiClass.txt: "The unassigned code points that default to BN have one of the following
        # properties: Default_Ignorable_Code_Point, Noncharacter_Code_Point".
        if c in self.default_ignorable or self.noncharacter(c):
            return "BN"
        result = "L"
        for lo, hi, value in BIDI_MISSING:
            if lo <= c <= hi:
                result = value
        return result

    @staticmethod
    def noncharacter(c):
        # Chapter 23.7: U+FDD0..U+FDEF and the last two code points of each plane.
        return 0 <= c < CODE_POINTS and (0xFDD0 <= c <= 0xFDEF or c & 0xFFFE == 0xFFFE)

    def ignorable(self, c):
        return c in self.default_ignorable

    def grapheme_cluster_break(self, c):
        # "@missing: 0000..10FFFF; Other"
        return self.gcb.get(c, "Other")

    def is_extended_pictographic(self, c):
        return c in self.extended_pictographic

    def indic_conjunct_break(self, c):
        # "@missing: 0000..10FFFF; InCB; None"
        return self.incb.get(c, "None")

    def width_class(self, c):
        # "@missing: 0000..10FFFF; N".  The file lists the unassigned code points that default to W.
        return self.east_asian_width.get(c, "N")
