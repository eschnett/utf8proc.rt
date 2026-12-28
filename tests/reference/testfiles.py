"""Reads Unicode's own test files."""

from .ucd import code_points, lines


def grapheme_break_test():
    """GraphemeBreakTest.txt as (text, breaks), with a truth value before, between and after the characters."""
    result = []
    for line in lines("GraphemeBreakTest.txt"):
        fields = line.split()
        result.append(([int(x, 16) for x in fields[1::2]], [x == "÷" for x in fields[0::2]]))
    return result


def normalization_test():
    """NormalizationTest.txt as (rows of five texts, the characters that part 1 lists)."""
    rows, part1 = [], set()
    part = None
    for line in lines("NormalizationTest.txt"):
        if line.startswith("@"):
            part = line
            continue
        row = [code_points(field) for field in line.split(";")[:5]]
        rows.append(row)
        if part.startswith("@Part1"):
            part1.add(row[0][0])
    return rows, part1
