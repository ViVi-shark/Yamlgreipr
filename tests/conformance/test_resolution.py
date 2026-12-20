"""Core resolution expectations for the pinned, syntactically valid streams."""

import unittest
import warnings

from yamlgreipr import YAMLDecodeError
from yamlgreipr._decoder.composer import compose

from .expectations import DUPLICATES, UNKNOWN_TAGS
from .fixtures import load_cases


class ResolutionConformanceTests(unittest.TestCase):
    def test_core_resolution_of_valid_streams(self) -> None:
        for case in load_cases():
            if case.error:
                continue
            with self.subTest(case=case.id), warnings.catch_warnings(record=True):
                warnings.simplefilter("always", UserWarning)
                docs = compose(case.source)
                if case.id in UNKNOWN_TAGS:
                    with self.assertRaises(YAMLDecodeError) as exc:
                        list(docs)
                    self.assertEqual(exc.exception.code, "unknown_tag")
                    self.assertEqual(case.source[exc.exception.pos], "!")
                elif case.id in DUPLICATES:
                    with self.assertRaises(YAMLDecodeError) as exc:
                        list(docs)
                    err = exc.exception
                    self.assertEqual(err.code, "duplicate_key")
                    self.assertEqual((err.related_pos, err.pos), DUPLICATES[case.id])
                else:
                    count = sum(
                        line.startswith("+DOC") for line in case.events.splitlines()
                    )
                    self.assertEqual(len(list(docs)), count)
