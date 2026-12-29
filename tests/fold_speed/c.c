// The same as src/main.rt with utf8proc. Compile it with the library's source: gcc -O2 -DUTF8PROC_STATIC -I UTF8PROC c.c
// Both print the kind of text, the time of one call in 0.01 ns, and a checksum.
#include "utf8proc.c"
#include <stdio.h>
#include <time.h>
enum { N = 1 << 20 };
static int32_t codes[N];
static unsigned long now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000000ul + t.tv_nsec; }
__attribute__((noinline)) static uint32_t work(const int32_t *c) {
  uint32_t sum = 0;
  int32_t out[32];
  int last = 0;
  for (int i = 0; i < N; i++) { uint32_t n = utf8proc_decompose_char(c[i], out, 32, UTF8PROC_CASEFOLD, &last); sum = sum * 3 + n + out[0]; }
  return sum;
}
int main(void) {
  for (int kind = 0; kind < 10; kind++) {
    uint32_t r = 1, sum = 0;
    for (int i = 0; i < N; i++) {
      r = r * 1103515245u + 12345; uint32_t x = r >> 8;
      codes[i] = kind == 0 ? x % 128 : kind == 1 ? 0x61 + x % 26 : kind == 2 ? 0xc0 + x % 0x1c0 : kind == 3 ? 0x391 + x % 0x39
        : kind == 4 ? 0x410 + x % 0x40 : kind == 5 ? 0x1e00 + x % 0x200 : kind == 6 ? 0x4e00 + x % 20000 : kind == 7 ? 0xac00 + x % 11172
        : kind == 8 ? 0x1f300 + x % 0x700 : x % 0x110000;
    }
    unsigned long least = -1ul;
    for (int i = 0; i < 50; i++) {
      unsigned long t = now();
      sum = work(codes);
      t = now() - t;
      if (t < least) least = t;
    }
    printf("%d %lu %u\n", kind, least / 10486, sum);
  }
}
