"""Run all pinned grammar cases against the real parser on every Python version."""

import unittest
import warnings

from yamlgreipr._decoder.parser import parse

from .fixtures import load_cases
from .runner import Status, check_events


class ParserConformanceTests(unittest.TestCase):
    def test_all_event_expectations(self) -> None:
        for case in load_cases():
            with self.subTest(case=case.id), warnings.catch_warnings(record=True):
                # Version and unknown directive warnings have separate unit tests.
                warnings.simplefilter("always", UserWarning)
                result = check_events(case, parse)
                self.assertEqual(result.status, Status.PASS, result.detail)
