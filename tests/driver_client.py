"""Runs a driver on a list of requests."""

import struct
import subprocess


class Crash:
    """The driver died, hung or sent nonsense instead of an answer.

    `located` tells if it was this very request that did it.
    """

    def __init__(self, reason, located=True):
        self.reason = reason
        self.located = located

    def __eq__(self, other):
        return False


HANGS = 15      # After so many hangs, a worker process stops asking the driver.


def pack(op, options, data):
    return struct.pack("<BII", op, options, len(data)) + data


class Driver:
    def __init__(self, path, timeout=30):
        self.path = path
        self.timeout = timeout
        # Finding the request to blame takes many runs.  Each worker process has this many for all batches.
        self.budget = 200
        self.hangs = 0

    def attempt(self, requests, timeout):
        """All answers, or the reason why there aren't any."""
        try:
            process = subprocess.run([self.path], input=b"".join(pack(*r) for r in requests), capture_output=True,
                                     timeout=timeout)
        except subprocess.TimeoutExpired:
            self.hangs += 1
            return None, f"no answer within {timeout} s"
        out, i, answers = process.stdout, 0, []
        while i + 8 <= len(out):
            status, length = struct.unpack_from("<iI", out, i)
            i += 8 + length
            if i > len(out):
                break
            answers.append((status, out[i - length:i]))
        if process.returncode == 0 and i == len(out) and len(answers) == len(requests):
            return answers, None
        message = process.stderr.decode(errors="replace").strip().splitlines()
        summary = next((m for m in message if "ERROR" in m or "runtime error" in m), message[0] if message else "")
        return None, f"exit status {process.returncode}, {len(answers)} of {len(requests)} answers. {summary}"[:400]

    def run(self, requests):
        """One answer for each request, as (status, bytes) or a Crash."""
        if self.hangs >= HANGS:
            return [Crash("not asked, since the driver hung too often", False)] * len(requests)
        answers, reason = self.attempt(requests, 10 if self.hangs else self.timeout)
        if answers is not None:
            return answers

        # A batch usually takes much less than a second, so a hang can be found with shorter limits.
        limit = 15 if sum(len(r[2]) for r in requests) > 1000000 else 3

        def search(part, reason):
            if len(part) == 1:
                return [Crash(reason)]
            result = []
            for half in (part[:len(part) // 2], part[len(part) // 2:]):
                if self.budget <= 0 or self.hangs >= HANGS:
                    result += [Crash("not known, since the driver failed too often", False)] * len(half)
                    continue
                self.budget -= 1
                answers, why = self.attempt(half, limit)
                result += answers if answers is not None else search(half, why)
            return result

        result = search(requests, reason)
        if not any(isinstance(a, Crash) for a in result):
            result[-1] = Crash("only together with the requests before it: " + reason)
        return result
