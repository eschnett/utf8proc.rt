// Calls every public function of the C version, and prints a checksum for each block of calls. trace.rs does the same with the Rust version.
// Both have to print the same.
#include <stdio.h>
#include "utf8proc_rt.h"

static uint64_t sum;
static void add(uint64_t value) { sum = (sum ^ value) * 0x100000001b3ULL; sum ^= sum >> 29; }
static void show(const char *name, unsigned long block) { printf("%s %lu %016llx\n", name, block, (unsigned long long)sum); sum = 0; }
static void need(bool fine) { if (!fine) { puts("out of memory"); exit(1); } }

static uint64_t state = 88172645463325252ULL;
static uint32_t below(uint32_t limit) {
    state ^= state << 13; state ^= state >> 7; state ^= state << 17;
    return (uint32_t)((state >> 32) % limit);
}
static uint32_t any_character(void) {
    switch (below(10)) {
    case 0: case 1: return 0x300 + below(0x50);
    case 2: return 0x591 + below(0x90);
    case 3: return 0x41 + below(0x3a);
    case 4: return 0xc0 + below(0x300);
    case 5: return 0x1e00 + below(0x200);
    case 6: return 0xac00 + below(11200);
    case 7: return 0x1100 + below(0x100);
    case 8: return below(0x3000);
    default: return below(0x110010);
    }
}
static void add_list(slice_u32 list) { add(list.length); for (size_t i = 0; i < list.length; i++) add(list.data[i]); }
static void add_bytes(slice_u8 list) { add(list.length); for (size_t i = 0; i < list.length; i++) add(list.data[i]); }
#define SLICE(list) {(list).data, (list).length}

static void properties(uint32_t c) {
    unicode_Class k = unicode_class(c);
    add(unicode_category(c)); add(unicode_Class_category(k)); add(unicode_combining_class(c)); add(unicode_Class_combining_class(k));
    option_unicode_Bidi bidi = unicode_bidi_class(c), again = unicode_Class_bidi_class(k);
    add(bidi.some ? bidi.value : 255); add(again.some ? again.value : 255);
    add(unicode_is_mirrored(c)); add(unicode_Class_is_mirrored(k)); add(unicode_grapheme_break(c)); add(unicode_Class_grapheme_break(k));
    add(unicode_conjunct(c)); add(unicode_Class_conjunct(k)); add(unicode_is_default_ignorable(c)); add(unicode_Class_is_default_ignorable(k));
    add(unicode_is_pictographic(c)); add(unicode_Class_is_pictographic(k)); add(unicode_width(c)); add(unicode_Class_width(k));
    add(unicode_is_ambiguous(c)); add(unicode_Class_is_ambiguous(k)); add(unicode_Class_break_kind(k));
    add(unicode_uppercase(c)); add(unicode_lowercase(c)); add(unicode_titlecase(c)); add(unicode_is_uppercase(c)); add(unicode_is_lowercase(c));
    add(unicode_mapping_tag(c));
}
static void encodings(uint32_t c) {
    uint8_t room[8] = {0};
    list_u8 out = {0};
    bool done;
    add(utf8_size(c)); add(utf8_write((mut_u8){room, 8}, below(5), c)); add(utf8_write_code_point((mut_u8){room, 8}, below(5), c));
    add_bytes((slice_u8){room, 8});
    need(utf8_push(&out, c, &done)); add(done);
    need(utf8_push_code_point(&out, c, &done)); add(done);
    add_bytes((slice_u8)SLICE(out));
    list_u8_free(&out);
}
static void decode(slice_u8 text) {
    option_list_u32 codes = {0};
    for (size_t at = 0; at < text.length; at++) {
        option_pair_u32_size first = utf8_first(text, at);
        add(first.some); add(first.some ? first.value.f0 : 0); add(first.some ? first.value.f1 : 0);
    }
    need(utf8_decode_all(text, &codes));
    add(codes.some);
    if (codes.some) add_list((slice_u32)SLICE(codes.value));
    option_list_u32_free(&codes);
}
static void decompositions(uint32_t c) {
    list_u32 out = {0};
    need(decomposition_decompose(&out, c, false)); need(decomposition_decompose(&out, c, true));
    add_list((slice_u32)SLICE(out)); add(decomposition_stays(c));
    list_u32_free(&out);
}
static void compositions(uint32_t l, uint32_t c) {
    option_u32 found = composition_pair(l, c);
    add(found.some ? found.value : 0xffffffff);
}
static void forms(slice_u32 text) {
    for (int k = 0; k < 2; k++) {
        list_u32 out = {0}, all = {0};
        need(normalization_decompose(text, k, &out)); add_list((slice_u32)SLICE(out)); list_u32_free(&out);
        out = (list_u32){0};
        need(normalization_normalize(text, k, &out)); add_list((slice_u32)SLICE(out));
        option_list_u8 bytes = {0};
        need(utf8_encode_all((slice_u32)SLICE(out), &bytes)); add(bytes.some);
        if (bytes.some) { add_bytes((slice_u8)SLICE(bytes.value)); decode((slice_u8)SLICE(bytes.value)); }
        option_list_u8_free(&bytes); list_u32_free(&out);
        need(list_u32_append(&all, text));
        if (k) normalization_compose(&all);
        need(normalization_order((mut_u32)SLICE(all))); add_list((slice_u32)SLICE(all));
        normalization_compose(&all); add_list((slice_u32)SLICE(all));
        list_u32_free(&all);
    }
}

int main(void) {
    for (uint32_t c = 0; c < 0x111000; c++) {
        properties(c); encodings(c); decompositions(c);
        if (c % 4096 == 4095) show("character", c / 4096);
    }
    for (int i = 0; i < 100000; i++) { uint32_t c = (uint32_t)below(0x10000) << 16 | below(0x10000); properties(c); encodings(c); decompositions(c); }
    show("number", 0);
    for (uint32_t l = 0; l < 0x3100; l++) for (uint32_t c = 0x2f0; c < 0x350; c++) compositions(l, c);
    for (uint32_t l = 0xabff; l < 0xd7a5; l++) for (uint32_t c = 0x11a6; c < 0x11c4; c++) compositions(l, c);
    for (uint32_t l = 0x10ff; l < 0x1114; l++) for (uint32_t c = 0x1160; c < 0x1177; c++) compositions(l, c);
    show("pair", 0);
    for (int i = 0; i < 3000000; i++) { uint32_t l = any_character(); compositions(l, any_character()); }
    show("pair", 1);
    for (uint32_t a = 0; a < 256; a++) {
        for (uint32_t b = 0; b < 256; b++) for (int i = 0; i < 24; i++) {
            static const uint8_t edges[8] = {0, 0x7f, 0x80, 0x8f, 0x9f, 0xbf, 0xc0, 0xff};
            uint8_t text[4] = {(uint8_t)a, (uint8_t)b, edges[below(8)], edges[below(8)]};
            decode((slice_u8){text, 1 + (size_t)below(4)});
        }
        show("bytes", a);
    }
    static uint32_t text[2000];
    for (unsigned long i = 0; i < 60000; i++) {
        size_t length = below(20);
        bool marks = i % 50 == 0;   // long runs of marks, which are sorted in another way
        if (marks) length = below(2000);
        for (size_t j = 0; j < length; j++) text[j] = marks && below(300) ? 0x300 + below(0x50) : any_character();
        forms((slice_u32){text, length});
        if (i % 1000 == 999) show("text", i / 1000);
    }
    return 0;
}
