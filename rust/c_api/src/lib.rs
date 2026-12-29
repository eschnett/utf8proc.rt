//! utf8proc's C functions, as include/utf8proc.h declares them.
//!
//! The proofs don't reach this crate. So it has as little logic as possible: it checks the arguments, turns pointers into slices, calls the
//! library, and copies the result. What it can check, it checks: null and misaligned pointers, negative lengths, numbers that are no
//! characters, and options that exclude each other. It can't see if a pointer, a length or a missing zero byte is wrong. The comments
//! that begin with SAFETY say what the caller has to promise.
#![deny(unsafe_op_in_unsafe_fn)]

mod arguments;
mod property;

use std::ffi::{c_char, c_int, c_uint, c_void};
use std::{ptr, slice};

use graphemes::Breaker;
use mapping::options::Options;
use property::Property;
use unicode::types::Conjunct;

use arguments::{
    checked, checked_options, give, give_code_points, given_characters, given_text, options, ours, without_overflow, Custom, COMPAT, COMPOSE,
    DECOMPOSE, CASEFOLD, IGNORE, INVALID_ARGUMENT, INVALID_OPTIONS, INVALID_UTF8, NOT_ASSIGNED, NO_MEMORY, NULL_TERMINATED, OVERFLOW, STABLE,
};

// ---- About the library

#[no_mangle]
pub extern "C" fn utf8proc_version() -> *const c_char {
    b"2.13.0\0".as_ptr().cast()
}

#[no_mangle]
pub extern "C" fn utf8proc_unicode_version() -> *const c_char {
    b"18.0.0\0".as_ptr().cast()
}

#[no_mangle]
pub extern "C" fn utf8proc_errmsg(errcode: isize) -> *const c_char {
    let message: &'static [u8] = match errcode {
        NO_MEMORY => b"Memory for processing UTF-8 data could not be allocated.\0",
        OVERFLOW => b"UTF-8 string is too long to be processed.\0",
        INVALID_UTF8 => b"Invalid UTF-8 string\0",
        NOT_ASSIGNED => b"Unassigned Unicode code point found in UTF-8 string.\0",
        INVALID_OPTIONS => b"Invalid options for UTF-8 processing chosen.\0",
        INVALID_ARGUMENT => b"Invalid argument, such as a null pointer or a negative length.\0",
        _ => b"An unknown error occurred while processing UTF-8 data.\0",
    };
    message.as_ptr().cast()
}

const fn sequence_lengths() -> [i8; 256] {
    let mut table = [0; 256];
    let mut byte = 0;
    while byte < 256 {
        table[byte] = match byte {
            0x00..=0x7f => 1,
            0xc0..=0xdf => 2,
            0xe0..=0xef => 3,
            0xf0..=0xf7 => 4,
            _ => 0,
        };
        byte += 1;
    }
    table
}

#[no_mangle]
pub static utf8proc_utf8class: [i8; 256] = sequence_lengths();

// ---- Characters. A negative number becomes one above all code points, so it counts as unassigned.

#[no_mangle]
pub extern "C" fn utf8proc_codepoint_valid(codepoint: i32) -> bool {
    utf8::size(codepoint as u32) != 0
}

#[no_mangle]
pub extern "C" fn utf8proc_get_property(codepoint: i32) -> *const Property {
    property::of(codepoint as u32)
}

#[no_mangle]
pub extern "C" fn utf8proc_tolower(c: i32) -> i32 {
    unicode::lowercase(c as u32) as i32
}

#[no_mangle]
pub extern "C" fn utf8proc_toupper(c: i32) -> i32 {
    casing::to_upper(c as u32) as i32
}

#[no_mangle]
pub extern "C" fn utf8proc_totitle(c: i32) -> i32 {
    casing::to_title(c as u32) as i32
}

#[no_mangle]
pub extern "C" fn utf8proc_islower(c: i32) -> c_int {
    unicode::is_lowercase(c as u32) as c_int
}

#[no_mangle]
pub extern "C" fn utf8proc_isupper(c: i32) -> c_int {
    unicode::is_uppercase(c as u32) as c_int
}

#[no_mangle]
pub extern "C" fn utf8proc_charwidth(codepoint: i32) -> c_int {
    unicode::width(codepoint as u32) as c_int
}

#[no_mangle]
pub extern "C" fn utf8proc_charwidth_ambiguous(codepoint: i32) -> bool {
    unicode::is_ambiguous(codepoint as u32)
}

/// The enum `Category` has the order of utf8proc_category_t.
#[no_mangle]
pub extern "C" fn utf8proc_category(codepoint: i32) -> c_uint {
    unicode::category(codepoint as u32) as c_uint
}

#[no_mangle]
pub extern "C" fn utf8proc_category_string(codepoint: i32) -> *const c_char {
    static NAMES: [[u8; 3]; 30] = [
        *b"Cn\0", *b"Lu\0", *b"Ll\0", *b"Lt\0", *b"Lm\0", *b"Lo\0", *b"Mn\0", *b"Mc\0", *b"Me\0", *b"Nd\0", *b"Nl\0", *b"No\0", *b"Pc\0",
        *b"Pd\0", *b"Ps\0", *b"Pe\0", *b"Pi\0", *b"Pf\0", *b"Po\0", *b"Sm\0", *b"Sc\0", *b"Sk\0", *b"So\0", *b"Zs\0", *b"Zl\0", *b"Zp\0",
        *b"Cc\0", *b"Cf\0", *b"Cs\0", *b"Co\0",
    ];
    NAMES[unicode::category(codepoint as u32) as usize].as_ptr().cast()
}

// ---- One character of UTF-8

/// # Safety
/// `str` has `strlen` bytes. If `strlen` is negative, it has those of its first character, or ends with a byte that can't be part of it,
/// such as a zero byte. `codepoint_ref` can be written, unless it is null.
#[no_mangle]
pub unsafe extern "C" fn utf8proc_iterate(str: *const u8, strlen: isize, codepoint_ref: *mut i32) -> isize {
    if codepoint_ref.is_null() || !codepoint_ref.is_aligned() {
        return INVALID_ARGUMENT;
    }
    let (code, status) = if strlen == 0 {
        (-1, 0)
    } else if str.is_null() {
        (-1, INVALID_ARGUMENT)
    } else {
        let place;
        let text = if strlen > 0 {
            // SAFETY: the caller promises these bytes.
            unsafe { slice::from_raw_parts(str, strlen as usize) }
        } else {
            // SAFETY: the same promise
            place = unsafe { arguments::first_bytes(str) };
            &place.0[..place.1]
        };
        match utf8::first(text, 0) {
            Some((code, length)) => (code as i32, length as isize),
            None => (-1, INVALID_UTF8),
        }
    };
    // SAFETY: the caller promises it, and it isn't null.
    unsafe { *codepoint_ref = code };
    status
}

/// # Safety
/// `dst` has room for four bytes, unless it is null.
#[no_mangle]
pub unsafe extern "C" fn utf8proc_encode_char(codepoint: i32, dst: *mut u8) -> isize {
    if dst.is_null() {
        return 0;
    }
    let mut bytes = [0; 4];
    let length = utf8::write_code_point(&mut bytes, 0, codepoint as u32);
    // It writes only the bytes of the character. For a known number of them the compiler needs no call of `memcpy`.
    // SAFETY: there is room for four bytes, and `bytes` is new.
    unsafe {
        match length {
            0 => {}
            1 => *dst = bytes[0],
            2 => ptr::copy_nonoverlapping(bytes.as_ptr(), dst, 2),
            3 => ptr::copy_nonoverlapping(bytes.as_ptr(), dst, 3),
            _ => ptr::copy_nonoverlapping(bytes.as_ptr(), dst, 4),
        }
    }
    length as isize
}

// ---- Grapheme clusters

/// Without a state only the two characters count, and GB9c doesn't apply, as in Unicode 8.
#[no_mangle]
pub extern "C" fn utf8proc_grapheme_break(codepoint1: i32, codepoint2: i32) -> bool {
    let (first, second) = (codepoint1 as u32, codepoint2 as u32);
    graphemes::is_break_between(first, second)
        || unicode::conjunct(first) == Conjunct::Linker && unicode::conjunct(second) == Conjunct::Consonant
}

/// # Safety
/// `state` can be read and written, unless it is null.
#[no_mangle]
pub unsafe extern "C" fn utf8proc_grapheme_break_stateful(codepoint1: i32, codepoint2: i32, state: *mut i32) -> bool {
    if state.is_null() || !state.is_aligned() {
        return utf8proc_grapheme_break(codepoint1, codepoint2);
    }
    // SAFETY: the caller promises it, and it isn't null.
    let before = unsafe { *state };
    let mut breaker = Breaker::resume(before as u32);
    if before == 0 {
        breaker.next(codepoint1 as u32);
    }
    let result = breaker.next(codepoint2 as u32);
    // SAFETY: the same
    unsafe { *state = breaker.number() as i32 };
    result
}

// ---- The steps of `utf8proc_map`

/// # Safety
/// `dst` has room for `bufsize` numbers, or `bufsize` is 0. `last_boundclass` can be read and written, unless it is null.
#[no_mangle]
pub unsafe extern "C" fn utf8proc_decompose_char(codepoint: i32, dst: *mut i32, bufsize: isize, bits: c_uint, last_boundclass: *mut i32) -> isize {
    let code = codepoint as u32;
    let o = options(bits);
    if code >= 0x110000 || o.reject_unassigned && mapping::has_unassigned(&[code]) {
        return NOT_ASSIGNED;
    }
    if !last_boundclass.is_null() && !last_boundclass.is_aligned() {
        return INVALID_ARGUMENT;
    }
    // Most characters stay as they are, and then there is no need for lists.
    if !o.boundaries && mapping::stays(code, o) {
        // SAFETY: the caller promises the room.
        return unsafe { give_code_points(&[code], dst, bufsize) };
    }
    let mut parts = mapping::decompose(vec![code], o);
    if o.boundaries {
        let mut breaker = Breaker::new();
        if !last_boundclass.is_null() {
            // SAFETY: the caller promises it, and it isn't null.
            breaker = Breaker::resume(unsafe { *last_boundclass } as u32);
        }
        parts = graphemes::mark(&parts, &mut breaker);
        if !last_boundclass.is_null() {
            // SAFETY: the same
            unsafe { *last_boundclass = breaker.number() as i32 };
        }
    }
    // SAFETY: the caller promises the room.
    unsafe { give_code_points(&parts, dst, bufsize) }
}

/// # Safety
/// As for `utf8proc_decompose_custom`
#[no_mangle]
pub unsafe extern "C" fn utf8proc_decompose(str: *const u8, strlen: isize, buffer: *mut i32, bufsize: isize, bits: c_uint) -> isize {
    // SAFETY: the same promise
    unsafe { utf8proc_decompose_custom(str, strlen, buffer, bufsize, bits, None, ptr::null_mut()) }
}

/// # Safety
/// `str` has `strlen` bytes, or with NULLTERM a zero byte. `buffer` has room for `bufsize` numbers, or `bufsize` is 0. `custom_func`
/// can be called with any character and `custom_data`, and returns.
#[no_mangle]
pub unsafe extern "C" fn utf8proc_decompose_custom(
    str: *const u8, strlen: isize, buffer: *mut i32, bufsize: isize, bits: c_uint, custom_func: Custom, custom_data: *mut c_void,
) -> isize {
    without_overflow(|| {
        let o = checked_options(bits)?;
        // SAFETY: the same promise
        let codes = unsafe { given_characters(given_text(str, strlen, bits)?, custom_func, custom_data)? };
        if o.reject_unassigned && mapping::has_unassigned(&codes) {
            return Err(NOT_ASSIGNED);
        }
        let mut parts = mapping::decompose(codes, o);
        if o.boundaries {
            parts = graphemes::mark(&parts, &mut Breaker::new());
        }
        // SAFETY: the caller promises the room.
        Ok(unsafe { give_code_points(&parts, buffer, bufsize) })
    })
}

/// # Safety
/// `buffer` has `length` numbers, which can be written.
#[no_mangle]
pub unsafe extern "C" fn utf8proc_normalize_utf32(buffer: *mut i32, length: isize, bits: c_uint) -> isize {
    without_overflow(|| {
        // SAFETY: the same promise. Nothing else uses the numbers during this call.
        let place = unsafe { ours(buffer, length)? };
        let result = mapping::renormalize(place.to_vec(), options(bits));
        // It never gets longer. If it did, this would stop it.
        place.get_mut(..result.len()).ok_or(OVERFLOW)?.copy_from_slice(&result);
        Ok(result.len() as isize)
    })
}

/// # Safety
/// `buffer` has `length` numbers and one byte more, which can be written.
#[no_mangle]
pub unsafe extern "C" fn utf8proc_reencode(buffer: *mut i32, length: isize, bits: c_uint) -> isize {
    without_overflow(|| {
        if buffer.is_null() {
            return Err(INVALID_ARGUMENT);
        }
        let o = options(bits);
        // SAFETY: the same promise. Nothing else uses the numbers during this call.
        let place = unsafe { ours(buffer, length)? };
        let room = 4 * place.len();
        let text = mapping::write_loosely(&mapping::renormalize(place.to_vec(), o), o.boundaries);
        if text.len() > room {
            return Err(OVERFLOW);
        }
        // SAFETY: `buffer` has `room` bytes and one more, and `text` is new.
        unsafe {
            ptr::copy_nonoverlapping(text.as_ptr(), buffer.cast(), text.len());
            *buffer.cast::<u8>().add(text.len()) = 0;
        }
        Ok(text.len() as isize)
    })
}

// ---- Whole texts

/// # Safety
/// As for `utf8proc_map_custom`
#[no_mangle]
pub unsafe extern "C" fn utf8proc_map(str: *const u8, strlen: isize, dstptr: *mut *mut u8, bits: c_uint) -> isize {
    // SAFETY: the same promise
    unsafe { utf8proc_map_custom(str, strlen, dstptr, bits, None, ptr::null_mut()) }
}

/// # Safety
/// `str` has `strlen` bytes, or with NULLTERM a zero byte. `dstptr` can be written, unless it is null. `custom_func` can be called with
/// any character and `custom_data`, and returns.
#[no_mangle]
pub unsafe extern "C" fn utf8proc_map_custom(
    str: *const u8, strlen: isize, dstptr: *mut *mut u8, bits: c_uint, custom_func: Custom, custom_data: *mut c_void,
) -> isize {
    if dstptr.is_null() || !dstptr.is_aligned() {
        return INVALID_ARGUMENT;
    }
    // SAFETY: the caller promises it, and it isn't null.
    unsafe { *dstptr = ptr::null_mut() };
    without_overflow(|| {
        let o: Options = checked_options(bits)?;
        // SAFETY: the same promise
        let text = unsafe { given_text(str, strlen, bits)? };
        let result = if custom_func.is_none() {
            checked(mapping::map(text, o))?
        } else {
            // SAFETY: the same promise
            checked(mapping::finish(unsafe { given_characters(text, custom_func, custom_data)? }, o))?
        };
        let place = give(&result)?;
        // SAFETY: as above
        unsafe { *dstptr = place };
        Ok(result.len() as isize)
    })
}

/// # Safety
/// `str` ends with a zero byte, unless it is null.
unsafe fn form(str: *const u8, bits: c_uint) -> *mut u8 {
    let mut result = ptr::null_mut();
    // SAFETY: the same promise. If there is an error, `result` stays null.
    unsafe { utf8proc_map(str, 0, &mut result, NULL_TERMINATED | STABLE | bits) };
    result
}

/// # Safety
/// `str` ends with a zero byte, unless it is null.
#[no_mangle]
pub unsafe extern "C" fn utf8proc_NFD(str: *const u8) -> *mut u8 {
    // SAFETY: the same promise
    unsafe { form(str, DECOMPOSE) }
}

/// # Safety
/// `str` ends with a zero byte, unless it is null.
#[no_mangle]
pub unsafe extern "C" fn utf8proc_NFC(str: *const u8) -> *mut u8 {
    // SAFETY: the same promise
    unsafe { form(str, COMPOSE) }
}

/// # Safety
/// `str` ends with a zero byte, unless it is null.
#[no_mangle]
pub unsafe extern "C" fn utf8proc_NFKD(str: *const u8) -> *mut u8 {
    // SAFETY: the same promise
    unsafe { form(str, DECOMPOSE | COMPAT) }
}

/// # Safety
/// `str` ends with a zero byte, unless it is null.
#[no_mangle]
pub unsafe extern "C" fn utf8proc_NFKC(str: *const u8) -> *mut u8 {
    // SAFETY: the same promise
    unsafe { form(str, COMPOSE | COMPAT) }
}

/// # Safety
/// `str` ends with a zero byte, unless it is null.
#[no_mangle]
pub unsafe extern "C" fn utf8proc_NFKC_Casefold(str: *const u8) -> *mut u8 {
    // SAFETY: the same promise
    unsafe { form(str, COMPOSE | COMPAT | CASEFOLD | IGNORE) }
}

/// # Safety
/// `ptr` comes from one of these functions and isn't free yet, or it is null.
#[no_mangle]
pub unsafe extern "C" fn utf8proc_free(ptr: *mut u8) {
    // SAFETY: the same promise. All results come from `malloc`.
    unsafe { arguments::free(ptr.cast()) }
}
