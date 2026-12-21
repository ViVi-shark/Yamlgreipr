"""Verify range invariants and window equivalence on the pinned YAML corpus."""

import unittest
import warnings

from yamlgreipr import (
    HighlightSession,
    HighlightSpan,
    YAMLDecodeError,
    analyze,
    highlight,
    loads,
)

from .fixtures import load_cases
from .runner import same_value


class HighlightConformanceTests(unittest.TestCase):
    def test_streams_and_windows(self) -> None:
        for case in load_cases():
            with self.subTest(case=case.id), warnings.catch_warnings(record=True):
                source = case.source
                spans = highlight(source)
                previous = None
                for span in spans:
                    gap_start = previous.end if previous is not None else 0
                    if not case.error:
                        self.assertEqual(
                            source[gap_start : span.start].strip(" \t\r\n\ufeff"), ""
                        )
                    self.assertTrue(0 <= span.start < span.end <= len(source))
                    self.assertNotRegex(source[span.start : span.end], r"[\r\n]")
                    if previous is not None:
                        self.assertLessEqual(previous.end, span.start)
                        if previous.end == span.start:
                            self.assertNotEqual(previous.tags, span.tags)
                    previous = span
                tail = previous.end if previous is not None else 0
                if not case.error:
                    self.assertEqual(source[tail:].strip(" \t\r\n\ufeff"), "")
                start = len(source) // 3
                end = len(source) - start
                expected = tuple(
                    HighlightSpan(max(start, s.start), min(end, s.end), s.tags)
                    for s in spans
                    if s.start < end and s.end > start
                )
                self.assertEqual(highlight(source, start=start, end=end), expected)

    def test_edit_between_unchanged_documents(self) -> None:
        for case in load_cases():
            with self.subTest(case=case.id), warnings.catch_warnings(record=True):
                session = HighlightSession()
                for body in ("flag: true", case.source, "flag: false"):
                    source = "head: 0\n---\n" + body + "\n---\ntail: 1"
                    self.assertEqual(session.highlight(source), highlight(source))
                    self.assertEqual(
                        session.highlight(source, start=2, end=len(source) - 2),
                        highlight(source, start=2, end=len(source) - 2),
                    )

    def test_next_document_after_each_syntax_error(self) -> None:
        for case in load_cases():
            if not case.error:
                continue
            with self.subTest(case=case.id), warnings.catch_warnings(record=True):
                source = case.source + "\r\n---\r\nsentinel: true"
                pos = source.index("sentinel:", len(case.source))
                self.assertEqual(
                    highlight(source, start=pos),
                    (
                        HighlightSpan(pos, pos + 8, ("mapping.key", "string.plain")),
                        HighlightSpan(pos + 8, pos + 9, ("punctuation.mapping",)),
                        HighlightSpan(pos + 10, pos + 14, ("boolean",)),
                    ),
                )

    def test_analysis_matches_single_document_decoding(self) -> None:
        for case in load_cases():
            with self.subTest(case=case.id), warnings.catch_warnings(record=True):
                source = case.source
                try:
                    expected = loads(source)
                except YAMLDecodeError as error:
                    with self.assertRaises(YAMLDecodeError) as raised:
                        analyze(source)
                    self.assertEqual(raised.exception.args, error.args)
                else:
                    result = analyze(source)
                    self.assertTrue(same_value(expected, result.document))
                    self.assertEqual(result.highlights, highlight(source))
