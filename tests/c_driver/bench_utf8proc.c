/* The functions of bench.h for the C library. */

#include <stdlib.h>

#include "bench.h"
#include "utf8proc.h"

uint64_t bench_decode(const uint8_t *text, size_t length) {
  uint64_t sum = 0;
  size_t i = 0;
  while (i < length) {
    int32_t c;
    utf8proc_ssize_t n = utf8proc_iterate(text + i, (utf8proc_ssize_t)(length - i), &c);
    if (n <= 0) abort();
    sum += (uint64_t)c;
    i += (size_t)n;
  }
  return sum;
}

static uint64_t map(const uint8_t *text, size_t length, unsigned int options) {
  uint8_t *result;
  utf8proc_ssize_t n = utf8proc_map(text, (utf8proc_ssize_t)length, &result, options);
  if (n < 0) abort();
  uint64_t sum = (uint64_t)n + (n ? result[n - 1] : 0);
  utf8proc_free(result);
  return sum;
}

uint64_t bench_nfc(const uint8_t *text, size_t length) {
  return map(text, length, UTF8PROC_STABLE | UTF8PROC_COMPOSE);
}

uint64_t bench_nfc_short(const uint8_t *text, size_t length) {
  uint64_t sum = 0;
  for (size_t start = 0; start < length;) {
    size_t end = start + 16 < length ? start + 16 : length;
    while (end < length && (text[end] & 0xC0) == 0x80) end++;
    sum += map(text + start, end - start, UTF8PROC_STABLE | UTF8PROC_COMPOSE);
    start = end;
  }
  return sum;
}

uint64_t bench_nfd(const uint8_t *text, size_t length) {
  return map(text, length, UTF8PROC_STABLE | UTF8PROC_DECOMPOSE);
}

uint64_t bench_nfkc_casefold(const uint8_t *text, size_t length) {
  return map(text, length,
             UTF8PROC_STABLE | UTF8PROC_COMPOSE | UTF8PROC_COMPAT | UTF8PROC_CASEFOLD | UTF8PROC_IGNORE);
}

uint64_t bench_graphemes(const int32_t *text, size_t count) {
  uint64_t breaks = 0;
  int32_t state = 0;
  for (size_t i = 1; i < count; i++) breaks += utf8proc_grapheme_break_stateful(text[i - 1], text[i], &state);
  return breaks;
}

uint64_t bench_lookup(const int32_t *text, size_t count) {
  uint64_t sum = 0;
  for (size_t i = 0; i < count; i++) sum += (uint64_t)utf8proc_get_property(text[i])->category;
  return sum;
}
