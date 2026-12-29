//! `utf8proc_property_t`, and the table of its values

/// utf8proc.h says what the fields mean. Fields of the C library that are places in its own tables only tell here if there is something.
#[repr(C)]
pub struct Property {
    /// category, combining_class, bidi_class, decomp_type
    values: [i16; 4],
    /// decomp_seqindex, casefold_seqindex, uppercase_seqindex, lowercase_seqindex, titlecase_seqindex: 0, or `NONE`
    mappings: [u16; 5],
    /// comb_index (10 bits: 0, or 0x3ff if there is none), comb_length (5), comb_issecond (1)
    composition: u16,
    /// bidi_mirrored (1), comp_exclusion (1), ignorable (1), control_boundary (1), charwidth (2), ambiguous_width (1), pad (1),
    /// boundclass (6), indic_conjunct_break (2)
    bits: u32,
}

const NONE: u16 = u16::MAX;

/// Packs C bit fields into a unit of `size` bits. C compilers begin at the lowest bit on little-endian machines, and at the highest on
/// big-endian ones.
const fn pack(size: u32, fields: &[u32], widths: &[u32]) -> u32 {
    let mut result = 0;
    let mut used = 0;
    let mut i = 0;
    while i < fields.len() {
        assert!(fields[i] < 1 << widths[i]);
        let shift = if cfg!(target_endian = "big") { size - used - widths[i] } else { used };
        result |= fields[i] << shift;
        used += widths[i];
        i += 1;
    }
    result
}

impl Property {
    const fn new(values: [i16; 4], mappings: [u16; 5], composition: [u32; 3], bits: [u32; 9]) -> Property {
        Property {
            values,
            mappings,
            composition: pack(16, &composition, &[10, 5, 1]) as u16,
            bits: pack(32, &bits, &[1, 1, 1, 1, 2, 1, 1, 6, 2]),
        }
    }
}

include!(concat!(env!("OUT_DIR"), "/properties.rs"));

// Every number in the tables is a place in the next one. The compiler checks this, so `of` doesn't have to.
const _: () = {
    assert!(PAGE.len() == 0x1100);
    let mut i = 0;
    while i < PAGE.len() {
        assert!((PAGE[i] as usize + 1) * 256 <= RECORD.len());
        i += 1;
    }
    i = 0;
    while i < RECORD.len() {
        assert!((RECORD[i] as usize) < RECORDS.len());
        i += 1;
    }
};

pub fn of(code: u32) -> &'static Property {
    if code >= 0x110000 {
        return &RECORDS[0];
    }
    // SAFETY: `code >> 8` is less than 0x1100, and the check above covers the other two places.
    unsafe {
        let page = *PAGE.get_unchecked((code >> 8) as usize) as usize;
        let record = *RECORD.get_unchecked(page * 256 + (code & 0xff) as usize) as usize;
        RECORDS.get_unchecked(record)
    }
}
