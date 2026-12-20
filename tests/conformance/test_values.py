"""Exercise the public loader on every valid pinned stream."""

import unittest
import warnings
from collections import Counter

from yamlgreipr import YAMLDecodeError, loads_all

from .expectations import DUPLICATES, EOF_EXPECTATIONS, UNKNOWN_TAGS
from .fixtures import load_cases
from .runner import Status, check_values, same_value

# Explicit expectations for the 29 valid streams without an in.json file.
_UNHASHABLE = {
    "4FJ6",
    "6BFJ",
    "6PBE",
    "9MMW",
    "KK5P",
    "LX3P",
    "M2N8/00",
    "M2N8/01",
    "M5DY",
    "Q9WF",
    "RZP5",
    "SBG9",
    "V9D5",
    "XW4D",
}
_EXPECTED: dict[str, list[object]] = {
    "4ABK": [{"unquoted": "separate", "http://foo.com": None, "omitted value": None}],
    "6M2F": [{"a": "b", None: "a"}],
    "CFD4": [[[{None: "empty key"}], [{None: "another empty key"}]]],
    "DFF7": [{"explicit": "entry", "implicit": "entry", None: None}],
    "FH7J": [["", {None: "a", "b": ""}, {"": None}]],
    "FRK4": [{"foo": None, None: "bar"}],
    "NHX8": [{None: None}],
    "NKF9": [
        {"key": "value", None: "empty key"},
        {"key": "value", None: "empty key"},
        {None: None},
        {None: None},
    ],
    "PW8X": [
        [None, "a", {None: "a", "b": None}, {None: None}, {None: None}, {None: None}]
    ],
    "S3PD": [{"plain key": "in-line value", None: None, "quoted key": ["entry"]}],
    "SM9W/01": [{None: None}],
    "UKK6/00": [[{None: None}]],
    "UKK6/02": [""],
}


class ValueConformanceTests(unittest.TestCase):
    def test_json_comparisons_and_unsupported_tags(self) -> None:
        counts: Counter[Status] = Counter()
        for case in load_cases():
            if case.error or case.expected_json is None:
                continue
            with self.subTest(case=case.id), warnings.catch_warnings(record=True):
                warnings.simplefilter("always", UserWarning)
                result = check_values(case, loads_all)
                counts[result.status] += 1
                expected = Status.PASS
                if case.id in UNKNOWN_TAGS:
                    expected = Status.EXCLUDED
                elif case.id in EOF_EXPECTATIONS:
                    expected = Status.KNOWN_DIFFERENCE
                self.assertEqual(result.status, expected, result.detail)
        self.assertEqual(
            counts, {Status.PASS: 261, Status.KNOWN_DIFFERENCE: 2, Status.EXCLUDED: 16}
        )

    def test_streams_without_json(self) -> None:
        for case in load_cases():
            if case.error or case.expected_json is not None:
                continue
            with self.subTest(case=case.id):
                if case.id in _EXPECTED:
                    values = list(loads_all(case.source))
                    self.assertTrue(same_value(_EXPECTED[case.id], values), values)
                else:
                    self.assertIn(case.id, _UNHASHABLE | DUPLICATES.keys())
                    code = (
                        "duplicate_key" if case.id in DUPLICATES else "unsupported_key"
                    )
                    with self.assertRaises(YAMLDecodeError) as exc:
                        list(loads_all(case.source))
                    self.assertEqual(exc.exception.code, code)
