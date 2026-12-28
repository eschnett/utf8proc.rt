# Tests

These tests compare a library with a model of the Unicode Standard, and with another library if there is one. A library is tested through a *driver*, a program that speaks the protocol in [protocol/README.md](protocol/README.md). Everything needs only Python 3.8 or later, gcc and git.

    tests/c_driver/build.sh OUT                  # OUT/driver and OUT/bench for the C library, commit f72a402
    tests/c_driver/build.sh --sanitize OUT2      # the same with the address and undefined-behaviour sanitizers
    tests/compare.py OUT/driver                  # the C library against the model, about a minute
    tests/compare.py OURS --against OUT/driver --no-known-bugs       # our library against the model and C
    tests/reference/selftest.py                  # the model against Unicode's test files, about a minute
    tests/check_tests.py OUT [NAME ...]          # plants bugs in the C library and looks if they are found
    tests/bench.py OUT/bench [OTHER/bench]       # speed, half a minute for each program

**compare.py** prints one line for each suite: the cases, the unexpected and the known differences, and the seed. For a suite with unexpected ones it adds the shortest failing example, after shrinking it. In texts, `|` is a marker of `CHARBOUND`. The exit status is 1 if anything is unexpected. `--seed N` repeats a run (the number of random batches depends on the time), `--seconds S` sets the time for the random suites, and `--only NAME` picks the suites whose name contains NAME. Use the sanitizer's driver too: only that one notices all accesses outside of a buffer.

**The model** is in `reference/`. It follows the standard's rules one by one, and is slow. For the options of `map` that no standard defines (`LUMP`, `STRIPCC`, `STRIPMARK`, the newline options and so on) it follows utf8proc's documentation. The order in which options apply isn't documented. The model has the order that the C library uses, and says so with the word "observed".

**expected_differences.py** lists where the C library differs from the standard or its own documentation. Each entry changes the model, and an answer is accepted only if it is exactly that of the changed model. A `BUG` is accepted, but a library doesn't need to have it. `--no-known-bugs` rejects it. A `CHOICE` is required.

**suites.py** has the test cases. Its comments say what each suite covers.

**bench.py** makes its texts from a fixed seed. It takes the best of several runs, does all that twice, and prints how far the two are apart. To measure another library, implement `c_driver/bench.h` and link it with `c_driver/bench.c`.

Not covered: `utf8proc_map_custom`, the functions with a buffer that is too small, `utf8proc_normalize_utf32` and `utf8proc_reencode` on their own, texts of 2 GB and more, running out of memory, and the fields `comp_exclusion` and `control_boundary`, which the library stores but doesn't use.
