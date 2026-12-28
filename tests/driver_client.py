"""Runs a driver on a list of requests."""

import struct
import subprocess


class Crash:
    """The driver died, hung or sent nonsense instead of an answer."""

    def __init__(self, reason):
        self.reason = reason

    def __eq__(self, other):
        return False


def pack(op, options, data):
    return struct.pack("<BII", op, options, len(data)) + data


class Driver:
    def __init__(self, path, timeout=60):
        self.path = path
        self.timeout = timeout

    def attempt(self, requests, timeout):
        """All answers, or the reason why there aren't any."""
        try:
            process = subprocess.run([self.path], input=b"".join(pack(*r) for r in requests), capture_output=True,
                                     timeout=timeout)
        except subprocess.TimeoutExpired:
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
        answers, reason = self.attempt(requests, self.timeout)
        if answers is not None:
            return answers
        # Find the requests that are to blame.  The number of tries is limited.
        budget = [100]

        def search(part, reason):
            if len(part) == 1:
                return [Crash(reason)]
            result = []
            for half in (part[:len(part) // 2], part[len(part) // 2:]):
                if budget[0] <= 0:
                    result += [Crash("not known, since the driver failed too often")] * len(half)
                    continue
                budget[0] -= 1
                answers, why = self.attempt(half, 10)
                result += answers if answers is not None else search(half, why)
            return result

        result = search(requests, reason)
        if not any(isinstance(a, Crash) for a in result):
            result[-1] = Crash("only together with the requests before it: " + reason)
        return result
