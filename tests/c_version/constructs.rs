//! Runs constructs/src/lib.rt in Rust. constructs.c does the same in C. Both have to print the same.
#![allow(dead_code, unused_assignments)]
#[path = "constructs/src/lib.rt"]
mod constructs;

fn main() {
    let mut state = 88172645463325252u64;
    let mut next = || { state ^= state << 13; state ^= state >> 7; state ^= state << 17; (state >> 32) as u32 };
    let mut sum = 0u64;
    for i in 0..300000 {
        let length = 3 + next() % 17;
        let codes: Vec<u32> = (0..length).map(|_| match next() % 4 { 0 => next(), 1 => next() % 1200, 2 => 0xffffffff - next() % 32, _ => next() % 16 }).collect();
        let mut out = Vec::new();
        constructs::all(&codes, &mut out);
        for code in out { sum = (sum ^ code as u64).wrapping_mul(0x100000001b3); sum ^= sum >> 29; }
        if i % 1000 == 999 { println!("{} {sum:016x}", i / 1000) }
    }
}
