// Made from the library by tools/to_c.py. Change that, not this file.
// All files at once, so that the compiler can build small functions into others.
#ifdef __clang__    // It has a header without `inline`, so C99 allows this.
#pragma clang diagnostic ignored "-Wstatic-in-inline"
#endif
#include "unicode.c"
#include "utf8.c"
#include "decomposition.c"
#include "composition.c"
#include "normalization.c"
