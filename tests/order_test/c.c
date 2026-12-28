// Times NFD of the same long runs with utf8proc: gcc -O2 -DUTF8PROC_STATIC -I UTF8PROC c.c
#include "utf8proc.c"
#include <stdio.h>
#include <time.h>
static unsigned long now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000000ul + t.tv_nsec; }
int main(void) {
  static uint8_t text[300000]; static int32_t out[200000];
  long sizes[] = {10, 60, 100, 1000, 10000, 100000};
  for (int k = 0; k < 6; k++) {
    long size = sizes[k], n = 0; text[n++] = 'a';
    for (long i = 0; i < size; i++) { text[n++] = 0xcc; text[n++] = i * 2 < size ? 0x81 : 0xa3; }
    unsigned long best = -1ul;
    for (int i = 0; i < (size > 20000 ? 1 : 5); i++) { unsigned long t = now(); utf8proc_decompose(text, n, out, 200000, UTF8PROC_DECOMPOSE); t = now() - t; if (t < best) best = t; }
    printf("%ld marks: %lu ns each (with decoding and decomposition)\n", size, best / size);
  }
}
