// Made from composition/src/lib.rt by tools/to_rust.py. Change that file, not this one.
//! The characters that two characters compose to.

mod tables;

use tables::{FIRST, SECOND, SHIFT, SLOT};

const L_BASE: u32 = 0x1100;
const V_BASE: u32 = 0x1161;
const T_BASE: u32 = 0x11a7;
const S_BASE: u32 = 0xac00;

/// What the table has for two characters.
#[inline]
fn find(l: u32, c: u32) -> u64
{
    let mixed = l.wrapping_mul(FIRST).wrapping_add(c.wrapping_mul(SECOND));
    let slot = (mixed >> 8) + SHIFT[(mixed >> 24) as usize] as u32;
    SLOT[(slot % 1024) as usize]
}

/// The primary composite that has the canonical mapping `<l, c>`, or `None` if there is none.
#[inline]
pub fn pair(l: u32, c: u32) -> Option<u32>
{
    // No second character is below U+0300, or between U+309A and U+11000.
    if c < 0x300 || c > 0x309a && c < 0x11000 {
        return None;
    }
    if c >= V_BASE && c < V_BASE + 21 {
        if l >= L_BASE && l < L_BASE + 19 {
            return Some(S_BASE + ((l - L_BASE) * 21 + (c - V_BASE)) * 28);
        }
        return None;
    }
    if c > T_BASE && c < T_BASE + 28 {
        if l >= S_BASE && l < S_BASE + 11172 && (l - S_BASE) % 28 == 0 {
            return Some(l + (c - T_BASE));
        }
        return None;
    }
    let entry = find(l, c);
    if (entry & 0x1f_ffff) as u32 == l && (entry >> 21 & 0x1f_ffff) as u32 == c {
        return Some((entry >> 42) as u32);
    }
    None
}
