// Times the C version against shared libraries with utf8proc's functions: speed TEXT LIBRARY...
// The numbers are ns for each byte of the text, or for each call with a single character. Each is the best of several runs.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <time.h>
#include "utf8proc_rt.h"
#ifdef WITH_MAPPING     // if the C version has all crates
#define DECOMPOSE(c, k, out) mapping_decompose_one(c, (mapping_Options){.form = mapping_Form_Decomposed, .compatibly = k}, out)
#else
static bool DECOMPOSE(uint32_t c, bool k, list_u32 *out) { return list_u32_reserve(out, 4) && decomposition_decompose(out, c, k); }
#endif

typedef ptrdiff_t (*map_function)(const uint8_t *, ptrdiff_t, uint8_t **, int);
typedef ptrdiff_t (*char_function)(int32_t, int32_t *, ptrdiff_t, int, int *);
typedef ptrdiff_t (*text_function)(const uint8_t *, ptrdiff_t, int32_t *, ptrdiff_t, int);
enum { STABLE = 2, COMPAT = 4, COMPOSE = 8, DECOMPOSED = 16, IGNORE = 32, CASEFOLD = 1024 };
static const struct { const char *name; int bits; } maps[] = {
    {"NFC", COMPOSE}, {"NFD", DECOMPOSED}, {"NFKC", COMPOSE | COMPAT}, {"NFKC_Casefold", COMPOSE | COMPAT | CASEFOLD | IGNORE}};
static const uint32_t single[] = {0xe9, 0x1e69, 0xac01, 0x4e00};
static uint8_t text[4 << 20];
static size_t length;
static size_t used;

static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (double)t.tv_sec * 1e9 + (double)t.tv_nsec; }

static void our_map(int bits) {
#ifdef WITH_MAPPING
    result_list_u8_mapping_Error out = {0};
    mapping_Options o = {.form = bits & COMPOSE ? mapping_Form_Composed : mapping_Form_Decomposed, .compatibly = bits & COMPAT,
                         .fold = bits & CASEFOLD, .ignore = bits & IGNORE};
    if (!mapping_map((slice_u8){text, length}, o, &out)) abort();
    used += out.value.length;
    result_list_u8_mapping_Error_free(&out);
#else
    option_list_u32 codes = {0}; list_u32 done = {0}; option_list_u8 out = {0};
    if (bits & CASEFOLD || !utf8_decode_all((slice_u8){text, length}, &codes)) return;
    slice_u32 given = {codes.value.data, codes.value.length};
    if (!(bits & COMPOSE ? normalization_normalize : normalization_decompose)(given, bits & COMPAT, &done)) abort();
    if (!utf8_encode_all((slice_u32){done.data, done.length}, &out)) abort();
    used += out.value.length;
    option_list_u32_free(&codes); list_u32_free(&done); option_list_u8_free(&out);
#endif
}

int main(int count, char **names) {
    if (count < 2) return 2;
    FILE *file = fopen(names[1], "rb");
    if (!file) return 2;
    length = fread(text, 1, sizeof text, file);
    fclose(file);
    double best[10][9];
    for (int row = 0; row < 10; row++) for (int i = 0; i < 9; i++) best[row][i] = 1e99;
    for (int round = 0; round < 15; round++) for (int i = 1; i < count && i < 9; i++) {
        void *library = i == 1 ? NULL : dlopen(names[i], RTLD_NOW | RTLD_LOCAL);
        if (i > 1 && !library) { puts(dlerror()); return 2; }
        for (int row = 0; row < 9; row++) {
            double start = now(), per = (double)length;
            if (row < 4) {
                if (i == 1) our_map(maps[row].bits);
                else {
                    uint8_t *out = NULL;
                    used += (size_t)((map_function)dlsym(library, "utf8proc_map"))(text, (ptrdiff_t)length, &out, maps[row].bits | STABLE);
                    free(out);
                }
            } else if (row < 8) {
                volatile uint32_t code = single[row - 4];
                char_function decompose = i == 1 ? NULL : (char_function)dlsym(library, "utf8proc_decompose_char");
                per = 20000;
                for (int j = 0; j < 20000; j++) {
                    if (i == 1) {
                        list_u32 out = {0};
                        if (!DECOMPOSE(code, false, &out)) abort();
                        used += out.data[0]; list_u32_free(&out);
                    } else {
                        int32_t out[32];
                        used += (size_t)decompose((int32_t)code, out, 32, DECOMPOSED, NULL);
                    }
                }
            } else {
                static int32_t codes[4 << 20];
                if (i == 1) {
                    option_list_u32 out = {0};
                    if (!utf8_decode_all((slice_u8){text, length}, &out)) abort();
                    used += out.value.length; option_list_u32_free(&out);
                } else used += (size_t)((text_function)dlsym(library, "utf8proc_decompose"))(text, (ptrdiff_t)length, codes, 4 << 20, 0);
            }
            double time = (now() - start) / per;
            if (time < best[row][i]) best[row][i] = time;
        }
    }
    static const char *rows[] = {"NFC", "NFD", "NFKC", "NFKC_Casefold", "é, NFD", "U+1E69, NFD", "U+AC01, NFD", "U+4E00, NFD", "decode"};
    for (int row = 0; row < 9; row++) {
        printf("%-15s", rows[row]);
        for (int i = 1; i < count && i < 9; i++) printf(" %8.2f", best[row][i]);
        puts("");
    }
    return used == 0;
}
