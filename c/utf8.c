// Made from the folder utf8/ by tools/to_c.py. Change that, not this file.
// UTF-8.

#include "utf8proc_rt.h"

static ALWAYS_INLINE uint32_t utf8_byte_at(slice_u8 text, size_t at);

// The byte at `at`, or 0 past the end, which is no part of a longer sequence.
static ALWAYS_INLINE uint32_t utf8_byte_at(slice_u8 text, size_t at) {
    if (at < text.length) {
        return (uint32_t)text.data[at];
    } else {
        return 0;
    }
}

// The character that starts at `at` and its length in bytes, or `None` if no well-formed sequence starts there.
RT_API option_pair_u32_size utf8_first(slice_u8 text, size_t at) {
    uint32_t a = (uint32_t)text.data[at];
    if (a < 0x80) {
        return (option_pair_u32_size){true, (pair_u32_size){a, 1}};
    }
    if (a < 0xc2 || a > 0xf4) {
        return (option_pair_u32_size){0};
    }
    uint32_t b = utf8_byte_at(text, at + 1);
    if (b < 0x80 || b > 0xbf) {
        return (option_pair_u32_size){0};
    }
    if (a < 0xe0) {
        return (option_pair_u32_size){true, (pair_u32_size){(a - 0xc0) * 0x40 + (b - 0x80), 2}};
    }
    uint32_t c = utf8_byte_at(text, at + 2);
    if (c < 0x80 || c > 0xbf) {
        return (option_pair_u32_size){0};
    }
    if (a < 0xf0) {
        uint32_t code = (a - 0xe0) * 0x1000 + (b - 0x80) * 0x40 + (c - 0x80);
        if (code < 0x800 || (code >= 0xd800 && code < 0xe000)) {
            return (option_pair_u32_size){0};
        }
        return (option_pair_u32_size){true, (pair_u32_size){code, 3}};
    }
    uint32_t d = utf8_byte_at(text, at + 3);
    if (d < 0x80 || d > 0xbf) {
        return (option_pair_u32_size){0};
    }
    uint32_t code = (a - 0xf0) * 0x40000 + (b - 0x80) * 0x1000 + (c - 0x80) * 0x40 + (d - 0x80);
    if (code < 0x10000 || code >= 0x110000) {
        return (option_pair_u32_size){0};
    }
    return (option_pair_u32_size){true, (pair_u32_size){code, 4}};
}

// How many bytes a character takes, or 0 for a number that isn't a scalar value, such as a surrogate.
RT_API size_t utf8_size(uint32_t code) {
    if (code < 0x80) {
        return 1;
    } else if (code < 0x800) {
        return 2;
    } else if (code < 0x10000) {
        if (code >= 0xd800 && code < 0xe000) {
            return 0;
        } else {
            return 3;
        }
    } else if (code < 0x110000) {
        return 4;
    } else {
        return 0;
    }
}

// Writes a character at `at`, and gives how many bytes that took. A number that isn't a scalar value takes 0. There has to be
// room for four bytes.
RT_API size_t utf8_write(mut_u8 out, size_t at, uint32_t code) {
    if (code < 0x800) {
        if (code < 0x80) {
            out.data[at] = (uint8_t)code;
            return 1;
        }
        out.data[at] = (uint8_t)(0xc0 | (code / 0x40));
        out.data[at + 1] = (uint8_t)(0x80 | (code % 0x40));
        return 2;
    }
    if (code >= 0x10000) {
        if (code >= 0x110000) {
            return 0;
        }
        out.data[at] = (uint8_t)(0xf0 | (code / 0x40000));
        out.data[at + 1] = (uint8_t)(0x80 | (code / 0x1000 % 0x40));
        out.data[at + 2] = (uint8_t)(0x80 | (code / 0x40 % 0x40));
        out.data[at + 3] = (uint8_t)(0x80 | (code % 0x40));
        return 4;
    }
    if (code >= 0xd800 && code < 0xe000) {
        return 0;
    }
    out.data[at] = (uint8_t)(0xe0 | (code / 0x1000));
    out.data[at + 1] = (uint8_t)(0x80 | (code / 0x40 % 0x40));
    out.data[at + 2] = (uint8_t)(0x80 | (code % 0x40));
    return 3;
}

// Appends a character. For a number that isn't a scalar value, such as a surrogate, it does nothing and gives `false`.
RT_API bool utf8_push(list_u8 *out, uint32_t code, bool *result) {
    if (code < 0x800) {
        if (code < 0x80) {
            if (!list_u8_push(out, (uint8_t)code)) return false;
            *result = true;
            return true;
        }
        if (!list_u8_push(out, (uint8_t)(0xc0 | (code / 0x40)))) return false;
        if (!list_u8_push(out, (uint8_t)(0x80 | (code % 0x40)))) return false;
        *result = true;
        return true;
    }
    if (code >= 0x10000) {
        if (code >= 0x110000) {
            *result = false;
            return true;
        }
        if (!list_u8_push(out, (uint8_t)(0xf0 | (code / 0x40000)))) return false;
        if (!list_u8_push(out, (uint8_t)(0x80 | (code / 0x1000 % 0x40)))) return false;
        if (!list_u8_push(out, (uint8_t)(0x80 | (code / 0x40 % 0x40)))) return false;
        if (!list_u8_push(out, (uint8_t)(0x80 | (code % 0x40)))) return false;
        *result = true;
        return true;
    }
    if (code >= 0xd800 && code < 0xe000) {
        *result = false;
        return true;
    }
    if (!list_u8_push(out, (uint8_t)(0xe0 | (code / 0x1000)))) return false;
    if (!list_u8_push(out, (uint8_t)(0x80 | (code / 0x40 % 0x40)))) return false;
    if (!list_u8_push(out, (uint8_t)(0x80 | (code % 0x40)))) return false;
    *result = true;
    return true;
}

// Like `push`, but it writes surrogates too, in three bytes. UTF-8 has no surrogates, so the result isn't well-formed then. It gives
// `false` for a number that is no code point.
RT_API bool utf8_push_code_point(list_u8 *out, uint32_t code, bool *result) {
    if (code >= 0xd800 && code < 0xe000) {
        if (!list_u8_push(out, 0xed)) return false;
        if (!list_u8_push(out, (uint8_t)(0x80 | (code / 0x40 % 0x40)))) return false;
        if (!list_u8_push(out, (uint8_t)(0x80 | (code % 0x40)))) return false;
        *result = true;
        return true;
    }
    return utf8_push(out, code, result);
}

// Like `write`, but it writes surrogates too, in three bytes. UTF-8 has no surrogates, so the result isn't well-formed then.
RT_API size_t utf8_write_code_point(mut_u8 out, size_t at, uint32_t code) {
    if (code >= 0xd800 && code < 0xe000) {
        out.data[at] = 0xed;
        out.data[at + 1] = (uint8_t)(0x80 | (code / 0x40 % 0x40));
        out.data[at + 2] = (uint8_t)(0x80 | (code % 0x40));
        return 3;
    }
    return utf8_write(out, at, code);
}

// How much room a new list should have at first, if it gets up to `most` numbers for each of `length` others. For a short text that is
// enough, so it needs a single piece of memory. For a long one it is little, and the list grows when needed.
// In Rattle, loops get slower if this is inlined into their function. tools/to_rust.py leaves the attribute out, since Rust is better without.
RT_API size_t utf8_room(size_t length, size_t most) {
    if (length < 256) {
        return length * most;
    } else {
        return 1024;
    }
}

// The characters of a text, or `None` if it isn't well-formed.
RT_API bool utf8_decode_all(slice_u8 text, option_list_u32 *result) {
    list_u32 codes = {0};
    bool ok = false;
    if (!list_u32_reserve(&codes, utf8_room(text.length, 1))) goto done;
    size_t at = 0;
    while (at < text.length) {
        option_pair_u32_size found = utf8_first(text, at);
        if (!found.some) {
            *result = (option_list_u32){0};
            ok = true;
            goto done;
        }
        uint32_t code = found.value.f0;
        size_t length = found.value.f1;
        if (!list_u32_push(&codes, code)) goto done;
        at += length;
    }
    *result = (option_list_u32){true, list_u32_take(&codes)};
    ok = true;
done:
    list_u32_free(&codes);
    return ok;
}

// The text of some characters, or `None` if one of them isn't a scalar value.
RT_API bool utf8_encode_all(slice_u32 codes, option_list_u8 *result) {
    list_u8 out = {0};
    bool ok = false;
    if (!list_u8_reserve(&out, utf8_room(codes.length, 4))) goto done;
    for (size_t i = 0; i < codes.length; i++) {
        uint32_t code = codes.data[i];
        bool value;
        if (!utf8_push(&out, code, &value)) goto done;
        if (!value) {
            *result = (option_list_u8){0};
            ok = true;
            goto done;
        }
    }
    *result = (option_list_u8){true, list_u8_take(&out)};
    ok = true;
done:
    list_u8_free(&out);
    return ok;
}
