// Made from utf8/src/lib.rt by tools/to_rust.py. Change that file, not this one.
//! UTF-8.

/// The byte at `at`, or 0 past the end, which is no part of a longer sequence.
#[inline(always)]
fn byte_at(text: &[u8], at: usize) -> u32
{
    if at < text.len() { text[at] as u32 } else { 0 }
}

/// The character that starts at `at` and its length in bytes, or `None` if no well-formed sequence starts there.
#[inline]
pub fn first(text: &[u8], at: usize) -> Option<(u32, usize)>
{
    let a = text[at] as u32;
    if a < 0x80 {
        return Some((a, 1));
    }
    if a < 0xc2 || a > 0xf4 {
        return None;
    }
    let b = byte_at(text, at + 1);
    if b < 0x80 || b > 0xbf {
        return None;
    }
    if a < 0xe0 {
        return Some(((a - 0xc0) * 0x40 + (b - 0x80), 2));
    }
    let c = byte_at(text, at + 2);
    if c < 0x80 || c > 0xbf {
        return None;
    }
    if a < 0xf0 {
        let code = (a - 0xe0) * 0x1000 + (b - 0x80) * 0x40 + (c - 0x80);
        if code < 0x800 || code >= 0xd800 && code < 0xe000 {
            return None;
        }
        return Some((code, 3));
    }
    let d = byte_at(text, at + 3);
    if d < 0x80 || d > 0xbf {
        return None;
    }
    let code = (a - 0xf0) * 0x40000 + (b - 0x80) * 0x1000 + (c - 0x80) * 0x40 + (d - 0x80);
    if code < 0x10000 || code >= 0x110000 {
        return None;
    }
    Some((code, 4))
}

/// How many bytes a character takes, or 0 for a number that isn't a scalar value, such as a surrogate.
#[inline]
pub fn size(code: u32) -> usize
{
    if code < 0x80 {
        1
    } else if code < 0x800 {
        2
    } else if code < 0x10000 {
        if code >= 0xd800 && code < 0xe000 { 0 } else { 3 }
    } else if code < 0x110000 {
        4
    } else {
        0
    }
}

/// Writes a character at `at`, and gives how many bytes that took. A number that isn't a scalar value takes 0. There has to be
/// room for four bytes.
#[inline]
pub fn write(out: &mut [u8], at: usize, code: u32) -> usize
{
    if code < 0x800 {
        if code < 0x80 {
            out[at] = code as u8;
            return 1;
        }
        out[at] = (0xc0 | code / 0x40) as u8;
        out[at + 1] = (0x80 | code % 0x40) as u8;
        return 2;
    }
    if code >= 0x10000 {
        if code >= 0x110000 {
            return 0;
        }
        out[at] = (0xf0 | code / 0x40000) as u8;
        out[at + 1] = (0x80 | code / 0x1000 % 0x40) as u8;
        out[at + 2] = (0x80 | code / 0x40 % 0x40) as u8;
        out[at + 3] = (0x80 | code % 0x40) as u8;
        return 4;
    }
    if code >= 0xd800 && code < 0xe000 {
        return 0;
    }
    out[at] = (0xe0 | code / 0x1000) as u8;
    out[at + 1] = (0x80 | code / 0x40 % 0x40) as u8;
    out[at + 2] = (0x80 | code % 0x40) as u8;
    3
}

/// Appends a character. For a number that isn't a scalar value, such as a surrogate, it does nothing and gives `false`.
#[inline]
pub fn push(out: &mut Vec<u8>, code: u32) -> bool
{
    if code < 0x800 {
        if code < 0x80 {
            out.push(code as u8);
            return true;
        }
        out.push((0xc0 | code / 0x40) as u8);
        out.push((0x80 | code % 0x40) as u8);
        return true;
    }
    if code >= 0x10000 {
        if code >= 0x110000 {
            return false;
        }
        out.push((0xf0 | code / 0x40000) as u8);
        out.push((0x80 | code / 0x1000 % 0x40) as u8);
        out.push((0x80 | code / 0x40 % 0x40) as u8);
        out.push((0x80 | code % 0x40) as u8);
        return true;
    }
    if code >= 0xd800 && code < 0xe000 {
        return false;
    }
    out.push((0xe0 | code / 0x1000) as u8);
    out.push((0x80 | code / 0x40 % 0x40) as u8);
    out.push((0x80 | code % 0x40) as u8);
    true
}

/// Like `push`, but it writes surrogates too, in three bytes. UTF-8 has no surrogates, so the result isn't well-formed then. It gives
/// `false` for a number that is no code point.
#[inline]
pub fn push_code_point(out: &mut Vec<u8>, code: u32) -> bool
{
    if code >= 0xd800 && code < 0xe000 {
        out.push(0xed);
        out.push((0x80 | code / 0x40 % 0x40) as u8);
        out.push((0x80 | code % 0x40) as u8);
        return true;
    }
    push(out, code)
}

/// Like `write`, but it writes surrogates too, in three bytes. UTF-8 has no surrogates, so the result isn't well-formed then.
#[inline]
pub fn write_code_point(out: &mut [u8], at: usize, code: u32) -> usize
{
    if code >= 0xd800 && code < 0xe000 {
        out[at] = 0xed;
        out[at + 1] = (0x80 | code / 0x40 % 0x40) as u8;
        out[at + 2] = (0x80 | code % 0x40) as u8;
        return 3;
    }
    write(out, at, code)
}

/// How much room a new list should have at first, if it gets up to `most` numbers for each of `length` others. For a short text that is
/// enough, so it needs a single piece of memory. For a long one it is little, and the list grows when needed.
// In Rattle, loops get slower if this is inlined into their function. tools/to_rust.py leaves the attribute out, since Rust is better without.
pub fn room(length: usize, most: usize) -> usize
{
    if length < 256 { length * most } else { 1024 }
}

/// The characters of a text, or `None` if it isn't well-formed.
pub fn decode_all(text: &[u8]) -> Option<Vec<u32>>
{
    let mut codes: Vec<u32> = Vec::with_capacity(room(text.len(), 1));
    let mut at = 0;
    while at < text.len() {
        let Some((code, length)) = first(text, at) else { return None };
        codes.push(code);
        at += length;
    }
    Some(codes)
}

/// The text of some characters, or `None` if one of them isn't a scalar value.
pub fn encode_all(codes: &[u32]) -> Option<Vec<u8>>
{
    let mut out: Vec<u8> = Vec::with_capacity(room(codes.len(), 4));
    for code in codes {
        if !push(&mut out, *code) {
            return None;
        }
    }
    Some(out)
}
