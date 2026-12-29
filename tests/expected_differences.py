"""The places where a library is known to differ from Unicode or from utf8proc's documentation.

There is no tolerance here.  Each entry says exactly what the library does
instead, by overriding functions of the model.  An answer counts as an expected
difference only if it is equal to the answer of the model with some of these
changes, and only if the entry applies to the request at all.

Two kinds:
  BUG     The library is wrong.  The tests accept both the right answer and
          the one with the bug, and count the latter.  With --no-known-bugs they
          accept only the right one.
  CHOICE  The library does this on purpose or by its interface.  The tests
          accept only this answer, and count the cases in which it differs from
          the standard's.

LIBRARIES at the end says which entries each library has.  For a library that
lacks one, an answer with that difference is a failure.

One more choice can't be seen through the protocol: data_generator.jl gives
lower-case letters without an upper case themselves as upper-case mapping (and
the same the other way round).  The mapping of a character without one is itself
anyway.  It matters only inside the C library, for `islower` and `isupper`.
"""

import copy
import itertools
import struct

from reference import graphemes, library as lib, utf8

BUG, CHOICE = "BUG", "CHOICE"


class Difference:
    """`name`, `kind`, `reason`, and
    applies(ucd, op, options, data): could this entry change the answer to this request?
    change_ucd(ucd): change a copy of the properties (optional).
    Changes: a class with the functions of the model that behave differently (optional).
    """
    Changes = None

    @staticmethod
    def change_ucd(ucd):
        pass


def text_of(op, data):
    if op == lib.DECODE or op in lib.ON_TEXTS:
        return utf8.decode(data)[0]
    return struct.unpack("<%di" % (len(data) // 4), data)


def uses_classes(op, options):
    """Does the answer depend on grapheme breaks?"""
    return op in (lib.PROPERTIES, lib.BREAKS, lib.BREAKS_WITHOUT_STATE) or \
        op in lib.ON_TEXTS and bool(options & lib.CHARBOUND)


# ---- Bugs of the C library ---------------------------------------------------

class UnassignedIgnorable(Difference):
    name = "unassigned-ignorable"
    kind = BUG
    reason = ("Unassigned code points with Default_Ignorable_Code_Point lose it, and with it the grapheme class "
              "Control. data_generator.jl stores properties only for the code points in UnicodeData.txt.")

    @staticmethod
    def applies(ucd, op, options, data):
        return (uses_classes(op, options) or op in lib.ON_TEXTS and bool(options & lib.IGNORE)) and \
            any(ucd.ignorable(c) and not ucd.assigned(c) for c in text_of(op, data))

    @staticmethod
    def change_ucd(ucd):
        ucd.default_ignorable = {c for c in ucd.default_ignorable if ucd.assigned(c)}
        ucd.gcb = {c: v for c, v in ucd.gcb.items() if ucd.assigned(c)}


class UnassignedPictographic(Difference):
    name = "unassigned-pictographic"
    kind = BUG
    reason = "Unassigned code points with Extended_Pictographic lose it, for the same cause."

    @staticmethod
    def applies(ucd, op, options, data):
        return uses_classes(op, options) and \
            any(ucd.is_extended_pictographic(c) and not ucd.assigned(c) for c in text_of(op, data))

    @staticmethod
    def change_ucd(ucd):
        ucd.extended_pictographic = {c for c in ucd.extended_pictographic if ucd.assigned(c)}


class HangulMarkers(Difference):
    name = "hangul-markers"
    kind = BUG
    reason = ("With CHARBOUND and COMPOSE or DECOMPOSE there is no marker at a Hangul syllable. "
              "utf8proc_decompose_char returns early for them, so the search for breaks doesn't see them at all.")

    @staticmethod
    def applies(ucd, op, options, data):
        return op in lib.ON_TEXTS and bool(options & lib.CHARBOUND) and \
            bool(options & (lib.COMPOSE | lib.DECOMPOSE)) and any(0xAC00 <= c <= 0xD7A3 for c in text_of(op, data))

    class Changes:
        def expand_text(self, text, options):
            if not (options & lib.CHARBOUND and options & (lib.COMPOSE | lib.DECOMPOSE)):
                return super().expand_text(text, options)
            # The breaks are those of the text without the syllables.
            parts = [(0xAC00 <= c <= 0xD7A3, self.expand(c, options)) for c in text]
            marked = self.mark_clusters([x for is_syllable, part in parts if not is_syllable for x in part])
            result, i = [], 0
            for is_syllable, part in parts:
                if is_syllable:
                    result += part
                else:
                    for _ in part:
                        n = 2 if marked[i] == lib.MARKER else 1
                        result += marked[i:i + n]
                        i += n
            return result


class ControlsBetweenMarks(Difference):
    name = "stripcc-order"
    kind = BUG
    reason = ("STRIPCC removes a control character after the marks were put in canonical order. Marks from both sides "
              "of it can then be out of order, so the result isn't normalized.")

    @staticmethod
    def applies(ucd, op, options, data):
        return op in lib.MAPS and bool(options & lib.STRIPCC) and bool(options & (lib.COMPOSE | lib.DECOMPOSE)) and \
            any(ucd.category(c) == "Cc" for c in text_of(op, data))

    class Changes:
        def reorder_after_removal(self, text, options):
            return text


# ---- Choices -------------------------------------------------------------------

class SharpS(Difference):
    name = "sharp-s"
    kind = CHOICE
    reason = "The upper and title case of U+00DF is U+1E9E. UnicodeData.txt has no simple mapping (issue 130)."

    @staticmethod
    def applies(ucd, op, options, data):
        return op == lib.PROPERTIES and b"\xdf\0\0\0" in data

    class Changes:
        def upper(self, c):
            return 0x1E9E if c == 0xDF else super().upper(c)

        def title(self, c):
            return 0x1E9E if c == 0xDF else super().title(c)


class UnassignedWidth(Difference):
    name = "unassigned-width"
    kind = CHOICE
    reason = ('Unassigned code points have width 1, although East_Asian_Width is W for some. data_generator.jl: "Use a '
              'default width of 1 [...] for unassigned/private-use chars".')

    @staticmethod
    def applies(ucd, op, options, data):
        return op == lib.PROPERTIES and not all(map(ucd.assigned, text_of(op, data)))

    class Changes:
        def width(self, c):
            return super().width(c) if self.ucd.assigned(c) else 1


class UnassignedBidi(Difference):
    name = "unassigned-bidi"
    kind = CHOICE
    reason = ("Unassigned code points have the bidi class 0, which means none. DerivedBidiClass.txt gives them L, R, AL, "
              "ET or BN. utf8proc.h says that they share one special record.")

    @staticmethod
    def applies(ucd, op, options, data):
        return op == lib.PROPERTIES and not all(map(ucd.assigned, text_of(op, data)))

    class Changes:
        def bidi_number(self, c):
            return super().bidi_number(c) if self.ucd.assigned(c) else 0


class EncodeSurrogates(Difference):
    name = "encode-surrogates"
    kind = CHOICE
    reason = ('Surrogates are encoded in three bytes, which isn\'t well-formed. utf8proc.c: "we allow encoding '
              '0xd800-0xdfff here, so as not to change the API". Other numbers that aren\'t code points give nothing.')

    @staticmethod
    def applies(ucd, op, options, data):
        return op == lib.ENCODE and any(0xD800 <= c <= 0xDFFF for c in text_of(op, data))

    class Changes:
        def encode(self, text):
            return b"".join(utf8.encode_one(c) for c in text if 0 <= c <= 0x10FFFF)


class StripTabs(Difference):
    name = "stripcc-tabs"
    kind = CHOICE
    reason = ("STRIPCC: a tab always becomes a space, and U+000B counts as a line break. utf8proc.h says that a tab is "
              "treated as a line break, which matters with NLF2LS or NLF2PS, and that U+000B is removed.")

    @staticmethod
    def applies(ucd, op, options, data):
        return op in lib.MAPS and bool(options & lib.STRIPCC) and (b"\t" in data or b"\x0b" in data)

    class Changes:
        def is_newline(self, c, options):
            return c in (0x0A, 0x0D, 0x85) or bool(options & lib.STRIPCC) and c in (0x0B, 0x0C)

        def replace_other_control(self, c, newline):
            return 0x20 if c == 0x09 else None


class AllRulesForPairs(Difference):
    name = "all-rules-for-pairs"
    kind = CHOICE
    reason = ("Breaks without state follow all rules of UAX #29 for a text of just these two characters. So a linker and a "
              "consonant stay together (GB9c), which utf8proc's function doesn't know. GB11 needs three characters.")

    @staticmethod
    def applies(ucd, op, options, data):
        return op == lib.BREAKS_WITHOUT_STATE

    class Changes:
        def breaks_without_state(self, text):
            return [graphemes.is_break(self.ucd, pair, 1) for pair in zip(text, text[1:])]


class ClustersOfResult(Difference):
    name = "clusters-of-result"
    kind = CHOICE
    reason = ("CHARBOUND marks the clusters of the text that comes out. utf8proc looks for them before the marks are put in "
              "order, line breaks replaced and control characters removed. Taking the steps one by one does the same.")

    @staticmethod
    def applies(ucd, op, options, data):
        return op == lib.MAP and bool(options & lib.CHARBOUND)

    class Changes:
        def map(self, data, options):
            status, result = super().map(data, options & ~lib.CHARBOUND)
            if status or not options & lib.CHARBOUND:
                return status, result
            text = utf8.decode(result)[0]
            return 0, b"".join(b"\xff" if c == lib.MARKER else utf8.encode_one(c) for c in self.mark_clusters(text))


class WellFormedFirst(Difference):
    name = "well-formed-first"
    kind = CHOICE
    reason = ("A text that isn't UTF-8 always gives that error. With REJECTNA utf8proc reports what comes first in the text, "
              "this or an unassigned character.")

    @staticmethod
    def applies(ucd, op, options, data):
        return op in lib.ON_TEXTS and bool(options & lib.REJECTNA)

    class Changes:
        def check(self, data, options):
            status, text = super().check(data, options)
            if status == lib.NOT_ASSIGNED:
                status, text = super().check(data, options & ~lib.REJECTNA)
                return status or lib.NOT_ASSIGNED, None
            return status, text


class StripMarksAlone(Difference):
    name = "strip-marks-alone"
    kind = CHOICE
    reason = "STRIPMARK works without COMPOSE or DECOMPOSE too. utf8proc calls these options invalid."

    @staticmethod
    def applies(ucd, op, options, data):
        return op in lib.ON_TEXTS and bool(options & lib.STRIPMARK) and not options & (lib.COMPOSE | lib.DECOMPOSE)

    class Changes:
        def check(self, data, options):
            return super().check(data, options if options & (lib.COMPOSE | lib.DECOMPOSE) else options & ~lib.STRIPMARK)


# ---- Libraries -------------------------------------------------------------------

class Profile:
    """What the tests expect of one library.

    missing_operations: {op: why}.  Only these may be answered with the status -100, and such cases are skipped.
    missing_fields: {name: (byte, bits)}, parts of the answer to op 1 that the library can't give yet.  They aren't
    compared with the standard.  The driver has to send 0 there, so that no field is forgotten here once it exists.
    """

    def __init__(self, name, differences, missing_operations=(), missing_fields=()):
        self.name = name
        self.differences = differences
        self.bugs = [d for d in differences if d.kind == BUG]
        self.choices = [d for d in differences if d.kind == CHOICE]
        self.missing_operations = dict(missing_operations)
        self.missing_fields = dict(missing_fields)

    def skips(self, op, answer):
        """Did the driver say that it doesn't have this operation, and may it?"""
        return op in self.missing_operations and answer == (lib.UNKNOWN_OP, b"")

    def clear_missing_fields(self, records):
        """Some answers to op 1, with 0 for the missing fields."""
        if not self.missing_fields:
            return records
        result = bytearray(records)
        for byte, bits in self.missing_fields.values():
            for i in range(byte, len(result), 20):
                result[i] &= ~bits
        return bytes(result)


UTF8PROC = Profile("utf8proc", [UnassignedIgnorable, UnassignedPictographic, HangulMarkers, ControlsBetweenMarks,
                                SharpS, UnassignedWidth, UnassignedBidi, EncodeSurrogates, StripTabs])

RATTLE = Profile("rattle", [SharpS, UnassignedWidth, UnassignedBidi, StripTabs, AllRulesForPairs, ClustersOfResult,
                            WellFormedFirst, StripMarksAlone])

# Our library through its C interface, which keeps what utf8proc.h promises
C_API = Profile("c_api", [SharpS, UnassignedWidth, UnassignedBidi, EncodeSurrogates, StripTabs, ClustersOfResult, WellFormedFirst])

LIBRARIES = {p.name: p for p in (UTF8PROC, RATTLE, C_API)}


def changed_library(ucd, normalizer, differences, profile):
    """The model with some of the differences."""
    ucd = copy.copy(ucd)
    for d in differences:
        d.change_ucd(ucd)
    changes = tuple(d.Changes for d in differences if d.Changes)

    class ChangedLibrary(*changes, lib.Library):
        def properties(self, c):
            return profile.clear_missing_fields(super().properties(c))

    return ChangedLibrary(ucd, normalizer)


class Judge:
    """Decides if an answer is right, an expected difference, or neither."""

    def __init__(self, ucd, normalizer, profile, known_bugs=True):
        self.ucd = ucd
        self.normalizer = normalizer
        self.profile = profile
        self.bugs = profile.bugs if known_bugs else []
        self.libraries = {}
        self.baseline = self.library(profile.choices)

    def library(self, differences):
        key = tuple(d.name for d in differences)
        if key not in self.libraries:
            self.libraries[key] = changed_library(self.ucd, self.normalizer, differences, self.profile)
        return self.libraries[key]

    def expected(self, op, options, data):
        """The answer that the library should give."""
        return self.baseline.answer(op, options, data)

    def judge(self, op, options, data, answer, expected=None):
        """The names of the differences that explain the answer, or None if nothing does.

        `expected` is the right answer, if it is known from a test file.
        """
        ours = self.expected(op, options, data)
        names = []
        choices = self.profile.choices
        for d in choices:
            if d.applies(self.ucd, op, options, data) and \
                    self.library([c for c in choices if c is not d]).answer(op, options, data) != ours:
                names.append(d.name)
        if answer == (expected or ours):
            return names
        possible = [d for d in self.bugs if d.applies(self.ucd, op, options, data)]

        def explains(some):
            return self.library(list(some) + choices).answer(op, options, data) == answer

        # First all bugs together, as in the C library.  Those count that make a difference here.
        if possible and explains(possible):
            needed = [d.name for d in possible if not explains([x for x in possible if x is not d])]
            return names + (needed or [d.name for d in possible])
        # A library may have only some of them.
        for n in range(1, len(possible)):
            for some in itertools.combinations(possible, n):
                if explains(some):
                    return names + [d.name for d in some]
        return None
