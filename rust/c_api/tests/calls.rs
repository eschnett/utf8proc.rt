//! Calls every function of the C interface as a C program would. tests/c_api has the thorough tests. These are for Miri, which finds undefined
//! behaviour, also on machines that aren't here: `cargo +nightly miri test -p c_api --target s390x-unknown-linux-gnu`. All memory has
//! exactly the size that the functions need, so Miri notices every access outside of it.

use std::ffi::{c_void, CStr};
use std::{mem, ptr, slice};

use utf8proc::*;

const NULLTERM: u32 = 1 << 0;
const COMPAT: u32 = 1 << 2;
const COMPOSE: u32 = 1 << 3;
const DECOMPOSE: u32 = 1 << 4;
const IGNORE: u32 = 1 << 5;
const REJECTNA: u32 = 1 << 6;
const NLF2LS: u32 = 1 << 7;
const STRIPCC: u32 = 1 << 9;
const CASEFOLD: u32 = 1 << 10;
const CHARBOUND: u32 = 1 << 11;
const LUMP: u32 = 1 << 12;
const STRIPMARK: u32 = 1 << 13;
const STRIPNA: u32 = 1 << 14;
const DECOMPOSE_FIRST: u32 = 1 << 15;

const INVALID_UTF8: isize = -3;
const NOT_ASSIGNED: isize = -4;
const INVALID_OPTIONS: isize = -5;
const INVALID_ARGUMENT: isize = -6;

/// Takes over a result of the library, and looks for its zero byte.
fn taken(result: *mut u8, length: isize) -> Vec<u8> {
    assert!(!result.is_null() && length >= 0);
    unsafe {
        let bytes = slice::from_raw_parts(result, length as usize + 1).to_vec();
        utf8proc_free(result);
        assert_eq!(bytes[length as usize], 0);
        bytes[..length as usize].to_vec()
    }
}

fn map(text: &[u8], options: u32) -> Result<Vec<u8>, isize> {
    let mut result = ptr::null_mut();
    let length = unsafe { utf8proc_map(text.as_ptr(), text.len() as isize, &mut result, options) };
    if length < 0 {
        assert!(result.is_null());
        return Err(length);
    }
    Ok(taken(result, length))
}

fn string(text: *const i8) -> &'static str {
    unsafe { CStr::from_ptr(text.cast()) }.to_str().unwrap()
}

#[test]
fn about_the_library() {
    assert_eq!(string(utf8proc_version().cast()), "2.13.0");
    assert_eq!(string(utf8proc_unicode_version().cast()), "18.0.0");
    for error in -8..2 {
        assert!(!string(utf8proc_errmsg(error).cast()).is_empty());
    }
    assert_eq!(utf8proc_utf8class.iter().map(|&n| n as i32).sum::<i32>(), 128 + 2 * 32 + 3 * 16 + 4 * 8);
}

#[test]
fn characters() {
    assert_eq!(string(utf8proc_category_string(0x41).cast()), "Lu");
    assert_eq!(string(utf8proc_category_string(-1).cast()), "Cn");
    assert_eq!(string(utf8proc_category_string(0x10fffd).cast()), "Co");
    assert_eq!((utf8proc_category(0x301), utf8proc_charwidth(0x4e00), utf8proc_charwidth_ambiguous(0xa1)), (6, 2, true));
    assert_eq!((utf8proc_toupper(0xdf), utf8proc_tolower(0xc9), utf8proc_totitle(0x1c6), utf8proc_toupper(-5)), (0x1e9e, 0xe9, 0x1c5, -5));
    assert_eq!((utf8proc_islower(0x61), utf8proc_isupper(0x61), utf8proc_islower(i32::MIN)), (1, 0, 0));
    assert!(utf8proc_codepoint_valid(0x10ffff) && !utf8proc_codepoint_valid(0xd800) && !utf8proc_codepoint_valid(-1));
    let mut bytes = [0xaa; 4];
    unsafe {
        assert_eq!((utf8proc_encode_char(0xe9, bytes.as_mut_ptr()), bytes), (2, [0xc3, 0xa9, 0xaa, 0xaa]));
        assert_eq!((utf8proc_encode_char(0xd800, bytes.as_mut_ptr()), bytes), (3, [0xed, 0xa0, 0x80, 0xaa]));
        assert_eq!((utf8proc_encode_char(-1, bytes.as_mut_ptr()), utf8proc_encode_char(0x41, ptr::null_mut())), (0, 0));
    }
}

/// The bytes that a C compiler gives a `utf8proc_property_t` with the values of U+0301: clang 14 for x86-64 and for s390x. For i686, ARM, RISC-V
/// and MSVC they are the same as for x86-64, and for PowerPC as for s390x.
const LITTLE_ENDIAN: [u8; 24] = [
    0x06, 0x00, 0xe6, 0x00, 0x0e, 0x00, 0x00, 0x00, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0x83, 0x40, 0xc5, 0x00, 0x00,
];
const BIG_ENDIAN: [u8; 24] = [
    0x00, 0x06, 0x00, 0xe6, 0x00, 0x0e, 0x00, 0x00, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xc1, 0x02, 0x17, 0x00, 0x00,
];

#[test]
fn records() {
    let bytes = |code| unsafe { slice::from_raw_parts(utf8proc_get_property(code).cast::<u8>(), mem::size_of_val(&*utf8proc_get_property(code))) };
    assert_eq!(bytes(0x301), if cfg!(target_endian = "big") { BIG_ENDIAN } else { LITTLE_ENDIAN });
    assert_eq!(utf8proc_get_property(-1), utf8proc_get_property(0x110000));
    for code in (0..0x110000).step_by(0x3fd) {
        assert_eq!(bytes(code).len(), 24);
    }
}

#[test]
fn reading_characters() {
    let read = |text: &[u8], length: isize| {
        let mut code = 7;
        (unsafe { utf8proc_iterate(text.as_ptr(), length, &mut code) }, code)
    };
    assert_eq!(read(b"a", -1), (1, 0x61));
    assert_eq!(read(b"a", 0), (0, -1));
    // These end where the character ends, or before it does.
    assert_eq!(read("é".as_bytes(), -1), (2, 0xe9));
    assert_eq!(read("😀".as_bytes(), -1), (4, 0x1f600));
    assert_eq!(read(b"\xf0\x9f\x98\0", -1), (INVALID_UTF8, -1));
    assert_eq!(read(b"\xf0\0", -1), (INVALID_UTF8, -1));
    assert_eq!(read(b"\xff", -1), (INVALID_UTF8, -1));
    assert_eq!(read(b"\xe0\x80\x80", -1), (INVALID_UTF8, -1));
    assert_eq!(read(b"\xe4\xb8", 2), (INVALID_UTF8, -1));
    assert_eq!(read("中".as_bytes(), 3), (3, 0x4e2d));
    unsafe {
        let mut code = 7;
        assert_eq!((utf8proc_iterate(ptr::null(), 1, &mut code), code), (INVALID_ARGUMENT, -1));
        assert_eq!(utf8proc_iterate(b"a".as_ptr(), 1, ptr::null_mut()), INVALID_ARGUMENT);
    }
}

#[test]
fn grapheme_breaks() {
    let breaks = |codes: &[i32]| {
        let mut state = 0;
        codes.windows(2).map(|pair| unsafe { utf8proc_grapheme_break_stateful(pair[0], pair[1], &mut state) }).collect::<Vec<bool>>()
    };
    assert_eq!(breaks(&[0x1f1e8, 0x1f1e6, 0x1f1e9, 0x1f1ea, 0x61]), [false, true, false, true]);
    assert_eq!(breaks(&[0x1f468, 0x301, 0x200d, 0x1f91d, 0x200d, 0x1f468]), [false; 5]);
    assert_eq!(breaks(&[0x915, 0x94d, 0x924, 0x915, 0x0d, 0x0a, 0x301]), [false, false, true, true, false, true]);
    assert!(!utf8proc_grapheme_break(0x61, 0x301) && utf8proc_grapheme_break(0x94d, 0x915));
    assert!(unsafe { utf8proc_grapheme_break_stateful(0x61, 0x62, ptr::null_mut()) });
}

#[test]
fn whole_texts() {
    assert_eq!(map("e\u{301}\u{fb01}".as_bytes(), COMPOSE), Ok("é\u{fb01}".into()));
    assert_eq!(map("e\u{301}\u{fb01}".as_bytes(), COMPOSE | COMPAT), Ok("éfi".into()));
    assert_eq!(map("Crème".as_bytes(), COMPOSE | STRIPMARK | CASEFOLD), Ok("creme".into()));
    assert_eq!(map("한\u{1}a".as_bytes(), DECOMPOSE | CHARBOUND | STRIPCC), Ok(b"\xff\xe1\x84\x92\xe1\x85\xa1\xe1\x86\xab\xffa".to_vec()));
    assert_eq!(map(b"a\0b", 0), Ok(b"a\0b".to_vec()));
    assert_eq!(map(b"a\0b", NULLTERM), Ok(b"a".to_vec()));
    assert_eq!(map(b"", COMPOSE), Ok(vec![]));
    assert_eq!(map(b"\xff", 0), Err(INVALID_UTF8));
    assert_eq!(map("\u{378}".as_bytes(), REJECTNA), Err(NOT_ASSIGNED));
    assert_eq!(map(b"a", COMPOSE | DECOMPOSE), Err(INVALID_OPTIONS));
    assert_eq!(map(b"a", STRIPMARK), Err(INVALID_OPTIONS));
    let equal = CASEFOLD | DECOMPOSE | DECOMPOSE_FIRST;
    assert_eq!(map("α\u{345}\u{301}".as_bytes(), equal), map("α\u{301}\u{345}".as_bytes(), equal));
    type Form = unsafe extern "C" fn(*const u8) -> *mut u8;
    let forms: [(Form, &str); 5] = [
        (utf8proc_NFC, "É\u{fb01}\u{ad}"), (utf8proc_NFD, "E\u{301}\u{fb01}\u{ad}"), (utf8proc_NFKC, "Éfi\u{ad}"), (utf8proc_NFKD, "E\u{301}fi\u{ad}"),
        (utf8proc_NFKC_Casefold, "éfi"),
    ];
    for (form, expected) in forms {
        let result = unsafe { form("É\u{fb01}\u{ad}\0".as_ptr()) };
        assert_eq!(taken(result, expected.len() as isize), expected.as_bytes());
        assert!(unsafe { form(ptr::null()) }.is_null() && unsafe { form(b"\xff\0".as_ptr()) }.is_null());
    }
    unsafe {
        let mut result = ptr::null_mut();
        assert_eq!(utf8proc_map(ptr::null(), 0, &mut result, NULLTERM), INVALID_ARGUMENT);
        assert_eq!(utf8proc_map(b"a".as_ptr(), -1, &mut result, 0), INVALID_ARGUMENT);
        assert_eq!(utf8proc_map(b"a".as_ptr(), 1, ptr::null_mut(), 0), INVALID_ARGUMENT);
        let empty = utf8proc_map(ptr::null(), 0, &mut result, 0);
        assert_eq!(taken(result, empty), b"");
        utf8proc_free(ptr::null_mut());
    }
}

unsafe extern "C" fn next(code: i32, calls: *mut c_void) -> i32 {
    unsafe { *calls.cast::<i32>() += 1 };
    if code == 0x7a { 0xd800 } else { code + 1 }
}

#[test]
fn a_function_of_the_caller() {
    let call = |text: &[u8]| unsafe {
        let (mut result, mut calls) = (ptr::null_mut(), 0);
        let data: *mut c_void = (&raw mut calls).cast();
        let length = utf8proc_map_custom(text.as_ptr(), text.len() as isize, &mut result, COMPOSE, Some(next), data);
        (if length < 0 { Err(length) } else { Ok(taken(result, length)) }, calls)
    };
    assert_eq!(call("HAL\u{300}".as_bytes()), (Ok("IBḾ".into()), 4));
    assert_eq!(call(b"z"), (Err(NOT_ASSIGNED), 1));
    let mut calls = 0;
    let data: *mut c_void = (&raw mut calls).cast();
    assert_eq!(unsafe { utf8proc_decompose_custom(b"z".as_ptr(), 1, ptr::null_mut(), 0, 0, Some(next), data) }, NOT_ASSIGNED);
}

#[test]
fn step_by_step() {
    let text = "한e\u{323}\u{301}\r\n\u{2}x";
    for options in [0, COMPOSE, DECOMPOSE | COMPAT, STRIPCC | NLF2LS | COMPOSE, CHARBOUND, CHARBOUND | STRIPCC | COMPOSE] {
        unsafe {
            let (start, size) = (text.as_ptr(), text.len() as isize);
            let length = utf8proc_decompose(start, size, ptr::null_mut(), 0, options);
            // Too small: it writes no more than there is room for.
            let mut small = vec![0i32; length as usize - 1];
            assert_eq!(utf8proc_decompose(start, size, small.as_mut_ptr(), length - 1, options), length);
            // One byte more than the numbers need, and no more. `Vec<i32>` can't do that, so this is memory from the allocator.
            let layout = std::alloc::Layout::from_size_align(4 * length as usize + 1, 4).unwrap();
            let buffer: *mut i32 = std::alloc::alloc(layout).cast();
            assert_eq!(utf8proc_decompose(start, size, buffer, length, options), length);
            let end = utf8proc_reencode(buffer, length, options);
            assert!(end >= 0 && *buffer.cast::<u8>().add(end as usize) == 0);
            let result = slice::from_raw_parts(buffer.cast::<u8>(), end as usize).to_vec();
            std::alloc::dealloc(buffer.cast(), layout);
            assert_eq!(Ok(result), map(text.as_bytes(), options), "options {options:#x}");
        }
    }
    let mut codes = [0x41, 0x301, -1, 0x42, 0x110000, 0x301];
    unsafe {
        assert_eq!(utf8proc_normalize_utf32(codes.as_mut_ptr(), 6, COMPOSE), 5);
        assert_eq!(codes[..5], [0xc1, -1, 0x42, 0x110000, 0x301]);
        assert_eq!(utf8proc_normalize_utf32(ptr::null_mut(), 1, COMPOSE), INVALID_ARGUMENT);
        assert_eq!(utf8proc_reencode(codes.as_mut_ptr(), -1, COMPOSE), INVALID_ARGUMENT);
        let mut full = [0x10ffff; 3];
        let mut bytes = [0i32; 4];
        bytes[..3].copy_from_slice(&full);
        assert_eq!(utf8proc_reencode(bytes.as_mut_ptr(), 3, 0), 12);
        assert_eq!(utf8proc_normalize_utf32(full.as_mut_ptr(), 3, 0), 3);
    }
}

#[test]
fn one_character() {
    let parts = |code, options, size: usize, state: *mut i32| {
        let mut buffer = vec![0; size];
        let place = if size == 0 { ptr::null_mut() } else { buffer.as_mut_ptr() };
        (unsafe { utf8proc_decompose_char(code, place, size as isize, options, state) }, buffer)
    };
    assert_eq!(parts(0x1e69, DECOMPOSE, 3, ptr::null_mut()), (3, vec![0x73, 0x323, 0x307]));
    assert_eq!(parts(0x1e69, DECOMPOSE, 2, ptr::null_mut()), (3, vec![0x73, 0x323]));
    assert_eq!(parts(0x1e69, DECOMPOSE, 0, ptr::null_mut()), (3, vec![]));
    assert_eq!(parts(-1, 0, 1, ptr::null_mut()).0, NOT_ASSIGNED);
    let mut state = 0;
    assert_eq!(parts(0x1f1e8, CHARBOUND, 2, &mut state), (2, vec![-1, 0x1f1e8]));
    assert_eq!(parts(0x1f1e6, CHARBOUND, 2, &mut state), (1, vec![0x1f1e6, 0]));
    assert_eq!(parts(0x1f1e9, CHARBOUND, 2, &mut state), (2, vec![-1, 0x1f1e9]));
}

/// `utf8proc_decompose_char` has a shorter way for characters that stay as they are. It has to agree with `utf8proc_decompose`.
#[test]
fn one_character_like_a_text() {
    let step = if cfg!(miri) { 0x4b57 } else { 1 };
    for options in 0..1u32 << 7 {
        // COMPAT, the forms, IGNORE, CASEFOLD, LUMP, and DECOMPOSE_FIRST or STRIPNA
        let has = |bit: u32, option: u32| if options >> bit & 1 == 1 { option } else { 0 };
        let mut bits = has(0, COMPAT) | has(1, DECOMPOSE) | has(2, IGNORE) | has(3, CASEFOLD) | has(4, LUMP) | has(5, DECOMPOSE_FIRST) | has(6, STRIPNA);
        if bits & DECOMPOSE != 0 && bits & LUMP != 0 {
            bits |= STRIPMARK;
        }
        // All characters that decompose or fold are below U+30000.
        for code in (0..0x30000).step_by(step).filter(|&code| utf8proc_codepoint_valid(code)) {
            let mut text = [0; 4];
            let (mut one, mut all) = ([0; 24], [0; 24]);
            let (count, expected) = unsafe {
                let length = utf8proc_encode_char(code, text.as_mut_ptr());
                (
                    utf8proc_decompose_char(code, one.as_mut_ptr(), 24, bits, ptr::null_mut()),
                    utf8proc_decompose(text.as_ptr(), length, all.as_mut_ptr(), 24, bits),
                )
            };
            assert_eq!((count, one), (expected, all), "U+{code:04X}, options {bits:#x}");
        }
    }
}
