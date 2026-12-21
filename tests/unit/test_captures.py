"""Original spellings and parser context captured by the optional recorder."""

import unittest
from dataclasses import FrozenInstanceError
from typing import Any
from unittest.mock import patch

from yamlgreipr import loads
from yamlgreipr._decoder.captures import Capture, Detail, Recorder
from yamlgreipr._decoder.parser import parse
from yamlgreipr._decoder.reader import Reader
from yamlgreipr._decoder.scanner import Scanner
from yamlgreipr._decoder.syntax import ScalarStyle
from yamlgreipr._decoder.tokens import TokenKind
from yamlgreipr._highlight import HighlightSpan


class HighlightSpanTests(unittest.TestCase):
    def test_immutable_half_open_range(self) -> None:
        span = HighlightSpan(1, 3, ("outer", "inner"))
        self.assertEqual("x猫🐈y"[span.start : span.end], "猫🐈")
        self.assertEqual(span.tags, ("outer", "inner"))
        frozen: Any = span
        with self.assertRaises(FrozenInstanceError):
            frozen.start = 0

    def test_invalid_offsets_and_tags(self) -> None:
        make: Any = HighlightSpan
        args: tuple[object, ...]
        for args in ((False, 1, ("a",)), (0, 1.0, ("a",)), (0, 1, ["a"]), (0, 1, (1,))):
            with self.subTest(args=args), self.assertRaises(TypeError):
                make(*args)
        for args in (
            (-1, 1, ("a",)),
            (1, 1, ("a",)),
            (2, 1, ("a",)),
            (0, 1, ()),
            (0, 1, ("",)),
            (0, 1, ("a", "a")),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                make(*args)


def capture(source: str | bytes) -> list[Capture]:
    recorder = Recorder()
    list(parse(source, recorder=recorder))
    return recorder.captures


class CaptureTests(unittest.TestCase):
    def test_document_and_properties_use_original_code_points(self) -> None:
        source = '\ufeff%YAML 1.2 # A\r\n---\r\n- &a !!str "猫🐈\\n" # B\r\n- *a\r\n...'
        expected = [
            Capture(TokenKind.DIRECTIVE, 1, 10),
            Capture(Detail.COMMENT, 11, 14),
            Capture(TokenKind.DOCUMENT_START, 16, 19),
            Capture(TokenKind.BLOCK_ENTRY, 21, 22),
            Capture(TokenKind.ANCHOR, 23, 25),
            Capture(TokenKind.TAG, 26, 31),
            Capture(Detail.QUOTE, 32, 33),
            Capture(Detail.ESCAPE, 35, 37),
            Capture(ScalarStyle.DOUBLE_QUOTED, 33, 37),
            Capture(Detail.QUOTE, 37, 38),
            Capture(Detail.COMMENT, 39, 42),
            Capture(TokenKind.BLOCK_ENTRY, 44, 45),
            Capture(TokenKind.ALIAS, 46, 48),
            Capture(TokenKind.DOCUMENT_END, 50, 53),
        ]
        self.assertEqual(capture(source), expected)
        self.assertEqual(capture(source.encode()), expected)
        self.assertEqual(capture(source.encode("utf-16-le")), expected)

    def test_mapping_context_and_flow_punctuation(self) -> None:
        source = '? [x, {k: v}] # note\n: [foo: bar, {a, : b}]\n"q": a:b#c\n'
        parts = capture(source)
        self.assertEqual(
            [source[c.start : c.end] for c in parts if c.kind is Detail.MAPPING_KEY],
            ["k", "[x, {k: v}]", "foo", "a", '"q"'],
        )
        self.assertEqual(
            "".join(
                source[c.start : c.end] for c in parts if isinstance(c.kind, TokenKind)
            ),
            "?[,{:}]:[:,{,:}]:",
        )
        self.assertEqual(
            [source[c.start : c.end] for c in parts if c.kind is Detail.COMMENT],
            ["# note"],
        )
        self.assertEqual(source[parts[-1].start : parts[-1].end], "a:b#c")

    def test_scalar_lines_before_folding_and_chomping(self) -> None:
        source = (
            "a: |-2 # header\r\n  hi\r\n  # text\r\n"
            "b: >+\r  i\r    j\r"
            "c: multi  \r\n   line\nd: 'it''s # ok'\n"
            'e: "one\\\r\n  two\\uD83D\\uDC08"'
        )
        parts = capture(source)

        def spellings(kind: Detail | ScalarStyle) -> list[str]:
            return [source[c.start : c.end] for c in parts if c.kind is kind]

        self.assertEqual(spellings(Detail.BLOCK_HEADER), ["|-2", ">+"])
        self.assertEqual(spellings(Detail.COMMENT), ["# header"])
        self.assertEqual(spellings(ScalarStyle.LITERAL), ["hi", "# text"])
        self.assertEqual(spellings(ScalarStyle.FOLDED), ["i", "  j"])
        self.assertEqual(
            spellings(ScalarStyle.PLAIN), ["a", "b", "c", "multi", "line", "d", "e"]
        )
        self.assertEqual(spellings(ScalarStyle.SINGLE_QUOTED), ["it''s # ok"])
        self.assertEqual(
            spellings(ScalarStyle.DOUBLE_QUOTED), ["one\\", r"two\uD83D\uDC08"]
        )
        self.assertEqual(spellings(Detail.ESCAPE), ["''", "\\", r"\uD83D\uDC08"])

    def test_empty_nodes_lookahead_and_stream_lifetime(self) -> None:
        recorder = Recorder()
        scanner = Scanner(Reader("x: 1"), recorder=recorder)
        self.assertTrue(scanner.implicit_key(flow=False))
        self.assertEqual(recorder.captures, [])
        events = parse("---\n--- ''", recorder=recorder)
        self.assertEqual(recorder.captures, [])
        list(events)
        self.assertEqual(
            [c.kind for c in recorder.captures],
            [
                TokenKind.DOCUMENT_START,
                TokenKind.DOCUMENT_START,
                Detail.QUOTE,
                Detail.QUOTE,
            ],
        )
        self.assertEqual(capture("\ufeff\r\n"), [])
        self.assertEqual(
            [c.kind for c in capture("? # empty key\n: x")],
            [TokenKind.KEY, Detail.COMMENT, TokenKind.VALUE, ScalarStyle.PLAIN],
        )

    def test_decode_does_not_allocate_captures(self) -> None:
        with patch("yamlgreipr._decoder.captures.Capture") as record:
            self.assertEqual(loads('key: ["a\\nb", 2] # end'), {"key": ["a\nb", 2]})
            record.assert_not_called()
