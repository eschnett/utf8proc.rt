// Made from tests/rattle_driver/src/operations.rt by tools/to_rust.py. Change that file, not this one.
//! The operations of the protocol.

use graphemes::Breaker;
use mapping::options::{Error, Form, Newlines, Options};
use unicode::types::GraphemeBreak;

use crate::streams::push_number;

const INVALID_UTF8: i32 = -3;
const NOT_ASSIGNED: i32 = -4;
const INVALID_OPTIONS: i32 = -5;

/// Why the driver has to stop.
pub struct Failure {
    pub message: String,
}

impl Failure {
    pub fn new(message: &str) -> Failure {
        Failure { message: message.to_string() }
    }
}

/// utf8proc's number for a grapheme class.
fn boundclass(class: GraphemeBreak) -> u8 {
    match class {
        GraphemeBreak::Other => 1,
        GraphemeBreak::CR => 2,
        GraphemeBreak::LF => 3,
        GraphemeBreak::Control => 4,
        GraphemeBreak::Extend => 5,
        GraphemeBreak::HangulL => 6,
        GraphemeBreak::HangulV => 7,
        GraphemeBreak::HangulT => 8,
        GraphemeBreak::HangulLV => 9,
        GraphemeBreak::HangulLVT => 10,
        GraphemeBreak::RegionalIndicator => 11,
        GraphemeBreak::SpacingMark => 12,
        GraphemeBreak::Prepend => 13,
        GraphemeBreak::ZWJ => 14,
    }
}

const PICTOGRAPHIC: u8 = 19;

/// Whether the functions that take a code point agree with the methods of its class.
fn agrees(code: u32, class: unicode::Class) -> bool {
    unicode::category(code) == class.category()
        && unicode::combining_class(code) == class.combining_class()
        && unicode::bidi_class(code) == class.bidi_class()
        && unicode::is_mirrored(code) == class.is_mirrored()
        && unicode::grapheme_break(code) == class.grapheme_break()
        && unicode::conjunct(code) == class.conjunct()
        && unicode::is_default_ignorable(code) == class.is_default_ignorable()
        && unicode::is_pictographic(code) == class.is_pictographic()
        && unicode::width(code) == class.width()
        && unicode::is_ambiguous(code) == class.is_ambiguous()
}

pub fn properties(codes: &[u32], out: &mut Vec<u8>) -> Result<i32, Failure> {
    let mut folded: Vec<u32> = Vec::new();
    for &code in codes {
        let class = unicode::class(code);
        if !agrees(code, class) {
            return Err(Failure { message: format!("a function and a method differ at {code:#x}") });
        }
        folded.clear();
        casing::fold(&mut folded, code);
        if casing::is_folded(code) != (folded.len() == 1 && folded[0] == code) {
            return Err(Failure { message: format!("`is_folded` and `fold` differ at {code:#x}") });
        }
        // The enums of categories, bidi classes, conjunct classes and mapping tags have utf8proc's order.
        out.push(class.category() as u8);
        out.push(class.combining_class());
        out.push(match class.bidi_class() {
            Some(bidi) => bidi as u8 + 1,
            None => 0,
        });
        out.push(unicode::mapping_tag(code) as u8);
        out.push(class.width());
        out.push(if class.is_pictographic() { PICTOGRAPHIC } else { boundclass(class.grapheme_break()) });
        out.push(class.conjunct() as u8);
        out.push(
            class.is_mirrored() as u8
                + class.is_default_ignorable() as u8 * 2
                + class.is_ambiguous() as u8 * 4
                + unicode::is_lowercase(code) as u8 * 8
                + unicode::is_uppercase(code) as u8 * 16,
        );
        push_number(out, casing::to_upper(code));
        push_number(out, unicode::lowercase(code));
        push_number(out, casing::to_title(code));
    }
    Ok(0)
}

/// Bytes that aren't part of the text, before and after it. The library must not look at them. If it reads too far, it finds
/// the rest of a sequence that is cut off.
const BEFORE: [u8; 3] = [0xff, 0xff, 0xff];
const AFTER: [u8; 3] = [0x80, 0x80, 0x80];

pub fn decode(text: &[u8], out: &mut Vec<u8>) -> Result<i32, Failure> {
    if text.len() == 0 {
        return Err(Failure::new("nothing to decode"));
    }
    let mut buffer: Vec<u8> = Vec::new();
    buffer.extend_from_slice(&BEFORE);
    buffer.extend_from_slice(text);
    buffer.extend_from_slice(&AFTER);
    let end = BEFORE.len() + text.len();
    let inside = &buffer[..end];

    let found = utf8::first(inside, BEFORE.len());
    if found != utf8::first(&inside[BEFORE.len()..], 0) {
        return Err(Failure::new("`first` depends on what is before the character"));
    }

    // The rest of the text, which the protocol doesn't ask for.
    let mut codes: Vec<u32> = Vec::new();
    let mut at = BEFORE.len();
    while at < end {
        let Some((code, length)) = utf8::first(inside, at) else { break };
        if length == 0 {
            return Err(Failure::new("`first` found a character without bytes"));
        }
        codes.push(code);
        at += length;
    }
    let agree = match utf8::decode_all(&inside[BEFORE.len()..]) {
        Some(all) => at == end && all[..] == codes[..],
        None => at < end,
    };
    if !agree {
        return Err(Failure::new("`decode_all` and `first` differ"));
    }

    match found {
        Some((code, length)) => {
            push_number(out, length as u32);
            push_number(out, code);
            Ok(0)
        }
        None => Ok(INVALID_UTF8),
    }
}

/// No byte of UTF-8. The library must leave it where it writes nothing.
const EMPTY: u8 = 0xfe;

pub fn encode(codes: &[u32], out: &mut Vec<u8>) -> Result<i32, Failure> {
    let mut written: Vec<u8> = Vec::new();
    written.resize(4 * codes.len(), EMPTY);
    let mut at = 0;
    let mut complete = true;
    for &code in codes {
        let length = utf8::write(&mut written, at, code);
        let mut clean = length <= 4;
        for i in length..4 {
            clean = clean && written[at + i] == EMPTY;
        }
        if !clean {
            return Err(Failure { message: format!("`write` changed too many bytes at {code:#x}") });
        }
        if utf8::size(code) != length || utf8::push(out, code) != (length > 0) {
            return Err(Failure { message: format!("`write`, `size` and `push` differ at {code:#x}") });
        }
        // The same for any code point, also a surrogate
        let mut four = [EMPTY; 4];
        let wide = utf8::write_code_point(&mut four, 0, code);
        let mut alone: Vec<u8> = Vec::new();
        if utf8::push_code_point(&mut alone, code) != (code < 0x110000) || alone[..] != four[..wide] {
            return Err(Failure { message: format!("`write_code_point` and `push_code_point` differ at {code:#x}") });
        }
        if length > 0 && alone[..] != written[at..at + length] {
            return Err(Failure { message: format!("`write_code_point` and `write` differ at {code:#x}") });
        }
        complete = complete && length > 0;
        at += length;
    }
    if out[..] != written[..at] {
        return Err(Failure::new("`write` and `push` differ"));
    }
    let agree = match utf8::encode_all(codes) {
        Some(all) => complete && all[..] == out[..],
        None => !complete,
    };
    if !agree {
        return Err(Failure::new("`encode_all` and `push` differ"));
    }
    // Without any option, `finish` only encodes. It has to refuse the same characters.
    if let Some(options) = read_options(0) {
        let agree = match mapping::finish(codes.to_vec(), options) {
            Ok(all) => complete && all[..] == out[..],
            Err(error) => !complete && error == Error::NotScalar,
        };
        if !agree {
            return Err(Failure::new("`finish` and `encode_all` differ"));
        }
    }
    Ok(0)
}

pub fn breaks(codes: &[u32], out: &mut Vec<u8>) -> Result<i32, Failure> {
    let mut breaker = Breaker::new();
    let mut found: Vec<bool> = Vec::new();
    for &code in codes {
        found.push(breaker.next(code));
    }
    if graphemes::breaks(codes)[..] != found[..] {
        return Err(Failure::new("`breaks` and `Breaker` differ"));
    }
    // The protocol asks only for the places between two characters.
    if codes.len() > 0 && !found[0] {
        return Err(Failure::new("no break before the first character"));
    }
    for i in 1..found.len() {
        out.push(found[i] as u8);
    }
    Ok(0)
}

/// Each pair as if nothing were before it. So it has all rules, but GB11 needs three characters.
pub fn breaks_without_state(codes: &[u32], out: &mut Vec<u8>) -> i32 {
    for i in 1..codes.len() {
        out.push(graphemes::is_break_between(codes[i - 1], codes[i]) as u8);
    }
    0
}

/// utf8proc's options as ours. `None` stands for both forms at once, which ours can't say.
fn read_options(bits: u32) -> Option<Options> {
    let has = |bit: u32| bits >> bit & 1 == 1;
    let form = match (has(3), has(4)) {
        (false, false) => Form::NoForm,
        (false, true) => Form::Decomposed,
        (true, false) => Form::Composed,
        (true, true) => return None,
    };
    let newlines = match (has(7), has(8)) {
        (false, false) => Newlines::Kept,
        (true, false) => Newlines::ToLineSeparator,
        (false, true) => Newlines::ToParagraphSeparator,
        (true, true) => Newlines::ToLineFeed,
    };
    Some(Options {
        form,
        compatibly: has(2),
        fold: has(10),
        decompose_first: has(15),
        ignore: has(5),
        strip_unassigned: has(14),
        reject_unassigned: has(6),
        strip_marks: has(13),
        strip_controls: has(9),
        lump: has(12),
        newlines,
        boundaries: has(11),
    })
}

/// Where a text ends. Ours takes a slice, so it needs no option for a text that ends with a zero byte.
fn end_of(data: &[u8], bits: u32) -> usize {
    let mut end = data.len();
    if bits & 1 == 1 {
        end = 0;
        while end < data.len() && data[end] != 0 {
            end += 1;
        }
    }
    end
}

/// The first steps of `map`, or all of them one after another. In between it takes the numbers of the clusters apart and together again.
pub fn decompose(data: &[u8], bits: u32, out: &mut Vec<u8>, to_the_end: bool) -> Result<i32, Failure> {
    let Some(options) = read_options(bits) else { return Ok(INVALID_OPTIONS) };
    let Some(codes) = utf8::decode_all(&data[..end_of(data, bits)]) else { return Ok(INVALID_UTF8) };
    if options.reject_unassigned && mapping::has_unassigned(&codes) {
        return Ok(NOT_ASSIGNED);
    }
    let whole = mapping::map_codes(codes.to_vec(), options);
    let single = if codes.len() == 1 { Some(codes[0]) } else { None };
    let mut parts = mapping::decompose(codes, options);
    if let Some(code) = single {
        if parts != mapping::decompose_one(code, options) || mapping::stays(code, options) && parts != [code] {
            return Err(Failure::new("a single character differs from a text"));
        }
    }
    if options.boundaries {
        let middle = parts.len() / 2;
        let mut breaker = Breaker::new();
        let mut marked = graphemes::mark(&parts[..middle], &mut breaker);
        let mut again = Breaker::resume(breaker.number());
        marked.extend_from_slice(&graphemes::mark(&parts[middle..], &mut again));
        if marked != graphemes::mark(&parts, &mut Breaker::new()) {
            return Err(Failure::new("a breaker doesn't go on where it was"));
        }
        parts = marked;
    }
    if !to_the_end {
        for &code in &parts {
            push_number(out, code);
        }
        return Ok(0);
    }
    let result = mapping::renormalize(parts, options);
    if !options.boundaries && result != whole {
        return Err(Failure::new("the two steps and `map_codes` differ"));
    }
    out.extend_from_slice(&mapping::write_loosely(&result, options.boundaries));
    Ok(0)
}

pub fn map(data: &[u8], bits: u32, out: &mut Vec<u8>) -> Result<i32, Failure> {
    let Some(options) = read_options(bits) else { return Ok(INVALID_OPTIONS) };
    let text = &data[..end_of(data, bits)];
    let result = mapping::map(text, options);
    if let Some(codes) = utf8::decode_all(text) {
        if mapping::finish(codes, options) != result {
            return Err(Failure::new("`map` and `finish` differ"));
        }
    }
    match result {
        Ok(mapped) => {
            out.extend_from_slice(&mapped);
            Ok(0)
        }
        Err(Error::InvalidUtf8) => Ok(INVALID_UTF8),
        Err(Error::Unassigned) => Ok(NOT_ASSIGNED),
        Err(Error::NotScalar) => Err(Failure::new("`map` found a character that isn't a scalar value")),
    }
}
