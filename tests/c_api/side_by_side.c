/* Calls our library and the C library side by side: side_by_side OURS.so THEIRS.so [SEED [PART]]
 *
 * It covers what the protocol of the other tests doesn't have: the whole record of every code point, single characters with every option,
 * buffers that are too small, `utf8proc_normalize_utf32` and `utf8proc_reencode` on any numbers, strings with a negative length, and wrong
 * arguments.  "Theirs" has to be utf8proc at commit f72a402.  Every difference that is accepted is written down here, with its reason.
 */
#define _GNU_SOURCE
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <dlfcn.h>
#endif

#include "utf8proc.h"

#define FUNCTIONS(F) \
  F(version) F(unicode_version) F(errmsg) F(iterate) F(codepoint_valid) F(encode_char) F(get_property) F(decompose_char) F(decompose) \
  F(decompose_custom) F(normalize_utf32) F(reencode) F(grapheme_break_stateful) F(grapheme_break) F(tolower) F(toupper) F(totitle) \
  F(islower) F(isupper) F(charwidth) F(charwidth_ambiguous) F(category) F(category_string) F(map) F(map_custom) F(NFD) F(NFC) F(NFKD) \
  F(NFKC) F(NFKC_Casefold) F(free)

struct library {
#define F(name) __typeof__(utf8proc_##name) *name;
  FUNCTIONS(F)
#undef F
  const utf8proc_int8_t *utf8class;
};

static struct library ours, theirs;
static long failures, cases;

static void fail(const char *format, ...) {
  va_list args;
  if (++failures > 20) return;
  va_start(args, format);
  fprintf(stderr, "FAILED: ");
  vfprintf(stderr, format, args);
  fprintf(stderr, "\n");
  va_end(args);
}
#define CHECK(condition, ...) do { cases++; if (!(condition)) fail(__VA_ARGS__); } while (0)

#ifdef _WIN32
enum { RTLD_NOW, RTLD_LOCAL };
static void *dlopen(const char *path, int mode) { return (void)mode, (void *)LoadLibraryA(path); }
static void *dlsym(void *handle, const char *name) { return (void *)(intptr_t)GetProcAddress((HMODULE)handle, name); }
static const char *dlerror(void) {
  static char message[50];
  snprintf(message, sizeof message, "Windows error %lu", GetLastError());
  return message;
}
#endif

static void *find(void *handle, const char *name) {
  void *result = dlsym(handle, name);
  if (!result) {
    fprintf(stderr, "%s\n", dlerror());
    exit(1);
  }
  return result;
}

static struct library load(const char *path) {
  struct library result;
  void *handle = dlopen(path, RTLD_NOW | RTLD_LOCAL);
  if (!handle) {
    fprintf(stderr, "%s\n", dlerror());
    exit(1);
  }
#define F(name) *(void **)&result.name = find(handle, "utf8proc_" #name);
  FUNCTIONS(F)
#undef F
  result.utf8class = find(handle, "utf8proc_utf8class");
  return result;
}

static uint64_t state;
static uint32_t below(uint32_t n) {
  state ^= state << 13, state ^= state >> 7, state ^= state << 17;
  return (uint32_t)((state >> 16) % n);
}

/* utf8proc loses Default_Ignorable_Code_Point, Extended_Pictographic and the class Control of unassigned characters (bug, #383). */
static char *lost;
static int is_hangul(int32_t c) { return c >= 0xAC00 && c < 0xD7A4; }

static void characters(void) {
  long ignorable = 0, pictographic = 0;
  for (int32_t c = -2; c < 0x110003; c++) {
    if (c == 0x110002) c = INT32_MAX;
    const utf8proc_property_t *a = ours.get_property(c), *b = theirs.get_property(c);
    uint8_t x[4] = {1, 2, 3, 4}, y[4] = {1, 2, 3, 4};
#define SAME(field) CHECK(a->field == b->field, "%s of %X: %d, not %d", #field, c, (int)a->field, (int)b->field)
    SAME(category); SAME(combining_class); SAME(bidi_class); SAME(decomp_type); SAME(comb_length); SAME(comb_issecond);
    SAME(bidi_mirrored); SAME(comp_exclusion); SAME(control_boundary); SAME(charwidth); SAME(ambiguous_width); SAME(indic_conjunct_break);
#define PRESENT(field, none) CHECK(a->field == (b->field == none ? none : 0), "%s of %X: %X, not %X", #field, c, a->field, b->field)
    PRESENT(decomp_seqindex, UINT16_MAX); PRESENT(casefold_seqindex, UINT16_MAX); PRESENT(comb_index, 0x3ff);
    PRESENT(uppercase_seqindex, UINT16_MAX); PRESENT(lowercase_seqindex, UINT16_MAX); PRESENT(titlecase_seqindex, UINT16_MAX);
    CHECK(a->pad == 0, "pad of %X", c);
    if (b->category == 0 && (a->ignorable != b->ignorable || a->boundclass != b->boundclass)) {
      CHECK(a->ignorable ? a->boundclass == UTF8PROC_BOUNDCLASS_CONTROL : a->boundclass == UTF8PROC_BOUNDCLASS_EXTENDED_PICTOGRAPHIC,
            "class of %X: %d", c, a->boundclass);
      a->ignorable ? ignorable++ : pictographic++;
      lost[c] = 1;
    } else {
      SAME(ignorable); SAME(boundclass);
    }
#define EQUAL(name) CHECK(ours.name(c) == theirs.name(c), "%s of %X: %d, not %d", #name, c, (int)ours.name(c), (int)theirs.name(c))
    EQUAL(codepoint_valid); EQUAL(tolower); EQUAL(toupper); EQUAL(totitle); EQUAL(islower); EQUAL(isupper); EQUAL(charwidth);
    EQUAL(charwidth_ambiguous); EQUAL(category);
    CHECK(!strcmp(ours.category_string(c), theirs.category_string(c)), "category_string of %X", c);
    CHECK(ours.encode_char(c, x) == theirs.encode_char(c, y) && !memcmp(x, y, 4), "encode_char of %X", c);
    if (c == INT32_MAX) break;
  }
  CHECK(ours.category(INT32_MIN) == 0 && ours.tolower(INT32_MIN) == INT32_MIN && !ours.codepoint_valid(INT32_MIN), "INT32_MIN");
  /* The numbers from DerivedCoreProperties.txt and emoji-data.txt */
  CHECK(ignorable == 3769 && pictographic == 1426, "%ld ignorable and %ld pictographic characters differ", ignorable, pictographic);
  CHECK(!memcmp(ours.utf8class, theirs.utf8class, 256), "utf8class");
  for (int e = 1; e >= -8; e--)
    CHECK(e == UTF8PROC_ERROR_INVALIDARG || !strcmp(ours.errmsg(e), theirs.errmsg(e)), "errmsg of %d", e);
  CHECK(!strcmp(ours.unicode_version(), theirs.unicode_version()), "unicode_version");
  CHECK(!strcmp(ours.version(), "2.13.0"), "version");
}

static void single_characters(void) {
  static const unsigned forms[] = {0, UTF8PROC_COMPOSE, UTF8PROC_DECOMPOSE, UTF8PROC_DECOMPOSE | UTF8PROC_COMPAT, UTF8PROC_COMPAT,
                                   UTF8PROC_COMPOSE | UTF8PROC_DECOMPOSE};
  static const unsigned others[] = {0, UTF8PROC_REJECTNA, UTF8PROC_IGNORE, UTF8PROC_STRIPNA, UTF8PROC_LUMP, UTF8PROC_STRIPMARK, UTF8PROC_CASEFOLD,
                                    UTF8PROC_CASEFOLD | UTF8PROC_STRIPMARK | UTF8PROC_LUMP | UTF8PROC_NLF2LF, UTF8PROC_CHARBOUND,
                                    UTF8PROC_CASEFOLD | UTF8PROC_IGNORE | UTF8PROC_CHARBOUND, UTF8PROC_NLF2LS | UTF8PROC_LUMP | UTF8PROC_STRIPCC};
  int32_t before[64], a[64], b[64];
  for (int32_t c = -1; c < 0x110001; c++) {
    /* Of the characters without a line of their own in UnicodeData.txt, some are enough. */
    int dull = c >= 0x20000 && c < 0xE0000 && !(c >= 0x2F800 && c < 0x2FA20);
    if ((dull || c >= 0xE0200 || (c >= 0x3400 && c < 0xA000)) && below(100)) continue;
    int combinations = c < 0x3000 || (c >= 0xA000 && c < 0xAC00) || (c >= 0xF900 && !dull && c < 0x20000) ? 66 : 6;
    for (int k = 0; k < combinations; k++) {
      int pick = combinations == 66 ? k : (int)below(66);
      unsigned options = forms[pick % 6] | others[pick / 6];
      utf8proc_ssize_t size = below(4) ? 64 : below(5), n, m;
      int bounds = options & UTF8PROC_CHARBOUND;
      int32_t s = 0, t = 0;
      if (c >= 0 && lost[c] && options & (UTF8PROC_IGNORE | UTF8PROC_CHARBOUND)) continue;                          /* the bug above */
      if (is_hangul(c) && bounds && options & (UTF8PROC_COMPOSE | UTF8PROC_DECOMPOSE)) continue;            /* no marks at syllables (bug, #374) */
      if (bounds && below(2)) s = t = (int32_t)(theirs.get_property(0x61 + (int32_t)below(0x3000))->boundclass);
      memset(before, 0x55, sizeof before), memcpy(a, before, sizeof a), memcpy(b, before, sizeof b);
      int32_t start = s;
      n = ours.decompose_char(c, size ? a : NULL, size, options, bounds ? &s : NULL);
      m = theirs.decompose_char(c, size ? b : NULL, size, options, bounds ? &t : NULL);
      CHECK(n == m, "decompose_char %X, options %X, size %zd, state %X: %zd, not %zd", c, options, size, start, n, m);
      if (n <= size) CHECK(!memcmp(a, b, sizeof a), "decompose_char %X, options %X, state %X", c, options, start);
      CHECK(!memcmp(a + size, before + size, sizeof a - 4 * (size_t)size), "decompose_char %X, options %X wrote past %zd", c, options, size);
      if (bounds && n > 0)      /* The numbers of the states can differ, but not what follows from them. */
        for (int i = 0; i < 8; i++) {
          static const int32_t next[] = {0x61, 0x301, 0x200D, 0x1F600, 0x1F1E6, 0x915, 0x1160, 0x11A8};
          int32_t s2 = s, t2 = t;
          CHECK(ours.grapheme_break_stateful(c, next[i], &s2) == theirs.grapheme_break_stateful(c, next[i], &t2),
                "after decompose_char %X, options %X, state %X: %X", c, options, start, next[i]);
        }
    }
  }
}

static int32_t any(void) {
  static const int32_t special[] = {0x0A, 0x0D, 0x85, 0x09, 0x0B, 0x0C, 0x01, 0x7F, 0x90, 0x41, 0x61, 0x65, 0x1100, 0x1161, 0x11A7, 0x11A8, 0xAC00,
                                    0xAC01, 0x301, 0x323, 0x345, 0x3B1, 0x915, 0x94D, 0x93C, 0x200D, 0x1F468, 0x1F1E6, 0x2028, 0xFB01, 0x958, 0x344};
  uint32_t k = below(10);
  return k < 6 ? special[below(sizeof special / 4)] : k < 8 ? (int32_t)below(0x500) : k < 9 ? (int32_t)below(0x20000) : (int32_t)below(0x110000);
}

/* Lists of numbers, also some that decompose never gives */
static void lists(void) {
  for (long round = 0; round < 1500000; round++) {
    int32_t a[20], b[20], given[20];
    utf8proc_ssize_t n = below(14), m, k;
    unsigned options = (below(2) ? UTF8PROC_COMPOSE : 0) | (below(2) ? UTF8PROC_CHARBOUND : 0) | below(2) * UTF8PROC_STRIPCC |
                       below(2) * UTF8PROC_NLF2LS | below(2) * UTF8PROC_NLF2PS | below(2) * UTF8PROC_LUMP | below(2) * UTF8PROC_STABLE;
    int composes = options & UTF8PROC_COMPOSE;
    for (int i = 0; i < n; i++) {
      do {
        given[i] = below(6) ? any() : below(3) ? -1 : below(2) ? 0x110000 + (int32_t)below(1000) : -2 - (int32_t)below(1000);
        /* Ours puts the marks in order again before it composes, since STRIPCC can bring marks together.  utf8proc doesn't, so this gives it only
           lists in order, and no control character before a mark. */
      } while (composes && i > 0 && ours.get_property(given[i])->combining_class > 0 &&
               (ours.get_property(given[i - 1])->combining_class > ours.get_property(given[i])->combining_class ||
                ours.get_property(given[i - 1])->category == UTF8PROC_CATEGORY_CC));
    }
    /* A mark that is removed as well can stand between a control character and a mark. */
    if (composes && options & UTF8PROC_STRIPCC && options & UTF8PROC_CHARBOUND) {
      int skip = 0;
      for (int i = 1; i + 1 < n; i++) skip |= given[i] == -1 && ours.get_property(given[i + 1])->category == UTF8PROC_CATEGORY_CC;
      if (skip) continue;
    }
    /* Two marks in a row: utf8proc drops one for each control character after them, and ours only the one before the character. decompose never
       gives two in a row. */
    if (options & UTF8PROC_STRIPCC && options & UTF8PROC_CHARBOUND)
      for (int i = 1; i < n; i++)
        if (given[i] == -1 && given[i - 1] == -1) given[i] = 0x61;
    for (int i = 0; i < 20; i++) a[i] = b[i] = i < n ? given[i] : 0x55555555;
    m = ours.normalize_utf32(a, n, options), k = theirs.normalize_utf32(b, n, options);
    CHECK(m == k && !memcmp(a, b, 4 * (size_t)(m > 0 ? m : 0)), "normalize_utf32, options %X, round %ld", options, round);
    CHECK(!memcmp(a + n, b + n, sizeof a - 4 * (size_t)n), "normalize_utf32 wrote past the end, round %ld", round);
    for (int i = 0; i < 20; i++) a[i] = b[i] = i < n ? given[i] : 0x55555555;
    m = ours.reencode(a, n, options), k = theirs.reencode(b, n, options);
    CHECK(m == k && !memcmp(a, b, (size_t)(m > 0 ? m : 0) + 1), "reencode, options %X, round %ld", options, round);
    CHECK(!memcmp((char *)(a + n) + 1, (char *)(b + n) + 1, sizeof a - 4 * (size_t)n - 1), "reencode wrote past the end, round %ld", round);
  }
}

static void grapheme_breaks(void) {
  static int32_t pool[4000];
  for (int i = 0; i < 4000; i++) do pool[i] = any(); while (lost[pool[i]]);
  for (long round = 0; round < 200000; round++) {
    int32_t s = 0, t = 0, before = pool[below(4000)];
    /* "it is safe to reset the state to zero after a grapheme break" */
    int resets = (int)below(2);
    for (int i = 0; i < 12; i++) {
      int32_t next = below(20) ? pool[below(4000)] : below(2) ? -1 : 0x110000;
      int x = ours.grapheme_break_stateful(before, next, &s), y = theirs.grapheme_break_stateful(before, next, &t);
      CHECK(x == y, "grapheme_break_stateful %X %X: %d", before, next, x);
      CHECK(ours.grapheme_break(before, next) == theirs.grapheme_break(before, next), "grapheme_break %X %X", before, next);
      CHECK(ours.grapheme_break_stateful(before, next, NULL) == theirs.grapheme_break(before, next), "grapheme_break_stateful without state");
      if (x && resets) s = t = 0;
      before = next;
    }
  }
}

/* The bytes are at the end of an allocation of their own, so that a sanitizer or valgrind sees every byte that is read too much. */
static void bytes(void) {
  static const uint8_t some[] = {0, 0x41, 0x7F, 0x80, 0x8F, 0x90, 0x9F, 0xA0, 0xBF, 0xC0, 0xC1, 0xC2, 0xDF, 0xE0, 0xE1, 0xED, 0xEF, 0xF0, 0xF1, 0xF4, 0xF5, 0xFF};
  for (long round = 0; round < 1000000; round++) {
    size_t n = 1 + below(6);
    uint8_t *text = malloc(n);
    int32_t c = 5, d = 5;
    utf8proc_ssize_t length = below(2) ? (utf8proc_ssize_t)below((uint32_t)n + 1) : -1 - (utf8proc_ssize_t)below(3);
    for (size_t i = 0; i < n; i++) text[i] = below(4) ? some[below(sizeof some)] : (uint8_t)below(256);
    if (length < 0) text[n - 1] = 0;
    CHECK(ours.iterate(text, length, &c) == theirs.iterate(text, length, &d) && c == d, "iterate, round %ld", round);
    free(text);
  }
}

/* A character of the user, by a table that `data` points to */
struct rule { int32_t from, to; int calls; };
static int32_t replace(int32_t c, void *data) {
  struct rule *rule = data;
  rule->calls++;
  return c == rule->from ? rule->to : c;
}

static void texts(void) {
  for (long round = 0; round < 300000; round++) {
    int32_t codes[12], a[80], b[80];
    uint8_t text[50], *x = (uint8_t *)1, *y = (uint8_t *)1;
    size_t length = 0;
    int n = (int)below(12), other = 0;
    unsigned options = below(1 << 15) & ~(unsigned)(UTF8PROC_CHARBOUND | UTF8PROC_STRIPCC | UTF8PROC_REJECTNA);   /* The other tests have these. */
    for (int i = 0; i < n; i++) {
      do codes[i] = any(); while (lost[codes[i]] || !theirs.codepoint_valid(codes[i]) || codes[i] == 0);
      length += (size_t)theirs.encode_char(codes[i], text + length);
    }
    text[length] = 0;
    struct rule rule = {n ? codes[0] : 0x61, any(), 0}, rule2 = {rule.from, rule.to, 0};
    if (lost[rule.to]) continue;
    if (!theirs.codepoint_valid(rule.to)) other = 1;    /* utf8proc encodes surrogates that come from the caller's function. Ours refuses them. */
    utf8proc_ssize_t k = ours.map_custom(text, (utf8proc_ssize_t)length, &x, options, replace, &rule);
    utf8proc_ssize_t m = theirs.map_custom(text, (utf8proc_ssize_t)length, &y, options, replace, &rule2);
    if (other && n && m >= 0)
      CHECK(k == UTF8PROC_ERROR_NOTASSIGNED && !x, "map_custom with a surrogate: %zd", k);
    else {
      CHECK(k == m && !x == !y && (!x || !memcmp(x, y, (size_t)m + 1)), "map_custom, options %X, round %ld: %zd, not %zd", options, round, k, m);
      CHECK(k < 0 || rule.calls == n, "map_custom called the function %d times", rule.calls);
    }
    ours.free(x), theirs.free(y);
    k = ours.decompose_custom(text, (utf8proc_ssize_t)length, NULL, 0, options, replace, &rule);
    m = theirs.decompose_custom(text, (utf8proc_ssize_t)length, NULL, 0, options, replace, &rule2);
    CHECK(k == (other && n && m >= 0 ? UTF8PROC_ERROR_NOTASSIGNED : m), "decompose_custom, options %X, round %ld: %zd, not %zd", options, round, k, m);
    /* A buffer of any size.  If it is too small, only the length is right. */
    utf8proc_ssize_t size = below(3) ? 80 : below(12);
    memset(a, 0x55, sizeof a), memset(b, 0x55, sizeof b);
    k = ours.decompose(text, (utf8proc_ssize_t)length, a, size, options), m = theirs.decompose(text, (utf8proc_ssize_t)length, b, size, options);
    CHECK(k == m, "decompose, options %X: %zd, not %zd", options, k, m);
    if (k <= size) CHECK(!memcmp(a, b, sizeof a), "decompose, options %X, round %ld", options, round);
    for (int i = (int)size; i < 80; i++) CHECK(a[i] == 0x55555555, "decompose wrote past %zd", size);
  }
  static const char *some[] = {"", "e\xCC\x81", "\xC3\xA9 \xEF\xAC\x81 \xCE\xA3\xC2\xAD", "\xFF"};
  for (int i = 0; i < 4; i++) {
    const uint8_t *text = (const uint8_t *)some[i];
#define FORM(name) do { uint8_t *x = ours.name(text), *y = theirs.name(text); \
    CHECK(!x == !y && (!x || !strcmp((char *)x, (char *)y)), #name " of %d", i); ours.free(x), theirs.free(y); } while (0)
    FORM(NFD); FORM(NFC); FORM(NFKD); FORM(NFKC); FORM(NFKC_Casefold);
  }
}

/* Where the C library would crash, or do something that nobody promised */
static void wrong_arguments(void) {
  const uint8_t *text = (const uint8_t *)"e\xCC\x81";
  int32_t buffer[8] = {0}, c = 7, *crooked = (int32_t *)((char *)buffer + 1);
  uint8_t *out = (uint8_t *)1;
  const int bad = UTF8PROC_ERROR_INVALIDARG;
  CHECK(ours.iterate(NULL, 1, &c) == bad && c == -1 && ours.iterate(NULL, 0, &c) == 0 && ours.iterate(text, 1, NULL) == bad, "iterate");
  CHECK(ours.encode_char(0x41, NULL) == 0, "encode_char");
  CHECK(ours.map(NULL, 1, &out, 0) == bad && !out && ours.map(NULL, 0, &out, UTF8PROC_NULLTERM) == bad && !out, "map without a text");
  CHECK(ours.map(text, -1, &out, 0) == bad && !out && ours.map(text, 1, NULL, 0) == bad, "map");
  CHECK(ours.map(NULL, 0, &out, 0) == 0 && out && !*out, "map of an empty text");
  ours.free(out), ours.free(NULL);
  CHECK(!ours.NFC(NULL) && !ours.NFKC_Casefold(NULL), "NFC");
  CHECK(ours.decompose(text, 3, NULL, 0, 0) == 2 && ours.decompose(text, 3, NULL, 2, 0) == bad && ours.decompose(text, 3, buffer, -1, 0) == bad, "decompose");
  CHECK(ours.decompose(text, 3, crooked, 2, 0) == bad && ours.decompose(text, -3, buffer, 8, 0) == bad, "decompose");
  CHECK(ours.decompose_char(0xE9, NULL, 1, UTF8PROC_DECOMPOSE, NULL) == bad && ours.decompose_char(0xE9, NULL, 0, UTF8PROC_DECOMPOSE, NULL) == 2, "decompose_char");
  CHECK(ours.normalize_utf32(NULL, 1, 0) == bad && ours.normalize_utf32(buffer, -1, 0) == bad && ours.normalize_utf32(NULL, 0, 0) == 0 &&
        ours.normalize_utf32(crooked, 1, 0) == bad && ours.normalize_utf32(buffer, PTRDIFF_MAX, 0) == UTF8PROC_ERROR_OVERFLOW, "normalize_utf32");
  CHECK(ours.reencode(NULL, 0, 0) == bad && ours.reencode(buffer, -1, 0) == bad && ours.reencode(crooked, 1, 0) == bad, "reencode");
  CHECK(!strcmp(ours.errmsg(bad), "Invalid argument, such as a null pointer or a negative length."), "errmsg");
  c = 0x12345678;       /* a state that no call gives counts as the start of a text */
  CHECK(ours.grapheme_break_stateful(0x61, 0x301, &c) && c > 0, "a wrong state");
}

int main(int argc, char **argv) {
  if (argc < 3) {
    fprintf(stderr, "usage: side_by_side OURS.so THEIRS.so [SEED [PART]]\n");
    return 2;
  }
  ours = load(argv[1]), theirs = load(argv[2]);
  state = argc > 3 ? strtoull(argv[3], NULL, 10) * 2 + 1 : 2027;
  for (int i = 0; i < 20; i++) below(1);
  lost = (char *)calloc(1, 0x110002);
  struct { const char *name; void (*run)(void); } parts[] = {{"single characters", single_characters},
    {"grapheme breaks", grapheme_breaks}, {"bytes", bytes}, {"lists", lists}, {"texts", texts}, {"wrong arguments", wrong_arguments}};
  characters();         /* The other parts need to know which characters differ. */
  printf("%-18s %10ld checks\n", "characters", cases);
  for (size_t i = 0; i < sizeof parts / sizeof *parts; i++) {
    long before = cases;
    if (argc > 4 && strcmp(argv[4], parts[i].name)) continue;
    parts[i].run();
    printf("%-18s %10ld checks\n", parts[i].name, cases - before);
    fflush(stdout);
  }
  printf(failures ? "%ld checks FAILED\n" : "all right\n", failures);
  return failures != 0;
}
