// Made from unicode/src/lib.rt by tools/to_rust.py. Change that file, not this one.
//! Character properties of Unicode 18.

mod tables;
pub mod types;

use tables::{
    BIDI, CASE_CLASS, CASE_PAGE, CATEGORY, COMBINING_CLASS, CONJUNCT, GRAPHEME_BREAK, IS_AMBIGUOUS, IS_IGNORABLE, IS_MIRRORED,
    IS_LOWERCASE, IS_PICTOGRAPHIC, IS_UPPERCASE, KIND, PAGE, TAG, TAG_RUN, TO_LOWER, TO_TITLE, TO_UPPER, WIDTH, WORDS,
};
use types::{Bidi, Category, Conjunct, GraphemeBreak, MappingTag};

/// The class of a code point. All code points of a class have the same properties, except for their mappings. Look it up once
/// to read several properties.
#[derive(Clone, Copy)]
pub struct Class {
    index: usize,
}

/// The class of a code point. Any other number has that of an unassigned one.
#[inline]
pub fn class(code: u32) -> Class
{
    Class { index: class_of(code) }
}

#[inline]
fn class_of(code: u32) -> usize
{
    if code >= 0x110000 {
        return 0;
    }
    let page = PAGE[(code >> 8) as usize] as usize;
    (WORDS[page * 32 + (code >> 3 & 31) as usize] >> (code << 3 & 63) & 0xff) as usize
}

/// The class of a code point by its case mappings, and by Uppercase and Lowercase.
#[inline]
fn case_class(code: u32) -> usize
{
    if code >= 0x1f200 {
        return 0;
    }
    CASE_CLASS[CASE_PAGE[(code >> 8) as usize] as usize * 256 + (code & 0xff) as usize] as usize
}

impl Class {
    /// The general category.
    #[inline]
    pub fn category(self) -> Category
    {
        CATEGORY[self.index]
    }

    /// The canonical combining class.
    #[inline]
    pub fn combining_class(self) -> u8
    {
        COMBINING_CLASS[self.index]
    }

    /// The bidirectional class, or `None` for an unassigned code point.
    #[inline]
    pub fn bidi_class(self) -> Option<Bidi>
    {
        BIDI[self.index]
    }

    /// Bidi_Mirrored: whether right-to-left text shows its mirror image.
    #[inline]
    pub fn is_mirrored(self) -> bool
    {
        IS_MIRRORED[self.index]
    }

    /// Grapheme_Cluster_Break.
    #[inline]
    pub fn grapheme_break(self) -> GraphemeBreak
    {
        GRAPHEME_BREAK[self.index]
    }

    /// Indic_Conjunct_Break.
    #[inline]
    pub fn conjunct(self) -> Conjunct
    {
        CONJUNCT[self.index]
    }

    /// Default_Ignorable_Code_Point.
    #[inline]
    pub fn is_default_ignorable(self) -> bool
    {
        IS_IGNORABLE[self.index]
    }

    /// Extended_Pictographic.
    #[inline]
    pub fn is_pictographic(self) -> bool
    {
        IS_PICTOGRAPHIC[self.index]
    }

    /// How many columns it takes in a terminal, by utf8proc's rules.
    #[inline]
    pub fn width(self) -> u8
    {
        WIDTH[self.index]
    }

    /// Whether East Asian text shows it in one column or two, depending on the context.
    #[inline]
    pub fn is_ambiguous(self) -> bool
    {
        IS_AMBIGUOUS[self.index]
    }

    /// What the rules for grapheme breaks need to know: the place of its combination in `specs.break_kinds`.
    #[inline]
    pub fn break_kind(self) -> u8
    {
        KIND[self.index]
    }
}

/// The general category.
#[inline]
pub fn category(code: u32) -> Category
{
    class(code).category()
}

/// The canonical combining class.
#[inline]
pub fn combining_class(code: u32) -> u8
{
    class(code).combining_class()
}

/// The bidirectional class, or `None` for an unassigned code point.
#[inline]
pub fn bidi_class(code: u32) -> Option<Bidi>
{
    class(code).bidi_class()
}

/// Bidi_Mirrored: whether right-to-left text shows its mirror image.
#[inline]
pub fn is_mirrored(code: u32) -> bool
{
    class(code).is_mirrored()
}

/// Grapheme_Cluster_Break.
#[inline]
pub fn grapheme_break(code: u32) -> GraphemeBreak
{
    class(code).grapheme_break()
}

/// Indic_Conjunct_Break.
#[inline]
pub fn conjunct(code: u32) -> Conjunct
{
    class(code).conjunct()
}

/// Default_Ignorable_Code_Point.
#[inline]
pub fn is_default_ignorable(code: u32) -> bool
{
    class(code).is_default_ignorable()
}

/// Extended_Pictographic.
#[inline]
pub fn is_pictographic(code: u32) -> bool
{
    class(code).is_pictographic()
}

/// How many columns it takes in a terminal, by utf8proc's rules.
#[inline]
pub fn width(code: u32) -> u8
{
    class(code).width()
}

/// Whether East Asian text shows it in one column or two, depending on the context.
#[inline]
pub fn is_ambiguous(code: u32) -> bool
{
    class(code).is_ambiguous()
}

/// The simple upper case, which is the code point itself if it has none.
pub fn uppercase(code: u32) -> u32
{
    code.wrapping_add(TO_UPPER[case_class(code)])
}

/// The simple lower case, which is the code point itself if it has none.
pub fn lowercase(code: u32) -> u32
{
    code.wrapping_add(TO_LOWER[case_class(code)])
}

/// The simple title case. Without one it is the upper case.
pub fn titlecase(code: u32) -> u32
{
    code.wrapping_add(TO_TITLE[case_class(code)])
}

/// Uppercase.
pub fn is_uppercase(code: u32) -> bool
{
    IS_UPPERCASE[case_class(code)]
}

/// Lowercase.
pub fn is_lowercase(code: u32) -> bool
{
    IS_LOWERCASE[case_class(code)]
}

/// The tag of its compatibility mapping.
pub fn mapping_tag(code: u32) -> MappingTag
{
    if code >= 0x20000 {
        return MappingTag::NoTag;
    }
    // The first run that ends at `code` or later
    let mut low = 0;
    let mut high = 766;
    while low < high {
        let middle = (low + high) / 2;
        if TAG_RUN[middle] >> 5 < code {
            low = middle + 1;
        } else {
            high = middle;
        }
    }
    TAG[(TAG_RUN[low] & 31) as usize]
}
