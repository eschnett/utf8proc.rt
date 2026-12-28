// The same as src/main.rt with utf8proc: gcc -O2 -DUTF8PROC_STATIC -I UTF8PROC c.c
#include "utf8proc.c"
#include <stdio.h>
#include <time.h>
static unsigned long now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000000ul + t.tv_nsec; }
__attribute__((noinline)) static uint32_t count(const uint8_t *t, long n) {
  long at = 0; uint32_t s = 0; int32_t c, before = -1, state = 0;
  while (at < n) {
    long k = utf8proc_iterate(t + at, n - at, &c);
    if (k <= 0) return 0;
    if (before < 0 || utf8proc_grapheme_break_stateful(before, c, &state)) s = s * 31 + (uint32_t)at;
    before = c; at += k;
  }
  return s;
}
static uint8_t text[1 << 22];
int main(void) {
  long n = fread(text, 1, sizeof text, stdin); unsigned long best = -1ul; uint32_t s = 0;
  for (int i = 0; i < 40; i++) { unsigned long t = now(); s = count(text, n); t = now() - t; if (t < best) best = t; }
  printf("%lu %u\n", best, s);
}
