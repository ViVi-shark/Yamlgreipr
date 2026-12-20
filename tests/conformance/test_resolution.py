"""Core resolution expectations for the pinned, syntactically valid streams."""

import unittest
import warnings

from yamlgreipr import YAMLDecodeError
from yamlgreipr._decoder.composer import compose

from .fixtures import load_cases

# These inputs deliberately use local, application-specific or optional tags.
_UNKNOWN_TAGS = {
    "2XXW",
    "565N",
    "5TYM",
    "6CK3",
    "6WLZ",
    "7FWL",
    "9WXW",
    "C4HZ",
    "CC74",
    "CUP7",
    "J7PZ",
    "M5C3",
    "P76L",
    "UGM3",
    "Z67P",
    "Z9M4",
}
# Positions of the first and repeated key, including alias occurrences.
_DUPLICATES = {"2JQS": (0, 4), "X38W": (2, 20)}


class ResolutionConformanceTests(unittest.TestCase):
    def test_core_resolution_of_valid_streams(self) -> None:
        for case in load_cases():
            if case.error:
                continue
            with self.subTest(case=case.id), warnings.catch_warnings(record=True):
                warnings.simplefilter("always", UserWarning)
                docs = compose(case.source)
                if case.id in _UNKNOWN_TAGS:
                    with self.assertRaises(YAMLDecodeError) as exc:
                        list(docs)
                    self.assertEqual(exc.exception.code, "unknown_tag")
                    self.assertEqual(case.source[exc.exception.pos], "!")
                elif case.id in _DUPLICATES:
                    with self.assertRaises(YAMLDecodeError) as exc:
                        list(docs)
                    err = exc.exception
                    self.assertEqual(err.code, "duplicate_key")
                    self.assertEqual((err.related_pos, err.pos), _DUPLICATES[case.id])
                else:
                    count = sum(
                        line.startswith("+DOC") for line in case.events.splitlines()
                    )
                    self.assertEqual(len(list(docs)), count)
