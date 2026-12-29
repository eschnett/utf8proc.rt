#!/usr/bin/env python3
"""Compares a driver with the reference model, and optionally with another driver.

    compare.py DRIVER [--library NAME] [--against DRIVER2] [--seed N] [--seconds S] [--only NAME]
"""

import argparse
import collections
import concurrent.futures
import gc
import itertools
import multiprocessing
import os
import random
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import expected_differences
import suites
from driver_client import Crash, Driver
from reference import library, utf8
from reference.normalization import Normalizer
from reference.ucd import Ucd

OP_NAMES = {1: "properties", 2: "decode", 3: "encode", 4: "breaks", 5: "breaks without state", 6: "map", 7: "decompose",
            8: "map by steps"}
CODE_POINT_OPS = (library.PROPERTIES, library.ENCODE, library.BREAKS, library.BREAKS_WITHOUT_STATE)
RECORD = struct.Struct("<8B3i")
RECORD_FIELDS = ("category combining-class bidi-class decomposition-type width boundclass conjunct-break flags "
                 "upper lower title").split()


class Failure:
    """An answer that nothing explains."""

    def __init__(self, request, answer, expected, driver):
        self.request, self.answer, self.expected, self.driver = request, answer, expected, driver

    def size(self):
        vague = isinstance(self.answer, Crash) and not self.answer.located
        return vague, len(self.request[2]), bin(self.request[1]).count("1")


class Tester:
    """Runs batches of requests and judges the answers.  The worker processes inherit it by fork."""

    def __init__(self, args):
        self.seed = args.seed
        self.drivers = [Driver(os.path.abspath(args.driver))]
        if args.against:
            self.drivers.append(Driver(os.path.abspath(args.against)))
        self.ucd = Ucd()
        self.normalizer = Normalizer(self.ucd)
        self.profiles = [expected_differences.LIBRARIES[name] for name in (args.library, args.against_library)]
        self.judges = [expected_differences.Judge(self.ucd, self.normalizer, self.profiles[0], not args.no_known_bugs),
                       expected_differences.Judge(self.ucd, self.normalizer, self.profiles[1])]
        self.context = suites.Context(self.ucd, self.normalizer)

    def rng(self, name, index=0):
        return random.Random(f"{self.seed}/{name}/{index}")

    def run_task(self, task):
        """(suite, part, parts) of a fixed suite, or (suite, index, None) of a random one."""
        name, index, parts = task
        result = Result()
        if parts is None:
            self.run_batch(suites.RANDOM[name](self.context, self.rng(name, index)), result)
        else:
            batches = suites.FIXED[name](self.context, self.rng(name))
            for batch in itertools.islice(batches, index, None, parts):
                self.run_batch(batch() if callable(batch) else batch, result)
        return name, result

    def run_batch(self, batch, result):
        requests = [r[:3] for r in batch]
        known = [r[3] if len(r) > 3 else None for r in batch]
        all_answers = [d.run(requests) for d in self.drivers]
        for i, request in enumerate(requests):
            answers = [a[i] for a in all_answers]
            if request[0] == library.PROPERTIES and len(request[2]) > 4:
                # Each code point is a case of its own.
                for j in range(len(request[2]) // 4):
                    single = request[0], request[1], request[2][4 * j:4 * j + 4]
                    parts = [a if isinstance(a, Crash) or a[0] or len(a[1]) != 5 * len(request[2]) else
                             (0, a[1][20 * j:20 * j + 20]) for a in answers]
                    self.judge_case(single, parts, None, result)
            else:
                self.judge_case(request, answers, known[i], result)

    def judge_case(self, request, answers, known, result):
        op = request[0]
        if any(self.profiles[k].skips(op, answer) for k, answer in enumerate(answers)):
            result.skipped[op] += 1
            return
        result.cases += 1
        explained = []
        for k, answer in enumerate(answers):
            names = self.judges[k].judge(*request, answer, known)
            explained.append(names is not None)
            if names is None:
                result.fail(Failure(request, answer, known or self.judges[k].expected(*request), k))
            elif k == 0:
                for name in names:
                    result.differences[name] += 1
        if len(answers) == 2:
            if any(isinstance(a, Crash) for a in answers) or self.comparable(op, answers[0]) != self.comparable(op, answers[1]):
                result.unequal += 1
                if not all(explained):
                    result.unequal_unexpected += 1

    def comparable(self, op, answer):
        """An answer without the fields that one of the libraries doesn't have."""
        status, data = answer
        if op == library.PROPERTIES:
            for profile in self.profiles:
                data = profile.clear_missing_fields(data)
        return status, data

    def is_failure(self, request, k):
        """The failure that this request gives, or None."""
        if not request[2] and request[0] == library.DECODE:
            return None
        answers, reason = self.drivers[k].attempt([request], 10)
        answer = answers[0] if answers else Crash(reason)
        if self.judges[k].judge(*request, answer) is None:
            return Failure(request, answer, self.judges[k].expected(*request), k)
        return None

    def shrink(self, failure):
        """Takes out parts of the text and options as long as the case still fails."""
        deadline = time.monotonic() + 15
        found = self.is_failure(failure.request, failure.driver)
        if found is None:
            return failure      # the test file says so, not the model, or it isn't reproducible
        failure = found
        unit = 4 if failure.request[0] in CODE_POINT_OPS else 1

        def smaller():
            op, options, data = failure.request
            length = len(data) // unit
            size = length // 2
            while size > 4:
                for i in range(0, length, size):
                    yield op, options, data[:i * unit] + data[(i + size) * unit:]
                size //= 2
            for size in (4, 3, 2, 1):
                for i in range(length - size + 1):
                    yield op, options, data[:i * unit] + data[(i + size) * unit:]
            for bit in range(32):
                if options >> bit & 1:
                    yield op, options & ~(1 << bit), data

        again = True
        while again:
            again = False
            for request in smaller():
                if time.monotonic() > deadline:
                    return failure
                found = self.is_failure(request, failure.driver)
                if found:
                    failure, again = found, True
                    break
        return failure


class Result:
    def __init__(self):
        self.cases = self.unexpected = self.unequal = self.unequal_unexpected = 0
        self.differences = collections.Counter()
        self.skipped = collections.Counter()    # by op
        self.failures = []

    def fail(self, failure):
        self.unexpected += 1
        self.failures = sorted(self.failures + [failure], key=Failure.size)[:3]

    def add(self, other):
        self.cases += other.cases
        self.unexpected += other.unexpected
        self.unequal += other.unequal
        self.unequal_unexpected += other.unequal_unexpected
        self.differences += other.differences
        self.skipped += other.skipped
        self.failures = sorted(self.failures + other.failures, key=Failure.size)[:3]


# ---- Output -------------------------------------------------------------------------

def number(c):
    return f"{c:04X}" if c >= 0 else str(c)


def hexadecimal(text, marked=True):
    """Code points, with | for a marker."""
    shown = " ".join("|" if marked and c == library.MARKER else number(c) for c in text[:40])
    return shown + (f" ... ({len(text)} code points)" if len(text) > 40 else "")


def show_bytes(data):
    text, good = [], True
    for i, part in enumerate(data.split(b"\xff")):
        decoded, well_formed = utf8.decode(part)
        text += [library.MARKER] * (i > 0) + decoded
        good = good and well_formed
    if good:
        return hexadecimal(text)
    return "bytes " + data[:60].hex(" ") + (f" ... ({len(data)} bytes)" if len(data) > 60 else "")


def show_answer(op, answer):
    if isinstance(answer, Crash):
        return "no answer: " + answer.reason
    status, data = answer
    if status:
        return f"error {status}"
    if op == library.PROPERTIES and len(data) == 20:
        fields = dict(zip(RECORD_FIELDS, RECORD.unpack(data)))
        return " ".join(f"{k}={number(v)}" if k in ("upper", "lower", "title") else f"{k}={v}" for k, v in fields.items())
    if op == library.DECODE and len(data) == 8:
        return "length %d, code point %04X" % struct.unpack("<2i", data)
    if op in (library.BREAKS, library.BREAKS_WITHOUT_STATE):
        return " ".join(map(str, data[:60])) + (" ..." if len(data) > 60 else "")
    if op == library.DECOMPOSE_OP and len(data) % 4 == 0:
        return hexadecimal(struct.unpack("<%di" % (len(data) // 4), data)) or "nothing"
    return show_bytes(data) or "nothing"


def show_failure(failure, names):
    op, options, data = failure.request
    text = hexadecimal(struct.unpack("<%di" % (len(data) // 4), data), False) if op in CODE_POINT_OPS else \
        show_bytes(data)
    if op in library.ON_TEXTS:
        text = f"options {library.option_text(options)}, {text or 'empty'}"
    return (f"    shortest failing example, {names[failure.driver]}: {OP_NAMES.get(op, op)}, {text}\n"
            f"        got       {show_answer(op, failure.answer)}\n"
            f"        expected  {show_answer(op, failure.expected)}")


def show_skipped(skipped):
    return ", ".join(f"{n} {OP_NAMES[op]}" for op, n in sorted(skipped.items()))


def show_missing(profile, skipped):
    """What the library doesn't have yet, so that nobody takes it for tested."""
    lines = [f"  {OP_NAMES[op]}: {why}. {skipped[op]} cases skipped, in which a driver answered -100."
             for op, why in profile.missing_operations.items()]
    if profile.missing_fields:
        lines.append(f"  In properties: {', '.join(profile.missing_fields)}. They are left out of the comparison.")
    return f"\nNOT TESTED, since the library {profile.name} doesn't have it yet:\n" + "\n".join(lines) if lines else ""


def show_suite(name, result, args):
    line = f"{name:21} {result.cases:9} cases, {result.unexpected} unexpected, " \
           f"{sum(result.differences.values())} known"
    if result.differences:
        line += " (" + ", ".join(f"{k} {v}" for k, v in sorted(result.differences.items())) + ")"
    if result.skipped:
        line += f"; skipped {show_skipped(result.skipped)}"
    if args.against:
        line += f"; the drivers differ in {result.unequal}, {result.unequal_unexpected} unexpected"
    return line + f"; seed {args.seed}"


# ---- Running ---------------------------------------------------------------------------

tester = None       # set before the worker processes are forked


def run_task(task):
    return tester.run_task(task)


def shrink(failure):
    return tester.shrink(failure)


def main():
    global tester
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("driver")
    libraries = sorted(expected_differences.LIBRARIES)
    parser.add_argument("--library", choices=libraries, default="utf8proc",
                        help="whose driver DRIVER is, which decides what is expected of it (default utf8proc)")
    parser.add_argument("--against", metavar="DRIVER2", help="another driver, which gets the same requests")
    parser.add_argument("--against-library", choices=libraries, default="utf8proc", help="the same for DRIVER2")
    parser.add_argument("--seed", type=int, help="default: a new one each time")
    parser.add_argument("--seconds", type=float, default=25, help="time for the random suites together (default 25)")
    parser.add_argument("--only", metavar="NAME", action="append",
                        help="run only suites whose name contains NAME (repeat it for more)")
    parser.add_argument("--no-known-bugs", action="store_true",
                        help="the known bugs of its library count as unexpected in DRIVER")
    parser.add_argument("--jobs", type=int, default=8, help="worker processes, at most 8")
    args = parser.parse_args()
    if args.seed is None:
        args.seed = random.SystemRandom().randrange(10 ** 6)
    jobs = max(1, min(args.jobs, 8))
    for path in filter(None, (args.driver, args.against)):
        if not os.access(path, os.X_OK) or os.path.isdir(path):
            parser.error(f"{path} isn't a program")

    chosen = [n for n in list(suites.FIXED) + list(suites.RANDOM)
              if not args.only or any(part in n for part in args.only)]
    if not chosen:
        parser.error("no suite has that name; there are " + ", ".join(list(suites.FIXED) + list(suites.RANDOM)))

    start = time.monotonic()
    tester = Tester(args)
    results = {name: Result() for name in chosen}
    gc.freeze()     # Python's garbage collector needn't look at the big tables again and again.
    with concurrent.futures.ProcessPoolExecutor(jobs, multiprocessing.get_context("fork")) as pool:
        tasks = [(name, part, jobs) for name in chosen if name in suites.FIXED for part in range(jobs)]
        for name, result in pool.map(run_task, tasks):
            results[name].add(result)

        # The random suites take turns until the time is over, but each runs at least once.
        random_names = [n for n in chosen if n in suites.RANDOM]
        rounds = ((name, i, None) for i in itertools.count() for name in random_names)
        deadline = time.monotonic() + args.seconds
        pending = set()
        started = 0
        while random_names:
            while len(pending) < jobs + 2 and (time.monotonic() < deadline or started < len(random_names)):
                pending.add(pool.submit(run_task, next(rounds)))
                started += 1
            if not pending:
                break
            done, pending = concurrent.futures.wait(pending, return_when=concurrent.futures.FIRST_COMPLETED)
            for future in done:
                name, result = future.result()
                results[name].add(result)

        failing = [name for name in chosen if results[name].unexpected]
        smallest = dict(zip(failing, pool.map(shrink, [results[name].failures[0] for name in failing])))

    names = [args.driver, args.against]
    total = Result()
    for name in chosen:
        print(show_suite(name, results[name], args))
        if name in smallest:
            print(show_failure(smallest[name], names))
        total.add(results[name])

    print("\nKnown differences of", args.driver)
    for d in tester.profiles[0].differences:
        everywhere = total.differences[d.name]
        line = f"  {d.kind:6} {d.name:23} {everywhere:8} cases"
        in_properties = results["properties"].differences[d.name] if "properties" in results else 0
        if in_properties:
            line += f", {in_properties} of them code points in the suite properties"
        print(line + ("" if everywhere else " (not seen)") + "\n         " + d.reason)
    for profile in dict.fromkeys(tester.profiles[:len(tester.drivers)]):
        missing = show_missing(profile, total.skipped)
        if missing:
            print(missing)
    skipped = f", {sum(total.skipped.values())} skipped" if total.skipped else ""
    print(f"\n{total.cases} cases, {total.unexpected} unexpected{skipped}. Seed {args.seed}, "
          f"{time.monotonic() - start:.0f} s.")
    if not total.cases:
        print("Nothing was tested.")
    return 1 if total.unexpected or not total.cases else 0


if __name__ == "__main__":
    sys.exit(main())
