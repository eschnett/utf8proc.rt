/* The test driver for the C library.  The protocol is in tests/protocol/README.md.
 *
 * A malformed request (one that ends too early, code points whose length isn't
 * a multiple of 4, or an empty payload for op 2) is a mistake in the tests.
 * The protocol has no answer for it, so the driver says so and exits with
 * status 2.
 */

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "utf8proc.h"

#if __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error "This driver copies numbers as they are, so it needs a little-endian machine."
#endif

enum { PROPERTIES = 1, DECODE, ENCODE, BREAKS, BREAKS_WITHOUT_STATE, MAP, DECOMPOSE, MAP_BY_STEPS };

static void fail(const char *message) {
  fflush(stdout);
  fprintf(stderr, "driver: %s\n", message);
  exit(2);
}

/* Each buffer has exactly the size that is needed, so that the sanitizer sees
   every access outside of it. */
static void *allocate(size_t size) {
  void *result = malloc(size ? size : 1);
  if (!result) fail("out of memory");
  return result;
}

static void answer(int64_t status, const void *data, size_t length) {
  int32_t status32 = (int32_t)status;
  uint32_t length32 = (uint32_t)length;
  if (length > UINT32_MAX) fail("the answer is too long for the protocol");
  if (fwrite(&status32, 4, 1, stdout) != 1 || fwrite(&length32, 4, 1, stdout) != 1 ||
      (length && fwrite(data, 1, length, stdout) != length))
    fail("can't write the answer");
}

static void properties(const int32_t *text, size_t count) {
  uint8_t *result = allocate(20 * count);
  for (size_t i = 0; i < count; i++) {
    int32_t c = text[i];
    const utf8proc_property_t *p = utf8proc_get_property(c);
    uint8_t *out = result + 20 * i;
    int32_t mapped[3] = {utf8proc_toupper(c), utf8proc_tolower(c), utf8proc_totitle(c)};
    out[0] = (uint8_t)utf8proc_category(c);
    out[1] = (uint8_t)p->combining_class;
    out[2] = (uint8_t)p->bidi_class;
    out[3] = (uint8_t)p->decomp_type;
    out[4] = (uint8_t)utf8proc_charwidth(c);
    out[5] = (uint8_t)p->boundclass;
    out[6] = (uint8_t)p->indic_conjunct_break;
    out[7] = (uint8_t)((p->bidi_mirrored ? 1 : 0) | (p->ignorable ? 2 : 0) | (utf8proc_charwidth_ambiguous(c) ? 4 : 0) |
                       (utf8proc_islower(c) ? 8 : 0) | (utf8proc_isupper(c) ? 16 : 0));
    memcpy(out + 8, mapped, 12);
  }
  answer(0, result, 20 * count);
  free(result);
}

static void decode(const uint8_t *text, size_t length) {
  int32_t result[2];
  utf8proc_ssize_t n = utf8proc_iterate(text, (utf8proc_ssize_t)length, &result[1]);
  result[0] = (int32_t)n;
  if (n < 0)
    answer(n, NULL, 0);
  else
    answer(0, result, 8);
}

static void encode(const int32_t *text, size_t count) {
  uint8_t *result = allocate(4 * count);
  size_t length = 0;
  for (size_t i = 0; i < count; i++) {
    /* "This array must be at least 4 bytes long." */
    length += (size_t)utf8proc_encode_char(text[i], result + length);
  }
  answer(0, result, length);
  free(result);
}

static void breaks(const int32_t *text, size_t count, int with_state) {
  size_t places = count ? count - 1 : 0;
  uint8_t *result = allocate(places);
  int32_t state = 0;
  for (size_t i = 0; i < places; i++)
    result[i] = with_state ? utf8proc_grapheme_break_stateful(text[i], text[i + 1], &state)
                           : utf8proc_grapheme_break(text[i], text[i + 1]);
  answer(0, result, places);
  free(result);
}

/* UTF8PROC_DECOMPOSE_FIRST: decompose the text canonically before everything else.  utf8proc 2.12 doesn't have this option.  There it
   takes another call before. */
#define DECOMPOSE_FIRST (1u << 15)

/* Makes that call if it is needed.  Then `*text` is new, and the caller has to free it. */
static int64_t decompose_first(const uint8_t **text, size_t *length, uint32_t *options, uint8_t **first) {
  *first = NULL;
#if UTF8PROC_VERSION_MAJOR == 2 && UTF8PROC_VERSION_MINOR < 13
  if (*options & DECOMPOSE_FIRST) {
    utf8proc_ssize_t n = utf8proc_map(*text, (utf8proc_ssize_t)*length, first, UTF8PROC_DECOMPOSE | (*options & UTF8PROC_NULLTERM));
    if (n < 0) return n;
    *text = *first;
    *length = (size_t)n;
    *options &= ~DECOMPOSE_FIRST;
  }
#else
  (void)text, (void)length, (void)options;
#endif
  return 0;
}

static void map(const uint8_t *text, size_t length, uint32_t options) {
  uint8_t *result = NULL, *first;
  utf8proc_ssize_t n = decompose_first(&text, &length, &options, &first);
  if (n == 0) n = utf8proc_map(text, (utf8proc_ssize_t)length, &result, options);
  utf8proc_free(first);
  if (n < 0) {
    if (result) fail("utf8proc_map returned both an error and a string");
    answer(n, NULL, 0);
    return;
  }
  /* "in any case the result will be NULL terminated" */
  if (result[n] != 0) fail("the result of utf8proc_map isn't terminated");
  answer(0, result, (size_t)n);
  utf8proc_free(result);
}

static void decompose(const uint8_t *text, size_t length, uint32_t options, int reencode) {
  int32_t *result;
  uint8_t *first;
  utf8proc_ssize_t size = decompose_first(&text, &length, &options, &first), n;
  if (size == 0) size = utf8proc_decompose(text, (utf8proc_ssize_t)length, NULL, 0, options);
  if (size < 0) {
    utf8proc_free(first);
    answer(size, NULL, 0);
    return;
  }
  /* utf8proc_reencode needs one byte more. */
  result = allocate(4 * (size_t)size + (reencode ? 1 : 0));
  n = utf8proc_decompose(text, (utf8proc_ssize_t)length, result, size, options);
  utf8proc_free(first);
  if (n != size) fail("utf8proc_decompose returned two different lengths");
  if (reencode) {
    n = utf8proc_reencode(result, n, options);
    if (n < 0 || n > 4 * size) fail("utf8proc_reencode returned an impossible length");
    if (((uint8_t *)result)[n] != 0) fail("the result of utf8proc_reencode isn't terminated");
    answer(0, result, (size_t)n);
  } else {
    answer(0, result, 4 * (size_t)n);
  }
  free(result);
}

int main(void) {
  static char input[1 << 16], output[1 << 16];
  uint8_t head[9];
  size_t got;
  setvbuf(stdin, input, _IOFBF, sizeof input);
  setvbuf(stdout, output, _IOFBF, sizeof output);

  while ((got = fread(head, 1, sizeof head, stdin)) == sizeof head) {
    uint8_t op = head[0];
    uint32_t options, length;
    uint8_t *data;
    memcpy(&options, head + 1, 4);
    memcpy(&length, head + 5, 4);

    /* With NULLTERM, the library reads up to a zero byte and ignores the
       length.  So the text gets one, but only then. */
    int terminated = (op == MAP || op == DECOMPOSE || op == MAP_BY_STEPS) && (options & UTF8PROC_NULLTERM);
    data = allocate((size_t)length + (terminated ? 1 : 0));
    if (fread(data, 1, length, stdin) != length) fail("a request ends too early");
    if (terminated) data[length] = 0;

    int code_points = op == PROPERTIES || op == ENCODE || op == BREAKS || op == BREAKS_WITHOUT_STATE;
    if (code_points && length % 4 != 0) fail("code points whose length isn't a multiple of 4");
    if (op == DECODE && length == 0) fail("nothing to decode");

    switch (op) {
      case PROPERTIES: properties((const int32_t *)data, length / 4); break;
      case DECODE: decode(data, length); break;
      case ENCODE: encode((const int32_t *)data, length / 4); break;
      case BREAKS: breaks((const int32_t *)data, length / 4, 1); break;
      case BREAKS_WITHOUT_STATE: breaks((const int32_t *)data, length / 4, 0); break;
      case MAP: map(data, length, options); break;
      case DECOMPOSE: decompose(data, length, options, 0); break;
      case MAP_BY_STEPS: decompose(data, length, options, 1); break;
      default: answer(-100, NULL, 0);
    }
    free(data);
  }
  if (ferror(stdin)) fail("can't read the requests");
  if (got != 0) fail("a request ends too early");
  if (fflush(stdout) != 0) fail("can't write the answer");
  return 0;
}
