//! Reading and writing. This is tests/rattle_driver/src/system.rt with the names of Rust's library, written by hand.

use std::io::{self, ErrorKind, Read, Write};

/// Reads some bytes from standard input, and gives how many: 0 at its end, or `None` if it can't.
pub fn read(buffer: &mut [u8]) -> Option<usize> {
    loop {
        match io::stdin().lock().read(buffer) {
            Ok(got) => return Some(got),
            Err(error) if error.kind() == ErrorKind::Interrupted => continue,
            Err(_) => return None,
        }
    }
}

/// Writes all bytes to standard output, or gives `false`.
pub fn write(data: &[u8]) -> bool {
    let mut output = io::stdout().lock();
    output.write_all(data).and_then(|()| output.flush()).is_ok()
}
