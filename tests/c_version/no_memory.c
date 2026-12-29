// Lets each request for memory fail, one after another. Every function has to say so, and free everything. Run it with the address sanitizer.
// With CONSTRUCTS it does that for constructs/src/lib.rt.
#include <stdio.h>
#include <stdlib.h>

static long allowed = -1, live;    // How many requests still succeed (-1: all), and how many pieces of memory are in use
static void *limited(void *old, size_t size) {
    if (allowed == 0) return NULL;
    if (allowed > 0) allowed--;
    void *new = realloc(old, size);
    if (new && !old) live++;
    return new;
}
static void freed(void *old) { live -= old != NULL; free(old); }
#define RT_REALLOC limited
#define RT_FREE freed
#define RT_API static __attribute__((unused))
#include "utf8proc_rt.c"

static uint32_t codes[3000];
static uint8_t bytes[3000];
static list_u32 out;

#ifdef CONSTRUCTS
enum { COUNT = 200 };
static void clear(void) { list_u32_free(&out); }
static bool run(int what) {
    uint64_t state = 88172645463325252ULL * (uint64_t)(what + 1);
    size_t length = 3 + (size_t)what % 17;
    for (size_t i = 0; i < length; i++) {
        state ^= state << 13; state ^= state >> 7; state ^= state << 17;
        codes[i] = (uint32_t)(state >> 32) % (i % 3 ? 16 : 1200);
    }
    return constructs_all((slice_u32){codes, length}, &out);
}
#else
enum { COUNT = 8 };
static list_u8 written;
static option_list_u32 maybe_codes;
static option_list_u8 maybe_bytes;
static bool done;
static void clear(void) { list_u32_free(&out); list_u8_free(&written); option_list_u32_free(&maybe_codes); option_list_u8_free(&maybe_bytes); }
static bool run(int what) {
    slice_u32 text = {codes, 3000};
    switch (what) {
    case 0: return decomposition_decompose(&out, 0xfdfa, true);
    case 1: return utf8_push(&written, 0x1f600, &done) && utf8_push(&written, 0x1f600, &done);
    case 2: return utf8_push_code_point(&written, 0xd800, &done) && utf8_push_code_point(&written, 0xd800, &done);
    case 3: return utf8_decode_all((slice_u8){bytes, 3000}, &maybe_codes) && maybe_codes.some;
    case 4: return utf8_encode_all(text, &maybe_bytes) && maybe_bytes.some;
    case 5: return normalization_order((mut_u32){codes, 3000});
    case 6: return normalization_decompose(text, true, &out);
    default: return normalization_normalize(text, true, &out);
    }
}
#endif

int main(void) {
    int bad = 0;
    for (int what = 0; what < COUNT; what++) {
        long needs = 0;
        for (;; needs++) {
            // Long runs of marks in the wrong order, so that sorting needs memory too, and a character with 18 parts
            for (int i = 0; i < 3000; i++) { codes[i] = i % 200 == 0 ? 0xfdfa : i % 3 ? 0x301 : 0x323; bytes[i] = 'a'; }
            allowed = needs;
            bool fine = run(what);
            long unused = allowed;
            allowed = -1;
            clear();
            if (live) { printf("function %d leaks %ld pieces when request %ld fails\n", what, live, needs); bad = 1; live = 0; }
            if (fine && unused == 0) break;     // Now it has just enough.
            if (fine || unused) { printf("function %d hides that request %ld failed\n", what, needs); bad = 1; if (fine) break; }
        }
        if (COUNT < 10 || what % 50 == 0) printf("function %d needs memory %ld times\n", what, needs);
        if (!needs) { puts("so this tests nothing"); bad = 1; }
    }
    puts(bad ? "FAILED" : "all right");
    return bad;
}
