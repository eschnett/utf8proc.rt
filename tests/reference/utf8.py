"""Well-formed UTF-8, from table 3-7 of the Unicode Standard."""

# "Table 3-7. Well-Formed UTF-8 Byte Sequences": the ranges of each byte.
TABLE_3_7 = [
    ((0x00, 0x7F),),                                            # U+0000..U+007F
    ((0xC2, 0xDF), (0x80, 0xBF)),                               # U+0080..U+07FF
    ((0xE0, 0xE0), (0xA0, 0xBF), (0x80, 0xBF)),                 # U+0800..U+0FFF
    ((0xE1, 0xEC), (0x80, 0xBF), (0x80, 0xBF)),                 # U+1000..U+CFFF
    ((0xED, 0xED), (0x80, 0x9F), (0x80, 0xBF)),                 # U+D000..U+D7FF
    ((0xEE, 0xEF), (0x80, 0xBF), (0x80, 0xBF)),                 # U+E000..U+FFFF
    ((0xF0, 0xF0), (0x90, 0xBF), (0x80, 0xBF), (0x80, 0xBF)),   # U+10000..U+3FFFF
    ((0xF1, 0xF3), (0x80, 0xBF), (0x80, 0xBF), (0x80, 0xBF)),   # U+40000..U+FFFFF
    ((0xF4, 0xF4), (0x80, 0x8F), (0x80, 0xBF), (0x80, 0xBF)),   # U+100000..U+10FFFF
]


def decode_first(data, start=0):
    """The length and code point of the well-formed sequence at `start`, or None."""
    for row in TABLE_3_7:
        if start < len(data) and not row[0][0] <= data[start] <= row[0][1]:
            continue
        part = data[start:start + len(row)]
        if len(part) == len(row) and all(lo <= byte <= hi for byte, (lo, hi) in zip(part, row)):
            # Table 3-6: the first byte gives 7, 5, 4 or 3 bits, each other byte gives 6.
            code = part[0] & (0x7F, 0x1F, 0x0F, 0x07)[len(row) - 1]
            for byte in part[1:]:
                code = code * 64 + (byte & 0x3F)
            return len(row), code
    return None


def decode(data):
    """All code points.  The second result tells if all of the text was well-formed.

    If it wasn't, the first result has the code points before the bad sequence.
    """
    result = []
    i = 0
    while i < len(data):
        if data[i] < 0x80:      # the first row of the table, treated here to save time
            result.append(data[i])
            i += 1
            continue
        first = decode_first(data, i)
        if first is None:
            return result, False
        i += first[0]
        result.append(first[1])
    return result, True


def is_scalar_value(c):
    # D76: "Any Unicode code point except high-surrogate and low-surrogate code points."
    return 0 <= c <= 0xD7FF or 0xE000 <= c <= 0x10FFFF


def encode_one(c):
    """Table 3-6.  It is also used for surrogates, where the result is not well-formed."""
    if c < 0x80:
        return bytes([c])
    if c < 0x800:
        return bytes([0xC0 | c >> 6, 0x80 | c & 0x3F])
    if c < 0x10000:
        return bytes([0xE0 | c >> 12, 0x80 | c >> 6 & 0x3F, 0x80 | c & 0x3F])
    return bytes([0xF0 | c >> 18, 0x80 | c >> 12 & 0x3F, 0x80 | c >> 6 & 0x3F, 0x80 | c & 0x3F])


def encode(text):
    """D92: each scalar value has a byte sequence, and nothing else has one."""
    return b"".join(encode_one(c) for c in text if is_scalar_value(c))
