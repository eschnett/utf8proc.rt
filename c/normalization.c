// Made from the folder normalization/ by tools/to_c.py. Change that, not this file.
// Unicode normalization.

#include "utf8proc_rt.h"

// A run up to this length is ordered by moving marks one by one.
#define normalization_SHORT ((size_t)64)

static void normalization_sink(mut_u32 codes, size_t from, uint8_t class_);
static uint8_t normalization_next_class(slice_u32 marks, uint8_t class_);
static bool normalization_by_class(slice_u32 marks, list_u32 *result);
static bool normalization_settle(mut_u32 run);
static size_t normalization_marks_end(slice_u32 codes, size_t from);
static bool normalization_settle_all(mut_u32 codes, size_t start, size_t next, pair_size_u8 *result);
static size_t normalization_compose_slice(mut_u32 codes);

// Moves the mark at `from`, whose combining class is `class`, back over all marks before it with a higher class.
static void normalization_sink(mut_u32 codes, size_t from, uint8_t class_) {
    uint32_t mark = codes.data[from];
    size_t place = from;
    while (place > 0) {
        uint32_t before = codes.data[place - 1];
        if (unicode_combining_class(before) <= class_) {
            return;
        }
        codes.data[place - 1] = mark;
        codes.data[place] = before;
        place--;
    }
}

// The lowest class above `class` that occurs, or 255, which no character has.
static uint8_t normalization_next_class(slice_u32 marks, uint8_t class_) {
    uint8_t lowest = 255;
    for (size_t i = 0; i < marks.length; i++) {
        uint32_t code = marks.data[i];
        uint8_t its = unicode_combining_class(code);
        if (its > class_ && its < lowest) {
            lowest = its;
        }
    }
    return lowest;
}

// Marks in the canonical order. It takes a pass for each class that occurs, so the time doesn't grow with the square of a run's
// length.
static bool normalization_by_class(slice_u32 marks, list_u32 *result) {
    list_u32 out = {0};
    bool ok = false;
    uint8_t class_ = 0;
    while (class_ < 255) {
        class_ = normalization_next_class(marks, class_);
        for (size_t i = 0; i < marks.length; i++) {
            uint32_t code = marks.data[i];
            if (unicode_combining_class(code) == class_) {
                if (!list_u32_push(&out, code)) goto done;
            }
        }
    }
    *result = list_u32_take(&out);
    ok = true;
done:
    list_u32_free(&out);
    return ok;
}

// Sorts a run of marks by class.
static bool normalization_settle(mut_u32 run) {
    list_u32 sorted = {0};
    bool ok = false;
    if (!normalization_by_class((slice_u32){run.data, run.length}, &sorted)) goto done;
    size_t index = 0;
    while (index < run.length) {
        run.data[index] = sorted.data[index];
        index++;
    }
    ok = true;
done:
    list_u32_free(&sorted);
    return ok;
}

// Where the marks end that start at `from`.
static size_t normalization_marks_end(slice_u32 codes, size_t from) {
    size_t end = from;
    while (end < codes.length) {
        if (unicode_combining_class(codes.data[end]) == 0) {
            return end;
        }
        end++;
    }
    return end;
}

// Sorts the run of marks that begins at `start`, of which those before `next` were seen. It gives where the run ends, and the class of
// its last mark.
static bool normalization_settle_all(mut_u32 codes, size_t start, size_t next, pair_size_u8 *result) {
    size_t end = normalization_marks_end((slice_u32){codes.data, codes.length}, next);
    pair_mut_u32_mut_u32 found = (pair_mut_u32_mut_u32){{codes.data, start}, {codes.data + start, codes.length - start}};
    mut_u32 rest = found.f1;
    size_t at = end - start;
    pair_mut_u32_mut_u32 found_2 = (pair_mut_u32_mut_u32){{rest.data, at}, {rest.data + at, rest.length - at}};
    mut_u32 run = found_2.f0;
    if (!normalization_settle(run)) return false;
    *result = (pair_size_u8){end, unicode_combining_class(codes.data[end - 1])};
    return true;
}

// Puts combining marks into the canonical order.
RT_API bool normalization_order(mut_u32 codes) {
    // The run of marks begins at `start`, and the last one before `next` has the class `last`.
    uint8_t last = 0;
    size_t start = 0;
    size_t next = 0;
    while (next < codes.length) {
        uint8_t class_ = unicode_combining_class(codes.data[next]);
        if (class_ == 0) {
            next++;
            start = next;
            last = 0;
            continue;
        }
        if (class_ >= last) {
            next++;
            last = class_;
            continue;
        }
        if (next - start < normalization_SHORT) {
            normalization_sink(codes, next, class_);
            next++;
            continue;
        }
        pair_size_u8 value;
        if (!normalization_settle_all(codes, start, next + 1, &value)) return false;
        next = value.f0;
        last = value.f1;
    }
    return true;
}

// Composes in place, and gives the length of the result, which is at the start.
static size_t normalization_compose_slice(mut_u32 codes) {
    // What is before `write` is done. If `has`, its last starter is at `starter`. The marks after that have classes up to `last`.
    size_t len = codes.length;
    size_t read = 0;
    size_t write = 0;
    bool has = false;
    size_t starter = 0;
    uint8_t last = 0;
    while (read < len) {
        uint32_t c = codes.data[read];
        uint8_t class_ = unicode_combining_class(c);
        read++;
        if (has && (last < class_ || last == 0)) {
            option_u32 found = composition_pair(codes.data[starter], c);
            if (found.some) {
                uint32_t composite = found.value;
                codes.data[starter] = composite;
                continue;
            }
        }
        codes.data[write] = c;
        if (class_ == 0) {
            has = true;
            starter = write;
            last = 0;
        } else if (class_ > last) {
            last = class_;
        }
        write++;
    }
    return write;
}

// Replaces each starter and a character after it by their composite, if there is one. This gives a normalization form if the text
// is decomposed and ordered.
RT_API void normalization_compose(list_u32 *codes) {
    size_t len = normalization_compose_slice((mut_u32){codes->data, codes->length});
    list_u32_truncate(codes, len);
}

// The full decomposition of a text in the canonical order: NFD, or NFKD if it is `compatibly`.
RT_API bool normalization_decompose(slice_u32 codes, bool compatibly, list_u32 *result) {
    list_u32 out = {0};
    bool ok = false;
    for (size_t i = 0; i < codes.length; i++) {
        uint32_t code = codes.data[i];
        if (!decomposition_decompose(&out, code, compatibly)) goto done;
    }
    if (!normalization_order((mut_u32){out.data, out.length})) goto done;
    *result = list_u32_take(&out);
    ok = true;
done:
    list_u32_free(&out);
    return ok;
}

// The canonical composition of a text's decomposition: NFC, or NFKC if it is `compatibly`.
RT_API bool normalization_normalize(slice_u32 codes, bool compatibly, list_u32 *result) {
    list_u32 out = {0};
    bool ok = false;
    if (!normalization_decompose(codes, compatibly, &out)) goto done;
    normalization_compose(&out);
    *result = list_u32_take(&out);
    ok = true;
done:
    list_u32_free(&out);
    return ok;
}
