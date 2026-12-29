// Made from mapping/src/lib.rt by tools/to_rust.py. Change that file, not this one.
//! Maps a text: normalization, case folding, and replacing or removing characters.

pub mod options;

use graphemes::{Breaker, MARK};
use options::{Error, Form, Newlines, Options};
use unicode::types::Category;

// ---- `ignore`, `strip_unassigned`, `lump` and `strip_marks`

fn is_mark(category: Category) -> bool
{
    match category {
        Category::Mn | Category::Mc | Category::Me => true,
        _ => false,
    }
}

fn is_unassigned(category: Category) -> bool
{
    match category {
        Category::Cn => true,
        _ => false,
    }
}

/// The ASCII character that one of these looks like. Another character stays.
fn look_up(code: u32) -> u32
{
    if code < 0x2bc || code > 0x3009 {
        code
    } else if code == 0x2018 || code == 0x2019 || code == 0x2bc || code == 0x2c8 {
        0x27
    } else if code == 0x2212 {
        0x2d
    } else if code == 0x2044 || code == 0x2215 {
        0x2f
    } else if code == 0x2236 {
        0x3a
    } else if code == 0x2039 || code == 0x2329 || code == 0x3008 {
        0x3c
    } else if code == 0x203a || code == 0x232a || code == 0x3009 {
        0x3e
    } else if code == 0x2216 {
        0x5c
    } else if code == 0x2c4 || code == 0x2c6 || code == 0x2038 || code == 0x2303 {
        0x5e
    } else if code == 0x2cd {
        0x5f
    } else if code == 0x2cb {
        0x60
    } else if code == 0x2223 {
        0x7c
    } else if code == 0x223c {
        0x7e
    } else {
        code
    }
}

fn to_feed(newlines: Newlines) -> bool
{
    match newlines {
        Newlines::ToLineFeed => true,
        _ => false,
    }
}

fn lump(code: u32, category: Category, newlines: Newlines) -> u32
{
    match category {
        Category::Zs => 0x20,
        Category::Pd => 0x2d,
        Category::Pc => 0x5f,
        Category::Zl | Category::Zp => if to_feed(newlines) { 0x0a } else { code },
        _ => look_up(code),
    }
}

// Without this, `clean_all` is slower, since `is_clean` calls the two functions too.
#[inline(always)]
fn is_removed(code: u32, o: Options) -> bool
{
    o.ignore && unicode::is_default_ignorable(code) || o.strip_unassigned && is_unassigned(unicode::category(code))
}

#[inline(always)]
fn replaced(code: u32, o: Options) -> u32
{
    if o.lump { lump(code, unicode::category(code), o.newlines) } else { code }
}

fn clean_one(out: &mut Vec<u32>, code: u32, o: Options)
{
    let replacement = replaced(code, o);
    if is_removed(code, o) || o.strip_marks && is_mark(unicode::category(replacement)) {
        return;
    }
    out.push(replacement);
}

fn clean_all(codes: &[u32], o: Options) -> Vec<u32>
{
    let mut out: Vec<u32> = Vec::with_capacity(utf8::room(codes.len(), 1));
    for code in codes {
        clean_one(&mut out, *code, o);
    }
    out
}

fn clean(codes: Vec<u32>, o: Options) -> Vec<u32>
{
    if o.ignore || o.strip_unassigned || o.lump || o.strip_marks { clean_all(&codes, o) } else { codes }
}

// ---- `fold` and the decomposition

fn has_form(form: Form) -> bool
{
    match form {
        Form::NoForm => false,
        _ => true,
    }
}

fn fold_all(codes: &[u32]) -> Vec<u32>
{
    let mut out: Vec<u32> = Vec::with_capacity(utf8::room(codes.len(), 1));
    for code in codes {
        casing::fold(&mut out, *code);
    }
    out
}

fn split_all(codes: &[u32], compatibly: bool) -> Vec<u32>
{
    let mut out: Vec<u32> = Vec::with_capacity(utf8::room(codes.len(), 3));
    for code in codes {
        decomposition::decompose(&mut out, *code, compatibly);
    }
    out
}

fn round(codes: Vec<u32>, o: Options) -> Vec<u32>
{
    let folded = if o.fold { fold_all(&codes) } else { codes };
    let split = if has_form(o.form) { split_all(&folded, o.compatibly) } else { folded };
    clean(split, o)
}

fn are_folded(codes: &[u32]) -> bool
{
    for code in codes {
        if !casing::is_folded(*code) {
            return false;
        }
    }
    true
}

fn replace(codes: Vec<u32>, o: Options) -> Vec<u32>
{
    let first = round(clean(codes, o), o);
    if !(o.fold && has_form(o.form)) {
        return first;
    }
    // In most texts nothing folds any more, and then the second round changes nothing.
    if are_folded(&first) {
        return first;
    }
    clean(split_all(&fold_all(&first), o.compatibly), o)
}

// ---- `newlines` and `strip_controls`

fn is_newline(code: u32, strip_controls: bool) -> bool
{
    code == 0x0a || code == 0x0d || code == 0x85 || strip_controls && (code == 0x0b || code == 0x0c)
}

fn newline_to(newlines: Newlines) -> u32
{
    match newlines {
        Newlines::Kept => 0x20,
        Newlines::ToLineSeparator => 0x2028,
        Newlines::ToParagraphSeparator => 0x2029,
        Newlines::ToLineFeed => 0x0a,
    }
}

fn is_kept(newlines: Newlines) -> bool
{
    match newlines {
        Newlines::Kept => true,
        _ => false,
    }
}

fn convert_all(codes: &[u32], o: Options) -> Vec<u32>
{
    let newline = newline_to(o.newlines);
    let mut out: Vec<u32> = Vec::with_capacity(utf8::room(codes.len(), 1));
    let mut index = 0;
    while index < codes.len() {
        let code = codes[index];
        index += 1;
        // Most characters are no control.
        if code >= 0x20 && code < 0x7f || code >= 0xa0 {
            out.push(code);
            continue;
        }
        if code == 0x0d && index < codes.len() && codes[index] == 0x0a {
            continue;
        }
        if is_newline(code, o.strip_controls) {
            out.push(newline);
            continue;
        }
        if !o.strip_controls {
            out.push(code);
            continue;
        }
        if code == 0x09 {
            out.push(0x20);
        }
    }
    out
}

fn convert(codes: Vec<u32>, o: Options) -> Vec<u32>
{
    if o.strip_controls || !is_kept(o.newlines) { convert_all(&codes, o) } else { codes }
}

// ---- The whole

fn put_in_form(codes: Vec<u32>, form: Form) -> Vec<u32>
{
    let mut codes = codes;
    match form {
        Form::NoForm => codes,
        Form::Decomposed => {
            normalization::order(&mut codes);
            codes
        }
        Form::Composed => {
            normalization::order(&mut codes);
            normalization::compose(&mut codes);
            codes
        }
    }
}

/// Maps the characters of a text. It doesn't look at `reject_unassigned` and `boundaries`.
pub fn map_codes(codes: Vec<u32>, o: Options) -> Vec<u32>
{
    let start = if o.decompose_first { normalization::decompose(&codes, false) } else { codes };
    put_in_form(convert(replace(start, o), o), o.form)
}

/// Whether a text has unassigned characters.
pub fn has_unassigned(codes: &[u32]) -> bool
{
    for code in codes {
        if is_unassigned(unicode::category(*code)) {
            return true;
        }
    }
    false
}

fn write_marked(codes: &[u32]) -> Option<Vec<u8>>
{
    let mut out: Vec<u8> = Vec::with_capacity(utf8::room(codes.len(), 4));
    let mut breaker = Breaker::new();
    for code in codes {
        if breaker.next(*code) {
            out.push(0xff);
        }
        if !utf8::push(&mut out, *code) {
            return None;
        }
    }
    Some(out)
}

fn write(codes: &[u32], o: Options) -> Option<Vec<u8>>
{
    if o.boundaries { write_marked(codes) } else { utf8::encode_all(codes) }
}

/// Maps characters, and writes the result as UTF-8. With this a caller can change the characters of a text first, as with
/// utf8proc's `utf8proc_map_custom`.
pub fn finish(codes: Vec<u32>, o: Options) -> Result<Vec<u8>, Error>
{
    if o.reject_unassigned && has_unassigned(&codes) {
        return Err(Error::Unassigned);
    }
    let result = map_codes(codes, o);
    match write(&result, o) {
        Some(text) => Ok(text),
        None => Err(Error::NotScalar),
    }
}

/// Whether these options don't change ASCII, except for its case.
fn keeps_ascii(o: Options) -> bool
{
    !o.lump && !o.strip_controls && !o.boundaries && is_kept(o.newlines)
}

/// An ASCII text, in lower case if `fold`. Both work on whole words at a time.
fn copy_ascii(text: &[u8], fold: bool) -> Vec<u8>
{
    let mut out: Vec<u8> = Vec::new();
    out.extend_from_slice(text);
    if fold {
        out.make_ascii_lowercase();
    }
    out
}

/// Maps a text.
pub fn map(text: &[u8], o: Options) -> Result<Vec<u8>, Error>
{
    if keeps_ascii(o) && text.is_ascii() {
        return Ok(copy_ascii(text, o.fold));
    }
    match utf8::decode_all(text) {
        Some(codes) => finish(codes, o),
        None => Err(Error::InvalidUtf8),
    }
}

// ---- The same in separate steps, as utf8proc's functions have them: `decompose`, `graphemes::mark` if clusters are to be marked,
// `renormalize` and `write_loosely`.

/// The first steps of `map_codes`: all but `newlines`, `strip_controls` and the composition. With a form, the marks are in order.
pub fn decompose(codes: Vec<u32>, o: Options) -> Vec<u32>
{
    let start = if o.decompose_first { normalization::decompose(&codes, false) } else { codes };
    let mut out = replace(start, o);
    if has_form(o.form) {
        normalization::order(&mut out);
    }
    out
}

/// Whether these steps keep a character: `ignore`, `strip_unassigned`, `lump` and `strip_marks`.
fn is_clean(code: u32, o: Options) -> bool
{
    !is_removed(code, o) && replaced(code, o) == code && !(o.strip_marks && is_mark(unicode::category(code)))
}

/// A quick check for a single character, which needs no lists: if this is true, `decompose` keeps it. The contract says nothing about
/// `false`.
pub fn stays(code: u32, o: Options) -> bool
{
    if o.fold && !casing::is_folded(code) {
        return false;
    }
    if (o.decompose_first || has_form(o.form)) && !decomposition::stays(code) {
        return false;
    }
    is_clean(code, o)
}

/// Whether `decompose` only decomposes characters and puts the marks in order.
fn only_splits(o: Options) -> bool
{
    has_form(o.form) && !(o.fold || o.ignore || o.strip_unassigned || o.lump || o.strip_marks || o.decompose_first)
}

/// The same as `decompose` for a single character, but faster if there is a form and no option that changes characters.
pub fn decompose_one(code: u32, o: Options) -> Vec<u32>
{
    if only_splits(o) {
        // The marks of a single character are in order already. Few characters have more than 4 parts.
        let mut out: Vec<u32> = Vec::with_capacity(4);
        decomposition::decompose(&mut out, code, o.compatibly);
        return out;
    }
    let mut codes: Vec<u32> = Vec::with_capacity(1);
    codes.push(code);
    decompose(codes, o)
}

/// Whether `strip_controls` removes a character.
fn is_stripped(code: u32, o: Options) -> bool
{
    o.strip_controls && (code < 0x20 || code >= 0x7f && code < 0xa0) && code != 0x09 && !is_newline(code, true)
}

fn unmark_all(codes: &[u32], o: Options) -> Vec<u32>
{
    let mut out: Vec<u32> = Vec::with_capacity(utf8::room(codes.len(), 1));
    let mut index = 0;
    while index < codes.len() {
        let code = codes[index];
        index += 1;
        if code == MARK && index < codes.len() && is_stripped(codes[index], o) {
            continue;
        }
        out.push(code);
    }
    out
}

/// Removes the `MARK` before each character that `strip_controls` removes, since that is a cluster of its own.
fn unmark(codes: Vec<u32>, o: Options) -> Vec<u32>
{
    if o.boundaries && o.strip_controls { unmark_all(&codes, o) } else { codes }
}

/// The other steps of `map_codes`: `newlines` and `strip_controls`, the order of the marks and the composition. The characters may
/// have a `MARK` before each cluster if `o` has `boundaries`. Nothing composes across one, nor across another number that is no code point.
pub fn renormalize(codes: Vec<u32>, o: Options) -> Vec<u32>
{
    put_in_form(convert(unmark(codes, o), o), o.form)
}

/// Writes any list of numbers: a code point as in UTF-8, also a surrogate, and with `boundaries` a `MARK` as the byte 0xFF. It leaves
/// out other numbers.
pub fn write_loosely(codes: &[u32], boundaries: bool) -> Vec<u8>
{
    let mut out: Vec<u8> = Vec::with_capacity(utf8::room(codes.len(), 4));
    for code in codes {
        if !utf8::push_code_point(&mut out, *code) && boundaries && *code == MARK {
            out.push(0xff);
        }
    }
    out
}
