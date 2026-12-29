/* The measuring loop of the benchmark.  It knows no library, only bench.h.
 *
 *   bench FILE REPEATS
 *
 * FILE holds UTF-8 text.  For each function it prints one line: its name, the
 * best time of REPEATS runs in nanoseconds, the number of bytes, the number of
 * code points, and what the function returned.
 */

#define _POSIX_C_SOURCE 199309L

#include <stdio.h>
#include <stdlib.h>
#include <time.h>

#include "bench.h"

static uint8_t *text;
static size_t length;
static int32_t *points;
static size_t count;

static double now(void) {
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return (double)t.tv_sec * 1e9 + (double)t.tv_nsec;
}

static void read_text(const char *name) {
  FILE *f = fopen(name, "rb");
  long size;
  if (!f || fseek(f, 0, SEEK_END) || (size = ftell(f)) < 0 || fseek(f, 0, SEEK_SET)) {
    perror(name);
    exit(1);
  }
  length = (size_t)size;
  text = malloc(length + 1);
  points = malloc(4 * length + 4);
  if (!text || !points || fread(text, 1, length, f) != length) {
    fprintf(stderr, "bench: can't read %s\n", name);
    exit(1);
  }
  fclose(f);
  /* The files are well-formed, so this needs no checks. */
  for (size_t i = 0; i < length;) {
    uint8_t b = text[i++];
    int more = b < 0x80 ? 0 : b < 0xE0 ? 1 : b < 0xF0 ? 2 : 3;
    int32_t c = more == 0 ? b : b & (0x3F >> more);
    while (more-- && i < length) c = c << 6 | (text[i++] & 0x3F);
    points[count++] = c;
  }
}

static void report(const char *name, double best, uint64_t result) {
  printf("%s %.0f %zu %zu %llu\n", name, best, length, count, (unsigned long long)result);
}

#define MEASURE(name, data, size)                             \
  do {                                                        \
    double best = 1e300;                                      \
    volatile uint64_t result = 0;                             \
    for (int i = 0; i < repeats; i++) {                       \
      double start = now();                                   \
      result = bench_##name(data, size);                      \
      double time = now() - start;                            \
      if (time < best) best = time;                           \
    }                                                         \
    report(#name, best, result);                              \
  } while (0)

int main(int argc, char **argv) {
  if (argc != 3 || atoi(argv[2]) < 1) {
    fprintf(stderr, "usage: bench FILE REPEATS\n");
    return 2;
  }
  int repeats = atoi(argv[2]);
  read_text(argv[1]);
  MEASURE(decode, text, length);
  MEASURE(nfc, text, length);
  MEASURE(nfc_short, text, length);
  MEASURE(nfd, text, length);
  MEASURE(nfkc_casefold, text, length);
  MEASURE(graphemes, points, count);
  MEASURE(lookup, points, count);
  return 0;
}
