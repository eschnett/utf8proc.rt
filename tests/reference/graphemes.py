"""Extended grapheme clusters, from UAX #29, revision 49 (Unicode 18.0).

Each rule looks at the whole string, as in the text of the annex.
"""


def is_break(ucd, text, i):
    """Is there a boundary between text[i - 1] and text[i]?  0 <= i <= len(text)."""
    # GB1: sot ÷ Any.  GB2: Any ÷ eot.
    if i == 0 or i == len(text):
        return len(text) > 0
    gcb = ucd.grapheme_cluster_break
    before, after = gcb(text[i - 1]), gcb(text[i])
    # GB3: CR × LF
    if before == "CR" and after == "LF":
        return False
    # GB4: (Control | CR | LF) ÷
    if before in ("Control", "CR", "LF"):
        return True
    # GB5: ÷ (Control | CR | LF)
    if after in ("Control", "CR", "LF"):
        return True
    # GB6: L × (L | V | LV | LVT)
    if before == "L" and after in ("L", "V", "LV", "LVT"):
        return False
    # GB7: (LV | V) × (V | T)
    if before in ("LV", "V") and after in ("V", "T"):
        return False
    # GB8: (LVT | T) × T
    if before in ("LVT", "T") and after == "T":
        return False
    # GB9: × (Extend | ZWJ)
    if after in ("Extend", "ZWJ"):
        return False
    # GB9a: × SpacingMark
    if after == "SpacingMark":
        return False
    # GB9b: Prepend ×
    if before == "Prepend":
        return False
    # GB9c: \p{InCB=Linker} \p{InCB=Extend}* × \p{InCB=Consonant}
    # This is the wording since revision 49.  Before, a consonant had to come first.
    if ucd.indic_conjunct_break(text[i]) == "Consonant":
        j = i - 1
        while j >= 0 and ucd.indic_conjunct_break(text[j]) == "Extend":
            j -= 1
        if j >= 0 and ucd.indic_conjunct_break(text[j]) == "Linker":
            return False
    # GB11: \p{Extended_Pictographic} Extend* ZWJ × \p{Extended_Pictographic}
    if before == "ZWJ" and ucd.is_extended_pictographic(text[i]):
        j = i - 2
        while j >= 0 and gcb(text[j]) == "Extend":
            j -= 1
        if j >= 0 and ucd.is_extended_pictographic(text[j]):
            return False
    # GB12: sot (RI RI)* RI × RI.  GB13: [^RI] (RI RI)* RI × RI.
    if before == "Regional_Indicator" and after == "Regional_Indicator":
        j = i
        while j > 0 and gcb(text[j - 1]) == "Regional_Indicator":
            j -= 1
        if (i - j) % 2 == 1:
            return False
    # GB999: Any ÷ Any
    return True


def breaks(ucd, text):
    """One truth value for each place between two neighbours."""
    return [is_break(ucd, text, i) for i in range(1, len(text))]


def breaks_without_state(ucd, text):
    """The same for a function that sees only two characters.

    The header of utf8proc describes it: "essentially matching the rules in
    Unicode 8.0.0".  Those had GB1 to GB9b, and "GB8a: RI × RI".  They had
    neither GB9c nor GB11.
    """
    result = []
    for a, b in zip(text, text[1:]):
        if ucd.indic_conjunct_break(a) == "Linker" and ucd.indic_conjunct_break(b) == "Consonant":
            # Without GB9c.  The other rules with a consonant on the right are GB4 and GB9b.
            result.append(ucd.grapheme_cluster_break(a) != "Prepend")
        else:
            result.append(is_break(ucd, [a, b], 1))
    return result
