// Made from tests/rattle_driver/src/streams.rt by tools/to_rust.py. Change that file, not this one.
//! Standard input and output, with buffers.

use crate::operations::Failure;
use crate::system;

const SIZE: usize = 1 << 16;

/// A little-endian number of four bytes.
pub fn number(data: &[u8], at: usize) -> u32 {
    data[at] as u32 | (data[at + 1] as u32) << 8 | (data[at + 2] as u32) << 16 | (data[at + 3] as u32) << 24
}

pub fn push_number(out: &mut Vec<u8>, value: u32) {
    out.push(value as u8);
    out.push((value >> 8) as u8);
    out.push((value >> 16) as u8);
    out.push((value >> 24) as u8);
}

pub struct Input {
    buffer: Vec<u8>,
    at: usize,
    end: usize,
}

impl Input {
    pub fn new() -> Input {
        let mut buffer: Vec<u8> = Vec::new();
        buffer.resize(SIZE, 0);
        Input { buffer, at: 0, end: 0 }
    }

    /// Appends the next `count` bytes, or fewer if the input ends. `out` grows with what really comes, so a wrong length in a
    /// request can't use up the memory.
    pub fn take(&mut self, count: usize, out: &mut Vec<u8>, output: &mut Output) -> Result<(), Failure> {
        let mut left = count;
        while left > 0 {
            if self.at == self.end {
                // The tests may wait for the answers before they send more.
                output.flush()?;
                self.at = 0;
                self.end = 0;
                match system::read(&mut self.buffer) {
                    Some(0) => return Ok(()),
                    Some(got) => self.end = got,
                    None => return Err(Failure::new("can't read the requests")),
                }
            }
            let part = left.min(self.end - self.at);
            out.extend_from_slice(&self.buffer[self.at..self.at + part]);
            self.at += part;
            left -= part;
        }
        Ok(())
    }
}

pub struct Output {
    waiting: Vec<u8>,
}

impl Output {
    pub fn new() -> Output {
        Output { waiting: Vec::new() }
    }

    pub fn answer(&mut self, status: i32, data: &[u8]) -> Result<(), Failure> {
        if data.len() > u32::MAX as usize {
            return Err(Failure::new("the answer is too long for the protocol"));
        }
        push_number(&mut self.waiting, status as u32);
        push_number(&mut self.waiting, data.len() as u32);
        self.waiting.extend_from_slice(data);
        if self.waiting.len() >= SIZE { self.flush() } else { Ok(()) }
    }

    pub fn flush(&mut self) -> Result<(), Failure> {
        let written = system::write(&self.waiting);
        self.waiting.clear();
        if written { Ok(()) } else { Err(Failure::new("can't write the answer")) }
    }
}
