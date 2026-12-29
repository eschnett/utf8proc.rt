// Made from the library by tools/to_c.py. Change that, not this file.
//
// Functions that need memory return whether they got it. If not, the result and all lists that they could change are only good to be
// freed. They own the lists that they get by value, and free those also then. Arguments have to fit the contracts in the Rattle files:
// nothing checks them here.

#ifndef UTF8PROC_RT_H
#define UTF8PROC_RT_H

#include "lists.h"

#ifdef __cplusplus
extern "C" {
#endif

// The class of a code point. All code points of a class have the same properties, except for their mappings. Look it up once
// to read several properties.
typedef struct {
    size_t index;
} unicode_Class;

// The general category.
typedef uint8_t unicode_Category;
enum {
    unicode_Category_Cn, unicode_Category_Lu, unicode_Category_Ll, unicode_Category_Lt, unicode_Category_Lm, unicode_Category_Lo,
    unicode_Category_Mn, unicode_Category_Mc, unicode_Category_Me, unicode_Category_Nd, unicode_Category_Nl, unicode_Category_No,
    unicode_Category_Pc, unicode_Category_Pd, unicode_Category_Ps, unicode_Category_Pe, unicode_Category_Pi, unicode_Category_Pf,
    unicode_Category_Po, unicode_Category_Sm, unicode_Category_Sc, unicode_Category_Sk, unicode_Category_So, unicode_Category_Zs,
    unicode_Category_Zl, unicode_Category_Zp, unicode_Category_Cc, unicode_Category_Cf, unicode_Category_Cs, unicode_Category_Co,
};

// The bidirectional class.
typedef uint8_t unicode_Bidi;
enum {
    unicode_Bidi_L, unicode_Bidi_LRE, unicode_Bidi_LRO, unicode_Bidi_R, unicode_Bidi_AL, unicode_Bidi_RLE, unicode_Bidi_RLO,
    unicode_Bidi_PDF, unicode_Bidi_EN, unicode_Bidi_ES, unicode_Bidi_ET, unicode_Bidi_AN, unicode_Bidi_CS, unicode_Bidi_NSM,
    unicode_Bidi_BN, unicode_Bidi_B, unicode_Bidi_S, unicode_Bidi_WS, unicode_Bidi_ON, unicode_Bidi_LRI, unicode_Bidi_RLI,
    unicode_Bidi_FSI, unicode_Bidi_PDI,
};

// The property Grapheme_Cluster_Break.
typedef uint8_t unicode_GraphemeBreak;
enum {
    unicode_GraphemeBreak_Other, unicode_GraphemeBreak_CR, unicode_GraphemeBreak_LF, unicode_GraphemeBreak_Control,
    unicode_GraphemeBreak_Extend, unicode_GraphemeBreak_RegionalIndicator, unicode_GraphemeBreak_Prepend,
    unicode_GraphemeBreak_SpacingMark, unicode_GraphemeBreak_HangulL, unicode_GraphemeBreak_HangulV, unicode_GraphemeBreak_HangulT,
    unicode_GraphemeBreak_HangulLV, unicode_GraphemeBreak_HangulLVT, unicode_GraphemeBreak_ZWJ,
};

// The property Indic_Conjunct_Break.
typedef uint8_t unicode_Conjunct;
enum {
    unicode_Conjunct_NoConjunct, unicode_Conjunct_Linker, unicode_Conjunct_Consonant, unicode_Conjunct_Extends,
};

// What kind of compatibility mapping a character has. Without one, or with a canonical mapping, it has `NoTag`.
typedef uint8_t unicode_MappingTag;
enum {
    unicode_MappingTag_NoTag, unicode_MappingTag_Font, unicode_MappingTag_NoBreak, unicode_MappingTag_Initial,
    unicode_MappingTag_Medial, unicode_MappingTag_Final, unicode_MappingTag_Isolated, unicode_MappingTag_Circle,
    unicode_MappingTag_Super, unicode_MappingTag_Sub, unicode_MappingTag_Vertical, unicode_MappingTag_Wide,
    unicode_MappingTag_Narrow, unicode_MappingTag_Small, unicode_MappingTag_Square, unicode_MappingTag_Fraction,
    unicode_MappingTag_Compat,
};

typedef struct {
    bool some;
    unicode_Bidi value;
} option_unicode_Bidi;

LISTS(u8, uint8_t)

typedef struct {
    uint32_t f0;
    size_t f1;
} pair_u32_size;

typedef struct {
    bool some;
    pair_u32_size value;
} option_pair_u32_size;

LISTS(u32, uint32_t)

typedef struct {
    bool some;
    list_u32 value;
} option_list_u32;
static inline void option_list_u32_free(option_list_u32 *it) {
    list_u32_free(&it->value);
}
static inline option_list_u32 option_list_u32_take(option_list_u32 *it) {
    option_list_u32 was = *it, empty = {0};
    *it = empty;
    return was;
}

typedef struct {
    bool some;
    list_u8 value;
} option_list_u8;
static inline void option_list_u8_free(option_list_u8 *it) {
    list_u8_free(&it->value);
}
static inline option_list_u8 option_list_u8_take(option_list_u8 *it) {
    option_list_u8 was = *it, empty = {0};
    *it = empty;
    return was;
}

typedef struct {
    bool some;
    uint32_t value;
} option_u32;

typedef struct {
    mut_u32 f0;
    mut_u32 f1;
} pair_mut_u32_mut_u32;

typedef struct {
    size_t f0;
    uint8_t f1;
} pair_size_u8;

// ---- unicode

// The class of a code point. Any other number has that of an unassigned one.
RT_API unicode_Class unicode_class(uint32_t code);

// The general category.
RT_API unicode_Category unicode_Class_category(unicode_Class self);

// The canonical combining class.
RT_API uint8_t unicode_Class_combining_class(unicode_Class self);

// The bidirectional class, or `None` for an unassigned code point.
RT_API option_unicode_Bidi unicode_Class_bidi_class(unicode_Class self);

// Bidi_Mirrored: whether right-to-left text shows its mirror image.
RT_API bool unicode_Class_is_mirrored(unicode_Class self);

// Grapheme_Cluster_Break.
RT_API unicode_GraphemeBreak unicode_Class_grapheme_break(unicode_Class self);

// Indic_Conjunct_Break.
RT_API unicode_Conjunct unicode_Class_conjunct(unicode_Class self);

// Default_Ignorable_Code_Point.
RT_API bool unicode_Class_is_default_ignorable(unicode_Class self);

// Extended_Pictographic.
RT_API bool unicode_Class_is_pictographic(unicode_Class self);

// How many columns it takes in a terminal, by utf8proc's rules.
RT_API uint8_t unicode_Class_width(unicode_Class self);

// Whether East Asian text shows it in one column or two, depending on the context.
RT_API bool unicode_Class_is_ambiguous(unicode_Class self);

// What the rules for grapheme breaks need to know: the place of its combination in `specs.break_kinds`.
RT_API uint8_t unicode_Class_break_kind(unicode_Class self);

// The general category.
RT_API unicode_Category unicode_category(uint32_t code);

// The canonical combining class.
RT_API uint8_t unicode_combining_class(uint32_t code);

// The bidirectional class, or `None` for an unassigned code point.
RT_API option_unicode_Bidi unicode_bidi_class(uint32_t code);

// Bidi_Mirrored: whether right-to-left text shows its mirror image.
RT_API bool unicode_is_mirrored(uint32_t code);

// Grapheme_Cluster_Break.
RT_API unicode_GraphemeBreak unicode_grapheme_break(uint32_t code);

// Indic_Conjunct_Break.
RT_API unicode_Conjunct unicode_conjunct(uint32_t code);

// Default_Ignorable_Code_Point.
RT_API bool unicode_is_default_ignorable(uint32_t code);

// Extended_Pictographic.
RT_API bool unicode_is_pictographic(uint32_t code);

// How many columns it takes in a terminal, by utf8proc's rules.
RT_API uint8_t unicode_width(uint32_t code);

// Whether East Asian text shows it in one column or two, depending on the context.
RT_API bool unicode_is_ambiguous(uint32_t code);

// The simple upper case, which is the code point itself if it has none.
RT_API uint32_t unicode_uppercase(uint32_t code);

// The simple lower case, which is the code point itself if it has none.
RT_API uint32_t unicode_lowercase(uint32_t code);

// The simple title case. Without one it is the upper case.
RT_API uint32_t unicode_titlecase(uint32_t code);

// Uppercase.
RT_API bool unicode_is_uppercase(uint32_t code);

// Lowercase.
RT_API bool unicode_is_lowercase(uint32_t code);

// The tag of its compatibility mapping.
RT_API unicode_MappingTag unicode_mapping_tag(uint32_t code);

// ---- utf8

// The character that starts at `at` and its length in bytes, or `None` if no well-formed sequence starts there.
RT_API option_pair_u32_size utf8_first(slice_u8 text, size_t at);

// How many bytes a character takes, or 0 for a number that isn't a scalar value, such as a surrogate.
RT_API size_t utf8_size(uint32_t code);

// Writes a character at `at`, and gives how many bytes that took. A number that isn't a scalar value takes 0. There has to be
// room for four bytes.
RT_API size_t utf8_write(mut_u8 out, size_t at, uint32_t code);

// Appends a character. For a number that isn't a scalar value, such as a surrogate, it does nothing and gives `false`.
RT_API bool utf8_push(list_u8 *out, uint32_t code, bool *result);

// Like `push`, but it writes surrogates too, in three bytes. UTF-8 has no surrogates, so the result isn't well-formed then. It gives
// `false` for a number that is no code point.
RT_API bool utf8_push_code_point(list_u8 *out, uint32_t code, bool *result);

// Like `write`, but it writes surrogates too, in three bytes. UTF-8 has no surrogates, so the result isn't well-formed then.
RT_API size_t utf8_write_code_point(mut_u8 out, size_t at, uint32_t code);

// How much room a new list should have at first, if it gets up to `most` numbers for each of `length` others. For a short text that is
// enough, so it needs a single piece of memory. For a long one it is little, and the list grows when needed.
// In Rattle, loops get slower if this is inlined into their function. tools/to_rust.py leaves the attribute out, since Rust is better without.
RT_API size_t utf8_room(size_t length, size_t most);

// The characters of a text, or `None` if it isn't well-formed.
RT_API bool utf8_decode_all(slice_u8 text, option_list_u32 *result);

// The text of some characters, or `None` if one of them isn't a scalar value.
RT_API bool utf8_encode_all(slice_u32 codes, option_list_u8 *result);

// ---- decomposition

// Without `inline(always)`, Rust makes it a call in the loops over whole texts, which are then 5 to 10% slower.
// Appends the full decomposition of a character: the canonical one, or the compatibility decomposition if it is `compatibly`.
RT_API bool decomposition_decompose(list_u32 *out, uint32_t code, bool compatibly);

// A quick check: if this is true, `decompose` keeps the character, with either value of `compatibly`. The contract says nothing about
// `false`.
RT_API bool decomposition_stays(uint32_t code);

// ---- composition

// The primary composite that has the canonical mapping `<l, c>`, or `None` if there is none.
RT_API option_u32 composition_pair(uint32_t l, uint32_t c);

// ---- normalization

// Puts combining marks into the canonical order.
RT_API bool normalization_order(mut_u32 codes);

// Replaces each starter and a character after it by their composite, if there is one. This gives a normalization form if the text
// is decomposed and ordered.
RT_API void normalization_compose(list_u32 *codes);

// The full decomposition of a text in the canonical order: NFD, or NFKD if it is `compatibly`.
RT_API bool normalization_decompose(slice_u32 codes, bool compatibly, list_u32 *result);

// The canonical composition of a text's decomposition: NFC, or NFKC if it is `compatibly`.
RT_API bool normalization_normalize(slice_u32 codes, bool compatibly, list_u32 *result);

#ifdef __cplusplus
}
#endif
#endif
