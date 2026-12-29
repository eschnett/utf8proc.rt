// Made from tests/rattle_driver/src/main.rt by tools/to_rust.py. Change that file, not this one.
//! The test driver for our library. The protocol is in tests/protocol/README.md.
//!
//! Where the library has two ways to the same answer, the driver takes both. If they differ, it says so and ends with status 2,
//! as it does at a malformed request. So the tests reach every public function, though the protocol has few operations.

mod operations;
mod streams;
mod system;

use std::process;

use operations::Failure;
use streams::{Input, Output};

const PROPERTIES: u8 = 1;
const DECODE: u8 = 2;
const ENCODE: u8 = 3;
const BREAKS: u8 = 4;
const BREAKS_WITHOUT_STATE: u8 = 5;
const MAP: u8 = 6;
const DECOMPOSE: u8 = 7;
const MAP_BY_STEPS: u8 = 8;

/// The library doesn't have this operation.
const UNKNOWN_OPERATION: i32 = -100;

fn code_points(data: &[u8], codes: &mut Vec<u32>) -> Result<(), Failure> {
    if data.len() % 4 != 0 {
        return Err(Failure::new("code points whose length isn't a multiple of 4"));
    }
    codes.clear();
    let mut at = 0;
    while at < data.len() {
        codes.push(streams::number(data, at));
        at += 4;
    }
    Ok(())
}

fn serve(input: &mut Input, output: &mut Output) -> Result<(), Failure> {
    let mut head: Vec<u8> = Vec::new();
    let mut data: Vec<u8> = Vec::new();
    let mut codes: Vec<u32> = Vec::new();
    let mut result: Vec<u8> = Vec::new();
    loop {
        head.clear();
        input.take(9, &mut head, output)?;
        if head.len() == 0 {
            return Ok(());
        }
        if head.len() < 9 {
            return Err(Failure::new("a request ends too early"));
        }
        let operation = head[0];
        let options = streams::number(&head, 1);
        let length = streams::number(&head, 5) as usize;
        data.clear();
        input.take(length, &mut data, output)?;
        if data.len() < length {
            return Err(Failure::new("a request ends too early"));
        }

        if operation == PROPERTIES || operation == ENCODE || operation == BREAKS || operation == BREAKS_WITHOUT_STATE {
            code_points(&data, &mut codes)?;
        }
        result.clear();
        let status = match operation {
            PROPERTIES => operations::properties(&codes, &mut result)?,
            DECODE => operations::decode(&data, &mut result)?,
            ENCODE => operations::encode(&codes, &mut result)?,
            BREAKS => operations::breaks(&codes, &mut result)?,
            BREAKS_WITHOUT_STATE => operations::breaks_without_state(&codes, &mut result),
            MAP => operations::map(&data, options, &mut result)?,
            DECOMPOSE => operations::decompose(&data, options, &mut result, false)?,
            MAP_BY_STEPS => operations::decompose(&data, options, &mut result, true)?,
            _ => UNKNOWN_OPERATION,
        };
        output.answer(status, &result)?;
    }
}

fn main() {
    let mut input = Input::new();
    let mut output = Output::new();
    let mut outcome = serve(&mut input, &mut output);
    // The answers before a mistake are still right.
    let flushed = output.flush();
    if outcome.is_ok() {
        outcome = flushed;
    }
    if let Err(failure) = outcome {
        eprintln!("driver: {}", failure.message);
        process::exit(2);
    }
}
