"""Position invariants and public error diagnostics."""

import pickle
import unittest
from dataclasses import FrozenInstanceError

from yamlgreipr import YAMLDecodeError, YAMLError
from yamlgreipr._decoder.positions import Mark, Span


class PositionTests(unittest.TestCase):
    def test_empty_span(self) -> None:
        start = Mark(0, 1, 1)
        span = Span(start, start)
        self.assertEqual(span.start, span.end)
        self.assertEqual(span, Span(Mark(0, 1, 1), start))
        with self.assertRaises(FrozenInstanceError):
            start.pos = 1  # type: ignore[misc]

    def test_invalid_coordinates(self) -> None:
        for pos, line, col in [(-1, 1, 1), (0, 0, 1), (0, 1, 0)]:
            with (
                self.subTest(pos=pos, line=line, col=col),
                self.assertRaises(ValueError),
            ):
                Mark(pos, line, col)
        with self.assertRaises(ValueError):
            Mark(0, 1, 1, -1)

    def test_span_requires_ordered_compatible_marks(self) -> None:
        start = Mark(1, 1, 2, 3)
        for end in (Mark(2, 1, 3), Mark(0, 1, 1, 0), Mark(2, 1, 3, 2)):
            with self.subTest(end=end), self.assertRaises(ValueError):
                Span(start, end)
        self.assertEqual(Span(start, Mark(3, 2, 1, 5)).end.bytepos, 5)

    def test_diagnostic_preserves_both_positions(self) -> None:
        error = Mark(6, 2, 1, 6).error(
            "Duplicate key", "duplicate_key", related=Mark(0, 1, 1, 0)
        )
        self.assertIsInstance(error, YAMLError)
        self.assertIsInstance(error, ValueError)
        self.assertEqual(error.code, "duplicate_key")
        self.assertEqual(error.msg, "Duplicate key")
        self.assertEqual((error.pos, error.bytepos, error.related_pos), (6, 6, 0))
        self.assertEqual((error.lineno, error.colno), (2, 1))
        self.assertEqual(str(error), "Duplicate key: line 2 column 1 (char 6)")
        self.assertEqual(pickle.loads(pickle.dumps(error)).args, error.args)

    def test_text_diagnostic_has_no_byte_offset(self) -> None:
        error = Mark(1, 1, 2).error("Unexpected end", "syntax")
        self.assertIsInstance(error, YAMLDecodeError)
        self.assertIsNone(error.bytepos)
        self.assertIsNone(error.related_pos)
