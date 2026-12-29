#!/usr/bin/env python3
"""Translates the library to C: `tools/to_c.py` writes `c/`, and `tools/to_c.py --check` only looks if that is up to date.

It takes the crates in CRATES. The proof text goes first, as in tools/to_rust.py. What is left is a small part of Rust, which this script
parses, gives types, and writes as C99, function by function and statement by statement. It stops at anything that it doesn't know.

Whatever the proofs say of an expression, they say of the same one in C, if these rules are right:

- Integers are unsigned, and the proofs exclude overflow, so C computes the same. Results of 8 and 16 bits are cast back, since C
  widens the operands.
- C doesn't fix in which order operands are evaluated. So a call that changes something becomes a statement of its own, and operands
  before it are saved first.
- Each variable that owns memory is declared at the start of its function, as an empty list. Moving out of it leaves it empty again.
  The function has a single exit, which frees all of them. Freeing an empty list does nothing.
- The proofs assume that there is always enough memory. In C there may not be. So a function that needs memory, also through
  others, returns whether it got it, and has its result as the last parameter. After a failure the caller frees what it owns and
  fails too. It doesn't look at any list again, since lists may be shorter than the proofs say.

lists.h, with the lists themselves, is written by hand.
"""

import argparse
import pathlib
import re
import sys

from to_rust import Problem, erase

CRATES = ["unicode", "utf8", "decomposition", "composition", "normalization"]
NAME = "utf8proc_rt"
WIDTH = 132

# ---- Tokens

TOKEN = re.compile(r"""(?P<space>\s+)|(?P<comment>//[^\n]*)|(?P<number>0x[0-9a-fA-F_]+|[0-9][0-9_]*)(?P<suffix>[a-z][a-z0-9]*)?|(?P<name>[A-Za-z_]\w*)
    |(?P<sign>\.\.=|<<=|>>=|&&|\|\||->|=>|==|!=|<=|>=|\+=|-=|\*=|/=|%=|&=|\|=|\^=|<<|>>|::|\.\.|[-+*/%&|^!<>=(){}\[\],;:.\#?@])""", re.X)


class Token:
    def __init__(self, kind, text, line, comments):
        self.kind, self.text, self.line, self.comments = kind, text, line, comments


def tokens(text):
    found, comments, at, line = [], [], 0, 1
    while at < len(text):
        m = TOKEN.match(text, at)
        if not m:
            raise Problem(f"line {line}: unknown sign `{text[at]}`")
        if m["comment"]:
            comments.append(m["comment"])
        elif not m["space"]:
            kind = "number" if m["number"] else "name" if m["name"] else "sign"
            if m["suffix"]:
                raise Problem(f"line {line}: a number with a type")
            found.append(Token(kind, m[0], line, comments))
            comments = []
        line += m[0].count("\n")
        at = m.end()
    found.append(Token("end", "", line, comments))
    return found


# ---- The syntax tree

class Node:
    def __init__(self, kind, line, **fields):
        self.kind, self.line, self.type, self.becomes = kind, line, None, None
        self.__dict__.update(fields)


LEVELS = [["||"], ["&&"], ["==", "!=", "<", ">", "<=", ">="], ["|"], ["^"], ["&"], ["<<", ">>"], ["+", "-"], ["*", "/", "%"]]
ASSIGN = ["=", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "<<=", ">>="]
BLOCKS = ["if", "match", "while", "for", "loop", "block"]


class Parser:
    def __init__(self, text):
        self.tokens, self.at = tokens(text), 0

    @property
    def next(self):
        return self.tokens[self.at]

    def problem(self, what):
        raise Problem(f"line {self.next.line}: {what} at `{self.next.text}`")

    def is_(self, *texts):
        return self.next.kind != "end" and self.next.text in texts

    def take(self, *texts):
        if not self.is_(*texts):
            return None
        self.at += 1
        return self.tokens[self.at - 1]

    def need(self, *texts):
        return self.take(*texts) or self.problem(f"not `{'` or `'.join(texts)}`")

    def name(self):
        if self.next.kind != "name":
            self.problem("no name")
        self.at += 1
        return self.tokens[self.at - 1].text

    def list_(self, end, part):
        parts = []
        while not self.take(end):
            parts.append(part())
            if not self.is_(end):
                self.need(",")
            else:
                self.need(end)
                break
        return parts

    # -- Items

    def file(self):
        items, first = [], self.next.comments
        about = [c for c in first if c.startswith("//!")]
        self.next.comments = [c for c in first if not c.startswith("//!")]
        while self.next.kind != "end":
            self.item(items, None)
        return about, items

    def item(self, items, owner):
        comments, line, marks = self.next.comments, self.next.line, []
        while self.take("#"):
            self.need("[")
            start, depth = self.at, 1
            while depth:
                depth += 1 if self.is_("[") else -1 if self.is_("]") else 0
                self.at += 1
            marks.append("".join(t.text for t in self.tokens[start:self.at - 1]))
        for mark in marks:
            if mark not in ("inline", "inline(always)") and not mark.startswith("derive("):
                raise Problem(f"line {line}: unknown attribute `{mark}`")
        public = bool(self.take("pub"))
        if public and self.take("("):
            self.need("crate"), self.need(")")
            public = False
        common = dict(comments=comments, public=public, owner=owner)
        what = self.need("mod", "use", "static", "const", "struct", "enum", "impl", "fn").text
        if what == "mod":
            items.append(Node("mod", line, name=self.name()))
            self.need(";")
        elif what == "use":
            for path in self.tree():
                items.append(Node("use", line, path=path))
            self.need(";")
        elif what in ("static", "const"):
            name = self.name()
            self.need(":")
            type_ = self.type_()
            self.need("=")
            items.append(Node(what, line, name=name, its=type_, value=self.expression(), **common))
            self.need(";")
        elif what == "struct":
            name = self.name()
            self.need("{")

            def field():
                comments = self.next.comments
                self.take("pub")
                name = self.name()
                self.need(":")
                return name, self.type_(), comments
            items.append(Node("struct", line, name=name, fields=self.list_("}", field), **common))
        elif what == "enum":
            name = self.name()
            self.need("{")
            items.append(Node("enum", line, name=name, variants=self.list_("}", self.name), **common))
        elif what == "impl":
            name = self.name()
            self.need("{")
            while not self.take("}"):
                self.item(items, name)
        else:
            name = self.name()
            self.need("(")
            parameters = self.list_(")", lambda: self.parameter(owner))
            result = self.type_() if self.take("->") else ("unit",)
            items.append(Node("fn", line, name=name, parameters=parameters, result=result, body=self.block(), always="inline(always)" in marks, **common))

    def tree(self):
        path = [self.name()]
        while self.take("::"):
            if self.take("{"):
                return [path + more for some in self.list_("}", self.tree) for more in some]
            path.append(self.name())
        return [path]

    def parameter(self, owner):
        if self.take("&"):
            changes = bool(self.take("mut"))
            self.need("self")
            return "self", ("ref", changes, ("path", [owner]))
        if self.is_("self"):
            self.need("self")
            return "self", ("path", [owner])
        name = self.name()
        self.need(":")
        return name, self.type_()

    def close(self):
        """The `>` of a type, which may be half of a `>>`."""
        if self.is_(">>"):
            self.next.text = ">"
        else:
            self.need(">")

    def type_(self):
        if self.take("&"):
            return ("ref", bool(self.take("mut")), self.type_())
        if self.take("["):
            of = self.type_()
            if self.take("]"):
                return ("slice", of)
            self.need(";")
            count = int(self.next.text.replace("_", ""), 0)
            self.at += 1
            self.need("]")
            return ("array", of, count)
        if self.take("("):
            parts = self.list_(")", self.type_)
            return ("tuple", *parts) if parts else ("unit",)
        name = self.name()
        if name in ("u8", "u16", "u32", "u64", "usize"):
            return ("int", name)
        if name == "bool":
            return ("bool",)
        if name in ("Vec", "Option", "Result"):
            self.need("<")
            parts = [self.type_()]
            while self.take(","):
                parts.append(self.type_())
            self.close()
            return (name.lower(), *parts)
        path = [name]
        while self.take("::"):
            path.append(self.name())
        return ("path", path)

    # -- Statements and expressions

    def block(self):
        line, parts, value = self.need("{").line, [], None
        while not self.is_("}"):
            comments = self.next.comments
            if self.is_("let"):
                part = self.let()
            else:
                part = self.expression()
                if self.take(";"):
                    part = Node("do", part.line, value=part)
                elif self.is_("}"):
                    value = part
                    value.comments = comments
                    break
                elif part.kind in BLOCKS:
                    part = Node("do", part.line, value=part)
                else:
                    self.problem("no `;`")
            part.comments = comments
            parts.append(part)
        last = self.need("}")
        return Node("block", line, parts=parts, value=value, last=last.comments)

    def let(self):
        line = self.need("let").line
        pattern = self.pattern()
        its = self.type_() if self.take(":") else None
        self.need("=")
        value = self.expression()
        other = self.block() if self.take("else") else None
        self.need(";")
        return Node("let", line, pattern=pattern, its=its, value=value, other=other)

    def pattern(self):
        line, first = self.next.line, self.one_pattern()
        ways = [first]
        while self.take("|"):
            ways.append(self.one_pattern())
        return first if len(ways) == 1 else Node("ways", line, ways=ways)

    def one_pattern(self):
        line = self.next.line
        if self.take("("):
            return Node("tuple", line, parts=self.list_(")", self.pattern))
        if self.take("_"):
            return Node("any", line)
        if self.take("mut"):
            return Node("bind", line, name=self.name())
        path = [self.name()]
        while self.take("::"):
            path.append(self.name())
        if self.take("("):
            return Node("variant", line, path=path, parts=self.list_(")", self.pattern))
        if len(path) == 1 and path[0] != "None" and path[0][0].islower():
            return Node("bind", line, name=path[0])
        return Node("variant", line, path=path, parts=[])

    def expression(self, literals=True):
        left = self.binary(0, literals)
        if sign := self.take(*ASSIGN):
            return Node("assign", sign.line, sign=sign.text, place=left, value=self.expression(literals))
        return left

    def binary(self, level, literals):
        if level == len(LEVELS):
            return self.cast(literals)
        left = self.binary(level + 1, literals)
        while sign := self.take(*LEVELS[level]):
            left = Node("binary", sign.line, sign=sign.text, left=left, right=self.binary(level + 1, literals))
        return left

    def cast(self, literals):
        value = self.unary(literals)
        while word := self.take("as"):
            value = Node("as", word.line, value=value, to=self.type_())
        return value

    def unary(self, literals):
        if self.is_("&&"):
            self.problem("two references")
        if sign := self.take("!", "*"):
            return Node({"!": "not", "*": "at"}[sign.text], sign.line, value=self.unary(literals))
        if sign := self.take("&"):
            return Node("ref", sign.line, changes=bool(self.take("mut")), value=self.unary(literals))
        value = self.primary(literals)
        while True:
            if sign := self.take("."):
                name = self.next.text
                self.at += 1
                if self.take("("):
                    value = Node("method", sign.line, value=value, name=name, arguments=self.list_(")", self.expression))
                else:
                    value = Node("field", sign.line, value=value, name=name)
            elif sign := self.take("["):
                value = Node("index", sign.line, value=value, index=self.expression())
                self.need("]")
            elif value.kind == "path" and (sign := self.take("(")):
                value = Node("call", sign.line, path=value.path, arguments=self.list_(")", self.expression))
            else:
                return value

    def primary(self, literals):
        line = self.next.line
        if self.next.kind == "number":
            self.at += 1
            return Node("number", line, text=self.tokens[self.at - 1].text.replace("_", "").lower())
        if self.take("("):
            parts = [self.expression()]
            if self.take(")"):
                return parts[0]
            self.need(",")
            return Node("tuple", line, parts=parts + self.list_(")", self.expression))
        if self.take("["):
            return Node("array", line, parts=self.list_("]", self.expression))
        if self.is_("{"):
            return self.block()
        if self.take("if"):
            return self.if_(line)
        if self.take("match"):
            value = self.expression(False)
            self.need("{")
            arms = []
            while not self.take("}"):
                comments = self.next.comments
                pattern = self.pattern()
                self.need("=>")
                arms.append((pattern, self.expression(), comments))
                if not self.take(",") and not self.is_("}") and arms[-1][1].kind != "block":
                    self.problem("no `,`")
            return Node("match", line, value=value, arms=arms)
        if self.take("while"):
            test = self.expression(False)
            return Node("while", line, test=test, body=self.block())
        if self.take("for"):
            name = self.name()
            self.need("in")
            value = self.expression(False)
            return Node("for", line, name=name, value=value, body=self.block())
        if self.take("return"):
            return Node("return", line, value=None if self.is_(";", "}", ",") else self.expression())
        if self.take("continue"):
            return Node("continue", line)
        if self.take("break"):
            return Node("break", line)
        if self.take("true"):
            return Node("bool", line, text="true")
        if self.take("false"):
            return Node("bool", line, text="false")
        path = [self.name()]
        while self.take("::"):
            path.append(self.name())
        if literals and self.is_("{") and path[-1][0].isupper():
            self.need("{")

            def field():
                name = self.name()
                return name, self.expression() if self.take(":") else Node("path", line, path=[name])
            return Node("struct", line, path=path, fields=self.list_("}", field))
        return Node("path", line, path=path)

    def if_(self, line):
        pattern = None
        if self.take("let"):
            pattern = self.pattern()
            self.need("=")
        test = self.expression(False)
        yes, no = self.block(), None
        if self.take("else"):
            inner = self.next.line
            no = self.if_(inner) if self.take("if") else self.block()
        return Node("if", line, pattern=pattern, test=test, yes=yes, no=no)


# ---- Types. A `Hole` is one that isn't known yet: that of a number, of `None`, or of an empty list.

class Hole:
    def __init__(self, number):
        self.number, self.is_ = number, None


def known(type_):
    while isinstance(type_, Hole) and type_.is_ is not None:
        type_ = type_.is_
    if isinstance(type_, tuple):
        return tuple(known(t) if isinstance(t, (tuple, Hole)) else t for t in type_)
    return type_


UNIT, BOOL, NEVER, SIZE = ("unit",), ("bool",), ("never",), ("int", "usize")


class Crate:
    def __init__(self, name):
        self.name, self.modules, self.items, self.others, self.about = name, set(), {}, {}, []


class Library:
    def __init__(self, source, names):
        self.crates, self.types, self.functions, self.values, self.c_names = {}, {}, {}, {}, {}
        for name in names:
            self.read(source, name)
        for crate in self.crates.values():
            self.declare(crate)
        for function in self.functions.values():
            Checker(self, function).check()
        for value in self.values.values():
            checker = Checker(self, value)
            checker.want(value.value, value.its)
            checker.finish()
        self.find_effects()

    def read(self, source, name):
        crate = self.crates[name] = Crate(name)
        for path in sorted((source / name / "src").glob("**/*.rt"), key=lambda p: (p.stem != "lib", p)):
            place = path.relative_to(source).as_posix()
            try:
                about, items = Parser(erase(path.read_text(encoding="utf-8"))).file()
            except Problem as problem:
                raise Problem(f"{place}: {problem}")
            if path.stem == "lib":
                crate.about = about
            for item in items:
                item.place, item.crate = place, crate
                if item.kind == "mod":
                    crate.modules.add(item.name)
                elif item.kind == "use":
                    crate.others.setdefault(item.path[-1], item)
                else:
                    key = f"{item.owner}::{item.name}" if item.owner else item.name
                    if key in crate.items:
                        raise Problem(f"{place}: two items are named {key}")
                    crate.items[key] = item

    def declare(self, crate):
        for key, item in crate.items.items():
            item.key = f"{crate.name}::{key}"
            item.c = item.key.replace("::", "_")
            names = [item.c] + ([f"{item.c}_{v}" for v in item.variants] if item.kind == "enum" else [])
            for name in names:
                if self.c_names.setdefault(name, item) is not item:
                    raise Problem(f"{item.place}: two C names are {name}")
            if item.kind in ("struct", "enum"):
                self.types[item.key] = item
        for item in crate.items.values():
            if item.kind == "struct":
                item.fields = [(n, self.meant(crate, t), c) for n, t, c in item.fields]
            elif item.kind == "fn":
                item.parameters = [(n, self.meant(crate, t)) for n, t in item.parameters]
                item.result = self.meant(crate, item.result)
                self.functions[item.key] = item
            elif item.kind in ("static", "const"):
                item.its = self.meant(crate, item.its)
                self.values[item.key] = item

    def meant(self, crate, type_):
        """A type with full names."""
        if type_[0] == "path":
            item, rest = self.find(crate, type_[1])
            if rest or item.kind not in ("struct", "enum"):
                raise Problem(f"{'::'.join(type_[1])} is no type")
            return ("item", f"{item.crate.name}::{item.name}")
        return tuple(self.meant(crate, t) if isinstance(t, tuple) else t for t in type_)

    def find(self, crate, path, deep=0):
        """The item that a path names, and the rest of the path, such as an enum's variant."""
        full, path = path, list(path)
        if deep > 5:
            raise Problem(f"{'::'.join(full)} goes in circles")
        if path[0] in self.crates and len(path) > 1 and path[0] not in crate.modules:
            crate = self.crates[path.pop(0)]
        elif path[0] == "crate":
            path.pop(0)
        while len(path) > 1 and path[0] in crate.modules:
            path.pop(0)
        for size in (2, 1):
            if len(path) >= size and (item := crate.items.get("::".join(path[:size]))):
                return item, path[size:]
        if path[0] in crate.others and crate.others[path[0]].path != full:
            return self.find(crate, crate.others[path[0]].path + path[1:], deep + 1)
        raise Problem(f"unknown name {'::'.join(full)}")

    def find_effects(self):
        """Which functions need memory, and which change something: all with a parameter `&mut`."""
        for f in self.functions.values():
            f.fails = f.needs_memory
            f.changes = any(t[0] == "ref" and t[1] for _, t in f.parameters)
        while more := [f for f in self.functions.values() if not f.fails and any(self.functions[c].fails for c in f.calls)]:
            for f in more:
                f.fails = True


# Methods of lists and numbers: what they need, whether they change the list, and whether they need memory
METHODS = {"len": (False, False), "is_ascii": (False, False), "push": (True, True), "truncate": (True, False), "extend_from_slice": (True, True),
           "make_ascii_lowercase": (True, False), "split_at_mut": (False, False), "wrapping_add": (False, False), "wrapping_mul": (False, False),
           "wrapping_sub": (False, False)}


class Checker:
    """Gives every expression its type."""

    def __init__(self, library, item):
        self.library, self.item, self.crate = library, item, item.crate
        self.scopes, self.nodes, self.line = [{}], [], item.line
        item.calls, item.needs_memory = set(), False

    def problem(self, what):
        raise Problem(f"{self.item.place}, {self.item.name}, line {self.line} without proofs: {what}")

    def check(self):
        for name, type_ in self.item.parameters:
            self.scopes[0][name] = Node("local", self.item.line, name=name, its=type_)
        self.item.locals = [self.scopes[0][name] for name, _ in self.item.parameters]
        self.want(self.item.body, self.item.result)
        self.finish()

    def finish(self):
        for node in self.nodes:
            node.type = known(node.type if node.kind != "local" else node.its)
            if node.kind == "local":
                node.its = node.type
            self.line = node.line
            if self.has_hole(node.type):
                self.problem("a type that isn't clear")

    def has_hole(self, type_):
        return isinstance(type_, Hole) or isinstance(type_, tuple) and any(map(self.has_hole, type_))

    def same(self, a, b):
        a, b = known(a), known(b)
        if isinstance(a, Hole) and isinstance(b, Hole):
            if a is not b:
                b.number = a.number = a.number or b.number
                a.is_ = b
        elif isinstance(b, Hole):
            self.same(b, a)
        elif isinstance(a, Hole):
            if a.number and b[0] != "int":
                self.problem(f"a number that should be {b}")
            a.is_ = b
        elif len(a) == len(b) and a[0] == b[0]:
            for x, y in zip(a[1:], b[1:]):
                if isinstance(x, (tuple, Hole)):
                    self.same(x, y)
                elif x != y:
                    self.problem(f"{a} should be {b}")
        else:
            self.problem(f"{a} should be {b}")

    def want(self, node, type_):
        """Checks that an expression has a type, or can become it. `node.becomes` is that type."""
        its, type_ = known(self.type_of(node, type_)), known(type_)
        node.becomes = None
        if its == NEVER:
            return
        if not isinstance(type_, Hole) and type_[0] == "ref" and not isinstance(its, Hole) and its[0] == "ref":
            if type_[2][0] == "slice" and its[2][0] == "vec" or type_[1] != its[1]:
                if type_[1] and not its[1]:
                    self.problem("a reference that can't change anything")
                inner = ("slice", its[2][1]) if its[2][0] == "vec" and type_[2][0] == "slice" else its[2]
                self.same(inner, type_[2])
                node.becomes = type_
                return
        self.same(its, type_)

    def type_of(self, node, hint=None):
        self.line = node.line
        node.type = self.find(node, hint)
        self.nodes.append(node)
        return node.type

    def look(self, name):
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]

    def bind(self, name, type_):
        local = Node("local", self.line, name=name, its=type_)
        self.scopes[-1][name] = local
        self.nodes.append(local)
        return local

    def pattern(self, pattern, type_):
        self.line, type_ = pattern.line, known(type_)
        pattern.type = type_
        self.nodes.append(pattern)
        if pattern.kind == "bind":
            pattern.local = self.bind(pattern.name, type_)
        elif pattern.kind == "tuple":
            if type_[0] != "tuple" or len(type_) != len(pattern.parts) + 1:
                self.problem("a pattern with another number of parts")
            for part, t in zip(pattern.parts, type_[1:]):
                self.pattern(part, t)
        elif pattern.kind == "ways":
            for way in pattern.ways:
                if way.kind != "variant" or way.parts:
                    self.problem("such a pattern with `|`")
                self.pattern(way, type_)
        elif pattern.kind == "variant":
            name = pattern.path[-1]
            if type_[0] in ("option", "result") and len(pattern.path) == 1:
                places = {"option": {"Some": 1, "None": None}, "result": {"Ok": 1, "Err": 2}}[type_[0]]
                if name not in places or len(pattern.parts) != (places[name] is not None):
                    self.problem("an unknown pattern")
                for part in pattern.parts:
                    self.pattern(part, type_[places[name]])
            else:
                item, rest = self.library.find(self.crate, pattern.path)
                if item.kind != "enum" or len(rest) != 1 or rest[0] not in item.variants or pattern.parts:
                    self.problem("an unknown pattern")
                self.same(type_, ("item", item.key))
                pattern.c = f"{item.c}_{rest[0]}"

    def scoped(self, action):
        self.scopes.append({})
        result = action()
        self.scopes.pop()
        return result

    def value_of(self, type_):
        """What a reference points to."""
        type_ = known(type_)
        while type_[0] == "ref":
            type_ = known(type_[2])
        return type_

    def join(self, types):
        """The type of branches, of which some may never end."""
        real = [t for t in types if known(t) != NEVER]
        for t in real[1:]:
            self.same(real[0], t)
        return real[0] if real else NEVER

    def branch(self, node, hint):
        if hint is not None:
            self.want(node, hint)
            return NEVER if known(node.type) == NEVER else hint
        node.becomes = None
        return self.type_of(node)

    def find(self, node, hint):
        kind = node.kind
        if kind == "number":
            return Hole(True)
        if kind == "bool":
            return BOOL
        if kind == "path":
            if len(node.path) == 1 and (local := self.look(node.path[0])):
                node.local = local
                return local.its
            node.local = None
            if node.path == ["None"]:
                return ("option", Hole(False))
            node.item, rest = self.library.find(self.crate, node.path)
            if node.item.kind == "enum" and len(rest) == 1 and rest[0] in node.item.variants:
                node.c = f"{node.item.c}_{rest[0]}"
                return ("item", node.item.key)
            if rest or node.item.kind not in ("static", "const"):
                self.problem("an unknown name")
            node.c = node.item.c
            return node.item.its
        if kind == "block":
            return self.scoped(lambda: self.block(node, hint))
        if kind == "if":
            return self.if_(node, hint)
        if kind == "match":
            type_ = self.type_of(node.value)
            node.value.becomes = None
            types = []
            for pattern, value, _ in node.arms:
                self.scopes.append({})
                self.pattern(pattern, type_)
                types.append(self.branch(value, hint))
                self.scopes.pop()
            return self.join(types)
        if kind == "while":
            self.want(node.test, BOOL)
            self.want(node.body, UNIT)
            return UNIT
        if kind == "for":
            type_ = known(self.type_of(node.value))
            node.value.becomes = None
            if type_[0] != "ref" or type_[2][0] not in ("slice", "vec") or type_[2][1][0] not in ("int", "bool") or type_[1]:
                self.problem("a loop over this")
            if type_[2][0] == "vec":
                node.value.becomes = ("ref", False, ("slice", type_[2][1]))
            self.scopes.append({})
            node.local = self.bind(node.name, ("ref", False, type_[2][1]))
            node.local.by_value = True      # It stands for the element itself. Nothing can change that during the loop.
            self.want(node.body, UNIT)
            self.scopes.pop()
            return UNIT
        if kind == "return":
            if node.value:
                self.want(node.value, self.item.result)
            else:
                self.same(self.item.result, UNIT)
            return NEVER
        if kind in ("continue", "break"):
            return NEVER
        if kind == "assign":
            if node.place.kind == "tuple":
                types = [self.type_of(p) for p in node.place.parts]
                self.want(node.value, ("tuple", *types))
                return UNIT
            type_ = self.type_of(node.place)
            if node.sign in ("<<=", ">>="):
                self.type_of(node.value)
                node.value.becomes = None
            else:
                self.want(node.value, type_)
            return UNIT
        if kind == "binary":
            return self.binary(node)
        if kind == "not":
            node.value.becomes = None
            return self.type_of(node.value)
        if kind == "at":
            node.value.becomes = None
            type_ = known(self.type_of(node.value))
            if type_[0] != "ref":
                self.problem("`*` of no reference")
            return type_[2]
        if kind == "ref":
            node.value.becomes = None
            return ("ref", node.changes, self.type_of(node.value))
        if kind == "as":
            node.value.becomes = None
            its = known(self.type_of(node.value))
            if not (isinstance(its, Hole) and its.number or its[0] in ("int", "bool")) or node.to[0] != "int":
                self.problem("such an `as`")
            if isinstance(its, Hole):
                self.same(its, node.to)
            return node.to
        if kind == "tuple":
            hints = known(hint)[1:] if hint is not None and known(hint)[0] == "tuple" else [None] * len(node.parts)
            return ("tuple", *[self.branch(p, h) for p, h in zip(node.parts, hints)])
        if kind == "array":
            hint = known(hint)
            if hint is None or hint[0] != "array" or hint[2] != len(node.parts):
                self.problem("an array here, or one with another length")
            for part in node.parts:
                self.want(part, hint[1])
            return hint
        if kind == "struct":
            item, rest = self.library.find(self.crate, node.path)
            if rest or item.kind != "struct" or sorted(n for n, _ in node.fields) != sorted(n for n, _, _ in item.fields):
                self.problem("an unknown struct, or other fields")
            node.item = item
            types = {n: t for n, t, _ in item.fields}
            for name, value in node.fields:
                self.want(value, types[name])
            return ("item", item.key)
        if kind == "field":
            node.value.becomes = None
            type_ = self.value_of(self.type_of(node.value))
            if type_[0] == "tuple" and node.name.isdigit():
                return type_[int(node.name) + 1]
            if type_[0] == "item":
                for name, t, _ in self.library.types[type_[1]].fields:
                    if name == node.name:
                        return t
            self.problem(f"no field {node.name}")
        if kind == "index":
            node.value.becomes = None
            type_ = self.value_of(self.type_of(node.value))
            if type_[0] not in ("vec", "slice", "array"):
                self.problem("an index of no list")
            self.want(node.index, SIZE)
            return type_[1]
        if kind == "call":
            return self.call(node, hint)
        if kind == "method":
            return self.method(node)
        self.problem(f"unknown expression {kind}")

    def block(self, node, hint):
        ends = False
        for part in node.parts:
            self.line = part.line
            if part.kind == "do":
                part.value.becomes = None
                ends = known(self.type_of(part.value)) == NEVER
                continue
            if part.its is not None:
                part.its = self.library.meant(self.crate, part.its)
                self.want(part.value, part.its)
                type_ = part.its
            else:
                part.value.becomes = None
                type_ = self.type_of(part.value)
            if part.other and known(self.scoped(lambda: self.type_of(part.other))) != NEVER:
                self.problem("an `else` that goes on")
            self.pattern(part.pattern, type_)
        if node.value:
            return self.branch(node.value, hint)
        return NEVER if ends else UNIT

    def if_(self, node, hint):
        self.scopes.append({})
        if node.pattern:
            node.test.becomes = None
            self.pattern(node.pattern, self.type_of(node.test))
        else:
            self.want(node.test, BOOL)
        yes = self.branch(node.yes, hint if node.no else UNIT)
        self.scopes.pop()
        if not node.no:
            return UNIT
        return self.join([yes, self.branch(node.no, hint)])

    def binary(self, node):
        left, right = node.left, node.right
        left.becomes = right.becomes = None
        if node.sign in ("&&", "||"):
            self.want(left, BOOL), self.want(right, BOOL)
            return BOOL
        a, b = self.type_of(left), self.type_of(right)
        self.line = node.line
        if node.sign in ("<<", ">>"):
            if isinstance(known(b), Hole):
                self.same(b, ("int", "u32"))
        else:
            self.same(a, b)
        if node.sign in ("==", "!=", "<", ">", "<=", ">="):
            type_ = known(a)
            if not isinstance(type_, Hole) and not self.is_plain(type_):
                self.problem("a comparison of this")
            return BOOL
        return a

    def is_plain(self, type_):
        return type_[0] in ("int", "bool") or type_[0] == "item" and self.library.types[type_[1]].kind == "enum"

    def call(self, node, hint):
        path, given = node.path, node.arguments
        node.what = None
        if len(path) == 1 and path[0] in ("Some", "Ok", "Err") and len(given) == 1:
            node.what = path[0]
            hint = known(hint) if hint is not None else None
            if path[0] == "Some":
                return ("option", self.branch(given[0], hint[1] if hint else None))
            if not hint:
                self.problem("a result whose type isn't clear")
            self.want(given[0], hint[1 if path[0] == "Ok" else 2])
            return hint
        if path[0] == "Vec" and path[1:] in (["new"], ["with_capacity"]):
            node.what = path[1]
            if path[1] == "with_capacity":
                self.item.needs_memory = True
                self.want(given[0], SIZE)
            return ("vec", Hole(False))
        item, rest = self.library.find(self.crate, path)
        if rest or item.kind != "fn":
            self.problem("a call of no function")
        return self.call_of(node, item, given)

    def call_of(self, node, item, given):
        node.what, node.item, node.given = "fn", item, given
        self.item.calls.add(item.key)
        if len(given) != len(item.parameters):
            self.problem("another number of arguments")
        for argument, (_, type_) in zip(given, item.parameters):
            self.want(argument, type_)
        return item.result

    def method(self, node):
        its = known(self.type_of(node.value))
        node.value.becomes = None
        type_, name = self.value_of(its), node.name
        if type_[0] == "item":
            item = self.library.functions.get(f"{type_[1]}::{name}")
            if not item:
                self.problem(f"no method {name}")
            wanted = item.parameters[0][1]
            if wanted[0] == "ref" and its[0] != "ref":
                value = Node("ref", node.line, changes=wanted[1], value=node.value)
                value.type = wanted
                self.nodes.append(value)
            elif wanted[0] != "ref" and its[0] == "ref":
                value = Node("at", node.line, value=node.value)
                value.type = wanted
                self.nodes.append(value)
            else:
                value = node.value
            value.becomes = None
            node.what, node.item, node.given = "fn", item, [value] + node.arguments
            self.item.calls.add(item.key)
            if len(node.given) != len(item.parameters):
                self.problem("another number of arguments")
            for argument, (_, t) in zip(node.arguments, item.parameters[1:]):
                self.want(argument, t)
            return item.result
        node.what = "own"
        if name not in METHODS:
            self.problem(f"unknown method {name}")
        self.item.needs_memory |= METHODS[name][1]
        given = node.arguments
        if name.startswith("wrapping_") and type_[0] == "int" and len(given) == 1:
            self.want(given[0], type_)
            return type_
        if type_[0] not in ("vec", "slice"):
            self.problem(f"{name} of this")
        if METHODS[name][0] and its[0] == "ref" and not its[1]:
            self.problem("a change through `&`")
        if name in ("push", "truncate", "extend_from_slice") and type_[0] != "vec":
            self.problem(f"{name} of no list")
        wanted = {"push": [type_[1]], "truncate": [SIZE], "extend_from_slice": [("ref", False, ("slice", type_[1]))], "split_at_mut": [SIZE]}.get(name, [])
        if len(given) != len(wanted):
            self.problem("another number of arguments")
        for argument, t in zip(given, wanted):
            self.want(argument, t)
        part = ("ref", True, ("slice", type_[1]))
        return {"len": SIZE, "is_ascii": BOOL, "split_at_mut": ("tuple", part, part)}.get(name, UNIT)


# ---- C

INTS = {"u8": "uint8_t", "u16": "uint16_t", "u32": "uint32_t", "u64": "uint64_t", "usize": "size_t"}
# The words of C and C++, and names that this script uses itself
RESERVED = set("""auto break case char const continue default do double else enum extern float for goto if inline int long register restrict return
short signed sizeof static struct switch typedef union unsigned void volatile while bool true false and and_eq asm bitand bitor catch class
compl const_cast delete dynamic_cast explicit export friend mutable namespace new not not_eq operator or or_eq private protected public
reinterpret_cast static_cast template this throw try typeid typename using virtual wchar_t xor xor_eq result ok done""".split())
# How tightly C's operators bind
BINDS = {"*": 13, "/": 13, "%": 13, "+": 12, "-": 12, "<<": 11, ">>": 11, "<": 10, ">": 10, "<=": 10, ">=": 10, "==": 9, "!=": 9, "&": 8,
         "^": 7, "|": 6, "&&": 5, "||": 4}
WHOLE, UNARY, CHOICE, LOWEST = 16, 14, 3, 0


class C:
    """An expression: its text, how tightly it binds, whether it is a constant, and whether it changes something."""

    def __init__(self, text, binds=WHOLE, constant=False, changes=False):
        self.text, self.binds, self.constant, self.changes = text, binds, constant, changes

    def within(self, binds):
        return self.text if self.binds >= binds else f"({self.text})"


class Types:
    """The names of types in C, and the structs that they need, in an order in which C can read them."""

    def __init__(self, library):
        self.library, self.made, self.text, self.own = library, set(), [], {}
        for key, item in library.types.items():
            self.define(key, item)

    def define(self, key, item):
        if key in self.own:
            return
        self.own[key] = item
        text = [*map(comment, item.comments)]
        if item.kind == "enum":
            text += [f"typedef uint8_t {item.c};", "enum {"]
            text += wrapped([f"{item.c}_{v}," for v in item.variants])
            text += ["};"]
        else:
            fields = []
            for name, type_, comments in item.fields:
                fields += [*("    " + comment(c) for c in comments), f"    {self.declare(type_, safe(name))};"]
            text += ["typedef struct {", *fields, f"}} {item.c};"]
        self.text += text + [""]

    def short(self, type_):
        """A name for a type that can be a part of another one."""
        kind = type_[0]
        if kind == "int":
            return "size" if type_[1] == "usize" else type_[1]
        if kind == "bool":
            return "bool"
        if kind == "item":
            return type_[1].replace("::", "_")
        if kind == "vec":
            return "list_" + self.short(type_[1])
        if kind == "ref" and type_[2][0] == "slice":
            return ("mut_" if type_[1] else "slice_") + self.short(type_[2][1])
        if kind in ("option", "result", "tuple"):
            return "_".join(["pair" if kind == "tuple" else kind, *map(self.short, type_[1:])])
        raise Problem(f"no name in C for {type_}")

    def name(self, type_):
        kind = type_[0]
        if kind == "int":
            return INTS[type_[1]]
        if kind == "unit":
            return "void"
        name = self.short(type_)
        if kind == "item" and type_[1] not in self.own:
            self.define(type_[1], self.library.types[type_[1]])
        if kind in ("bool", "item") or name in self.made:
            return name
        self.made.add(name)
        if kind == "vec" or kind == "ref":
            of = type_[1] if kind == "vec" else type_[2][1]
            self.name(of)
            self.made |= {start + self.short(of) for start in ("list_", "slice_", "mut_")}
            self.text += [f"LISTS({self.short(of)}, {self.name(of)})", ""]
            return name
        fields = {"option": ["bool some;", "{} value;"], "result": ["bool ok;", "{} value;", "{} error;"]}.get(kind) or [f"{{}} f{i};" for i in range(len(type_) - 1)]
        parts = iter([self.name(t) for t in type_[1:]])
        fields = [f.format(next(parts)) if "{}" in f else f for f in fields]
        self.text += ["typedef struct {", *("    " + f for f in fields), f"}} {name};"]
        if self.owns(type_):
            names = {"option": ["", "value"], "result": ["", "value", "error"]}.get(kind) or ["", *(f"f{i}" for i in range(len(type_) - 1))]
            frees = [f"    {self.name(t)}_free(&it->{n});" for t, n in zip(type_[1:], names[1:]) if self.owns(t)]
            self.text += [f"static inline void {name}_free({name} *it) {{", *frees, "}", f"static inline {name} {name}_take({name} *it) {{",
                          f"    {name} was = *it, empty = {{0}};", "    *it = empty;", "    return was;", "}"]
        self.text += [""]
        return name

    def owns(self, type_):
        """Whether a value of this type has memory that has to be freed."""
        if type_[0] == "vec":
            return True
        if type_[0] == "item":
            item = self.library.types[type_[1]]
            if item.kind == "struct" and any(self.owns(t) for _, t, _ in item.fields):
                raise Problem(f"{type_[1]} has a list in it")
            return False
        return type_[0] in ("option", "result", "tuple") and any(map(self.owns, type_[1:]))

    def declare(self, type_, name):
        """The declaration of a variable."""
        if type_[0] == "ref" and type_[2][0] != "slice":
            return f"{'' if type_[1] else 'const '}{self.name(type_[2])} *{name}"
        return f"{self.name(type_)} {name}"


def comment(text):
    return re.sub(r"^//[/!]", "//", text)


def number(text):
    """A small one is an `int` in C, and becomes what the other operand is."""
    value = int(text, 0)
    return text + ("ULL" if value >= 2 ** 32 else "U" if value >= 2 ** 31 else "")


def safe(name):
    return name + "_" if name in RESERVED else name


def wrapped(parts, start="    "):
    lines, line = [], start
    for part in parts:
        if len(line) + len(part) + 1 > WIDTH and line.strip():
            lines.append(line.rstrip())
            line = start
        line += part + " "
    return lines + [line.rstrip()]


class Writer:
    """Writes a function. It runs twice, since only at the end it is clear whether something has to be freed."""

    def __init__(self, library, types, item, checked):
        self.library, self.types, self.item, self.checked = library, types, item, checked

    def problem(self, node, what):
        raise Problem(f"{self.item.place}, {self.item.name}, line {node.line} without proofs: {what}")

    def function(self):
        self.owned = []
        for _ in range(2):
            self.frees, self.owned = bool(self.owned), []
            self.lines, self.depth, self.loops, self.in_switch, self.used, self.names = [], 1, 0, False, set(), [set()]
            for local in self.item.locals:
                self.new_name(local)
                if self.types.owns(local.its):
                    self.owned.append((local.c, None))
            self.into(self.item.body, "return")
        text = [*map(comment, self.item.comments), self.head() + " {"]
        if self.frees:
            text += [f"    {self.types.name(t)} {n} = {{0}};" for n, t in self.owned if t]
            if self.item.fails:
                text += ["    bool ok = false;"]
            elif self.item.result != UNIT:
                text += [f"    {self.types.declare(self.item.result, 'result')};"]
            if self.lines[-1] == "    goto done;":
                self.lines.pop()
            text += self.lines + (["done:"] if any("goto done;" in line for line in self.lines) else [])
            by_name = {l.c: l.its for l in self.item.locals}
            text += [f"    {self.types.name(t or by_name[n])}_free(&{n});" for n, t in reversed(self.owned)]
            text += ["    return ok;"] if self.item.fails else ["    return result;"] if self.item.result != UNIT else []
        else:
            text += self.lines
            if self.item.result == UNIT and text[-1] == "    return;":
                text.pop()
        return text + ["}", ""]

    def head(self, inline=True):
        item = self.item
        for local in item.locals:
            local.c = getattr(local, "c", None) or safe(local.name)
        given = [self.types.declare(local.its, local.c) for local in item.locals]
        start = "RT_API " if item.public else "static "
        start += "ALWAYS_INLINE " if item.always and inline else ""
        if not item.fails:
            result = self.types.declare(item.result, "").strip()
        else:
            result = "bool"
            if item.result != UNIT:
                given.append(self.types.declare(("ref", True, item.result), "result") if item.result[0] != "ref" else self.problem(item, "a reference as result"))
        return f"{start}{result} {item.c}({', '.join(given) or 'void'})"

    # -- Names and lines

    def new_name(self, local):
        name = plain = safe(local.name)
        owned = self.types.owns(local.its)
        count = 2
        while any(name in names for names in self.names) or name in (n for n, _ in self.owned) or owned and name in self.used:
            name = f"{plain.rstrip('_')}_{count}"
            count += 1
        self.names[0 if owned else -1].add(name)
        self.used.add(name)
        local.c = name
        return name

    def fresh(self, name, type_):
        local = Node("local", 0, name=name, its=type_)
        self.new_name(local)
        return local.c

    def line(self, text):
        self.lines.append("    " * self.depth + text)

    def open(self, text):
        self.line(text + " {")
        self.depth += 1
        self.names.append(set())

    def shut(self, text="}"):
        self.depth -= 1
        self.names.pop()
        self.line(text)

    def comments(self, comments):
        for one in comments:
            self.line(comment(one))

    def variable(self, name, type_):
        """A variable without a value yet. If it owns memory, it is declared at the start of the function."""
        c = self.fresh(name, type_)
        if self.types.owns(type_):
            self.owned.append((c, type_))
            if self.loops:
                self.line(f"{self.types.name(type_)}_free(&{c});")
        else:
            self.line(self.types.declare(type_, c) + ";")
        return c

    def saved(self, value, type_, name="value"):
        """A new variable with a value."""
        if self.types.owns(type_):
            c = self.variable(name, type_)
            self.line(f"{c} = {self.moved(value)};")
        else:
            c = self.fresh(name, type_)
            self.line(f"{self.types.declare(type_, c)} = {value.text};")
        return c

    def moved(self, value):
        """The text of a list that is new or moved out. A copy would be freed twice."""
        if not re.match(r"\w+_take\(&|\(\w+\)\{", value.text):
            raise Problem(f"{self.item.place}, {self.item.name}: a copy of a list, {value.text}")
        return value.text

    # -- Where a value goes: "return", None if nobody needs it, or the name of a variable

    def ended(self, node):
        """Whether what comes after an expression is never reached."""
        return node.type == NEVER

    def fail(self):
        return "goto done;" if self.frees else "return false;"

    def give(self, value):
        """Returns from the function."""
        fails, result = self.item.fails, self.item.result
        if value is not None and self.types.owns(result):
            self.moved(value)
        if fails and value is not None:
            self.line(f"*result = {value.text};")
        if self.frees:
            if fails:
                self.line("ok = true;")
            elif value is not None:
                self.line(f"result = {value.text};")
            self.line("goto done;")
        elif fails:
            self.line("return true;")
        else:
            self.line(f"return {value.text};" if value is not None else "return;")

    def put(self, value, type_, to):
        if to == "return":
            if type_ == UNIT:
                self.line(value.text + ";") if value.text else None
                self.give(None)
            else:
                self.give(value)
        elif to is None:
            if value.text and (value.changes or value.text.endswith(")")):
                self.line(value.text + ";" if type_ == UNIT else f"(void){value.within(UNARY)};")
        else:
            self.line(f"{to} = {self.moved(value) if self.types.owns(type_) else value.text};")

    def into(self, node, to):
        """An expression whose value goes somewhere."""
        kind = node.kind
        if kind == "block":
            for part in node.parts:
                self.comments(part.comments)
                self.let(part) if part.kind == "let" else self.into(part.value, None)
            if node.value:
                self.comments(getattr(node.value, "comments", []))
                self.into(node.value, to)
            elif to == "return" and node.type == UNIT and not self.ended(node):
                self.give(None)
            self.comments(node.last)
        elif kind == "if":
            if to not in (None, "return") and node.becomes:
                self.problem(node, "a conversion of an `if`")
            self.if_(node, to)
        elif kind == "match":
            self.match(node, to)
        elif kind == "while":
            before = len(self.lines)
            self.loops += 1
            within, self.in_switch = self.in_switch, False
            self.depth += 1
            test = self.value(node.test)
            self.depth -= 1
            extra = self.lines[before:]
            del self.lines[before:]
            self.open(f"while ({'true' if extra else test.text})")
            self.lines += extra
            if extra:
                self.line(f"if (!{test.within(UNARY)}) break;")
            self.into(node.body, None)
            self.shut()
            self.loops -= 1
            self.in_switch = within
            self.done_with_loop(to)
        elif kind == "for":
            of = node.local.its[2]
            given = self.value(node.value)
            if not re.fullmatch(r"\w+", given.text):
                given = C(self.saved(given, ("ref", False, ("slice", of)), "list"))
            index = self.fresh("i", SIZE)
            self.loops += 1
            within, self.in_switch = self.in_switch, False
            self.open(f"for (size_t {index} = 0; {index} < {given.text}.length; {index}++)")
            self.line(f"{self.types.declare(of, self.new_name(node.local))} = {given.text}.data[{index}];")
            self.into(node.body, None)
            self.shut()
            self.loops -= 1
            self.in_switch = within
            self.done_with_loop(to)
        elif kind == "return":
            if node.value:
                self.into(node.value, "return")
            else:
                self.give(None)
        elif kind == "continue":
            self.line("continue;")
        elif kind == "break":
            if self.in_switch:
                self.problem(node, "`break` within `match`")
            self.line("break;")
        elif kind == "assign":
            self.assign(node)
            self.done_with_loop(to)
        elif kind in ("call", "method") and node.what == "fn" and node.item.fails and to == "return" and not node.becomes and node.type == self.item.result:
            call = self.call_text(node, None if node.type == UNIT else "result")
            if self.frees:
                self.line(f"ok = {call};")
                self.line("goto done;")
            else:
                self.line(f"return {call};")
        elif kind in ("call", "method") and node.what == "fn" and node.item.fails and to and to != "return" and not node.becomes:
            self.line(f"if (!{self.call_text(node, '&' + to)}) {self.fail()}")
        elif kind in ("call", "method") and node.what == "fn" and not node.item.fails and not node.becomes:
            self.put(self.call(node, used=False), node.type, to)    # Nothing else is in this statement.
        else:
            self.put(self.value(node), node.type, to)

    def done_with_loop(self, to):
        if to == "return":
            self.give(None)

    def if_(self, node, to):
        head = ""
        while True:
            undo = 0
            if node.pattern:
                scrutinee = self.scrutinee(node.test, bool(head))
                if scrutinee is None:   # This needs statements before the test, so it can't follow an `else`.
                    self.open("else")
                    self.if_(node, to)
                    return self.shut()
                test = self.test(node.pattern, scrutinee)
            else:
                before = len(self.lines)
                test = self.value(node.test).text
                if head and len(self.lines) > before:
                    extra = self.lines[before:]
                    del self.lines[before:]
                    self.lines[-1] = "    " * self.depth + "} else {"
                    self.depth += 1
                    self.names.append(set())
                    self.lines += ["    " + line for line in extra]
                    undo, head = 1, ""
            if head:
                self.lines.pop()
            self.open(f"{head}if ({test})")
            if node.pattern:
                self.bindings(node.pattern, scrutinee)
            self.into(node.yes, to)
            self.shut()
            if undo:
                if node.no:
                    self.lines[-1] = "    " * self.depth + "} else {"
                    self.depth += 1
                    self.names.append(set())
                    self.into(node.no, to)
                    self.shut()
                elif to == "return":
                    self.give(None)
                return self.shut()
            if node.no and node.no.kind == "if" and not node.no.pattern:
                node, head = node.no, "} else "
                continue
            if node.no:
                self.lines[-1] = "    " * self.depth + "} else {"
                self.depth += 1
                self.names.append(set())
                self.into(node.no, to)
                self.shut()
            elif to == "return":
                self.give(None)
            return

    def scrutinee(self, node, follows=False):
        """The place of a value that a pattern looks at."""
        value = self.value(node, keep=True)
        if re.fullmatch(r"\w+", value.text):
            return value.text
        return self.saved(value, node.type, "found")

    def test(self, pattern, place):
        """Whether a value fits a pattern."""
        if pattern.kind == "variant" and pattern.type[0] in ("option", "result"):
            yes = {"Some": "{}.some", "None": "!{}.some", "Ok": "{}.ok", "Err": "!{}.ok"}[pattern.path[0]].format(place)
            if any(self.test(p, "x") for p in pattern.parts):
                self.problem(pattern, "a pattern within a pattern")
            return yes
        if pattern.kind == "variant":
            return f"{place} == {pattern.c}"
        if pattern.kind == "ways":
            return " || ".join(self.test(way, place) for way in pattern.ways)
        if pattern.kind == "tuple" and any(self.test(p, "x") for p in pattern.parts):
            self.problem(pattern, "a pattern within a pattern")
        return ""

    def bindings(self, pattern, place):
        """Gives the names in a pattern their values."""
        if pattern.kind == "bind":
            type_, value = pattern.local.its, C(place)
            if self.types.owns(type_):
                value = C(f"{self.types.name(type_)}_take(&{place})")
                self.new_name(pattern.local)
                self.owned.append((pattern.local.c, type_))
                if self.loops:
                    self.line(f"{self.types.name(type_)}_free(&{pattern.local.c});")
                self.line(f"{pattern.local.c} = {value.text};")
            else:
                self.line(f"{self.types.declare(type_, self.new_name(pattern.local))} = {value.text};")
        elif pattern.kind == "tuple":
            for i, part in enumerate(pattern.parts):
                self.bindings(part, f"{place}.f{i}")
        elif pattern.kind == "variant":
            for part in pattern.parts:
                self.bindings(part, f"{place}.{'error' if pattern.path[0] == 'Err' else 'value'}")

    def let(self, node):
        pattern, value = node.pattern, node.value
        if pattern.kind == "any" and not node.other:
            return self.into(value, None)
        if pattern.kind == "bind":
            local = pattern.local
            simple = value.kind not in ("if", "match", "block") or self.is_simple(value)
            plain = value.kind in ("call", "method") and value.what == "fn" and not value.becomes
            call = plain and value.item.fails
            if value.kind == "call" and value.what == "with_capacity":
                size = self.value(value.arguments[0])
                name = local.c = self.variable(local.name, local.its)
                return self.line(f"if (!{self.types.name(local.its)}_reserve(&{name}, {size.text})) {self.fail()}")
            if simple and not call:
                c = C(self.call_text(value, None)) if plain else self.value(value)
                self.new_name(local)
                if self.types.owns(local.its):
                    self.owned.append((local.c, local.its))
                    if self.loops:
                        self.line(f"{self.types.name(local.its)}_free(&{local.c});")
                    self.moved(c)
                    if c.text != f"({self.types.name(local.its)}){{0}}" or self.loops:
                        self.line(f"{local.c} = {c.text};")
                else:
                    self.line(f"{self.types.declare(local.its, local.c)} = {c.text};")
                return
            if call:
                before = [self.argument_values(value.given)]
            name = self.variable(local.name, local.its)
            local.c = name
            if call:
                self.line(f"if (!{self.call_with(value, before[0], '&' + name)}) {self.fail()}")
            else:
                self.into(value, name)
            return
        place = self.scrutinee(value)
        if node.other:
            test = self.test(pattern, place)
            self.open(f"if ({'!' + test if not test.startswith('!') else test[1:]})")
            self.into(node.other, None)
            self.shut()
        elif self.test(pattern, place):
            self.problem(node, "a `let` that may not fit")
        self.bindings(pattern, place)

    def match(self, node, to):
        place = self.scrutinee(node.value)
        if node.value.type[0] == "item":
            self.line(f"switch ({place}) {{")
            within, self.in_switch = self.in_switch, True
            for i, (pattern, value, comments) in enumerate(node.arms):
                self.comments(comments)
                if i == len(node.arms) - 1:     # The arms have every case, so the last one can have the rest.
                    self.line("default:" if pattern.kind != "bind" else self.problem(pattern, "a name for the rest"))
                else:
                    for way in pattern.ways if pattern.kind == "ways" else [pattern]:
                        self.line(f"case {way.c}:")
                self.depth += 1
                self.names.append(set())
                braces = value.kind == "block"
                if braces:
                    self.lines[-1] += " {"
                self.into(value, to)
                if not self.ended(value) and to != "return":
                    self.line("break;")
                self.names.pop()
                self.depth -= 1
                if braces:
                    self.line("}")
            self.in_switch = within
            self.line("}")
            return
        for i, (pattern, value, comments) in enumerate(node.arms):
            last = i == len(node.arms) - 1
            test = self.test(pattern, place)
            if i == 0:
                self.open(f"if ({test})")
            else:
                self.lines[-1] = "    " * self.depth + ("} else {" if last else f"}} else if ({test}) {{")
                self.depth += 1
                self.names.append(set())
            self.comments(comments)
            self.bindings(pattern, place)
            self.into(value, to)
            self.shut()

    def assign(self, node):
        if node.place.kind == "tuple":
            place = self.scrutinee(node.value)
            for i, part in enumerate(node.place.parts):
                self.line(f"{self.value(part, keep=True).text} = {place}.f{i};")
            return
        type_ = node.place.type
        if self.types.owns(type_):
            self.problem(node, "an assignment of a list")
        small = type_[0] == "int" and type_[1] in ("u8", "u16")
        if node.sign != "=" and small:
            self.problem(node, f"`{node.sign}` with a small number")
        # C may look at the place before or after the value. So both are simple, or the value is saved first, as Rust does it for `=`.
        value = self.value(node.value)
        before = len(self.lines)
        place = self.value(node.place, keep=True)
        if len(self.lines) > before:
            self.problem(node, "a place that needs statements")
        if value.changes:
            value = C(self.saved(value, type_))
        if node.sign in ("+=", "-=") and value.text == "1":
            self.line(f"{place.text}{node.sign[0] * 2};")
        else:
            self.line(f"{place.text} {node.sign} {value.text};")

    # -- Expressions

    def is_simple(self, node):
        """Whether an expression can be one in C too: no statements, and nothing that changes something."""
        kind = node.kind
        if kind in ("number", "bool", "path"):
            return not self.types.owns(node.type)
        if kind == "block":
            return not node.parts and not node.last and bool(node.value) and not getattr(node.value, "comments", []) and self.is_simple(node.value)
        if kind == "if":
            return not node.pattern and bool(node.no) and all(map(self.is_simple, (node.test, node.yes, node.no)))
        if kind == "binary":
            return self.is_simple(node.left) and self.is_simple(node.right)
        if kind in ("not", "at", "ref", "as", "field"):
            return self.is_simple(node.value)
        if kind == "index":
            return self.is_simple(node.value) and self.is_simple(node.index)
        if kind in ("call", "method"):
            if node.what == "fn":
                return not node.item.fails and not node.item.changes and all(map(self.is_simple, node.given))
            if kind == "call":
                return node.what == "Some" and self.is_simple(node.arguments[0])
            return METHODS[node.name] == (False, False) and node.name != "split_at_mut" and self.is_simple(node.value) and all(map(self.is_simple, node.arguments))
        return False

    def values(self, nodes, keep=()):
        """Operands, from left to right. If a later one needs statements or changes something, those before it are saved first."""
        done = []
        for i, node in enumerate(nodes):
            before = len(self.lines)
            value = self.value(node, keep=i in keep)
            if len(self.lines) > before or value.changes:
                new = self.lines[before:]
                del self.lines[before:]
                for j in range(i):
                    if j in keep and self.types.owns(nodes[j].type):
                        continue    # A list that stays where it is. The later operands can't change it, since it is borrowed.
                    if not done[j].constant and not done[j].text.startswith("&"):
                        done[j] = C(self.saved(done[j], nodes[j].becomes or nodes[j].type), constant=True)
                self.lines += new
            done.append(value)
        return done

    def value(self, node, keep=False):
        """The text of an expression, after the statements that it needs. With `keep` a list stays where it is, and isn't moved out."""
        value = self.plain_value(node, keep)
        if node.becomes and node.becomes != node.type:
            value = self.converted(value, node.type, node.becomes)
        return value

    def converted(self, value, its, to):
        of, changes = its[2], to[1]
        if to[2][0] != "slice":
            return value
        start = "mut_" if changes else "slice_"
        name = start + self.types.short(to[2][1])
        self.types.name(to)
        if of[0] == "vec":
            text = value.text[1:] if value.text.startswith("&") else f"(*{value.text})"
            text = re.sub(r"^\(\*(\w+)\)", r"\1->", text) if text.startswith("(*") else text + "."
            return C(f"({name}){{{text}data, {text}length}}", UNARY)
        if not re.fullmatch(r"\w+", value.text):
            value = C(self.saved(value, its, "list"))
        return C(f"({name}){{{value.text}.data, {value.text}.length}}", UNARY)

    def plain_value(self, node, keep):
        kind, type_ = node.kind, node.type
        if kind == "number":
            return C(number(node.text), constant=True)
        if kind == "bool":
            return C(node.text, constant=True)
        if kind == "path":
            if node.local:
                if self.types.owns(type_) and not keep:
                    return C(f"{self.types.name(type_)}_take(&{node.local.c})", changes=True)
                if getattr(node.local, "by_value", False):
                    return C(f"&{node.local.c}", UNARY)
                return C(node.local.c)
            if node.path == ["None"]:
                return C(f"({self.types.name(type_)}){{0}}", UNARY, constant=True)
            return C(node.c, constant=True)
        if kind in ("if", "match", "block"):
            if kind == "block" and self.is_simple(node):
                return self.value(node.value)
            if kind == "if" and self.is_simple(node):
                test, yes, no = map(self.value, (node.test, node.yes, node.no))
                return C(f"{test.within(CHOICE + 1)} ? {yes.within(CHOICE + 1)} : {no.within(CHOICE)}", CHOICE)
            if type_ in (UNIT, NEVER):
                self.into(node, None)
                return C("")
            name = self.variable("value", type_)
            self.into(node, name)
            return C(f"{self.types.name(type_)}_take(&{name})", changes=True) if self.types.owns(type_) and not keep else C(name)
        if kind == "binary":
            return self.binary(node)
        if kind == "not":
            value = self.value(node.value)
            if type_ == BOOL:
                return C("!" + value.within(UNARY), UNARY)
            return self.small(C("~" + value.within(UNARY), UNARY), type_)
        if kind == "at":
            value = self.value(node.value)
            return C(value.text[1:]) if value.text.startswith("&") else C("*" + value.within(UNARY), UNARY)
        if kind == "ref":
            value = self.value(node.value, keep=True)
            if type_[2][0] == "slice":
                self.problem(node, "a reference to a part of a list")
            if node.value.kind in ("path", "field", "index", "at"):
                return C(value.text[1:]) if value.text.startswith("*") else C("&" + value.within(UNARY), UNARY)
            if value.text in self.used:     # It has a variable already.
                return C("&" + value.text, UNARY, constant=True)
            return C("&" + self.saved(value, node.value.type), UNARY, constant=True)
        if kind == "as":
            value = self.value(node.value)
            if node.value.type == node.to:
                return value
            return C(f"({INTS[node.to[1]]}){value.within(UNARY)}", UNARY, value.constant)
        if kind == "tuple":
            parts = self.values(node.parts)
            return C(f"({self.types.name(type_)}){{{', '.join(p.text for p in parts)}}}", UNARY, all(p.constant for p in parts), any(p.changes for p in parts))
        if kind == "struct":
            parts = self.values([v for _, v in node.fields])
            return C(f"({self.types.name(type_)}){{{', '.join(f'.{safe(n)} = {p.text}' for (n, _), p in zip(node.fields, parts))}}}", UNARY)
        if kind == "field":
            value = self.value(node.value, keep=True)
            name = f"f{node.name}" if node.name.isdigit() else safe(node.name)
            if self.types.owns(type_):
                self.problem(node, "a list out of a field")
            return C(f"{value.within(WHOLE)}{'->' if node.value.type[0] == 'ref' else '.'}{name}")
        if kind == "index":
            of = node.value.type
            value, index = self.values([node.value, node.index], keep=(0,))
            if of[0] == "array":
                length, data = str(of[2]), value.text
            else:
                dot = "->" if of[0] == "ref" and of[2][0] == "vec" else "."
                length, data = f"{value.within(WHOLE)}{dot}length", f"{value.within(WHOLE)}{dot}data"
            return C(f"{data}[CHECKED({index.text}, {length})]" if self.checked else f"{data}[{index.text}]")
        if kind == "call" and node.what == "Some":
            value = self.value(node.arguments[0])
            return C(f"({self.types.name(type_)}){{true, {value.text}}}", UNARY, value.constant, value.changes)
        if kind == "call" and node.what in ("Ok", "Err"):
            value = self.value(node.arguments[0])
            field = {"Ok": ".ok = true, .value", "Err": ".error"}[node.what]
            return C(f"({self.types.name(type_)}){{{field} = {value.text}}}", UNARY, value.constant, value.changes)
        if kind == "call" and node.what == "new":
            return C(f"({self.types.name(type_)}){{0}}", UNARY, constant=True)
        if kind == "call" and node.what == "with_capacity":
            size = self.value(node.arguments[0])
            name = self.variable("list", type_)
            self.line(f"if (!{self.types.name(type_)}_reserve(&{name}, {size.text})) {self.fail()}")
            return C(f"{self.types.name(type_)}_take(&{name})", changes=True)
        if kind in ("call", "method") and node.what == "fn":
            return self.call(node, keep)
        if kind == "method":
            return self.method(node)
        if kind in ("return", "continue", "break", "assign", "while", "for"):
            self.into(node, None)
            return C("")
        self.problem(node, f"{kind} here")

    def small(self, value, type_):
        """C computes with 8 and 16 bits in `int`. This cuts the result."""
        return C(f"({INTS[type_[1]]})({value.text})", UNARY) if type_[1] in ("u8", "u16") else value

    def binary(self, node):
        sign = node.sign
        if sign in ("&&", "||") and not self.is_simple(node.right):
            name = self.saved(self.value(node.left), BOOL, "both" if sign == "&&" else "either")
            self.open(f"if ({name if sign == '&&' else '!' + name})")
            right = self.value(node.right)
            self.line(f"{name} = {right.text};")
            self.shut()
            return C(name)
        left, right = self.values([node.left, node.right])
        binds = BINDS[sign]
        type_ = node.left.type
        if left.constant and node.left.kind == "number" and sign in ("<<", "+", "-", "*") and (sign == "<<" or right.constant):
            left = C(f"({INTS[type_[1]]}){left.text}", UNARY, True)

        def part(value, tight):
            # Not only where C needs them: these are hard to read, and compilers warn of them.
            unclear = sign in ("<<", ">>", "&", "^", "|") and value.binds < UNARY and value.binds != binds or sign == "||" and value.binds == BINDS["&&"]
            return f"({value.text})" if unclear or value.binds < tight else value.text
        value = C(f"{part(left, binds)} {sign} {part(right, binds + 1)}", binds, left.constant and right.constant)
        return self.small(value, type_) if type_[0] == "int" and sign in ("+", "-", "*", "<<") else value

    def argument_values(self, given):
        values = self.values(given)
        for node, value in zip(given, values):
            if self.types.owns(node.type):
                self.moved(value)
        return values

    def call_with(self, node, arguments, result):
        return f"{node.item.c}({', '.join([a.text for a in arguments] + ([result] if result else []))})"

    def call_text(self, node, result):
        return self.call_with(node, self.argument_values(node.given), result)

    def call(self, node, keep=False, used=True):
        item, type_ = node.item, node.type
        if not item.fails:
            value = C(self.call_text(node, None), changes=item.changes)
            if item.changes and type_ != UNIT and used:
                return C(self.saved(value, type_))
            return value
        arguments = self.argument_values(node.given)
        if type_ == UNIT:
            self.line(f"if (!{self.call_with(node, arguments, None)}) {self.fail()}")
            return C("")
        name = self.variable("value", type_)
        self.line(f"if (!{self.call_with(node, arguments, '&' + name)}) {self.fail()}")
        if self.types.owns(type_) and not keep:
            return C(f"{self.types.name(type_)}_take(&{name})", changes=True)
        return C(name)

    def method(self, node):
        name, its = node.name, node.value.type
        of = its[2] if its[0] == "ref" else its
        if name.startswith("wrapping_"):
            left, right = self.values([node.value, *node.arguments])
            return C(f"{name}_{of[1]}({left.text}, {right.text})")
        list_, *given = self.values([node.value, *node.arguments], keep=(0,))
        pointer = its[0] == "ref" and of[0] == "vec"
        dot = list_.within(WHOLE) + ("->" if pointer else ".")
        short = self.types.short(of[1])
        self.types.name(("vec", of[1]))
        if name == "len":
            return C(f"{dot}length")
        address = list_.text if pointer else "&" + list_.within(UNARY)
        if name in ("push", "extend_from_slice"):
            self.line(f"if (!list_{short}_{'push' if name == 'push' else 'append'}({address}, {given[0].text})) {self.fail()}")
            return C("")
        if name == "truncate":
            return C(f"list_{short}_truncate({address}, {given[0].text})", changes=True)
        if name == "split_at_mut" and of[0] == "slice":
            at = given[0]
            if not at.constant and not re.fullmatch(r"\w+", at.text):
                at = C(self.saved(at, SIZE, "at"))
            return C(f"({self.types.name(node.type)}){{{{{dot}data, {at.text}}}, {{{dot}data + {at.text}, {dot}length - {at.text}}}}}", UNARY)
        if name in ("is_ascii", "make_ascii_lowercase"):
            return C(f"rt_{name}({dot}data, {dot}length)", changes=name != "is_ascii")
        self.problem(node, f"{name} here")


def constant(types, node):
    """A value in the initializer of a table."""
    if node.kind == "number":
        return number(node.text)
    if node.kind == "bool" or node.kind == "path" and node.path != ["None"]:
        return node.text if node.kind == "bool" else node.c
    if node.kind == "path":
        return "{false, 0}"
    if node.kind == "call" and node.what == "Some":
        return f"{{true, {constant(types, node.arguments[0])}}}"
    if node.kind == "struct":
        values = dict(node.fields)
        return f"{{{', '.join(constant(types, values[n]) for n, _, _ in node.item.fields)}}}"
    raise Problem(f"line {node.line}: {node.kind} in a table")


def translate(source, names, checked):
    """{file name: text}"""
    library = Library(source, names)
    types = Types(library)
    note = "Made from {} by tools/to_c.py{}. Change that, not this file."
    quiet = "#ifdef __clang__    // It has a header without `inline`, so C99 allows this.\n#pragma clang diagnostic ignored \"-Wstatic-in-inline\"\n#endif\n"
    how = " --checked" if checked else ""
    files, heads = {}, []
    for crate in library.crates.values():
        items = list(crate.items.values())
        functions = [i for i in items if i.kind == "fn"]
        bodies = [line for f in functions for line in Writer(library, types, f, checked).function()]
        text = [f"// {note.format(f'the folder {crate.name}/', how)}", *map(comment, crate.about), "", f'#include "{NAME}.h"', ""]
        later = [f"// ---- {crate.name}", ""]   # What comes into the header, after all types
        for item in items:
            if item.kind not in ("static", "const"):
                continue
            here = later if item.public else text
            here += map(comment, item.comments)
            if item.kind == "const" and item.its[0] == "int":
                here += [f"#define {item.c} (({INTS[item.its[1]]}){constant(types, item.value)})", ""]
            elif item.kind == "const" and item.its[0] == "item":
                here += [f"static const {types.name(item.its)} {item.c} = {constant(types, item.value)};", ""]
            elif item.its[0] == "array":
                values = [constant(types, v) + "," for v in item.value.parts]
                text += [f"static const {types.name(item.its[1])} {item.c}[{item.its[2]}] = {{", *wrapped(values), "};", ""]
            else:
                raise Problem(f"{item.place}: the constant {item.name}")
        heads += later
        private = [Writer(library, types, f, checked).head() + ";" for f in functions if not f.public]
        files[f"{crate.name}.c"] = "\n".join(text + private + ([""] if private else []) + bodies).rstrip("\n") + "\n"
        for f in functions:
            if f.public:
                heads += [*map(comment, f.comments), Writer(library, types, f, checked).head(False) + ";", ""]
    guard = f"{NAME.upper()}_H"
    files[f"{NAME}.h"] = "\n".join([
        f"// {note.format('the library', how)}", "//",
        "// Functions that need memory return whether they got it. If not, the result and all lists that they could change are only good to be",
        "// freed. They own the lists that they get by value, and free those also then. Arguments have to fit the contracts in the Rattle files:",
        "// nothing checks them here.", "",
        f"#ifndef {guard}", f"#define {guard}", "", '#include "lists.h"', "", "#ifdef __cplusplus", 'extern "C" {', "#endif", "",
        *types.text, *heads, "#ifdef __cplusplus", "}", "#endif", "#endif", ""])
    files[f"{NAME}.c"] = f"// {note.format('the library', how)}\n// All files at once, so that the compiler can build small functions into others.\n{quiet}" + "".join(
        f'#include "{name}.c"\n' for name in library.crates)
    return files


def main():
    here = pathlib.Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="write nothing, and fail if a file isn't what it should be")
    parser.add_argument("--checked", action="store_true", help="for tests: look at every index before it is used")
    parser.add_argument("--from", dest="source", type=pathlib.Path, default=here)
    parser.add_argument("--to", dest="target", type=pathlib.Path)
    parser.add_argument("--crate", action="append", metavar="NAME", help="instead of the usual crates, those before that they use")
    arguments = parser.parse_args()
    target = arguments.target or arguments.source / "c"
    sys.setrecursionlimit(10000)
    try:
        files = translate(arguments.source, arguments.crate or CRATES, arguments.checked)
    except Problem as problem:
        sys.exit(f"to_c.py: {problem}")
    changed = [n for n, text in files.items() if not (target / n).is_file() or (target / n).read_text(encoding="utf-8") != text]
    if arguments.check:
        for name in changed:
            print(f"{name} isn't up to date")
        if changed:
            sys.exit("to_c.py: run tools/to_c.py")
    else:
        target.mkdir(parents=True, exist_ok=True)
        for name in changed:
            (target / name).write_text(files[name], encoding="utf-8")
    print(f"{len(files)} files, {0 if arguments.check else len(changed)} written")


if __name__ == "__main__":
    main()
