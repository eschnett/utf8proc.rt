# The test protocol

A *driver* is a program that makes one library's functions available to the tests. There is one for the C library and one for ours. It reads requests from standard input until it ends, and writes one answer for each. All numbers are little-endian.

    request:  op: u8, options: u32, length: u32, then `length` bytes
    answer:   status: i32, length: u32, then `length` bytes

`status` is 0, or utf8proc's negative error code, and then the length is 0. An `op` that the driver doesn't have gives the status -100. `options` has utf8proc's bits, and for ops 6, 7 and 8 also 32768 for our `decompose_first`, for which the C driver calls utf8proc twice. Text that is passed as code points is an array of `i32`.

| op | Function | Payload | Answer |
|---|---|---|---|
| 1 | Properties | code points | 20 bytes for each: category, combining class, bidi class, decomposition type, width, boundclass, indic conjunct break (`u8` each, with utf8proc's numbers), flags (`u8`: 1 mirrored, 2 ignorable, 4 ambiguous width, 8 `islower`, 16 `isupper`), then the simple upper, lower and title case (`i32` each) |
| 2 | Decode the first character | bytes, at least one | its length in bytes (`i32`) and the code point (`i32`) |
| 3 | Encode | code points | the bytes of all of them, one after another |
| 4 | Grapheme breaks with state | code points | one byte, 0 or 1, for each place between two neighbours |
| 5 | Grapheme breaks without state | code points | the same |
| 6 | Map | bytes | the resulting bytes |
| 7 | Decompose | bytes | the resulting code points |
| 8 | Map in the two steps `utf8proc_decompose` and `utf8proc_reencode` | bytes | the resulting bytes |

Properties of a number that isn't a code point are those of an unassigned one.

Some details:

- **Op 1:** a driver sends 0 for a field that its library doesn't have.
- **Requests:** a driver ends with exit status 2 at a malformed request, such as one that is cut off.
- **Op 3:** a number that isn't a code point gives no bytes. Unicode doesn't allow encoding a surrogate, and ours gives no bytes for one, but utf8proc writes three.
- **Op 5** looks at each pair of neighbours alone. GB11 needs three characters, so it never applies. utf8proc has the rules GB1 to GB9b, and joins any two regional indicators. Ours has all rules, as if nothing were before the two characters. So it also has GB9c, and it joins two regional indicators by GB12.
- **Ops 7 and 8** in our library are `mapping::decompose` with `graphemes::mark`, and then `mapping::renormalize` with `write_loosely`.
- **Ops 6, 7 and 8:** with the option `NULLTERM` the text ends before its first zero byte, or at its end if it has none.
- **Op 7:** a grapheme marker is the code point -1.
