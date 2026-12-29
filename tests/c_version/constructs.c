// Runs constructs/src/lib.rt in C. constructs.rs does the same in Rust. Both have to print the same.
#include <stdio.h>
#include "utf8proc_rt.h"

static uint64_t state = 88172645463325252ULL;
static uint32_t next(void) { state ^= state << 13; state ^= state >> 7; state ^= state << 17; return (uint32_t)(state >> 32); }

int main(void) {
    uint64_t sum = 0;
    for (int i = 0; i < 300000; i++) {
        uint32_t codes[20];
        size_t length = 3 + next() % 17;
        for (size_t j = 0; j < length; j++) { uint32_t kind = next() % 4; codes[j] = kind == 0 ? next() : kind == 1 ? next() % 1200 : kind == 2 ? 0xffffffffU - next() % 32 : next() % 16; }
        list_u32 out = {0};
        if (!constructs_all((slice_u32){codes, length}, &out)) return 1;
        for (size_t j = 0; j < out.length; j++) { sum = (sum ^ out.data[j]) * 0x100000001b3ULL; sum ^= sum >> 29; }
        list_u32_free(&out);
        if (i % 1000 == 999) printf("%d %016llx\n", i / 1000, (unsigned long long)sum);
    }
    return 0;
}
