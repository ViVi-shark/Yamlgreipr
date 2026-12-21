"""Exercise deterministic malformed and large inputs in a time-limited child."""

import random
import subprocess
import sys
import unittest
import warnings
from pathlib import Path

import yamlgreipr as yaml


def probe(source: str | bytes) -> None:
    """Accept either a complete stream or a positioned public diagnostic."""
    try:
        for _ in yaml.loads_all(source, max_depth=32):
            pass
    except yaml.YAMLDecodeError as exc:
        if not 0 <= exc.pos <= len(source) or exc.lineno < 1 or exc.colno < 1:
            raise AssertionError((source, exc)) from exc
        if isinstance(source, bytes) and (
            exc.bytepos is None or not 0 <= exc.bytepos <= len(source)
        ):
            raise AssertionError((source, exc)) from exc


def exercise() -> None:
    rng = random.Random(9122)
    tokens = list(" :!?%a#\\:-|012+-\r\n\t\x00\"{}][],~✓*'&.<>\ufeff")
    tokens += [
        "--- ",
        "\n  ",
        "...\n",
        "a: ",
        " - ",
        "!!str ",
        " &a ",
        "*a ",
        ": ",
        "\n",
        " ",
    ]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        for _ in range(5000):
            probe("".join(rng.choices(tokens, k=rng.randint(1, 30))))
            probe(rng.randbytes(rng.randrange(32)))
        for source in (
            '%YAML 1.2\n--- {"日": [true, "\\u0041"]}',
            "a: &a [*a]\n--- |+\n  text\n",
        ):
            for encoding in ("utf-8", "utf-16", "utf-32"):
                data = source.encode(encoding)
                for i in range(len(data) + 1):
                    probe(data[:i])

    for malformed in ("[" * 10000, '"\\' + "u1234\\" * 5000, "[1, " * 10000):
        try:
            yaml.loads(malformed)
        except yaml.YAMLDecodeError as exc:
            if exc.code not in {"depth_limit", "syntax"}:
                raise
        else:
            raise AssertionError("Expected malformed input to fail")
    # Recovery must make progress even across consecutive failures, without
    # recursively invoking the parser or losing the final valid document.
    damaged = "bad: [1,\r\ninvalid: &\r\n" * 2500
    tail = "---\nok: true"
    recovered = yaml.highlight(damaged + tail, start=len(damaged))
    if not recovered or recovered[-1].tags != ("boolean",):
        raise AssertionError("Highlighting did not resume after malformed lines")

    entries = yaml.loads("[&a [*a]" + ", *a" * 5000 + "]")
    if not isinstance(entries, list) or len(entries) != 5001:
        raise AssertionError("Unexpected number of aliases")
    if entries[0][0] is not entries[0] or not all(v is entries[0] for v in entries):
        raise AssertionError("Recursive alias identity was lost")
    if yaml.loads("-\n" * 5000) != [None] * 5000:
        raise AssertionError("Empty sequence entries were lost")


class RobustnessTests(unittest.TestCase):
    def test_bounded_subprocess(self) -> None:
        result = subprocess.run(
            [sys.executable, "-I", str(Path(__file__).resolve())],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    exercise()
