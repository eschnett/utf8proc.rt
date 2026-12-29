#!/usr/bin/env python3
"""Translates the library to Rust: `tools/to_rust.py` writes `rust/`, and `tools/to_rust.py --check` only looks if that is up to date.

Rattle is Rust with contracts, so the translation only removes them: `requires` and `ensures` clauses, `ghost` blocks, and the
attributes `#![total]` and `#![dialect(...)]`. It also leaves out `#[inline(never)]`, which only matters for speed, since Rust's compiler
is better at some places where Rattle's isn't. Every other character is copied, except that each file begins with a line that says where
it comes from. Whatever the proofs say of the code that Rattle compiles, they say of the same expressions in Rust. The script
stops at proof text that it doesn't know.

For another project: `tools/to_rust.py --from FOLDER --to FOLDER`. It takes each package with a `src/lib.rt`, and the dependencies
from its BUILD.bazel. `--program FOLDER=NAME` adds the program in FOLDER. Rust's library has other names for reading and writing, so a
file `system.rt` isn't translated: write a `system.rs` with the same functions.
"""

import argparse
import pathlib
import re
import sys

EDITION = "2021"
PROGRAMS = ["tests/rattle_driver=driver"]
BY_HAND = "system"
PROOF_WORDS = r"\b(requires|ensures|ghost|specs|prove|invariant|decreases)\b"
# Where proof text can start, each at the start of a line. The first two end with the brace that closes the one here.
PROOF = re.compile(r"^[ \t]*(?:requires|ensures)(?: [\w-]+)? (?=\{)|^[ \t]*ghost (?=\{)|^#!\[(?:total|dialect\(\w+\))\]\n|^#\[inline\(never\)\]\n", re.M)
TOKEN = re.compile(r"""(?P<comment>//[^\n]*)|(?P<text>b?"(?:\\.|[^"\\])*"|b?'(?:\\[^\n]*?|[^'\\\n])')|(?P<code>.)""", re.S)


class Problem(Exception):
    pass


def code_only(text):
    """The text with spaces in place of comments, strings and characters. All places stay the same."""
    return TOKEN.sub(lambda m: m[0] if m["code"] else re.sub(r"[^\n]", " ", m[0]), text)


def closing(code, start):
    """The place after the brace that closes the one at `start`."""
    depth = 0
    for m in re.compile(r"[{}]").finditer(code, start):
        depth += 1 if m[0] == "{" else -1
        if depth == 0:
            return m.end()
    raise Problem("a brace has no end")


def erase(text):
    """A Rattle file without its proof text."""
    if "/*" in code_only(text) or re.search(r'\br#*"', code_only(text)):
        raise Problem("block comments and raw strings aren't supported")
    # Contracts have signs that aren't ASCII, but no strings or characters that hide a brace.
    code = code_only(text)
    kept, at = [], 0
    for m in PROOF.finditer(code):
        if m.start() < at:
            continue    # inside of a block that is gone already
        end = m.end()
        if not m[0].startswith("#"):
            end = closing(code, end)
            end += len(re.match(r";?\n?", code[end:])[0])
        kept.append(text[at:m.start()])
        at = end
    result = "".join(kept) + text[at:]
    left = code_only(result)
    if m := re.search(PROOF_WORDS + r"|[^\x00-\x7f]", left):
        raise Problem(f"line {left.count(chr(10), 0, m.start()) + 1} of the result still has `{m[0]}`")
    return result


def translate(source, programs):
    """{path: text} of the Rust files for all library crates in the folder `source`, and for some programs, {folder: name}."""
    crates = sorted(p.parent.parent.name for p in source.glob("*/src/lib.rt"))
    files = {}
    for folder, crate in [(c, c) for c in crates] + sorted(programs.items()):
        code = ""
        for path in sorted((source / folder / "src").glob("**/*.rt")):
            if path.stem == BY_HAND:
                continue
            name = path.relative_to(source)
            try:
                text = erase(path.read_text(encoding="utf-8"))
            except Problem as problem:
                raise Problem(f"{name}: {problem}")
            code += code_only(text)
            place = pathlib.PurePath(crate) / path.relative_to(source / folder).with_suffix(".rs")
            files[place.as_posix()] = f"// Made from {name} by tools/to_rust.py. Change that file, not this one.\n{text}"
        listed = set(re.findall(r'"//(\w+)"', (source / folder / "BUILD.bazel").read_text()))
        used = [c for c in crates if c in listed and re.search(rf"\b{c}::", code)]
        dependencies = "".join(f'{c} = {{ path = "../{c}" }}\n' for c in used)
        files[f"{crate}/Cargo.toml"] = (f"# Made by tools/to_rust.py.\n[package]\nname = \"{crate}\"\nversion.workspace = true\n"
                                        f"edition = \"{EDITION}\"\nlicense = \"MIT\"\npublish = false\n\n[dependencies]\n{dependencies}")
    return files


def main():
    here = pathlib.Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="write nothing, and fail if a file isn't what it should be")
    parser.add_argument("--from", dest="source", type=pathlib.Path, default=here)
    parser.add_argument("--to", dest="target", type=pathlib.Path)
    parser.add_argument("--program", action="append", metavar="FOLDER=NAME")
    arguments = parser.parse_args()
    target = arguments.target or arguments.source / "rust"
    try:
        programs = arguments.program or (PROGRAMS if arguments.source == here else [])
        files = translate(arguments.source, dict(p.split("=") for p in programs))
    except Problem as problem:
        sys.exit(f"to_rust.py: {problem}")
    if not files:
        sys.exit(f"to_rust.py: no crates in {arguments.source}")

    # Files that nothing makes any more, in the folders of the crates
    crates = {name.split("/")[0] for name in files}
    extra = [p for c in sorted(crates) for p in sorted((target / c / "src").glob("**/*.rs")) if p.relative_to(target).as_posix() not in files and p.stem != BY_HAND]
    changed = [n for n, text in files.items() if not (target / n).is_file() or (target / n).read_text(encoding="utf-8") != text]
    if arguments.check:
        for name in changed:
            print(f"{name} isn't up to date")
        for path in extra:
            print(f"{path.relative_to(target).as_posix()} comes from no file")
        if changed or extra:
            sys.exit("to_rust.py: run tools/to_rust.py")
    else:
        for path in extra:
            path.unlink()
        for name in changed:
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            (target / name).write_text(files[name], encoding="utf-8")
    print(f"{len(files)} files in {len(crates)} crates, {0 if arguments.check else len(changed)} written")


if __name__ == "__main__":
    main()
