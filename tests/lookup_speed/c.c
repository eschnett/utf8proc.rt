// The same as src/main.rt with utf8proc. Compile it with the library's source: gcc -O2 -DUTF8PROC_STATIC -I UTF8PROC c.c
#include "utf8proc.c"
#include <stdio.h>
#include <time.h>
enum { N = 1 << 20 };
static int32_t codes[N];
static unsigned long now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000000ul + t.tv_nsec; }
__attribute__((noinline)) static uint32_t two(const int32_t *c) {
  uint32_t sum = 0;
  for (int i = 0; i < N; i++) { const utf8proc_property_t *p = utf8proc_get_property(c[i]); sum += p->combining_class + p->charwidth; }
  return sum;
}
__attribute__((noinline)) static uint32_t one(const int32_t *c) {
  uint32_t sum = 0;
  for (int i = 0; i < N; i++) sum += utf8proc_get_property(c[i])->combining_class;
  return sum;
}
__attribute__((noinline)) static uint32_t upper(const int32_t *c) {
  uint32_t sum = 0;
  for (int i = 0; i < N; i++) sum += utf8proc_toupper(c[i]);
  return sum;
}
static unsigned long best(uint32_t (*work)(const int32_t *), uint32_t *sum) {
  unsigned long least = -1ul;
  for (int i = 0; i < 50; i++) { unsigned long t = now(); *sum = work(codes); t = now() - t; if (t < least) least = t; }
  return least;
}
int main(void) {
  for (int kind = 0; kind < 4; kind++) {
    uint32_t r = 1, x, y, z;
    for (int i = 0; i < N; i++) {
      r = r * 1103515245u + 12345; uint32_t v = r >> 8;
      codes[i] = kind == 0 ? v % 128 : kind == 1 ? v % 0x530 : kind == 2 ? 0x4e00 + v % 20000 : v % 0x110000;
    }
    unsigned long c = best(one, &z), a = best(two, &x), b = best(upper, &y);
    printf("%d one %lu two %lu upper %lu %u %u\n", kind, c / 10486, a / 10486, b / 10486, x, y);
  }
}
