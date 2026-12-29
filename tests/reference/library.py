"""What each request of the protocol should answer (tests/protocol/README.md).

Where the Unicode Standard says what is right, this follows the standard.  For
the rest it follows the documentation of utf8proc: the comments in utf8proc.h,
lump.md, and the comments in data_generator.jl for the width.  Neither fixes
the order in which the options of `map` apply.  Comments below that say
"observed" name the places where I took the order from the library's behaviour.

The deliberate differences between utf8proc and the standard aren't here.  They
are in expected_differences.py, as subclasses that override single functions.
"""

import functools
import struct

from . import graphemes, utf8
from .normalization import Normalizer
from .ucd import BIDI, BOUNDCLASS, CATEGORY, CONJUNCT, DECOMPOSITION_TYPE

NULLTERM, STABLE, COMPAT, COMPOSE, DECOMPOSE, IGNORE, REJECTNA, NLF2LS, NLF2PS, STRIPCC, CASEFOLD, CHARBOUND, \
    LUMP, STRIPMARK, STRIPNA, DECOMPOSE_FIRST = (1 << i for i in range(16))     # The last isn't one of utf8proc's.
OPTION_NAMES = ("NULLTERM STABLE COMPAT COMPOSE DECOMPOSE IGNORE REJECTNA NLF2LS NLF2PS STRIPCC CASEFOLD CHARBOUND "
                "LUMP STRIPMARK STRIPNA DECOMPOSE_FIRST").split()

INVALID_UTF8, NOT_ASSIGNED, INVALID_OPTIONS = -3, -4, -5
UNKNOWN_OP = -100

PROPERTIES, DECODE, ENCODE, BREAKS, BREAKS_WITHOUT_STATE, MAP, DECOMPOSE_OP, MAP_BY_STEPS = OPERATIONS = range(1, 9)
MAPS = MAP, MAP_BY_STEPS
ON_TEXTS = MAP, DECOMPOSE_OP, MAP_BY_STEPS

MARKER = -1     # stands for the byte 0xFF between grapheme clusters

# lump.md, without the general categories Zs, Pd, Pc and the line separators.
LUMP_TABLE = {
    0x2018: "'", 0x2019: "'", 0x02BC: "'", 0x02C8: "'",
    0x2212: "-",
    0x2044: "/", 0x2215: "/",
    0x2236: ":",
    0x2039: "<", 0x2329: "<", 0x3008: "<",
    0x203A: ">", 0x232A: ">", 0x3009: ">",
    0x2216: "\\",
    0x02C4: "^", 0x02C6: "^", 0x2038: "^", 0x2303: "^",
    0x02CD: "_",
    0x02CB: "`",
    0x2223: "|",
    0x223C: "~",
}
LUMP_CATEGORIES = {"Zs": " ", "Pd": "-", "Pc": "_"}


# The tests often send the same text with several options.
decode_cached = functools.lru_cache(maxsize=8)(utf8.decode)


def option_text(options):
    names = [name for i, name in enumerate(OPTION_NAMES) if options >> i & 1]
    if options >> len(OPTION_NAMES):
        names.append(hex(options >> len(OPTION_NAMES) << len(OPTION_NAMES)))
    return "|".join(names) or "0"


class Library:
    def __init__(self, ucd, normalizer=None):
        self.ucd = ucd
        self.normalizer = normalizer or Normalizer(ucd)
        self.expansions = {}

    # ---- Properties ------------------------------------------------------

    def upper(self, c):
        # UAX #44, 4.2.9: "For most string-valued properties, including the definition of foldings and mappings,
        # the default value is the code point of the character itself."
        character = self.ucd.characters.get(c)
        return character.upper if character and character.upper is not None else c

    def lower(self, c):
        character = self.ucd.characters.get(c)
        return character.lower if character and character.lower is not None else c

    def title(self, c):
        # UAX #44: "If this field is null, then the Simple_Titlecase_Mapping is the same as the
        # Simple_Uppercase_Mapping for this character."
        character = self.ucd.characters.get(c)
        return character.title if character and character.title is not None else self.upper(c)

    def is_lower(self, c):
        return c in self.ucd.lowercase

    def is_upper(self, c):
        return c in self.ucd.uppercase

    def width(self, c):
        """No standard defines this.  The rules are those that data_generator.jl describes.

        "Use a default width of 1 for all character categories that are letter/symbol/number-like, as well as for
        unassigned/private-use chars."  The exceptions follow.
        """
        category = self.ucd.category(c)
        # "By definition, should have zero width (on the same line)": the line and paragraph separators.
        # "A few exceptional cases": Mn has width 0 in any case.
        if category in ("Zl", "Zp", "Mn"):
            return 0
        # "Soft hyphen is typically printed as a hyphen (-) in terminals."
        if c == 0x00AD:
            return 1
        # "Widths from UAX #11: East Asian Width": wide and full 2, narrow, half-width and ambiguous 1.
        east_asian = self.ucd.width_class(c)
        if east_asian in ("W", "F"):
            return 2
        if east_asian in ("Na", "H", "A"):
            return 1
        # "Various zero-width categories"
        return 0 if category in ("Mc", "Me", "Cc", "Cf", "Cs") else 1

    def is_ambiguous_width(self, c):
        return self.ucd.width_class(c) == "A"

    def decomposition_type(self, c):
        character = self.ucd.characters.get(c)
        return character.decomposition_type if character else None

    def bidi_number(self, c):
        return BIDI[self.ucd.bidi_class(c)]

    def properties(self, c):
        """The answer of op 1 for one code point."""
        ucd = self.ucd
        kind = self.decomposition_type(c)
        boundclass = "Extended_Pictographic" if ucd.is_extended_pictographic(c) else ucd.grapheme_cluster_break(c)
        flags = ((c in ucd.characters and ucd.characters[c].mirrored)
                 + 2 * ucd.ignorable(c) + 4 * self.is_ambiguous_width(c)
                 + 8 * self.is_lower(c) + 16 * self.is_upper(c))
        return struct.pack("<8B3i", CATEGORY[ucd.category(c)], ucd.combining_class(c), self.bidi_number(c),
                           DECOMPOSITION_TYPE[kind] if kind else 0, self.width(c), BOUNDCLASS[boundclass],
                           CONJUNCT[ucd.indic_conjunct_break(c)], flags, self.upper(c), self.lower(c), self.title(c))

    # ---- The options of map ------------------------------------------------

    def lump(self, c, options):
        if c in LUMP_TABLE:
            return ord(LUMP_TABLE[c])
        category = self.ucd.category(c)
        if category in LUMP_CATEGORIES:
            return ord(LUMP_CATEGORIES[category])
        # utf8proc.h: "If NLF2LF is set, this includes a transformation of paragraph and line separators to
        # ASCII line-feed (LF)."
        if options & NLF2LS and options & NLF2PS and category in ("Zl", "Zp"):
            return 0x0A
        return c

    def expand(self, c, options):
        """The replacement of one character, before reordering and composition.

        The steps are repeated until nothing changes, as the standard does for
        NFKC_Casefold.  That a character which goes through several steps is
        treated in this order is observed.  It matters for few characters, such
        as U+0345, which is a mark, but whose case folding is a letter.
        """
        key = c, options & (COMPAT | COMPOSE | DECOMPOSE | IGNORE | CASEFOLD | LUMP | STRIPMARK | STRIPNA
                            | NLF2LS | NLF2PS)
        result = self.expansions.get(key)
        if result is None:
            if len(self.expansions) > 100000:
                self.expansions.clear()     # only to save memory
            result = self.expansions[key] = tuple(self.expand_uncached(c, options))
        return result

    def expand_uncached(self, c, options):
        ucd = self.ucd
        old, new = None, [c]
        while new != old:
            old = new
            if options & IGNORE:
                new = [x for x in new if not ucd.ignorable(x)]
            if options & STRIPNA:
                new = [x for x in new if ucd.assigned(x)]
            if options & LUMP:
                new = [self.lump(x, options) for x in new]
            if options & STRIPMARK:
                new = [x for x in new if ucd.category(x) not in ("Mn", "Mc", "Me")]
            if options & CASEFOLD:
                new = self.normalizer.to_casefold(new)
            if options & (COMPOSE | DECOMPOSE):
                # COMPAT alone does nothing.  That is observed.
                new = [y for x in new for y in self.normalizer.decompose_character(x, bool(options & COMPAT))]
        return new

    def expand_text(self, text, options):
        """All characters replaced, with markers where grapheme clusters begin.

        utf8proc.h: "Inserts 0xFF bytes at the beginning of each sequence which
        is representing a single grapheme cluster (see UAX#29)."  The clusters
        are those of the text after the replacements.  That is observed.
        """
        new = [x for c in text for x in self.expand(c, options)]
        return self.mark_clusters(new) if options & CHARBOUND else new

    def mark_clusters(self, text):
        result = []
        for i, c in enumerate(text):
            if graphemes.is_break(self.ucd, text, i):
                result.append(MARKER)
            result.append(c)
        return result

    def by_parts(self, function, text):
        """Applies a function between the markers, since characters neither move nor compose across them."""
        result, part = [], []
        for c in text:
            if c == MARKER:
                result += function(part)
                result.append(MARKER)
                part = []
            else:
                part.append(c)
        return result + function(part)

    def is_newline(self, c, options):
        # utf8proc.h: "NLF-sequences (LF, CRLF, CR, NEL)".  For STRIPCC: "HorizontalTab (HT) and FormFeed (FF)
        # are treated as a NLF-sequence in this case."
        return c in (0x0A, 0x0D, 0x85) or bool(options & STRIPCC) and c in (0x09, 0x0C)

    def replace_controls(self, text, options):
        """NLF2LS, NLF2PS and STRIPCC."""
        if not options & (NLF2LS | NLF2PS | STRIPCC):
            return text
        newline = {0: 0x20, NLF2LS: 0x2028, NLF2PS: 0x2029, NLF2LS | NLF2PS: 0x0A}[options & (NLF2LS | NLF2PS)]
        result = []
        i = 0
        while i < len(text):
            c = text[i]
            if self.is_newline(c, options):
                if text[i:i + 2] == [0x0D, 0x0A]:
                    i += 1
                result.append(newline)
            elif options & STRIPCC and c != MARKER and self.ucd.category(c) == "Cc":
                replacement = self.replace_other_control(c, newline)
                if replacement is not None:
                    result.append(replacement)
                elif result and result[-1] == MARKER:
                    # A control character is a cluster of its own, so its marker goes too.
                    result.pop()
            else:
                result.append(c)
            i += 1
        return result

    def replace_other_control(self, c, newline):
        """STRIPCC: "All other control characters are simply removed." """
        return None

    def reorder_after_removal(self, text, options):
        """Taking out a control character can bring marks together that aren't in canonical order."""
        return self.by_parts(self.normalizer.reorder, text)

    def check(self, data, options):
        """The code points of the text, or the error, as (status, code points)."""
        # COMPOSE and DECOMPOSE exclude each other (observed).  utf8proc.h on STRIPMARK: "This option works only
        # with UTF8PROC_COMPOSE or UTF8PROC_DECOMPOSE".
        if options & COMPOSE and options & DECOMPOSE:
            return INVALID_OPTIONS, None
        if options & STRIPMARK and not options & (COMPOSE | DECOMPOSE):
            return INVALID_OPTIONS, None
        if options & NULLTERM:
            data = data.split(b"\0", 1)[0]
        text, well_formed = decode_cached(data)
        # The first of several errors in the text counts.  That is observed.
        if options & REJECTNA and not all(map(self.ucd.assigned, text)):
            return NOT_ASSIGNED, None
        if not well_formed:
            return INVALID_UTF8, None
        return 0, text

    def decompose(self, data, options):
        """Op 7: the code points, and MARKER for each marker."""
        status, text = self.check(data, options)
        if status:
            return status, None
        if options & DECOMPOSE_FIRST:
            text = self.normalizer.nfd(text)
        text = self.expand_text(text, options)
        if options & (COMPOSE | DECOMPOSE):
            text = self.by_parts(self.normalizer.reorder, text)
        return 0, text

    def map(self, data, options):
        """Op 6. utf8proc.h: "`utf8proc_map` simply calls `utf8proc_decompose` followed by `utf8proc_reencode`"."""
        return self.map_by_steps(data, options)

    def map_by_steps(self, data, options):
        """Op 8: the marks of the clusters stay where the first step put them."""
        status, text = self.decompose(data, options)
        if status:
            return status, None
        text = self.replace_controls(text, options)
        if options & STRIPCC and options & (COMPOSE | DECOMPOSE):
            text = self.reorder_after_removal(text, options)
        if options & COMPOSE:
            text = self.by_parts(self.normalizer.compose, text)
        return 0, b"".join(b"\xff" if c == MARKER else utf8.encode_one(c) for c in text)

    # ---- The protocol --------------------------------------------------------

    def encode(self, text):
        return utf8.encode(text)

    def breaks_without_state(self, text):
        return graphemes.breaks_without_state(self.ucd, text)

    def answer(self, op, options, data):
        """The answer to a request, as (status, bytes)."""
        if op == DECODE:
            first = utf8.decode_first(data)
            return (0, struct.pack("<2i", *first)) if first else (INVALID_UTF8, b"")
        if op in MAPS:
            status, result = (self.map if op == MAP else self.map_by_steps)(data, options)
            return status, result or b""
        if op == DECOMPOSE_OP:
            status, result = self.decompose(data, options)
            return status, struct.pack("<%di" % len(result), *result) if result else b""
        if op not in OPERATIONS:
            return UNKNOWN_OP, b""
        text = struct.unpack("<%di" % (len(data) // 4), data)
        if op == PROPERTIES:
            return 0, b"".join(map(self.properties, text))
        if op == ENCODE:
            return 0, self.encode(text)
        if op == BREAKS:
            return 0, bytes(graphemes.breaks(self.ucd, text))
        return 0, bytes(self.breaks_without_state(text))
