// Made from graphemes/src/lib.rt by tools/to_rust.py. Change that file, not this one.
//! Extended grapheme clusters: what a reader takes for one character, such as a letter with its accents, a flag or a family of emoji.

mod tables;

use tables::{NEXT, NUMBER, STATE};

/// Reads a text character by character, and tells where a grapheme cluster begins.
#[derive(Clone, Copy)]
pub struct Breaker {
    state: u8,
}

impl Breaker {
    /// Before the first character of a text.
    pub fn new() -> Breaker
    {
        Breaker { state: 0 }
    }

    /// Whether a cluster begins before the next character, `code`.
    #[inline]
    pub fn next(&mut self, code: u32) -> bool
    {
        let entry = NEXT[self.state as usize * 32 + unicode::class(code).break_kind() as usize];
        self.state = entry & 0x7f;
        entry >= 0x80
    }

    /// What it has read as a number, for a program that can't keep a `Breaker`. It is 0 only before the first character. The
    /// numbers are those that utf8proc has for its state, except that some are 0x300 larger. A caller shouldn't rely on that.
    #[inline]
    pub fn number(self) -> u32
    {
        NUMBER[self.state as usize] as u32
    }

    /// Goes on from where a breaker had this number. Any other number counts as the start of a text, or as utf8proc understands it.
    #[inline]
    pub fn resume(number: u32) -> Breaker
    {
        if number >= 0x400 {
            return Breaker { state: 0 };
        }
        Breaker { state: STATE[(number / 256 * 32 + number % 32) as usize] }
    }
}

/// Stands for the start of a grapheme cluster in a list of characters. It is no code point.
pub const MARK: u32 = 0xffff_ffff;

/// Puts a `MARK` before each character that begins a cluster. The breaker has read what is before the text, and goes on.
pub fn mark(codes: &[u32], breaker: &mut Breaker) -> Vec<u32>
{
    let mut out: Vec<u32> = Vec::new();
    for code in codes {
        if breaker.next(*code) {
            out.push(MARK);
        }
        out.push(*code);
    }
    out
}

/// For each character of a text, whether a cluster begins before it. The first is always `true`.
pub fn breaks(codes: &[u32]) -> Vec<bool>
{
    let mut breaker = Breaker::new();
    let mut out: Vec<bool> = Vec::new();
    for code in codes {
        out.push(breaker.next(*code));
    }
    out
}

/// Whether there is a break between two characters, if nothing is before them.
pub fn is_break_between(first: u32, second: u32) -> bool
{
    let mut breaker = Breaker::new();
    breaker.next(first);
    breaker.next(second)
}
