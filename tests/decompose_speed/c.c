// The same as src/main.rt with utf8proc. Compile it with the library's source: gcc -O2 -DUTF8PROC_STATIC -I UTF8PROC c.c
// Both print the kind of text, whether it is the compatibility decomposition, the time of one call in 0.01 ns, and a checksum.
#include "utf8proc.c"
#include <stdio.h>
#include <time.h>
enum { N = 1 << 20 };
static int32_t codes[N];
static const int32_t latin[16] = {0xe9, 0xe8, 0xe0, 0xfc, 0xf6, 0xe4, 0xe7, 0xf1, 0x159, 0x161, 0x10d, 0x17e, 0xe5, 0x1ec7, 0x1ed9, 0xea};
static unsigned long now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000000ul + t.tv_nsec; }
__attribute__((noinline)) static uint32_t work(const int32_t *c, unsigned options) {
  uint32_t sum = 0;
  int32_t out[32];
  int last = 0;
  for (int i = 0; i < N; i++) { uint32_t n = utf8proc_decompose_char(c[i], out, 32, options, &last); sum = sum * 3 + n + out[0]; }
  return sum;
}
int main(void) {
  for (int kind = 0; kind < 8; kind++) {
    uint32_t r = 1, sum = 0;
    for (int i = 0; i < N; i++) {
      r = r * 1103515245u + 12345; uint32_t x = r >> 8;
      codes[i] = kind == 0 ? x % 128 : kind == 1 ? 0xc0 + x % 0x1c0 : kind == 2 ? latin[x % 16]
        : kind == 3 ? (x % 8 == 0 ? latin[x / 8 % 16] : 0x61 + x / 8 % 26) : kind == 4 ? 0x4e00 + x % 20000
        : kind == 5 ? 0xac00 + x % 11172 : kind == 6 ? 0xf900 + x % 0x700 : x % 0x110000;
    }
    for (int k = 0; k < 2; k++) {
      unsigned long least = -1ul;
      for (int i = 0; i < 50; i++) {
        unsigned long t = now();
        sum = work(codes, UTF8PROC_DECOMPOSE | (k ? UTF8PROC_COMPAT : 0));
        t = now() - t;
        if (t < least) least = t;
      }
      printf("%d %s %lu %u\n", kind, k ? "true" : "false", least / 10486, sum);
    }
  }
}
