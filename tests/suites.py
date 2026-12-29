"""The requests that compare.py sends.

A suite is a function that takes a Context and yields batches, or for random
suites, a function that takes a Context and a random generator and returns one
batch.  A batch is a list of requests (op, options, data) or, if a test file
says what is right, (op, options, data, answer).  A fixed suite can also yield
a function that returns the batch, so that only the process that runs it has to
make it.
"""

import collections
import functools
import random
import struct

from reference import library as lib, testfiles, utf8
from reference.library import (BREAKS, BREAKS_WITHOUT_STATE, CASEFOLD, CHARBOUND, COMPAT, COMPOSE, DECODE, DECOMPOSE,
                               DECOMPOSE_FIRST, DECOMPOSE_OP, ENCODE, IGNORE, LUMP, MAP, MAP_BY_STEPS, NLF2LS, NLF2PS, NULLTERM, PROPERTIES, REJECTNA,
                               STABLE, STRIPCC, STRIPMARK, STRIPNA)
from reference.ucd import CODE_POINTS

NFKC_CASEFOLD = STABLE | COMPOSE | COMPAT | CASEFOLD | IGNORE
FORMS = [STABLE | COMPOSE, STABLE | DECOMPOSE, STABLE | COMPOSE | COMPAT, STABLE | DECOMPOSE | COMPAT, NFKC_CASEFOLD]
ALL_OPTIONS = [1 << i for i in range(1, 15)]     # all but NULLTERM
MODELLED = [COMPOSE, DECOMPOSE, COMPAT, CHARBOUND, IGNORE, CASEFOLD, STABLE]


def points(text):
    return struct.pack("<%di" % len(text), *text)


def utf8_text(text):
    return b"".join(utf8.encode_one(c) for c in text if utf8.is_scalar_value(c))


class Context:
    """What the suites need to know about the characters."""

    def __init__(self, ucd, normalizer):
        self.ucd = ucd
        self.normalizer = normalizer
        individual = collections.Counter(id(c) for c in ucd.characters.values())
        # The code points that have their own line in UnicodeData.txt, and not a range.
        self.listed = [c for c, x in ucd.characters.items() if individual[id(x)] == 1]
        self.marks = [c for c in self.listed if ucd.combining_class(c)]
        self.marks_by_class = collections.defaultdict(list)
        for c in self.marks:
            self.marks_by_class[ucd.combining_class(c)].append(c)
        self.composites = [(pair, c) for pair, c in normalizer.composites.items() if not 0xAC00 <= c <= 0xD7A3]
        self.firsts = sorted({a for (a, _), _ in self.composites})
        self.seconds = sorted({b for (_, b), _ in self.composites})
        self.decomposable = [c for c in self.listed if ucd.characters[c].decomposition]
        self.folding = sorted(ucd.case_folding)
        self.ignorable = sorted(ucd.default_ignorable)

        # The characters by what matters for grapheme breaks.
        self.classes = collections.defaultdict(list)
        for c in range(CODE_POINTS):
            key = (ucd.grapheme_cluster_break(c), ucd.is_extended_pictographic(c), ucd.indic_conjunct_break(c))
            if key != ("Other", False, "None"):
                self.classes[key].append(c)
        self.classes["Other", False, "None"] = [0x61, 0x20, 0x416, 0x4E00, 0x378, 0xE0FFF + 1, 0x10FFFF]
        self.class_list = sorted(self.classes)

        # Both sides of each place where a property changes.
        self.edges = []
        before = None
        for c in range(CODE_POINTS):
            now = (ucd.category(c), ucd.combining_class(c), ucd.grapheme_cluster_break(c), ucd.width_class(c),
                   ucd.indic_conjunct_break(c), ucd.is_extended_pictographic(c), ucd.ignorable(c))
            if now != before:
                self.edges += [c - 1, c] if c else [c]
            before = now
        self.edges = [c for c in self.edges if utf8.is_scalar_value(c)]
        self.unassigned_edges = [c for c in self.edges if not ucd.assigned(c)]


def grouped(requests, size):
    batch = []
    for r in requests:
        batch.append(r)
        if len(batch) == size:
            yield batch
            batch = []
    if batch:
        yield batch


# ---- Suites that always do the same -------------------------------------------

def properties(ctx, rng):
    """Every code point, and numbers that aren't code points."""
    for start in range(0, CODE_POINTS, 4096):
        yield [(PROPERTIES, 0, points(range(start, start + 4096)))]
    yield [(PROPERTIES, 0, points([-1, -2, -0x80000000, 0x7FFFFFFF, 0x110000, 0x110001, 0x1FFFFF, 0x200000, -0x110000]))]


def encoding(ctx, rng):
    """Every code point encoded, and its bytes decoded again."""
    def batch(start):
        block = range(start, start + 4096)
        scalars = [c for c in block if utf8.is_scalar_value(c)]
        # All of them in one request, but one request for each surrogate.
        return [(ENCODE, 0, points(scalars))] + \
            [(ENCODE, 0, points([c])) for c in block if not utf8.is_scalar_value(c)] + \
            [(DECODE, 0, utf8.encode_one(c)) for c in block]
    for start in range(0, CODE_POINTS, 4096):
        yield functools.partial(batch, start)
    yield [(ENCODE, 0, points([c])) for c in (-1, -0x80000000, 0x7FFFFFFF, 0x110000, 0x1FFFFF, 0x200000)] + \
        [(ENCODE, 0, b"")]


def byte_strings(ctx, rng):
    """Byte strings that may be well-formed or not.

    All of length 1 and 2.  For length 3 and 4: every first byte, and for each
    other byte the values at both sides of every bound of table 3-7.  The
    second byte has the bounds 80, 90, A0 and 8F, 9F, BF.  The third and fourth
    have 80 and BF.  To these come 00, 41, 7F, C0, C2, FF, and one value from
    the middle of the valid range.  Since the table looks at each byte only
    through these ranges, no other value can behave differently in it.
    """
    second = [0x00, 0x41, 0x7F, 0x80, 0x8F, 0x90, 0x9F, 0xA0, 0xAA, 0xBF, 0xC0, 0xC2, 0xFF]
    other = [0x00, 0x7F, 0x80, 0xAA, 0xBF, 0xC0, 0xFF]
    for a in range(256):
        batch = [bytes([a])]
        batch += [bytes([a, b]) for b in range(256)]
        batch += [bytes([a, b, c]) for b in second for c in other]
        batch += [bytes([a, b, c, d]) for b in second for c in other for d in other]
        # Every second byte with valid ones after it.
        batch += [bytes([a, b, 0x80, 0xBF]) for b in range(256)]
        yield [(DECODE, 0, s) for s in batch] + [(MAP, 0, s) for s in batch]


def truncations(ctx, rng):
    """Sequences that end too early, at the end of the text, before a zero byte and before another character."""
    ends = []
    for row in utf8.TABLE_3_7:
        ends.append(bytes(lo for lo, _ in row))
        ends.append(bytes(hi for _, hi in row))
    batch = []
    for sequence in ends:
        for n in range(1, len(sequence) + 1):
            part = sequence[:n]
            for before in (b"", b"a", "\u0301\U0001f600".encode()):
                batch.append((DECODE, 0, part))
                for after in (b"", b"a", b"\0", b"\0a", sequence, b"\xff"):
                    for options in (0, COMPOSE, CHARBOUND, NULLTERM):
                        batch.append((MAP, options, before + part + after))
                        batch.append((DECOMPOSE_OP, options, before + part + after))
    yield batch


def unicode_test_files(ctx, rng):
    """GraphemeBreakTest.txt and NormalizationTest.txt.  The right answers are those in the files."""
    batch = []
    for text, breaks in testfiles.grapheme_break_test():
        batch.append((BREAKS, 0, points(text), (0, bytes(breaks[1:-1]))))
        if all(map(utf8.is_scalar_value, text)):
            marked = b"".join(b"\xff" * b + utf8.encode_one(c) for c, b in zip(text, breaks))
            batch.append((MAP, CHARBOUND, utf8_text(text), (0, marked)))
    yield batch

    def normalization():
        for row in testfiles.normalization_test()[0]:
            c1, c2, c3, c4, c5 = map(utf8_text, row)
            nfc, nfd, nfkc, nfkd = FORMS[:4]
            for source, results in ((c1, (c2, c3, c4, c5)), (c2, (c2, c3, c4, c5)), (c3, (c2, c3, c4, c5)),
                                    (c4, (c4, c5, c4, c5)), (c5, (c4, c5, c4, c5))):
                for form, result in zip((nfc, nfd, nfkc, nfkd), results):
                    yield MAP, form, source, (0, result)
    yield from grouped(normalization(), 8000)


def every_character(ctx, rng):
    """Map and decompose every code point with the options that look at tables.

    A text holds 256 code points with a line break after each, which keeps them
    apart.  Pages of characters that UnicodeData.txt gives only as a range, and
    unassigned pages, get fewer combinations of options.
    """
    many = FORMS + [CASEFOLD, IGNORE, LUMP, LUMP | NLF2LS | NLF2PS, STRIPNA, STRIPCC, CHARBOUND, COMPOSE | STRIPMARK,
                    DECOMPOSE | CASEFOLD | STRIPMARK, NLF2LS, COMPOSE | COMPAT | CHARBOUND | LUMP]
    few = [NFKC_CASEFOLD, DECOMPOSE | COMPAT | CHARBOUND, STRIPNA | LUMP | CASEFOLD]
    listed_pages = {c >> 8 for c in ctx.listed}

    def requests():
        for page in range(CODE_POINTS >> 8):
            text = [c for c in range(page << 8, (page + 1) << 8) if utf8.is_scalar_value(c)]
            if text:
                data = b"\n".join(map(utf8.encode_one, text))
                for options in many if page in listed_pages else few:
                    yield MAP, options, data
                yield DECOMPOSE_OP, DECOMPOSE | COMPAT | CASEFOLD, data
    yield from grouped(requests(), 60)
    yield from grouped(((MAP, REJECTNA, utf8.encode_one(c)) for c in ctx.listed + ctx.edges), 5000)


def composition(ctx, rng):
    """Which pairs compose, and what blocks them."""
    def pairs():
        # Every first with every second character, whether they compose or not.
        for a in ctx.firsts:
            for b in ctx.seconds:
                yield a, b
        # Every other character with some that come second, and with all of them if it has a case or a
        # decomposition.  Such characters have records of their own in a table, so an error can be in one alone.
        for a in ctx.listed:
            character = ctx.ucd.characters[a]
            own = character.upper or character.lower or character.decomposition and not character.decomposition_type
            for b in ctx.seconds if own else rng.sample(ctx.seconds, 6):
                yield a, b
        ccc = ctx.ucd.combining_class
        for (a, b), _ in ctx.composites:
            yield a, b
            classes = sorted(ctx.marks_by_class)
            i = ccc(b)
            between = [k for k in classes if k < i][-1:] + [k for k in classes if k > i][:1] + [i] * (i > 0)
            for k in between + [rng.choice(classes)]:
                # A mark with a lower class doesn't block, an equal one does, and a higher one is moved.
                yield a, rng.choice(ctx.marks_by_class[k]), b
            yield a, rng.choice([0x034F, 0x200D, 0x61, 0x094D]), b
            yield a, b, rng.choice(ctx.seconds)
            yield a, b, b
    for batch in grouped(grouped(pairs(), 64), 40):
        requests = []
        for texts in batch:
            data = b"\n".join(map(utf8_text, texts))
            requests += [(MAP, COMPOSE, data), (MAP, DECOMPOSE, data)]
        yield requests


def hangul(ctx, rng):
    """All conjoining jamo and all syllables, and the code points just outside of the ranges."""
    leading, vowels, trailing = range(0x10FF, 0x1115), range(0x1160, 0x1178), range(0x11A6, 0x11C5)
    batch = []
    for l in leading:
        for v in vowels:
            texts = [[l, v]] + [[l, v, t] for t in trailing]
            data = b"\n".join(map(utf8_text, texts))
            batch += [(MAP, o, data) for o in (COMPOSE, DECOMPOSE, COMPOSE | CHARBOUND, COMPOSE | COMPAT)]
    yield batch
    for start in range(0xABF0, 0xD7B0, 0x200):
        syllables = range(start, min(start + 0x200, 0xD7B0))
        batch = []
        for texts in ([[s] for s in syllables], [[s, rng.choice(trailing)] for s in syllables],
                      [[s, rng.choice(vowels)] for s in syllables], [[s, 0x301, 0x11A8] for s in syllables],
                      [[rng.choice(leading), s] for s in syllables]):
            data = b"\n".join(map(utf8_text, texts))
            batch += [(MAP, o, data) for o in (COMPOSE, DECOMPOSE, DECOMPOSE | CHARBOUND, CHARBOUND)]
            batch.append((DECOMPOSE_OP, DECOMPOSE, data))
        yield batch


def grapheme_classes(ctx, rng):
    """All sequences of up to four classes.  Each class is one combination of the three properties in the rules."""
    def requests():
        texts = [[]]
        for length in range(1, 5):
            texts = [t + [k] for t in texts for k in ctx.class_list]
            for keys in texts:
                data = points([rng.choice(ctx.classes[k]) for k in keys])
                yield BREAKS, 0, data
                if length == 2:
                    yield BREAKS_WITHOUT_STATE, 0, data
    yield from grouped(requests(), 4000)


def grapheme_states(ctx, rng):
    """What a state machine for op 4 has to remember, whatever its states are.

    The rules need to know five things of the text before a place.  For each combination of them that occurs there are a
    few texts.  After each comes a character of each class, and then one or two that show what is remembered now.
    """
    emoji, joiner = ("Other", True, "None"), ("ZWJ", False, "Extend")

    def known(before, key):
        """The same five for a longer text: the last class, and if it ends with a linker, an emoji, a joined emoji and an
        odd number of regional indicators, each as the rules GB9c, GB11 and GB12 say."""
        _, linker, picture, _, odd = before
        gcb, is_picture, conjunct = key
        return (gcb, conjunct == "Linker" or linker and conjunct == "Extend", is_picture or picture and gcb == "Extend",
                picture and gcb == "ZWJ", gcb == "Regional_Indicator" and not odd)

    nothing = None, False, False, False, False
    texts = collections.defaultdict(list)
    layer = [([], nothing)]
    for _ in range(5):
        for keys, state in layer:
            texts[state].append(keys)
        # Going on from a few texts for each combination is enough to find all of them.
        few = collections.defaultdict(list)
        for keys, state in layer:
            for k in ctx.class_list:
                few[known(state, k)].append((keys + [k], known(state, k)))
        layer = [x for found in few.values() for x in rng.sample(found, min(3, len(found)))]
    endings = [[k] for k in ctx.class_list] + [[joiner, emoji]]

    def requests():
        for found in texts.values():
            for before in found[:1] + rng.sample(found, min(3, len(found))):
                for k in ctx.class_list:
                    for after in endings:
                        yield BREAKS, 0, points([rng.choice(ctx.classes[x]) for x in before + [k] + after])
    yield from grouped(requests(), 4000)


def grapheme_characters(ctx, rng):
    """Characters one by one, each between others that show its class.

    A library can look at another table for breaks than for op 1.  These are all characters with their own line in
    UnicodeData.txt, both sides of each place where a property changes, Hangul, and some of the rest.
    """
    a, cr, lf, linker, consonant, emoji, joiner, flag = 0x61, 0x0D, 0x0A, 0x94D, 0x915, 0x1F468, 0x200D, 0x1F1E6
    chosen = set(ctx.listed) | set(ctx.edges) | set(range(0xAC00, 0xD7A4)) | \
        {rng.randrange(CODE_POINTS) for _ in range(10000)}

    def requests():
        for c in sorted(chosen):
            yield BREAKS, 0, points([
                a, c, a, cr, c, lf, a,                                          # GB3 to GB5, GB9, GB9a, GB9b
                0x1100, c, 0x1161, a, 0xAC00, c, 0x11A8, a, 0xAC01, c, a,       # GB6 to GB8
                linker, c, consonant, a, c, consonant, a,                       # GB9c
                emoji, c, joiner, emoji, a, c, joiner, emoji, a, emoji, c, emoji, a,     # GB11
                flag, c, flag, a])                                              # GB12
    yield from grouped(requests(), 1000)


def option_combinations(ctx, rng):
    """Every combination of options, on short texts from characters that the options treat specially."""
    special = [0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x85, 0x01, 0x7F, 0x9F, 0x20, 0x61, 0x41, 0xDF, 0xC5, 0x212B, 0xAD, 0xA0,
               0x2010, 0x2028, 0x2029, 0x203F, 0x2212, 0x300, 0x323, 0x327, 0x345, 0x3B1, 0x1F80, 0xFB01, 0x130,
               0xAC00, 0xAC01, 0x1100, 0x1161, 0x11A8, 0x3000, 0x200D, 0x1F468, 0x1F1E6, 0x378, 0xE0080, 0x1F10D + 0xA0,
               0x915, 0x94D, 0x903, 0x1E9E, 0x2329, 0x20DD, 0x301]
    options = [sum(o for i, o in enumerate(ALL_OPTIONS) if n >> i & 1) for n in range(1 << len(ALL_OPTIONS))]

    def requests():
        for o in options:
            for _ in range(5):
                text = [rng.choice(special) for _ in range(rng.randrange(1, 9))]
                if rng.random() < 0.3:
                    text[rng.randrange(len(text)):0] = [0x0D, 0x0A]
                yield rng.choice([MAP, MAP, DECOMPOSE_OP, MAP_BY_STEPS]), o, utf8_text(text)
        # With bits that have no meaning.
        for o in (1 << 15, 1 << 31, 0xFFFF8000, 0xFFFF8000 | COMPOSE):
            yield MAP, o, "A\u030a\u00ad".encode()
    yield from grouped(requests(), 3000)


def zero_bytes(ctx, rng):
    """NULLTERM: the text ends before its first zero byte.  Without it, zero is a character."""
    batch = []
    for _ in range(3000):
        text = [rng.choice([0, 0, 0x41, 0x30A, 0xAC00, 0x1F600, 0xAD]) for _ in range(rng.randrange(8))]
        data = utf8_text(text)
        if rng.random() < 0.3:
            data = data[:rng.randrange(len(data) + 1)] + rng.choice([b"\xff", b"\xc3", b"\xf0\x9f"]) + \
                data[rng.randrange(len(data) + 1):]
        options = rng.choice(FORMS + [0, CHARBOUND, STRIPCC])
        op = rng.choice([MAP, MAP, DECOMPOSE_OP, MAP_BY_STEPS])
        batch += [(op, options | NULLTERM, data), (op, options, data)]
    yield batch


def long_texts(ctx, rng):
    """Texts of up to two megabytes, and long runs of characters that a state machine has to remember."""
    names = sorted(MIXES)
    seed = rng.random()

    def mixed(size, number):
        rng = random.Random(f"{seed}/{number}")
        text = []
        while len(text) < size:
            text += MIXES[rng.choice(names)](ctx, rng, 200)
        return text

    for number, options in enumerate(FORMS + [CHARBOUND, COMPOSE | CHARBOUND | STRIPCC, 0]):
        size = 600000 if options in (0, FORMS[0]) else 60000
        yield functools.partial(lambda *a: [(MAP, a[0], utf8_text(mixed(*a[1:])))], options, size, number)
    yield lambda: [(MAP, 0, utf8_text(mixed(300000, -1)) + b"\xf0\x9f\x98"),
                   (DECOMPOSE_OP, 0, utf8_text(mixed(300000, -1)) + b"\xc0\x80")]
    yield lambda: [(BREAKS, 0, points(mixed(100000, -2)))]
    marks = sorted((rng.choice(ctx.marks) for _ in range(3000)), key=ctx.ucd.combining_class, reverse=True)
    yield [(MAP, DECOMPOSE, utf8_text([0x61] + marks)), (MAP, COMPOSE, utf8_text([0x61] + marks[::-1]))]
    extend = [0x301] * 1500
    yield [(BREAKS, 0, points(text)) for text in (
        [0x1F468] + extend + [0x200D, 0x1F469], [0x61] + extend + [0x200D, 0x1F469],
        [0x915, 0x94D] + extend + [0x915], [0x915] + extend + [0x915], [0x1F1E6] * 1501, [0x61] + [0x1F1E6] * 1500,
        [0x1100] * 500 + [0x1161] * 500 + [0x11A8] * 500)]


# ---- Random texts ----------------------------------------------------------------

def any_mark(ctx, rng):
    """All combining classes are equally likely.  The frequent ones would hide the rest otherwise."""
    return rng.choice(ctx.marks_by_class[rng.choice(list(ctx.marks_by_class))])


def ascii_mix(ctx, rng, n):
    return [rng.choice([rng.randrange(0x80), rng.randrange(0x20, 0x7F), rng.choice(b"\t\n\r\r\n \x0b\x0c\x7f")])
            for _ in range(n)]


def latin_mix(ctx, rng, n):
    result = []
    while len(result) < n:
        kind = rng.random()
        if kind < 0.4:
            pair, c = rng.choice(ctx.composites)
            result += [c] if rng.random() < 0.5 else pair
        elif kind < 0.6:
            result.append(rng.choice(ctx.folding))
        elif kind < 0.8:
            result.append(rng.choice(b"aeiouAEIOUnNsS \t"))
        else:
            result.append(rng.choice(ctx.seconds))
    return result[:n]


def marks_mix(ctx, rng, n):
    result = []
    while len(result) < n:
        result.append(rng.choice([0x61, 0x41, 0x3B1, 0x5D0, 0x3099, 0xAC00, 0x1100, 0x01, rng.choice(ctx.firsts)]))
        result += [any_mark(ctx, rng) if rng.random() < 0.6 else rng.choice(ctx.seconds)
                   for _ in range(rng.choice([0, 1, 2, 3, 5, 20]))]
        if rng.random() < 0.1:
            result.append(rng.choice([0x34F, 0x200D, 0x01, 0xAD]))
    return result[:n]


def hangul_mix(ctx, rng, n):
    choices = [
        lambda: rng.randrange(0x1100, 0x1113), lambda: rng.randrange(0x1161, 0x1176),
        lambda: rng.randrange(0x11A7, 0x11C3), lambda: rng.randrange(0x1100, 0x1200),
        lambda: rng.randrange(0xAC00, 0xD7A4), lambda: 0xAC00 + 28 * rng.randrange(399),
        lambda: rng.choice([0xA960, 0xA97C, 0xD7B0, 0xD7C6, 0xD7CB, 0xD7FB, 0xD7A3, 0xD7A4, 0xABFF, 0x115F, 0x1160]),
        lambda: any_mark(ctx, rng), lambda: rng.choice([0x3131, 0x3164, 0xFFA1, 0x3200, 0x3260, 0x61])]
    return [rng.choice(choices)() for _ in range(n)]


def indic_mix(ctx, rng, n):
    by = {name: [k for k in ctx.class_list if k[2] == name] for name in ("Linker", "Consonant", "Extend")}
    other = [0x20, 0x61, 0x903, 0x93E, 0x200C, 0x200D, 0x200D, 0x9C7, 0x9BE, 0x9D7, 0xD4E, 0x600]
    result = []
    for _ in range(n):
        name = rng.choice(["Linker", "Linker", "Consonant", "Consonant", "Extend", None])
        result.append(rng.choice(other) if name is None else rng.choice(ctx.classes[rng.choice(by[name])]))
    return result


def emoji_mix(ctx, rng, n):
    pictures = ctx.classes["Other", True, "None"]
    choices = [lambda: rng.choice(pictures), lambda: rng.choice([0x1F468, 0x1F469, 0x2764, 0x1F600]), lambda: 0x200D,
               lambda: 0x200D, lambda: 0xFE0F, lambda: rng.randrange(0x1F3FB, 0x1F400), lambda: 0x1F1E6,
               lambda: rng.choice([0x20E3, 0x23, 0x61, 0x301, 0x903, 0xE0067, 0xE007F])]
    return [rng.choice(choices)() for _ in range(n)]


def flags_mix(ctx, rng, n):
    return [rng.randrange(0x1F1E6, 0x1F200) if rng.random() < 0.8 else
            rng.choice([0x200D, 0x301, 0xFE0F, 0x61, 0x0A, 0x600, 0x1F1E5, 0x1F200, 0x903, 0x1F468]) for _ in range(n)]


def edges_mix(ctx, rng, n):
    return [rng.choice(ctx.edges) for _ in range(n)]


def unassigned_mix(ctx, rng, n):
    choices = [lambda: rng.choice(ctx.unassigned_edges), lambda: rng.choice(ctx.ignorable), lambda: 0x200D,
               lambda: rng.choice(ctx.classes["Other", True, "None"]), lambda: rng.choice(b"aB\n"),
               lambda: rng.randrange(CODE_POINTS), lambda: any_mark(ctx, rng)]
    return [c for c in (rng.choice(choices)() for _ in range(n)) if utf8.is_scalar_value(c)]


def tables_mix(ctx, rng, n):
    """Any character with a line in UnicodeData.txt, most often one that some option changes."""
    lists = [ctx.listed, ctx.decomposable, ctx.folding, ctx.ignorable, ctx.seconds, sorted(lib.LUMP_TABLE),
             [0x20, 0xA0, 0x2003, 0x2013, 0xFE58, 0x203F, 0x2028, 0x2029, 0x85, 0x0D, 0x0A, 0x09, 0x0B, 0x01]]
    return [rng.choice(rng.choice(lists)) for _ in range(n)]


MIXES = {"ascii": ascii_mix, "latin": latin_mix, "marks": marks_mix, "hangul": hangul_mix, "indic": indic_mix,
         "emoji": emoji_mix, "flags": flags_mix, "edges": edges_mix, "unassigned": unassigned_mix, "tables": tables_mix}


def random_options(rng):
    kind = rng.random()
    if kind < 0.25:
        return rng.choice([0] + ALL_OPTIONS)                    # one option alone
    if kind < 0.45:
        return rng.choice(FORMS) | rng.choice([0, CHARBOUND])
    options = 0
    for o in MODELLED if kind < 0.75 else ALL_OPTIONS:
        if rng.random() < 0.4:
            options |= o
    if options & COMPOSE and options & DECOMPOSE and rng.random() < 0.95:
        options &= ~rng.choice([COMPOSE, DECOMPOSE])
    if options & STRIPMARK and not options & (COMPOSE | DECOMPOSE) and rng.random() < 0.9:
        options |= rng.choice([COMPOSE, DECOMPOSE])
    if options & REJECTNA and rng.random() < 0.7:
        options &= ~REJECTNA
    return options


def random_requests(text, data, rng):
    yield MAP, random_options(rng), data
    yield MAP, random_options(rng), data
    yield rng.choice([DECOMPOSE_OP, MAP_BY_STEPS]), random_options(rng), data
    yield BREAKS, 0, points(text)
    yield rng.choice([(BREAKS_WITHOUT_STATE, 0, points(text)), (ENCODE, 0, points(text)),
                      (PROPERTIES, 0, points(text)), (DECODE, 0, data or b"\0")])


def random_length(rng):
    return rng.choice([1, 2, 3, 4, 5, 6, 8, 12, rng.randrange(1, 40)])


def random_suite(mix):
    def suite(ctx, rng):
        batch = []
        for _ in range(1000):
            text = mix(ctx, rng, random_length(rng))
            batch += random_requests(text, utf8_text(text), rng)
        return batch
    return suite


def caseless(ctx, rng):
    """DECOMPOSE_FIRST, mostly on texts with U+0345, whose folding is a letter.  Each text comes with an equivalent one."""
    iota = [c for c in ctx.decomposable if 0x345 in ctx.normalizer.nfd([c])]
    batch = []
    for _ in range(1500):
        text = []
        for _ in range(rng.choice([1, 1, 2, 3])):
            text.append(rng.choice([0x3B1, 0x3C9, 0x397, 0x41, 0xDF, 0x3F4, 0xAC01, rng.choice(iota), rng.choice(iota), rng.choice(ctx.listed)]))
            text += [rng.choice([0x345, 0x301, 0x342, 0x313, 0x323, any_mark(ctx, rng)]) for _ in range(rng.choice([0, 1, 2, 3]))]
        options = rng.choice([COMPOSE, DECOMPOSE, 0]) | rng.choice([0, COMPAT]) | rng.choice([CASEFOLD, CASEFOLD, CASEFOLD, 0])
        for o in (IGNORE, STRIPMARK, LUMP, STRIPCC, CHARBOUND, STRIPNA):
            if rng.random() < 0.15 and (o != STRIPMARK or options & (COMPOSE | DECOMPOSE)):
                options |= o
        for data in utf8_text(text), utf8_text(rng.choice([ctx.normalizer.nfd, ctx.normalizer.nfc])(text)):
            batch += [(MAP, options | DECOMPOSE_FIRST, data), (MAP, options, data)]
    return batch


def malformed(ctx, rng):
    """Valid texts with some bytes changed, removed, added or cut off."""
    names = sorted(MIXES)
    batch = []
    for _ in range(1500):
        data = bytearray(utf8_text(MIXES[rng.choice(names)](ctx, rng, random_length(rng))))
        for _ in range(rng.choice([0, 1, 1, 1, 2, 3])):
            i = rng.randrange(len(data) + 1)
            kind = rng.randrange(5)
            if kind == 0:
                data[i:i + 1] = bytes([rng.randrange(256)])
            elif kind == 1:
                del data[i:i + 1]
            elif kind == 2:
                data[i:i] = rng.choice([b"\xc0\x80", b"\xed\xa0\x80", b"\xf4\x90\x80\x80", b"\xe0\x9f\xbf", b"\xf0\x8f\xbf\xbf",
                                        b"\xff", b"\x80", b"\xc1\xbf", b"\xf5\x80\x80\x80", b"\xe2\x82"])
            elif kind == 3:
                del data[i:]
            else:
                j = rng.randrange(len(data) + 1)
                data[i:i] = data[j:j + 3]
        data = bytes(data)
        batch += [(MAP, random_options(rng), data), (MAP, 0, data), (DECOMPOSE_OP, random_options(rng), data),
                  (DECODE, 0, data or b"\xc2")]
    return batch


FIXED = {"properties": properties, "encoding": encoding, "byte-strings": byte_strings, "truncations": truncations,
         "unicode-test-files": unicode_test_files, "every-character": every_character, "composition": composition,
         "hangul": hangul, "grapheme-classes": grapheme_classes, "grapheme-states": grapheme_states,
         "grapheme-characters": grapheme_characters, "option-combinations": option_combinations,
         "zero-bytes": zero_bytes, "long-texts": long_texts}
RANDOM = {"random-" + name: random_suite(mix) for name, mix in MIXES.items()}
RANDOM["random-malformed"] = malformed
RANDOM["random-caseless"] = caseless
