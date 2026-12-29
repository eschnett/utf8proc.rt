# Plan

Status: approved on 2026-12-28. All milestones are done.

## Goal

A Rattle library that does what utf8proc does: decoding and encoding UTF-8, character properties, grapheme breaks, normalization, case, width, and `map` with its options. Its contracts state Unicode's semantics, not the contents of tables. Its tables take no more memory and its functions no more time than those of the C library.

## What the theorems will rest on

- Rattle's compiler and proof checker.
- The specs, which people have to read. They are kept short, and quote the rule of the standard that each part states.
- The text of the Unicode files. It is in the specs word for word, except for the lines that are comments, with one string for each line, so a script can compare it with the published files. Proofs read that text themselves. So the program that makes the tables needs no trust: if it makes a wrong table, the build fails.

## What the trial showed (2026-12-28)

| Question | Result |
|---|---|
| Can a proof read a Unicode file? | Yes. AnTT read the fields that utf8proc uses from all 41,341 lines of UnicodeData.txt. The build took 7 s, and one changed digit was rejected. |
| Can it check a table for every code point? | Yes. A two-stage table was compared with a list of ranges for all 1,114,112 code points, within seconds. A wrong entry on either side was rejected. |
| Is there a limit on tables? | Proofs see an array only up to 10,000 numbers, so larger tables are split. |
| Does another layout pay off? | It should save memory: about 212 KiB by estimate, against 335 KiB in C. Properties that many characters share need only 249 records, not 8,555. In C, one lookup there takes as long as in utf8proc (1.7 ns), and a second map adds about 1 ns where it is needed. |

Not known yet: how fast Rattle's compiled code is compared with C, and how hard the proofs of composition are.

## Milestones

Milestones 2 and 3 can run side by side after 1, and so can 4 and the properties of 6. Each ends with a proved build, tests against the C library, a comparison of time and memory, a report, and a commit.

### 0. Groundwork
- The build, the Unicode 18 files with checksums, and the pinned C library as a reference
- A test program that compares both libraries on every code point, on Unicode's own test files and on random input, valid or not
- A benchmark
- **An early speed check:** table lookup and UTF-8 decoding in Rattle without proofs, against C

*Done when* the tests run, find the two known bugs of the C library, and the speed check has a result. If Rattle is clearly slower, we talk before going on.

**Result on 2026-12-28:** the tests are in `tests/`. They compare a library with a model of the standard in Python, about 8 million cases in a minute. The C library has the two known bugs, one more that a pull request upstream already covers (`STRIPCC` can leave marks out of order), and no other unexpected difference. The tests found all 44 bugs that their author planted, and all 13 of mine. For the speed, see `docs/SPEED_CHECK.md`.

### 1. Unicode data and tables
- Specs that read the Unicode files and give each property of each code point, with the standard's defaults for unassigned ones (except that these have no bidi class, as in utf8proc)
- The table layout, and the program that makes the tables
- Lookup functions

*Done when* it is proved that each lookup gives the property that the files state, for every code point.

**Changed on 2026-12-28:** the tables for decomposition, composition and case folding move to milestones 4, 5 and 6. They should hold finished results, such as a full decomposition, and their layout depends on those algorithms. The specs of the mappings themselves are in milestone 1. The limit of 335 KiB holds for all tables together:

| Tables | Size |
|---|---|
| Category, combining class, bidi class, mirroring, grapheme and conjunct class, ignorable, pictographic, width | 53.0 KiB |
| Simple upper, lower and title case, Uppercase and Lowercase | 12.6 KiB |
| Kinds of characters and states for grapheme breaks | 1.0 KiB |
| Decomposition | 52.7 KiB |
| Composition | 8.5 KiB |
| Tags of compatibility mappings | 3.0 KiB |
| Case folding | 6.7 KiB |
| **Together** | **137.5 KiB of 335** |

### 2. UTF-8
- Decoding and encoding one character, and whole strings

*Done when* it is proved that decoding accepts exactly well-formed UTF-8 (Unicode's table 3-7), and that encoding and decoding are inverse to each other.

**Result on 2026-12-28:** proved, in `utf8/`. That decoding gives back what was encoded follows from the two contracts and the lemma `one_text` in `utf8/proofs/Whole.antt`. Decoding and encoding agree with the C library on 17.9 million byte strings and on every code point, except that the C library also encodes surrogates. Decoding is faster than in C, and since milestone 7 encoding is too.

### 3. Grapheme breaks
- The rules GB1 to GB999 of UAX #29 as a spec that looks at the whole string
- The state machine, which sees two characters and a small state

*Done when* it is proved that the state machine finds a break exactly where the rules have one, in any string.

**Result on 2026-12-28:** proved, in `graphemes/`. The machine has 24 states and 19 kinds of characters, in a table of 768 bytes. It is about three to four times as fast as the C library. `tests/rattle_driver` connects our library to the tests.

### 4. Decomposition (NFD, NFKD)
- Full decomposition, Hangul, and the canonical ordering of marks

*Done when* it is proved that the result is what the standard defines (D65, D68, D109), that it always ends, and that it can't overrun a buffer. The C code sorts by swapping neighbours, which takes quadratic time on long runs of marks. We aim for better.

**Result on 2026-12-28:** proved, in `decomposition/` (one character) and `normalization/` (order and whole texts). A long run of marks takes linear time. The tables take 52.7 KiB. The result is a `Vec`, so there is no buffer to overrun.

### 5. Composition (NFC, NFKC)
- The composition table and the algorithm, with Hangul

*Done when* it is proved that the result is what the standard defines (D117), and that normalizing twice changes nothing. This is the hardest milestone. The second theorem may need facts about the data that proofs have to compute over all pairs that compose.

**Result on 2026-12-28:** proved, in `composition/` (the pairs) and `normalization/`. `normalization/lemmas/Twice.antt` has the theorems that normalizing twice changes nothing, and that a text has only one form of each kind. All of NormalizationTest.txt passes, and 200,000 random texts agree with the C library. It is 1.5 to 6 times as fast.

D117 composes `<L, C>` to a primary composite that is *canonically equivalent* to it. The spec asks for one that has the *canonical mapping* `<L, C>`, which is simpler. `normalization/lemmas/ByEquivalence.antt` proves that both give the same for every text that is decomposed and ordered (added after milestone 7).

### 6. Case, width and `map`
- Upper, lower and title case, case folding, width, categories
- `map` with all its options, among them `CHARBOUND`, `IGNORE`, `LUMP`, `STRIPMARK`, `STRIPCC` and the newline options, and the caller's own mapping function
- A spec for each option and for the order in which they apply, since the C documentation leaves that open

*Done when* `map` is proved to do what these specs say for each allowed combination, and each difference from the C library is listed with its reason.

**Result on 2026-12-28:** proved, in `casing/` (folding, upper and title case), `unicode/` (Uppercase, Lowercase and the tag of a mapping) and `mapping/`. `mapping/specs/Lib.antt` has one short definition for each option and for their order. The type of the options allows no contradiction, such as two forms at once, and `map` is proved for every value of it. `docs/DIFFERENCES.md` lists the differences from the C library. The tests found nothing unexpected in 7.4 million cases, compared with the model and with C. Normalizing takes 18 to 57% of the time of C, and with case folding 43 to 95%.

There is no function that takes the caller's own mapping. The caller changes the characters between `utf8::decode_all` and `mapping::finish`, and the contract of `finish` holds for any list of numbers. It refuses a result that isn't all scalar values.

`compatibly`, `fold`, `ignore` and the composed form together give toNFKC_Casefold, as Unicode's file has it. That was proved after milestone 7, in `mapping/lemmas/Casefold.antt`.

### 7. Speed and finish
- Fast paths, such as for ASCII and for text that is normalized already
- A last round of planted bugs, a review of all specs, and the documentation

*Done when* no benchmark is slower than the C library beyond the noise, or we have agreed on the exceptions.

**Result on 2026-12-28:** `docs/SPEED.md` has the measurements. Nothing is slower than C beyond the noise, except the upper case of code points drawn at random, by about 15%. For real text it is faster. There is a fast path for ASCII. Text in other scripts that is normalized already has none: it takes 40 to 60% of the time of C, and a quick check would need another table and a harder proof.

A reviewer who hadn't written the specs compared all of them with the standard, and found no wrong rule. It found that the contract of `finish` allowed a result that isn't well-formed, which the code never gave. The contract excludes that now. It also found a false statement about the standard's caseless match and several loose comments, which are corrected.

**Added later**, as theorems. The files `normalization/specs/Standard.antt` and `mapping/specs/Standard.antt` state most of them, with the standard's own definitions:

- Canonically equivalent texts (D70) have the same NFC, NFD, NFKC and NFKD (`normalization/lemmas/Equivalent.antt`).
- Composing by mapping is composing as in D117 (`normalization/lemmas/ByEquivalence.antt`).
- The full decomposition of a single character is already in the canonical order (`normalization/lemmas/Single.antt`).
- `map` has only one result, and with the option `decompose_first` canonically equivalent texts have the same one, whatever the other options are (`mapping/lemmas/Match.antt`).
- The options for it give toNFKC_Casefold (R5), with the property NFKC_CF as DerivedNormalizationProps.txt has it. With `decompose_first` they give one side of the match for identifiers (D147), and the canonical options one side of the canonical caseless match (D145) (`mapping/lemmas/Casefold.antt`).
- Three calls of `map` give one side of the compatibility caseless match (D146) (`mapping/lemmas/Compatibility.antt`).
- After two rounds of folding and decomposing, a third changes nothing, whatever the other options are (`mapping/lemmas/Casefold.antt`).

### 8. Rust and C
- A script that translates the library to Rust, by removing the contracts
- A C library on top of that, compatible with utf8proc 2.x

*Done when* the tests of the library pass for both, on more than one kind of machine, and utf8proc's own tests pass with the C library or their failures are explained.

**Result on 2026-12-28:** `rust/`, and `docs/C_API.md`. The C library is compatible with 2.12, and calls itself 2.13.0. For it `mapping`, `graphemes` and `utf8` got the functions that they lacked, with proofs: the steps of `map` one by one, marks in a list of characters, the state of grapheme breaks as a number, and writing surrogates. `mapping/lemmas/TwoSteps.antt` proves that the steps make the whole. The layer that turns C's pointers into slices has about 700 lines, isn't proved, and is tested against utf8proc side by side.

## What isn't proved

Not proved are the C functions in `rust/c_api`, and that a text means the same in Rattle and in Rust. What no standard defines, such as the width and `lump`, is stated as utf8proc has it. We know of no other claim about results that is open. The speed, the comparisons with the C library and statements about which characters some difference concerns are measured or tested.

## How the work is supervised

- **I write the specs and contracts.** Sub-agents write code and proofs for them. They can't change a spec, and have to report one that they think is wrong or too weak.
- Each sub-agent works on its own branch, in its own worktree, on one package with a written brief. At most two run at a time, since the machine is shared.
- **I don't rely on their reports.** Before merging I rebuild from a clean state, check that no file of the specs has changed, search for axioms and `unproved`, read the code, plant bugs that the agent wasn't told about, and run the tests with new random seeds.
- Work goes to `main` only after that. You get a report after each milestone, and the next one starts unless you object or it needs a decision.
- `main` is pushed to https://github.com/eschnett/utf8proc.rt after each milestone. Nothing else is published without permission.

## Decisions for you

1. **Interface.** I propose a safe Rattle interface with slices and `Vec`. A drop-in replacement for the C library would need raw pointers, which take much more work to prove. It could come later as a thin layer.
2. **Where C and Unicode differ,** I propose to follow Unicode. Deliberate choices of utf8proc stay, such as ẞ as the upper case of ß, and width 1 for unassigned characters.
3. **Unicode version.** I propose only 18.0. A later version would mean new files, new tables and a new build, with little change to the proofs.
