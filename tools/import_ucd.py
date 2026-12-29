#!/usr/bin/env python3
"""Copies the Unicode files' lines into specs, word for word, and checks that they are the same.

    tools/import_ucd.py           writes unicode/specs/Files/
    tools/import_ucd.py --check   reads those back, and compares them with data/ucd

It leaves out empty lines and lines that start with `#`, and those of DerivedNormalizationProps.txt about other properties than NFKC_CF. Characters outside ASCII are written as `\\u{..}`. The check doesn't use the code that writes."""
import hashlib, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UCD, SPECS = os.path.join(ROOT, 'data/ucd'), os.path.join(ROOT, 'unicode/specs')
FILES = {
    'UnicodeData': 'unicode_data', 'DerivedCoreProperties': 'derived_core_properties',
    'GraphemeBreakProperty': 'grapheme_break_property', 'emoji-data': 'emoji_data',
    'EastAsianWidth': 'east_asian_width', 'CaseFolding': 'case_folding', 'CompositionExclusions': 'composition_exclusions',
    'DerivedNormalizationProps': 'derived_normalization_props',
}
# Only the lines with this property, since the file has many others that nothing here uses
ONLY = {'DerivedNormalizationProps': 'NFKC_CF'}
SIZE = 1000


def wanted(name):
    data = open(os.path.join(UCD, name + '.txt'), 'rb').read()
    sums = dict(reversed(line.split()) for line in open(os.path.join(UCD, 'SHA256SUMS')))
    if hashlib.sha256(data).hexdigest() != sums[name + '.txt']:
        sys.exit(f'{name}.txt does not have the checksum in SHA256SUMS')
    lines = [line for line in data.decode('utf-8').split('\n') if line and not line.startswith('#')]
    return [line for line in lines if line.split(';')[1].strip() == ONLY[name]] if name in ONLY else lines


def module(name, number):
    return ''.join(part.capitalize() if part.islower() else part for part in name.split('-')) + str(number)


def write():
    folder = os.path.join(SPECS, 'Files')
    os.makedirs(folder, exist_ok=True)
    for old in os.listdir(folder):
        os.remove(os.path.join(folder, old))
    mods, uses, lists = [], [], []
    for name, term in FILES.items():
        lines = wanted(name)
        parts = [lines[i:i + SIZE] for i in range(0, len(lines), SIZE)]
        names = []
        for number, part in enumerate(parts):
            mod = module(name, number)
            names.append(f'{term}{number}')
            mods.append(f'pub mod {mod}\n')
            uses.append(f'from Rattle.unicode.specs.Files.{mod} use lines as {term}{number}\n')
            with open(os.path.join(folder, mod + '.antt'), 'w') as out:
                out.write(f'-- {name}.txt, made by tools/import_ucd.py\nfrom Prim.Native.String use String\n'
                          'from std.List use List, [], ◌∷◌\n\nunfoldable pub lines : List String\nlines =\n')
                for line in part:
                    quoted = line.replace('\\', '\\\\').replace('"', '\\"').replace('\t', '\\t')
                    quoted = ''.join(c if ' ' <= c <= '~' else f'\\u{{{ord(c):X}}}' for c in quoted)
                    out.write(f'    "{quoted}" ∷\n')
                out.write('    []\n')
        lists.append(f'\n-- {name}.txt\nunfoldable pub {term} : List (List String)\n{term} =\n'
                     + ''.join(f'    {n} ∷\n' for n in names) + '    []\n')
    with open(os.path.join(SPECS, 'Files.antt'), 'w') as out:
        out.write('-- The lines of the Unicode files, word for word, without comments and empty lines. DerivedNormalizationProps.txt has only\n'
                  '-- those about NFKC_CF. They come in pieces of up to\n'
                  f'-- {SIZE}. Made by tools/import_ucd.py, whose `--check` compares them with data/ucd.\n')
        out.write(''.join(mods) + 'from Prim.Native.String use String\nfrom std.List use List, [], ◌∷◌\n' + ''.join(uses) + ''.join(lists))


def check():
    index = open(os.path.join(SPECS, 'Files.antt')).read()
    where = dict((term, mod) for mod, term in re.findall(r'^from Rattle\.unicode\.specs\.Files\.(\w+) use lines as (\w+)$', index, re.M))
    used, total = set(), 0
    for name, term in FILES.items():
        block = re.search(r'^unfoldable pub ' + term + r' : List \(List String\)\n' + term + r' =\n((?:    \w+ ∷\n)+)    \[\]\n', index, re.M)
        found = []
        for piece in re.findall(r'(\w+) ∷', block[1]):
            used.add(where[piece])
            text = open(os.path.join(SPECS, 'Files', where[piece] + '.antt'), encoding='utf-8').read()
            head, body = text.split('\nlines =\n')
            rest = body
            for literal in re.findall(r'^    "((?:[^"\\\n]|\\.)*)" ∷$', body, re.M):
                found.append(re.sub(r'\\u\{([0-9A-F]+)\}|\\(["\\t])',
                                    lambda m: chr(int(m[1], 16)) if m[1] else {'t': '\t'}.get(m[2], m[2]), literal))
            if body.count('\n') != len(re.findall(r'^    ".*" ∷$', body, re.M)) + 1 or not body.endswith('    []\n'):
                sys.exit(f'{where[piece]}.antt has something besides lines')
        if found != wanted(name):
            sys.exit(f'{name}.txt differs from the specs')
        total += len(found)
    if used != {f[:-5] for f in os.listdir(os.path.join(SPECS, 'Files'))}:
        sys.exit('specs/Files has a file that nothing uses')
    print(f'{total} lines of {len(FILES)} files are the same')


if __name__ == '__main__':
    check() if sys.argv[1:] == ['--check'] else write()
