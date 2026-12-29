// Made from unicode/src/types.rt by tools/to_rust.py. Change that file, not this one.
//! The values of properties.

/// The general category.
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Category {
    Cn, Lu, Ll, Lt, Lm, Lo, Mn, Mc, Me, Nd, Nl, No, Pc, Pd, Ps, Pe, Pi, Pf, Po, Sm, Sc, Sk, So, Zs, Zl, Zp, Cc, Cf, Cs, Co,
}

/// The bidirectional class.
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Bidi {
    L, LRE, LRO, R, AL, RLE, RLO, PDF, EN, ES, ET, AN, CS, NSM, BN, B, S, WS, ON, LRI, RLI, FSI, PDI,
}

/// The property Grapheme_Cluster_Break.
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum GraphemeBreak {
    Other, CR, LF, Control, Extend, RegionalIndicator, Prepend, SpacingMark, HangulL, HangulV, HangulT, HangulLV, HangulLVT, ZWJ,
}

/// The property Indic_Conjunct_Break.
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Conjunct {
    NoConjunct, Linker, Consonant, Extends,
}

/// What kind of compatibility mapping a character has. Without one, or with a canonical mapping, it has `NoTag`.
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum MappingTag {
    NoTag, Font, NoBreak, Initial, Medial, Final, Isolated, Circle, Super, Sub, Vertical, Wide, Narrow, Small, Square, Fraction,
    Compat,
}
