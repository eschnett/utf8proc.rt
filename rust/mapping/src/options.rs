// Made from mapping/src/options.rt by tools/to_rust.py. Change that file, not this one.
//! What `map` does to a text.

/// A normalization form.
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Form {
    NoForm, Decomposed, Composed,
}

/// What a line break becomes: LF, CR LF, CR or NEL.
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Newlines {
    Kept, ToLineSeparator, ToParagraphSeparator, ToLineFeed,
}

/// The steps are in this order: `reject_unassigned`; `decompose_first`; `ignore`, `strip_unassigned`, `lump` and `strip_marks`; `fold` and the
/// decomposition, with the four before again; `newlines` and `strip_controls`; the order and the composition; `boundaries`.
#[derive(Clone, Copy)]
pub struct Options {
    pub form: Form,
    /// Uses compatibility mappings for the form, which lose formatting. Without a form this does nothing.
    pub compatibly: bool,
    /// Folds the case.
    pub fold: bool,
    /// Decomposes the text canonically (NFD) before the other steps change it. To compare texts without regard to case, use it with
    /// `fold` and a form, for both texts. That is the standard's canonical caseless match (D145), or with `compatibly` and `ignore`
    /// its match for identifiers (D147). It makes a difference only for texts with the Greek iota below a letter (U+0345).
    /// NFKC_Casefold is defined without it. The compatibility caseless match (D146) takes three calls, see docs/DIFFERENCES.md.
    pub decompose_first: bool,
    /// Removes the characters that are ignorable by default, such as the soft hyphen.
    pub ignore: bool,
    /// Removes unassigned characters.
    pub strip_unassigned: bool,
    /// Refuses a text with unassigned characters.
    pub reject_unassigned: bool,
    /// Removes marks, such as accents. Those in a letter such as `é` are only removed with a form.
    pub strip_marks: bool,
    /// Removes control characters. A tab, and a line break if `newlines` is `Kept`, becomes a space.
    pub strip_controls: bool,
    /// Replaces characters that look like an ASCII one by that one.
    pub lump: bool,
    pub newlines: Newlines,
    /// Puts a byte 0xFF before each grapheme cluster of the result.
    pub boundaries: bool,
}

impl Options {
    /// Every option is off, so `map` only checks that a text is UTF-8. Start from this, and name what you want:
    /// `Options { form: Form::Composed, ..Options::PLAIN }` gives NFC.
    pub const PLAIN: Options = Options {
        form: Form::NoForm,
        compatibly: false,
        fold: false,
        decompose_first: false,
        ignore: false,
        strip_unassigned: false,
        reject_unassigned: false,
        strip_marks: false,
        strip_controls: false,
        lump: false,
        newlines: Newlines::Kept,
        boundaries: false,
    };
}

/// Why a text can't be mapped.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Error {
    InvalidUtf8, Unassigned,
    /// Only from `finish`: the mapped text has a number that is no Unicode scalar value, so it has no UTF-8.
    NotScalar,
}
