/* What a library has to provide for the benchmark.
 *
 * Each function works through the whole text once.  It returns a number that
 * depends on all of the work, so that the compiler can't leave any out, and so
 * that the numbers of two libraries can be compared.
 */
#ifndef BENCH_H
#define BENCH_H

#include <stddef.h>
#include <stdint.h>

/* Decode every character.  Returns the sum of the code points. */
uint64_t bench_decode(const uint8_t *text, size_t length);
/* Normalize into a new string and free it.  Returns the length of the result, plus its last byte. */
uint64_t bench_nfc(const uint8_t *text, size_t length);
uint64_t bench_nfd(const uint8_t *text, size_t length);
uint64_t bench_nfkc_casefold(const uint8_t *text, size_t length);
/* The same as bench_nfc for pieces of about 16 bytes, one after another.  Returns the sum of the results. */
uint64_t bench_nfc_short(const uint8_t *text, size_t length);
/* Find the breaks between code points, with state.  Returns their number. */
uint64_t bench_graphemes(const int32_t *text, size_t count);
/* Look up the category of every code point.  Returns the sum of utf8proc's numbers for them. */
uint64_t bench_lookup(const int32_t *text, size_t count);

#endif
