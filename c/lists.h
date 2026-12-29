// Lists, written by hand, and what else the files of tools/to_c.py need.
//
// LISTS(NAME, TYPE) makes list_NAME, which owns its memory, and slice_NAME and mut_NAME, which are a part of a list that belongs to someone
// else, to read or to change. A list of zeros is empty and owns nothing. So freeing it is allowed, and does nothing.

#ifndef UTF8PROC_RT_LISTS_H
#define UTF8PROC_RT_LISTS_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

// A program can have its own functions for memory.
#ifndef RT_REALLOC
#define RT_REALLOC realloc
#define RT_FREE free
#endif

// Define this as `static` to include utf8proc_rt.c in another file, without any names for the linker.
#ifndef RT_API
#define RT_API
#endif

#if defined(__GNUC__)
#define ALWAYS_INLINE __attribute__((always_inline)) inline
#define RT_RARELY(test) __builtin_expect(test, 0)
#define RT_COLD __attribute__((noinline, cold, unused))
#else
#define ALWAYS_INLINE inline
#define RT_RARELY(test) (test)
#define RT_COLD
#endif

// With `to_c.py --checked` every index goes through this.
static inline size_t CHECKED(size_t index, size_t length) {
    if (index >= length) {
        abort();
    }
    return index;
}

// `reserve` makes room for at least `capacity` elements. `push` and `append` add some at the end. If there isn't enough memory, all three
// return false and leave the list as it was. `take` moves the list out. It leaves an empty list, and so does `free`.
#define LISTS(NAME, TYPE) \
    typedef struct { const TYPE *data; size_t length; } slice_##NAME; \
    typedef struct { TYPE *data; size_t length; } mut_##NAME; \
    typedef struct { TYPE *data; size_t length, capacity; } list_##NAME; \
    static inline void list_##NAME##_free(list_##NAME *list) { \
        RT_FREE(list->data); \
        list->data = NULL; \
        list->length = list->capacity = 0; \
    } \
    static inline list_##NAME list_##NAME##_take(list_##NAME *list) { \
        list_##NAME was = *list; \
        list->data = NULL; \
        list->length = list->capacity = 0; \
        return was; \
    } \
    static RT_COLD bool list_##NAME##_reserve(list_##NAME *list, size_t capacity) { \
        if (capacity <= list->capacity) { \
            return true; \
        } \
        if (capacity > (size_t)PTRDIFF_MAX / sizeof(TYPE)) { \
            return false; \
        } \
        TYPE *data = (TYPE *)RT_REALLOC(list->data, capacity * sizeof(TYPE)); \
        if (!data) { \
            return false; \
        } \
        list->data = data; \
        list->capacity = capacity; \
        return true; \
    } \
    /* Room for `more` elements, and at least twice as much as before */ \
    static RT_COLD bool list_##NAME##_grow(list_##NAME *list, size_t more) { \
        size_t half = (size_t)PTRDIFF_MAX / 2; \
        if (more > half || list->capacity > half) { \
            return false; \
        } \
        size_t needed = list->length + more, twice = 2 * list->capacity; \
        size_t capacity = needed > twice ? needed : twice; \
        return list_##NAME##_reserve(list, capacity < 4 ? 4 : capacity); \
    } \
    static inline bool list_##NAME##_push(list_##NAME *list, TYPE value) { \
        if (RT_RARELY(list->length == list->capacity) && !list_##NAME##_grow(list, 1)) { \
            return false; \
        } \
        list->data[list->length++] = value; \
        return true; \
    } \
    static inline bool list_##NAME##_append(list_##NAME *list, slice_##NAME more) { \
        if (more.length > list->capacity - list->length && !list_##NAME##_grow(list, more.length)) { \
            return false; \
        } \
        if (more.length) { \
            memcpy(list->data + list->length, more.data, more.length * sizeof(TYPE)); \
        } \
        list->length += more.length; \
        return true; \
    } \
    static inline void list_##NAME##_truncate(list_##NAME *list, size_t length) { \
        if (length < list->length) { \
            list->length = length; \
        } \
    }

// For lists of bytes
static inline bool rt_is_ascii(const uint8_t *data, size_t length) {
    uint64_t all = 0, word;
    size_t at = 0;
    for (; length - at >= 8; at += 8) {
        memcpy(&word, data + at, 8);
        all |= word;
    }
    for (; at < length; at++) {
        all |= (uint64_t)data[at] << 56 | data[at];
    }
    return !(all & 0x8080808080808080ULL);
}
static inline void rt_make_ascii_lowercase(uint8_t *data, size_t length) {
    for (size_t at = 0; at < length; at++) {
        data[at] = (uint8_t)(data[at] | (data[at] >= 'A' && data[at] <= 'Z' ? 0x20 : 0));
    }
}

// These wrap around on purpose. Nothing else in the library does.
#if defined(__clang__)
#define RT_WRAPS __attribute__((no_sanitize("unsigned-integer-overflow", "implicit-conversion")))
#else
#define RT_WRAPS
#endif
static inline RT_WRAPS uint32_t wrapping_add_u32(uint32_t a, uint32_t b) {
    return (uint32_t)(a + b);
}
static inline RT_WRAPS uint32_t wrapping_mul_u32(uint32_t a, uint32_t b) {
    return (uint32_t)((uint64_t)a * b);
}

#endif
