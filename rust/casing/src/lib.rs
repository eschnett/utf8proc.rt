// Made from casing/src/lib.rt by tools/to_rust.py. Change that file, not this one.
//! Case conversion and case folding of characters.

mod tables;

use tables::{CLASS, PAGE, SEQUENCE, SHIFT};


/// How a character folds: a place in `SHIFT`, or behind that one in `SEQUENCE`.
#[inline]
fn class_of(code: u32) -> usize
{
    CLASS[PAGE[(code >> 6) as usize] as usize * 64 + (code & 0x3f) as usize] as usize
}

/// Appends the full case folding of a character: the mappings with the status C or F in CaseFolding.txt. It has one to three
/// characters. A character without one stays.
pub fn fold(out: &mut Vec<u32>, code: u32)
{
    if code < 0x80 {
        out.push(if code >= 0x41 && code <= 0x5a { code + 32 } else { code });
        return;
    }
    // Nothing folds from the end of Coptic to the start of Cyrillic Extended-B, which has CJK, nor after Adlam.
    if code >= 0x2d00 && code < 0xa640 || code >= 0x1e940 {
        out.push(code);
        return;
    }
    let class = class_of(code);
    if class < 102 {
        out.push(code.wrapping_add(SHIFT[class]));
        return;
    }
    let sequence = SEQUENCE[class - 102];
    out.push((sequence & 0x1f_ffff) as u32);
    out.push((sequence >> 21 & 0x1f_ffff) as u32);
    let third = (sequence >> 42) as u32;
    if third != 0 {
        out.push(third);
    }
}

/// A quick check: if this is true, `fold` keeps the character. The contract says nothing about `false`.
#[inline]
pub fn is_folded(code: u32) -> bool
{
    if code < 0x80 {
        return !(code >= 0x41 && code <= 0x5a);
    }
    if code >= 0x2d00 && code < 0xa640 || code >= 0x1e940 {
        return true;
    }
    class_of(code) == 0
}

/// The upper case. This is Unicode's simple mapping, except that ß becomes ẞ.
#[inline]
pub fn to_upper(code: u32) -> u32
{
    if code == 0xdf { 0x1e9e } else { unicode::uppercase(code) }
}

/// The title case. This is Unicode's simple mapping, except that ß becomes ẞ.
#[inline]
pub fn to_title(code: u32) -> u32
{
    if code == 0xdf { 0x1e9e } else { unicode::titlecase(code) }
}
