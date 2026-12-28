"""Reads the Unicode files for the table maker. Nothing here is trusted: proofs check the tables against the files' text."""
import os, re

UCD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data/ucd')
COUNT = 0x110000


def lines(name):
    for line in open(os.path.join(UCD, name + '.txt'), encoding='utf-8'):
        line = line.split('#')[0].strip()
        if line:
            yield [field.strip() for field in line.split(';')]


def ranges(name, value=1):
    """A map from code points to field `value`. Later lines don't replace earlier ones."""
    found = {}
    for fields in lines(name):
        first, _, last = fields[0].partition('..')
        for code in range(int(first, 16), int(last or first, 16) + 1):
            found.setdefault(code, fields[value] if len(fields) > value else '')
    return found


def members(name, wanted, value=1):
    found = {}
    for fields in lines(name):
        if fields[value] == wanted:
            first, _, last = fields[0].partition('..')
            for code in range(int(first, 16), int(last or first, 16) + 1):
                found[code] = fields
    return found


def characters():
    found, start = {}, None
    for fields in lines('UnicodeData'):
        code = int(fields[0], 16)
        if fields[1].endswith(', First>'):
            start = code
        elif fields[1].endswith(', Last>'):
            found.update((c, fields) for c in range(start, code + 1))
        else:
            found[code] = fields
    return found
