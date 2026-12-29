// Made from decomposition/src/lib.rt by tools/to_rust.py. Change that file, not this one.
//! The full decomposition of characters.

mod tables;

use tables::{INDEX, PAGE, UNITS};


/// The place in `UNITS` of a character's decompositions, or 0 if it has no mapping.
#[inline]
fn place_of(code: u32) -> usize
{
    if code >= 0x2fa40 {
        return 0;
    }
    let page = PAGE[(code >> 6) as usize] as usize;
    let low = (code & 0x3f) as usize;
    (INDEX[page * 16 + low / 4] >> (low % 4 * 16) & 0xffff) as usize
}

/// A code point in the low 21 bits. The bits above them are 0, except in the first unit of a character.
#[inline]
fn unit(at: usize) -> u32
{
    (UNITS[at / 2] >> (at % 2 * 32) & 0xffff_ffff) as u32
}

// Without `inline(always)`, Rust makes it a call in the loops over whole texts, which are then 5 to 10% slower.
/// Appends the full decomposition of a character: the canonical one, or the compatibility decomposition if it is `compatibly`.
#[inline(always)]
pub fn decompose(out: &mut Vec<u32>, code: u32, compatibly: bool)
{
    if code < 0xa0 {
        out.push(code);
        return;
    }
    if code >= 0xac00 && code < 0xd7a4 {
        let syllable = code - 0xac00;
        out.push(0x1100 + syllable / 588);
        out.push(0x1161 + syllable % 588 / 28);
        let last = syllable % 28;
        if last != 0 {
            out.push(0x11a7 + last);
        }
        return;
    }
    let place = place_of(code);
    if place == 0 {
        out.push(code);
        return;
    }
    // The lengths of both decompositions. The canonical one comes first. It has length 0 if it is the character itself, and
    // the other has length 0 if it is the same.
    let first = unit(place);
    let canonical = (first >> 21 & 7) as usize;
    let compatible = (first >> 24) as usize;
    let mut at = place;
    let mut count = canonical;
    if compatibly && compatible != 0 {
        at += canonical;
        count = compatible;
    }
    if count == 0 {
        out.push(code);
        return;
    }
    while count > 0 {
        out.push(unit(at) & 0x1f_ffff);
        at += 1;
        count -= 1;
    }
}

/// A quick check: if this is true, `decompose` keeps the character, with either value of `compatibly`. The contract says nothing about
/// `false`.
#[inline]
pub fn stays(code: u32) -> bool
{
    if code < 0xa0 {
        return true;
    }
    if code >= 0xac00 && code < 0xd7a4 {
        return false;
    }
    place_of(code) == 0
}
