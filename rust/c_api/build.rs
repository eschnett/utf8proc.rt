//! Makes the table for `utf8proc_get_property`, which gives a pointer to a record. It asks the proved functions about every code point,
//! so the table can't say anything else than they do. It also names the shared library as utf8proc does.

use std::collections::{BTreeMap, BTreeSet};
use std::fmt::Write;
use std::path::Path;
use std::{env, fs};

use unicode::types::{Category, GraphemeBreak};

const CODE_POINTS: u32 = 0x110000;
const PAGE: usize = 256;

/// The fields of `utf8proc_property_t`, in the order of the header.
#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
struct Record {
    category: u16,
    combining_class: u16,
    bidi_class: u16,
    decomp_type: u16,
    /// Decomposition, case folding, upper, lower and title case: is there one? The C library has indices into its tables here.
    has_mapping: [bool; 5],
    is_first: bool,
    comb_length: u16,
    is_second: bool,
    /// The fields with one or more bits
    bidi_mirrored: bool,
    comp_exclusion: bool,
    ignorable: bool,
    control_boundary: bool,
    charwidth: u8,
    ambiguous_width: bool,
    boundclass: u8,
    indic_conjunct_break: u8,
}

/// utf8proc's number for a grapheme class
fn boundclass(code: u32) -> u8 {
    if unicode::is_pictographic(code) {
        return 19;
    }
    match unicode::grapheme_break(code) {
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

fn is_hangul(code: u32) -> bool {
    (0xac00..0xd7a4).contains(&code)
}

/// The pair of characters that composes to this one. Hangul syllables aren't in utf8proc's tables.
fn pair(code: u32) -> Option<(u32, u32)> {
    let parts = normalization::decompose(&[code], false);
    if parts.len() < 2 || is_hangul(code) {
        return None;
    }
    let second = parts[parts.len() - 1];
    match normalization::normalize(&parts[..parts.len() - 1], false)[..] {
        [first] if composition::pair(first, second) == Some(code) => Some((first, second)),
        _ => None,
    }
}

/// Whether it has a canonical decomposition into a starter and more, but composition doesn't make it: CompositionExclusions.txt.
fn is_excluded(code: u32) -> bool {
    let normal = normalization::normalize(&[code], false);
    normal.len() > 1 && unicode::combining_class(normal[0]) == 0
}

fn record(code: u32, seconds_of: &BTreeMap<u32, u16>, seconds: &BTreeSet<u32>) -> Record {
    let category = unicode::category(code);
    let mut parts = Vec::new();
    decomposition::decompose(&mut parts, code, true);
    let mut folded = Vec::new();
    casing::fold(&mut folded, code);
    // As in utf8proc, a letter without the other case has itself there. Programs that look at these fields can depend on that.
    let (is_upper, is_lower) = (unicode::is_uppercase(code), unicode::is_lowercase(code));
    let maps_up = casing::to_upper(code) != code || is_lower;
    let maps_down = unicode::lowercase(code) != code || is_upper;
    let maps_to_title = casing::to_title(code) != code || casing::to_upper(code) != code;
    // The enums of categories, bidi classes, conjunct classes and mapping tags have utf8proc's order.
    Record {
        category: category as u16,
        combining_class: unicode::combining_class(code) as u16,
        bidi_class: unicode::bidi_class(code).map_or(0, |class| class as u16 + 1),
        decomp_type: unicode::mapping_tag(code) as u16,
        has_mapping: [parts != [code] && !is_hangul(code), folded != [code], maps_up, maps_down, maps_to_title],
        is_first: seconds_of.contains_key(&code),
        comb_length: seconds_of.get(&code).copied().unwrap_or(0),
        is_second: seconds.contains(&code),
        bidi_mirrored: unicode::is_mirrored(code),
        comp_exclusion: is_excluded(code),
        ignorable: unicode::is_default_ignorable(code),
        control_boundary: matches!(category, Category::Zl | Category::Zp | Category::Cc | Category::Cf) && code != 0x200c && code != 0x200d,
        charwidth: unicode::width(code),
        ambiguous_width: unicode::is_ambiguous(code),
        boundclass: boundclass(code),
        indic_conjunct_break: unicode::conjunct(code) as u8,
    }
}

/// The place of an item in a list, which gets it if it has none.
fn place<T: Clone + Ord>(item: T, items: &mut Vec<T>, places: &mut BTreeMap<T, usize>) -> usize {
    *places.entry(item.clone()).or_insert_with(|| {
        items.push(item);
        items.len() - 1
    })
}

fn tables() -> String {
    let mut seconds_of: BTreeMap<u32, u16> = BTreeMap::new();
    let mut seconds: BTreeSet<u32> = BTreeSet::new();
    for (first, second) in (0..CODE_POINTS).filter_map(pair) {
        *seconds_of.entry(first).or_insert(0) += 1;
        seconds.insert(second);
    }
    // The first record is that of an unassigned character, for every number that is no code point.
    let (mut records, mut record_places) = (Vec::new(), BTreeMap::new());
    place(record(CODE_POINTS, &seconds_of, &seconds), &mut records, &mut record_places);
    let all: Vec<usize> = (0..CODE_POINTS)
        .map(|code| place(record(code, &seconds_of, &seconds), &mut records, &mut record_places))
        .collect();
    let (mut pages, mut page_places) = (Vec::new(), BTreeMap::new());
    let of_page: Vec<usize> = all.chunks(PAGE).map(|page| place(page.to_vec(), &mut pages, &mut page_places)).collect();

    let mut out = String::new();
    writeln!(out, "static RECORDS: [Property; {}] = [", records.len()).unwrap();
    for r in &records {
        let indices = r.has_mapping.map(|has| if has { "0" } else { "NONE" }).join(", ");
        writeln!(
            out,
            "    Property::new([{}, {}, {}, {}], [{indices}], [{}, {}, {}], [{}, {}, {}, {}, {}, {}, 0, {}, {}]),",
            r.category, r.combining_class, r.bidi_class, r.decomp_type,
            if r.is_first { 0 } else { 0x3ff }, r.comb_length, r.is_second as u16,
            r.bidi_mirrored as u32, r.comp_exclusion as u32, r.ignorable as u32, r.control_boundary as u32, r.charwidth, r.ambiguous_width as u32,
            r.boundclass, r.indic_conjunct_break
        )
        .unwrap();
    }
    writeln!(out, "];\n\n/// For each 256 code points, their page in `RECORD`").unwrap();
    writeln!(out, "static PAGE: [u16; {}] = {of_page:?};\n", of_page.len()).unwrap();
    writeln!(out, "/// The places in `RECORDS`").unwrap();
    writeln!(out, "static RECORD: [u16; {}] = {:?};", pages.len() * PAGE, pages.concat()).unwrap();
    out
}

fn main() {
    println!("cargo:rerun-if-changed=build.rs");
    let folder = env::var("OUT_DIR").unwrap();
    fs::write(Path::new(&folder).join("properties.rs"), tables()).unwrap();

    // The shared library calls itself what utf8proc's does, so programs that were linked with that one find it.
    let system = env::var("CARGO_CFG_TARGET_OS").unwrap_or_default();
    match system.as_str() {
        "linux" | "android" | "freebsd" | "netbsd" | "openbsd" | "dragonfly" => link("-Wl,-soname,libutf8proc.so.3"),
        "macos" => {
            link("-Wl,-install_name,@rpath/libutf8proc.3.dylib");
            link("-Wl,-compatibility_version,3,-current_version,3.3.0");
        }
        "windows" if env::var("CARGO_CFG_TARGET_ENV").as_deref() == Ok("gnu") => {
            // Rust would call it utf8proc.dll.
            let definitions = Path::new(&folder).join("name.def");
            fs::write(&definitions, "LIBRARY libutf8proc.dll\n").unwrap();
            link(definitions.to_str().unwrap());
        }
        _ => {}
    }
}

fn link(argument: &str) {
    println!("cargo:rustc-cdylib-link-arg={argument}");
}
