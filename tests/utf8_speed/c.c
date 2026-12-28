// The same as src/main.rt with utf8proc: gcc -O2 -DUTF8PROC_STATIC -I UTF8PROC c.c
#include "utf8proc.c"
#include <stdio.h>
#include <time.h>
typedef unsigned long u64;
static u64 now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000000ul + t.tv_nsec; }
static u64 mix(u64 s, u64 v) { return ((s << 5 | s >> 59) ^ v) * 0x9e3779b97f4a7c15ul; }
static u64 add(u64 sum, const uint8_t *t, int n) {
  int32_t c; long k = utf8proc_iterate(t, n, &c); uint32_t code = k > 0 ? (uint32_t)c : 0xffffffffu; if (k < 0) k = 0;
  return mix(sum, (u64)code * 8 + k);
}
static u64 strings(void) {
  static const uint8_t e[16] = {0, 0x41, 0x7f, 0x80, 0x81, 0x8f, 0x90, 0x9f, 0xa0, 0xbf, 0xc0, 0xc2, 0xe0, 0xed, 0xf4, 0xff};
  u64 s = 0;
  for (int a = 0; a < 256; a++) {
    uint8_t t[4] = {a}; s = add(s, t, 1);
    for (int b = 0; b < 256; b++) { t[1] = b; s = add(s, t, 2); for (int c = 0; c < 256; c++) { t[2] = c; s = add(s, t, 3); } }
    for (int b = 0; b < 16; b++) for (int c = 0; c < 16; c++) for (int d = 0; d < 16; d++) { t[1] = e[b]; t[2] = e[c]; t[3] = e[d]; s = add(s, t, 4); }
  }
  return s;
}
static u64 encoded(void) {
  u64 s = 0;
  for (int32_t c = 0; c < 0x110010; c++) {
    uint8_t t[4]; long n = c >= 0xd800 && c < 0xe000 ? 0 : utf8proc_encode_char(c, t); // the C library also encodes surrogates
    u64 v = n; for (int i = 0; i < n; i++) v = v * 256 + t[i];
    s = mix(s, v);
  }
  return s;
}
__attribute__((noinline)) static uint32_t decode(const uint8_t *t, long n) {
  long at = 0; uint32_t s = 0; int32_t c;
  while (at < n) { long k = utf8proc_iterate(t + at, n - at, &c); if (k <= 0) return 0; s += c; at += k; }
  return s;
}
__attribute__((noinline)) static uint32_t encode(const int32_t *c, long n, uint8_t *out) {
  long at = 0; for (long i = 0; i < n; i++) at += utf8proc_encode_char(c[i], out + at); return at;
}
static uint8_t text[1 << 22], out[1 << 22]; static int32_t codes[1 << 22];
int main(void) {
  long n = fread(text, 1, sizeof text, stdin), m = 0;
  if (!n) { printf("%lu %lu\n", strings(), encoded()); return 0; }
  for (long at = 0; at < n;) at += utf8proc_iterate(text + at, n - at, &codes[m++]);
  u64 a = -1ul, b = -1ul; uint32_t x = 0, y = 0;
  for (int i = 0; i < 40; i++) {
    u64 t = now(); x = decode(text, n); t = now() - t; if (t < a) a = t;
    t = now(); y = encode(codes, m, out); t = now() - t; if (t < b) b = t;
  }
  printf("%lu %lu %u %u\n", a, b, x, y);
}
