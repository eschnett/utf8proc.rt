"""Normalization forms, from chapter 3.11 and 3.12 of the Unicode Standard and UAX #15."""

# 3.12, "Conjoining Jamo Behavior"
S_BASE, L_BASE, V_BASE, T_BASE = 0xAC00, 0x1100, 0x1161, 0x11A7
L_COUNT, V_COUNT, T_COUNT = 19, 21, 28


class Normalizer:
    def __init__(self, ucd):
        self.ucd = ucd
        self.cache = {}

        # The mappings of one step, for Hangul syllables too (3.12.2: an LVT
        # syllable maps to <LV, T>, and an LV syllable to <L, V>).
        self.canonical = {}
        self.compatibility = {}
        for c, character in ucd.characters.items():
            if character.decomposition:
                self.compatibility[c] = character.decomposition
                if character.decomposition_type is None:
                    self.canonical[c] = character.decomposition
        hangul = {}
        for l in range(L_COUNT):
            for v in range(V_COUNT):
                lv = S_BASE + (l * V_COUNT + v) * T_COUNT
                hangul[lv] = (L_BASE + l, V_BASE + v)
                for t in range(1, T_COUNT):
                    hangul[lv + t] = (lv, T_BASE + t)
        self.canonical.update(hangul)
        self.compatibility.update(hangul)

        # D110: a singleton decomposition maps to one character.
        # D111: a non-starter decomposition has ccc != 0 for the character or for the first of its mapping.
        # D113: full composition exclusions are the listed ones and those two kinds.
        self.full_composition_exclusions = set(ucd.composition_exclusions)
        for c, mapping in self.canonical.items():
            if len(mapping) == 1 or ucd.combining_class(c) != 0 or ucd.combining_class(mapping[0]) != 0:
                self.full_composition_exclusions.add(c)

        # D114: "Primary composite: A Canonical Decomposable Character (D69)
        # which is not a Full Composition Exclusion."
        self.composites = {mapping: c for c, mapping in self.canonical.items()
                           if c not in self.full_composition_exclusions}

    def decompose_character(self, c, compat):
        """D65 (compat) or D68 without the reordering: apply the mappings until none applies."""
        key = c, compat
        if key not in self.cache:
            mapping = (self.compatibility if compat else self.canonical).get(c)
            self.cache[key] = (c,) if mapping is None else tuple(
                x for part in mapping for x in self.decompose_character(part, compat))
        return self.cache[key]

    def reorder(self, text):
        """D109, the Canonical Ordering Algorithm.

        D108: "Two adjacent characters A and B [...] are a Reorderable Pair if
        and only if ccc(A) > ccc(B) > 0."  Exchanging such pairs until there
        are none sorts each run of characters with ccc > 0, and keeps the
        order of equal ones.  Python's sort is stable, so it does the same.
        `reorder_by_exchange` follows the text to the letter, and the self-test
        compares both.
        """
        ccc = self.ucd.combining_class
        result = []
        i = 0
        while i < len(text):
            if ccc(text[i]) == 0:
                result.append(text[i])
                i += 1
            else:
                j = i
                while j < len(text) and ccc(text[j]) != 0:
                    j += 1
                result.extend(sorted(text[i:j], key=ccc))
                i = j
        return result

    def reorder_by_exchange(self, text):
        ccc = self.ucd.combining_class
        text = list(text)
        again = True
        while again:
            again = False
            for i in range(len(text) - 1):
                if ccc(text[i]) > ccc(text[i + 1]) > 0:
                    text[i], text[i + 1] = text[i + 1], text[i]
                    again = True
        return text

    def compose(self, text):
        """D117, the Canonical Composition Algorithm, for a text in canonical order."""
        ccc = self.ucd.combining_class
        result = []
        for c in text:
            # R1: "Seek back (left) in the coded character sequence from the character C to find the last
            # Starter L preceding C in the character sequence."
            i = len(result) - 1
            blocked = False
            while i >= 0 and ccc(result[i]) != 0:
                # D115: C is blocked if a B between has ccc(B) = 0 or ccc(B) >= ccc(C).  B isn't a starter here.
                blocked = blocked or ccc(result[i]) >= ccc(c)
                i -= 1
            # R2: "If there is such an L, and C is not blocked from L, and there exists a Primary Composite P
            # which is canonically equivalent to the sequence <L, C>, then replace L by P in the sequence and
            # delete C from the sequence."
            if i >= 0 and not blocked and (result[i], c) in self.composites:
                result[i] = self.composites[result[i], c]
            else:
                result.append(c)
        return result

    def normalize(self, text, compat, compose):
        """UAX #15: NFD and NFKD are the reordered decompositions, NFC and NFKC compose them."""
        result = self.reorder([x for c in text for x in self.decompose_character(c, compat)])
        return self.compose(result) if compose else result

    def nfd(self, text):
        return self.normalize(text, False, False)

    def nfc(self, text):
        return self.normalize(text, False, True)

    def nfkd(self, text):
        return self.normalize(text, True, False)

    def nfkc(self, text):
        return self.normalize(text, True, True)

    # Chapter 3.13

    def to_casefold(self, text):
        """R4: "Map each character C in X to Case_Folding(C)", with the lines C and F."""
        return [x for c in text for x in self.ucd.case_folding.get(c, (c,))]

    def nfkc_casefold_character(self, c):
        """The property NFKC_Casefold, computed as DerivedNormalizationProps.txt says.

        "It is constructed by applying NFKC, CaseFolding, and removal of
        Default_Ignorable_Code_Points.  The process of applying these
        transformations is repeated until a stable result is produced."
        """
        key = c, "NFKC_CF"
        if key not in self.cache:
            old, new = None, [c]
            while new != old:
                old = new
                new = [x for x in self.to_casefold(self.nfkc(old)) if not self.ucd.ignorable(x)]
                new = self.nfkc(new)
            self.cache[key] = tuple(new)
        return self.cache[key]

    def to_nfkc_casefold(self, text):
        """R5: "Map each character C in X to NFKC_Casefold(C) and then normalize the resulting string to NFC." """
        return self.nfc([x for c in text for x in self.nfkc_casefold_character(c)])
