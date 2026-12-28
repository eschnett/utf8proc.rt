#!/usr/bin/env python3
"""Plants bugs in copies of the C library, one at a time, and looks if compare.py finds them.

    check_tests.py FOLDER [NAME ...] [--list] [--seconds S] [--seed N]

FOLDER must hold a driver that c_driver/build.sh made, with the library's
sources in FOLDER/utf8proc.  Each copy goes to FOLDER/mutants/NAME.  Without
names, all bugs are tried, which takes half a minute for each.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# Changes of utf8proc.c: name -> (old text, new text).  The old text must occur exactly once.
CODE = {
    "decode-surrogate": ("uc == 0xed && *str > 0x9f", "uc == 0xed && *str > 0xa0"),
    "decode-above-10ffff": ("if (*str > 0x8f)", "if (*str > 0x90)"),
    "decode-overlong-4": ("if (*str < 0x90)", "if (*str < 0x8f)"),
    "decode-first-byte-f5": ("> (0xf4-0xc2)", "> (0xf5-0xc2)"),
    "decode-overlong-3": ("if (uc < 0x800)\n         return", "if (uc < 0x7ff)\n         return"),
    "decode-reads-too-far": ("(str + 2 >= end)", "(str + 2 > end)"),
    "gb9b-dropped": ("     tbc == UTF8PROC_BOUNDCLASS_SPACINGMARK ||        // GB9a\n     lbc == UTF8PROC_BOUNDCLASS_PREPEND)",
                     "     tbc == UTF8PROC_BOUNDCLASS_SPACINGMARK)"),
    "gb9c-extend-dropped": ("ticb == UTF8PROC_INDIC_CONJUNCT_BREAK_EXTEND) ? state_icb : ticb", "0) ? state_icb : ticb"),
    "gb11-extend-dropped": ("        state_bc = UTF8PROC_BOUNDCLASS_EXTENDED_PICTOGRAPHIC;", "        state_bc = tbc;"),
    "gb12-pairs-dropped": ("      state_bc = UTF8PROC_BOUNDCLASS_OTHER;", "      state_bc = tbc;"),
    "gb7-v-t-dropped": ("     (tbc == UTF8PROC_BOUNDCLASS_V ||                 // ---\n      tbc == UTF8PROC_BOUNDCLASS_T)",
                        "     (tbc == UTF8PROC_BOUNDCLASS_V)"),
    "hangul-last-syllable": ("#define UTF8PROC_HANGUL_SCOUNT 11172", "#define UTF8PROC_HANGUL_SCOUNT 11171"),
    "hangul-l-bound": ("hangul_lindex < UTF8PROC_HANGUL_LCOUNT", "hangul_lindex <= UTF8PROC_HANGUL_LCOUNT"),
    "hangul-t-zero": ("hangul_tindex > 0 &&", "hangul_tindex >= 0 &&"),
    "compose-equal-class": ("current_property->combining_class > max_combining_class) {\n        /* combination",
                            "current_property->combining_class >= max_combining_class) {\n        /* combination"),
    "compose-starter-kept": ("        starter = buffer + wpos;\n        starter_property = NULL;\n        max_combining_class = -1;",
                             "        starter = buffer + wpos;\n        starter_property = NULL;"),
    "reorder-one-pass": ("if (pos > 0) pos--; else pos++;", "pos++;"),
    "reorder-endless": ("property1->combining_class > property2->combining_class &&",
                        "property1->combining_class >= property2->combining_class &&"),
    "compat-ignored": ("(!property->decomp_type || (options & UTF8PROC_COMPAT))", "(!property->decomp_type)"),
    "lump-wrong-target": ("if (uc == 0x2236) utf8proc_decompose_lump(0x003A);", "if (uc == 0x2236) utf8proc_decompose_lump(0x003B);"),
    "stripmark-enclosing": ("      category == UTF8PROC_CATEGORY_MC ||\n      category == UTF8PROC_CATEGORY_ME) return 0;",
                            "      category == UTF8PROC_CATEGORY_MC) return 0;"),
    "stripcc-last-control": ("uc < 0x00A0", "uc < 0x009F"),
    "stripcc-marker-kept": ("buffer[wpos-1] == -1) wpos--;", "buffer[wpos-1] == -2) wpos--;"),
    "crlf-at-end": ("rpos < length-1 && buffer", "rpos < length-2 && buffer"),
    "rejectna-late": ("  if (options & UTF8PROC_REJECTNA) {\n    if (!category) return UTF8PROC_ERROR_NOTASSIGNED;",
                      "  if (options & UTF8PROC_REJECTNA) {\n    if (!category && uc < 0xE0000) return UTF8PROC_ERROR_NOTASSIGNED;"),
    "ignore-after-fold": ("    if (property->ignorable) return 0;", "    if (property->ignorable && !(options & UTF8PROC_CASEFOLD)) return 0;"),
    "property-bound": ("uc >= 0x110000 ? utf8proc_properties", "uc > 0x110000 ? utf8proc_properties"),
    "terminator-overflow": ("* sizeof(utf8proc_int32_t) + 1);", "* sizeof(utf8proc_int32_t));"),
    "title-is-upper": ("utf8proc_get_property(c)->titlecase_seqindex", "utf8proc_get_property(c)->uppercase_seqindex"),
    "encode-bound": ("  } else if (uc < 0x800) {\n    dst[0]", "  } else if (uc <= 0x800) {\n    dst[0]"),
}


def array(source, name):
    """The start and end of the initializer of an array."""
    start = source.index("{", source.index(name + "[]"))
    return start, source.index("};", start)


def change_number(name, index, change):
    """Changes one number of an array."""
    def edit(source):
        start, end = array(source, name)
        numbers = list(re.finditer(r"\d+", source[start:end]))
        m = numbers[index]
        return source[:start + m.start()] + str(change(int(m.group()))) + source[start + m.end():]
    return edit


def swap_numbers(name, index):
    def edit(source):
        start, end = array(source, name)
        a, b = list(re.finditer(r"\d+", source[start:end]))[index:index + 2]
        assert a.group() != b.group()
        return source[:start + a.start()] + b.group() + source[start + a.end():start + b.start()] + a.group() + \
            source[start + b.end():]
    return edit


def change_record(condition, field, value):
    """Changes one field of the first record of utf8proc_properties for which the condition holds."""
    def edit(source):
        start, end = array(source, "utf8proc_properties")
        for m in re.finditer(r"^  \{(.*)\},$", source[start:end], re.M):
            fields = [f.strip() for f in m.group(1).split(",")]
            if condition(fields) and fields[field] != value:
                fields[field] = value
                return source[:start + m.start()] + "  {" + ", ".join(fields) + "}," + source[start + m.end():]
        raise ValueError("no such record")
    return edit


# The fields of a record: 0 category, 1 combining class, 2 bidi class, 3 decomposition type, 4 decomposition,
# 5 case folding, 6 upper, 7 lower, 8 title, 9 comb_index, 10 comb_length, 11 comb_issecond, 12 mirrored,
# 13 exclusion, 14 ignorable, 15 control, 16 width, 17 ambiguous, 18 padding, 19 boundclass, 20 conjunct break.
NONE = "UINT16_MAX"
TABLES = {
    "table-sequence": change_number("utf8proc_sequences", 5000, lambda x: x + 1),
    "table-stage1": change_number("utf8proc_stage1table", 0x1D1, lambda x: x + 256),
    "table-stage2": change_number("utf8proc_stage2table", 0x1234, lambda x: x + 1),
    "table-second": change_number("utf8proc_combinations_second", 500, lambda x: x + 1),
    "table-combined": swap_numbers("utf8proc_combinations_combined", 700),
    "table-ccc": change_record(lambda f: f[1] == "220" and f[11] == "false", 1, "230"),
    "table-issecond": change_record(lambda f: f[11] == "true" and f[1] == "9", 11, "false"),
    "table-comb-length": change_record(lambda f: f[10] == "3" and f[4] != NONE, 10, "2"),
    "table-casefold": change_record(lambda f: f[0] == "UTF8PROC_CATEGORY_LL" and f[5] != NONE, 5, NONE),
    "table-ignorable": change_record(lambda f: f[14] == "true" and f[0] == "UTF8PROC_CATEGORY_LO", 14, "false"),
    "table-boundclass": change_record(lambda f: f[19].endswith("PREPEND"), 19, "UTF8PROC_BOUNDCLASS_OTHER"),
    "table-conjunct": change_record(lambda f: f[20].endswith("LINKER"), 20, "UTF8PROC_INDIC_CONJUNCT_BREAK_EXTEND"),
    "table-width": change_record(lambda f: f[16] == "2" and f[0] == "UTF8PROC_CATEGORY_NL", 16, "1"),
    "table-decomposition-type": change_record(lambda f: f[3].endswith("FRACTION"), 3, "0"),
}

# These touch memory that isn't theirs, so they need the sanitizers.
SANITIZE = {"terminator-overflow", "decode-reads-too-far", "property-bound"}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder")
    parser.add_argument("names", nargs="*")
    parser.add_argument("--list", action="store_true", help="print the names and stop")
    parser.add_argument("--seconds", default="5")
    parser.add_argument("--seed", default="1")
    args = parser.parse_intermixed_args()
    known = list(CODE) + list(TABLES)
    if args.list:
        print("\n".join(known))
        return 0
    unknown = set(args.names) - set(known)
    if unknown:
        parser.error("no such bug: " + " ".join(unknown))

    missed = []
    for name in args.names or known:
        folder = os.path.join(args.folder, "mutants", name)
        shutil.rmtree(folder, ignore_errors=True)
        shutil.copytree(os.path.join(args.folder, "utf8proc"), os.path.join(folder, "utf8proc"))
        path = os.path.join(folder, "utf8proc", "utf8proc.c" if name in CODE else "utf8proc_data.c")
        with open(path) as f:
            old = f.read()
        if name in CODE:
            before, after = CODE[name]
            if old.count(before) != 1:
                sys.exit(f"{name}: the text to change occurs {old.count(before)} times")
            new = old.replace(before, after)
        else:
            new = TABLES[name](old)
        assert new != old
        with open(path, "w") as f:
            f.write(new)
        build = [os.path.join(HERE, "c_driver", "build.sh"), "--library", os.path.join(folder, "utf8proc"), folder]
        if name in SANITIZE:
            build.insert(1, "--sanitize")
        subprocess.run(build, check=True, stdout=subprocess.DEVNULL)
        result = subprocess.run([sys.executable, os.path.join(HERE, "compare.py"), os.path.join(folder, "driver"),
                                 "--seconds", args.seconds, "--seed", args.seed], capture_output=True, text=True)
        lines = result.stdout.splitlines()
        if result.returncode not in (0, 1) or not lines:
            sys.exit(f"{name}: compare.py failed\n{result.stderr}")
        suites = [(line.split()[0], line.split()[3]) for line in lines if re.search(r" [1-9]\d* unexpected, \d+ known", line)]
        print(f"{name}: " + ("found by " + ", ".join(f"{s} ({n})" for s, n in suites) if suites else "NOT FOUND"))
        example = next((i for i, line in enumerate(lines) if "shortest failing example" in line), None)
        if example is not None:
            print("\n".join(line[4:] for line in lines[example:example + 3]))
        sys.stdout.flush()
        if not suites:
            missed.append(name)
    print(f"{len(args.names or known) - len(missed)} found, {len(missed)} not found" + ": " * bool(missed) + " ".join(missed))
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
