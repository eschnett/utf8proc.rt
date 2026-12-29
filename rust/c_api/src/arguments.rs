//! From C's arguments to ours, and back

use std::ffi::{c_int, c_uint, c_void, CStr};
use std::panic::{self, AssertUnwindSafe};
use std::{ptr, slice};

use mapping::options::{Error, Form, Newlines, Options};

// ---- The numbers of utf8proc.h

pub const NO_MEMORY: isize = -1;
pub const OVERFLOW: isize = -2;
pub const INVALID_UTF8: isize = -3;
pub const NOT_ASSIGNED: isize = -4;
pub const INVALID_OPTIONS: isize = -5;
pub const INVALID_ARGUMENT: isize = -6;

pub const NULL_TERMINATED: c_uint = 1 << 0;
pub const STABLE: c_uint = 1 << 1;
pub const COMPAT: c_uint = 1 << 2;
pub const COMPOSE: c_uint = 1 << 3;
pub const DECOMPOSE: c_uint = 1 << 4;
pub const IGNORE: c_uint = 1 << 5;
const REJECT_UNASSIGNED: c_uint = 1 << 6;
const NEWLINE_TO_LINE_SEPARATOR: c_uint = 1 << 7;
const NEWLINE_TO_PARAGRAPH_SEPARATOR: c_uint = 1 << 8;
const STRIP_CONTROLS: c_uint = 1 << 9;
pub const CASEFOLD: c_uint = 1 << 10;
const BOUNDARIES: c_uint = 1 << 11;
const LUMP: c_uint = 1 << 12;
const STRIP_MARKS: c_uint = 1 << 13;
const STRIP_UNASSIGNED: c_uint = 1 << 14;
const DECOMPOSE_FIRST: c_uint = 1 << 15;

/// Like the C library, it ignores bits that have no meaning. With both forms, COMPOSE counts.
pub fn options(bits: c_uint) -> Options {
    let has = |bit| bits & bit != 0;
    Options {
        form: if has(COMPOSE) {
            Form::Composed
        } else if has(DECOMPOSE) {
            Form::Decomposed
        } else {
            Form::NoForm
        },
        compatibly: has(COMPAT),
        fold: has(CASEFOLD),
        decompose_first: has(DECOMPOSE_FIRST),
        ignore: has(IGNORE),
        strip_unassigned: has(STRIP_UNASSIGNED),
        reject_unassigned: has(REJECT_UNASSIGNED),
        strip_marks: has(STRIP_MARKS),
        strip_controls: has(STRIP_CONTROLS),
        lump: has(LUMP),
        newlines: match (has(NEWLINE_TO_LINE_SEPARATOR), has(NEWLINE_TO_PARAGRAPH_SEPARATOR)) {
            (false, false) => Newlines::Kept,
            (true, false) => Newlines::ToLineSeparator,
            (false, true) => Newlines::ToParagraphSeparator,
            (true, true) => Newlines::ToLineFeed,
        },
        boundaries: has(BOUNDARIES),
    }
}

/// For the functions that take a text. As in the C library, both forms at once are an error, and so is STRIPMARK without one.
pub fn checked_options(bits: c_uint) -> Result<Options, isize> {
    match bits & (COMPOSE | DECOMPOSE) {
        0 if bits & STRIP_MARKS != 0 => Err(INVALID_OPTIONS),
        both if both == COMPOSE | DECOMPOSE => Err(INVALID_OPTIONS),
        _ => Ok(options(bits)),
    }
}

pub fn checked(result: Result<Vec<u8>, Error>) -> Result<Vec<u8>, isize> {
    result.map_err(|error| match error {
        Error::InvalidUtf8 => INVALID_UTF8,
        Error::Unassigned => NOT_ASSIGNED,
        // Only a function of the caller can give a number that isn't a character, and `given_characters` refuses it.
        Error::NotScalar => NOT_ASSIGNED,
    })
}

// ---- Texts and lists that the caller has

/// # Safety
/// `str` has `strlen` bytes, or with NULLTERM a zero byte, and nothing changes them while the result is in use.
pub unsafe fn given_text<'a>(str: *const u8, strlen: isize, bits: c_uint) -> Result<&'a [u8], isize> {
    if str.is_null() {
        return if strlen == 0 && bits & NULL_TERMINATED == 0 { Ok(&[]) } else { Err(INVALID_ARGUMENT) };
    }
    if bits & NULL_TERMINATED != 0 {
        // SAFETY: the caller promises the zero byte.
        return Ok(unsafe { CStr::from_ptr(str.cast()) }.to_bytes());
    }
    let length = usize::try_from(strlen).map_err(|_| INVALID_ARGUMENT)?;
    // SAFETY: the caller promises these bytes.
    Ok(unsafe { slice::from_raw_parts(str, length) })
}

/// The bytes to look at for the first character of a text of unknown length, and how many they are. It reads no more than utf8proc does: it
/// stops at a byte that doesn't belong to the character.
///
/// # Safety
/// `str` has the bytes of its first character, or ends with a byte that can't be part of it. It isn't null.
pub unsafe fn first_bytes(str: *const u8) -> ([u8; 4], usize) {
    let mut bytes = [0; 4];
    // SAFETY: there is at least one byte.
    bytes[0] = unsafe { *str };
    let length = match bytes[0] {
        0xc2..=0xdf => 2,
        0xe0..=0xef => 3,
        0xf0..=0xf4 => 4,
        _ => 1,
    };
    let mut count = 1;
    while count < length {
        // SAFETY: the bytes before it all belong to the character, so this one does too, or it is the one that ends the text.
        bytes[count] = unsafe { *str.add(count) };
        count += 1;
        if bytes[count - 1] & 0xc0 != 0x80 {
            break;
        }
    }
    (bytes, count)
}

pub type Custom = Option<unsafe extern "C" fn(i32, *mut c_void) -> i32>;

/// The characters of a text after a function of the caller has changed them, if there is one. It is called once for each.
///
/// # Safety
/// The function can be called with any character and `data`.
pub unsafe fn given_characters(text: &[u8], custom: Custom, data: *mut c_void) -> Result<Vec<u32>, isize> {
    let mut codes = utf8::decode_all(text).ok_or(INVALID_UTF8)?;
    if let Some(function) = custom {
        for code in &mut codes {
            // SAFETY: the caller promises it.
            *code = unsafe { function(*code as i32, data) } as u32;
            if utf8::size(*code) == 0 {
                return Err(NOT_ASSIGNED);
            }
        }
    }
    Ok(codes)
}

/// # Safety
/// `buffer` has `length` numbers, which only the result uses while it exists.
pub unsafe fn ours<'a>(buffer: *mut i32, length: isize) -> Result<&'a mut [u32], isize> {
    let length = usize::try_from(length).map_err(|_| INVALID_ARGUMENT)?;
    if length == 0 {
        return Ok(&mut []);
    }
    if buffer.is_null() || !buffer.is_aligned() {
        return Err(INVALID_ARGUMENT);
    }
    if length > isize::MAX as usize / 4 {
        return Err(OVERFLOW);
    }
    // SAFETY: the caller promises these numbers. `i32` and `u32` have the same size, and every pattern of bits is a `u32`.
    Ok(unsafe { slice::from_raw_parts_mut(buffer.cast(), length) })
}

// ---- Results

/// Copies as many numbers as there is room for, and gives how many there are.
///
/// # Safety
/// `buffer` has room for `size` numbers, or `size` is 0.
pub unsafe fn give_code_points(codes: &[u32], buffer: *mut i32, size: isize) -> isize {
    let Ok(size) = usize::try_from(size) else { return INVALID_ARGUMENT };
    if size > 0 {
        if buffer.is_null() || !buffer.is_aligned() {
            return INVALID_ARGUMENT;
        }
        // SAFETY: the caller promises the room, and `codes` is a list of our own.
        unsafe { ptr::copy_nonoverlapping(codes.as_ptr().cast(), buffer, codes.len().min(size)) };
    }
    codes.len() as isize
}

extern "C" {
    fn malloc(size: usize) -> *mut c_void;
    pub fn free(ptr: *mut c_void);
}

/// A copy with a zero byte after it, in memory from `malloc`, as utf8proc.h promises
pub fn give(text: &[u8]) -> Result<*mut u8, isize> {
    // SAFETY: a `Vec` has at most isize::MAX bytes, so the size is right, and there is room for the text and the zero byte.
    unsafe {
        let place: *mut u8 = malloc(text.len() + 1).cast();
        if place.is_null() {
            return Err(NO_MEMORY);
        }
        ptr::copy_nonoverlapping(text.as_ptr(), place, text.len());
        *place.add(text.len()) = 0;
        Ok(place)
    }
}

/// The only panic in the library is that of a `Vec` that would be larger than the address space allows. That can happen on 32-bit machines.
pub fn without_overflow(work: impl FnOnce() -> Result<isize, isize>) -> isize {
    match panic::catch_unwind(AssertUnwindSafe(work)) {
        Ok(Ok(length)) => length,
        Ok(Err(error)) => error,
        Err(_) => OVERFLOW,
    }
}

// The interface uses C's `int` for characters, which has 32 bits wherever utf8proc works.
const _: () = assert!(c_int::BITS == 32);
