# Tests

These tests compare a library with a model of the Unicode Standard, and with another library if there is one. A library is tested through a *driver*, a program that speaks the protocol in [protocol/README.md](protocol/README.md). Everything needs only Python 3.8 or later, gcc and git, and for our library Bazel.

    tests/c_driver/build.sh OUT                  # OUT/driver and OUT/bench for the C library, commit f72a402
    tests/c_driver/build.sh --sanitize OUT2      # the same with the address and undefined-behaviour sanitizers
    tests/compare.py OUT/driver                  # the C library against the model, about a minute
    bazel build //tests/rattle_driver //tests/rattle_bench           # the same two programs for our library
    OURS=bazel-bin/tests/rattle_driver/rattle_driver
    tests/compare.py $OURS --library rattle                          # our library against the model
    tests/compare.py $OURS --library rattle --against OUT/driver     # and against the C library
    tests/reference/selftest.py                  # the model against Unicode's test files, about a minute
    tests/check_tests.py OUT [NAME ...]          # plants bugs in the C library and looks if they are found
    tests/bench.py OUT/bench [OTHER]             # speed, half a minute for each program
    tests/bench.py OUT/bench bazel-bin/tests/rattle_bench/rattle_bench       # C and ours

**compare.py** prints one line for each suite: the cases, the unexpected and the known differences, and the seed. For a suite with unexpected ones it adds the shortest failing example, after shrinking it. In texts, `|` is a marker of `CHARBOUND`. The exit status is 1 if anything is unexpected. `--seed N` repeats a run (the number of random batches depends on the time), `--seconds S` sets the time for the random suites, and `--only NAME` picks the suites whose name contains NAME. Use the sanitizer's driver too: only that one notices all accesses outside of a buffer.

**The model** is in `reference/`. It follows the standard's rules one by one, and is slow. For the options of `map` that no standard defines (`LUMP`, `STRIPCC`, `STRIPMARK`, the newline options and so on) it follows utf8proc's documentation. The order in which options apply isn't documented. The model has the order that the C library uses, and says so with the word "observed".

**expected_differences.py** lists where a library differs from the standard or from utf8proc's documentation. Each entry changes the model, and an answer is accepted only if it is exactly that of the changed model. A `BUG` is accepted, but a library doesn't need to have it. `--no-known-bugs` rejects it. A `CHOICE` is required.

**Each library has a profile** at the end of that file. `--library` names the one for the driver, and `--against-library` the one for the second driver. The default is `utf8proc` for both. The profile `rattle` says this of our library:

- It has none of the C library's bugs, so they are failures.
- It shares four choices of utf8proc: the width of unassigned code points, that they have no bidi class, ẞ as the upper case of ß, and what `STRIPCC` does with tabs. It doesn't encode surrogates.
- Breaks without state follow all rules for the two characters, also GB9c.
- `map` has three choices of its own: `clusters-of-result`, `well-formed-first` and `strip-marks-alone`. `docs/DIFFERENCES.md` has the reasons.

**The profile `c_api`** is for the C interface. It has fewer differences, since that keeps what utf8proc.h promises.

A driver can answer -100 for an operation that its library doesn't have, if the profile says so. With `--against`, a case that one driver skips is skipped for both. The output ends with what wasn't tested.

**rattle_driver/** calls every public function of `unicode`, `utf8` and `graphemes`, and those of `mapping`. Where two of them should agree, such as `write` and `push`, it compares them. If they differ, it says so and ends with status 2, which the tests count as a failure. It also puts other bytes around a text, to see if the library reads or writes too far.

**suites.py** has the test cases. Its comments say what each suite covers.

**bench.py** makes its texts from a fixed seed. It takes the best of several runs, does all that twice, and prints how far the two are apart. To measure another library, implement `c_driver/bench.h` and link it with `c_driver/bench.c`. A Rattle crate can't easily offer C functions, so `rattle_bench/` has its own measuring loop. It works on the same texts and prints the same lines. bench.py also compares the results, and ends with status 1 if they differ. For `graphemes` and `nfkc_casefold` on `random` they do: that text has an unassigned character that is ignorable, which the C library doesn't treat as such (`unassigned-ignorable`).

Not covered by these tests: `utf8proc_map_custom`, the functions with a buffer that is too small, `utf8proc_normalize_utf32` and `utf8proc_reencode` on their own (`c_api/side_by_side.c` has them), texts of 2 GB and more, running out of memory, and the fields `comp_exclusion` and `control_boundary`, which the library stores but doesn't use.

## Rust and C

    tools/to_rust.py --check                     # is rust/ up to date?
    tests/c_api/build.sh OUT                     # the Rust version and the C interface, with all programs below. `--checked` looks for overflow
    tests/compare.py OUT/rust_driver --library rattle                # the Rust crates
    tests/compare.py OUT/driver --library c_api                      # the C interface
    tests/c_api/upstream.sh OUT                  # utf8proc's own test programs
    tests/bench.py C/bench OUT/bench             # speed, against the C library that c_driver/build.sh C has built

    # Side by side with the C library, some seconds
    gcc -O2 -fPIC -shared -DUTF8PROC_EXPORTS C/utf8proc/utf8proc.c -o C/libutf8proc.so
    OUT/side_by_side OUT/libutf8proc.so C/libutf8proc.so [SEED]

    # Undefined behaviour, a minute for each machine. It needs a nightly Rust with miri and rust-src.
    cd rust && cargo +nightly miri test -p c_api --test calls --target s390x-unknown-linux-gnu

`rust/driver` is `rattle_driver` in Rust. It can be built for another machine and run in an emulator: give compare.py a script that starts it, such as `exec qemu-aarch64 driver`.

## The C version

    tools/to_c.py --check                        # is c/ up to date?
    tests/c_version/run.sh OUT                   # the same as the Rust version? Half a minute, with sanitizers and without memory
    gcc -O2 -I c tests/c_version/speed.c c/utf8proc_rt.c -o speed -ldl && ./speed TEXT LIBRARY.so ...    # speed, against libraries with utf8proc's functions

[docs/C_VERSION.md](../docs/C_VERSION.md) says what these do.

## On other systems

    export UTF8PROC_REPO=...                     # a clone of utf8proc
    tests/c_driver/build.sh OUT/c                # the C library, also as OUT/c/libutf8proc.so
    tests/c_api/build.sh OUT                     # ours; .dylib on macOS and .dll on Windows
    tests/c_api/names.sh OUT/libutf8proc.so OUT/c/libutf8proc.so          # the same names, so that it can take the other's place?
    tests/c_api/upstream.sh OUT                  # utf8proc's own tests
    OUT/side_by_side OUT/libutf8proc.so OUT/c/libutf8proc.so
    cd rust && cargo test --release -p c_api     # a call of every function

GitHub runs these after every push on Linux, macOS and Windows ([test.yml](../.github/workflows/test.yml)), and `compare.py` on Linux and macOS. They need neither Rattle nor Bazel, and don't check the proofs.

## Smaller tests

Each of these folders has a program in Rattle, and most have the same in C beside it. They need less than a minute.

| Folder | What it does |
|---|---|
| `dump/`, `lookup_speed/` | Compares the properties of all code points with the C library and with the Unicode files, and times lookups |
| `utf8_speed/` | Compares decoding and encoding by checksums, and times them |
| `breaks_speed/` | Times grapheme breaks |
| `decompose_dump/`, `decompose_speed/` | Compares the decomposition of all code points with a model, and times it |
| `fold_dump/`, `fold_speed/` | Compares the case folding of all code points with CaseFolding.txt and with the C library, and times it |
| `order_test/` | Compares the canonical ordering with its definition, and times long runs of marks |
| `normalize_test/` | Runs NormalizationTest.txt, compares random texts with the C library, and times all four forms |
