"""Editor-facing YAML highlights, independent of Python value construction."""

import unittest
from typing import Any

from yamlgreipr import HighlightSpan, YAMLDecodeError, highlight


def fragments(source: str) -> list[tuple[str, tuple[str, ...]]]:
    return [(source[s.start : s.end], s.tags) for s in highlight(source)]


class HighlightTests(unittest.TestCase):
    def test_absolute_positions_and_comments(self) -> None:
        source = "\ufeff名前: 猫🐈 # メモ\r\nport: 8080"
        self.assertEqual(
            highlight(source),
            (
                HighlightSpan(1, 3, ("mapping.key", "string.plain")),
                HighlightSpan(3, 4, ("punctuation.mapping",)),
                HighlightSpan(5, 7, ("string.plain",)),
                HighlightSpan(8, 12, ("comment",)),
                HighlightSpan(14, 18, ("mapping.key", "string.plain")),
                HighlightSpan(18, 19, ("punctuation.mapping",)),
                HighlightSpan(20, 24, ("number.integer",)),
            ),
        )
        self.assertEqual(
            highlight(source, start=6, end=9),
            (HighlightSpan(6, 7, ("string.plain",)), HighlightSpan(8, 9, ("comment",))),
        )
        self.assertEqual(highlight(source, start=12, end=14), ())
        self.assertEqual(
            highlight(source, start=22), (HighlightSpan(22, 24, ("number.integer",)),)
        )

    def test_schemas_and_string_forms(self) -> None:
        source = """[true, TRUE, 0xA, 1, 1e3, ~, null, yes, 'true', "1"]"""

        def scalar_tags(spans: tuple[HighlightSpan, ...]) -> list[str]:
            return [
                s.tags[-1] for s in spans if not s.tags[-1].startswith("punctuation.")
            ]

        plain = "string.plain"
        quoted = ["string.single", "string.double"]
        self.assertEqual(
            scalar_tags(highlight(source)),
            [
                "boolean",
                "boolean",
                "number.integer",
                "number.integer",
                "number.float",
                "null",
                "null",
                plain,
                *quoted,
            ],
        )
        self.assertEqual(
            scalar_tags(highlight(source, schema="json")),
            [
                "boolean",
                plain,
                plain,
                "number.integer",
                "number.float",
                plain,
                "null",
                plain,
                *quoted,
            ],
        )
        self.assertEqual(
            scalar_tags(highlight(source, schema="failsafe")), [plain] * 8 + quoted
        )

    def test_quoted_key_and_adjacent_escapes(self) -> None:
        source = r'"a\n\u3042": ' + "'it''s'"
        self.assertEqual(
            fragments(source),
            [
                ('"', ("mapping.key", "punctuation.string")),
                ("a", ("mapping.key", "string.double")),
                (r"\n\u3042", ("mapping.key", "string.double", "escape")),
                ('"', ("mapping.key", "punctuation.string")),
                (":", ("punctuation.mapping",)),
                ("'", ("punctuation.string",)),
                ("it", ("string.single",)),
                ("''", ("string.single", "escape")),
                ("s", ("string.single",)),
                ("'", ("punctuation.string",)),
            ],
        )
        self.assertEqual(
            highlight(source, start=6, end=8),
            (HighlightSpan(6, 8, ("mapping.key", "string.double", "escape")),),
        )
        self.assertEqual(fragments("[[]]"), [("[[]]", ("punctuation.bracket",))])

    def test_nested_keys_apply_only_to_syntax(self) -> None:
        source = "? [a, {b: 2}, # note\n   c]\n: [d: e]"
        parts = fragments(source)
        self.assertIn(("b", ("mapping.key", "string.plain")), parts)
        self.assertIn(("2", ("mapping.key", "number.integer")), parts)
        self.assertIn(("# note", ("comment",)), parts)
        self.assertIn(("d", ("mapping.key", "string.plain")), parts)
        self.assertIn(("e", ("string.plain",)), parts)
        pos = source.index("2")
        self.assertEqual(
            highlight(source, start=pos, end=pos + 1),
            (HighlightSpan(pos, pos + 1, ("mapping.key", "number.integer")),),
        )

    def test_block_headers_and_original_body_lines(self) -> None:
        source = "- |2- # header\r\n  # text\r\n  猫🐈\r- >+\n  a\n  b"
        self.assertEqual(
            fragments(source),
            [
                ("-", ("punctuation.sequence",)),
                ("|2-", ("punctuation.block",)),
                ("# header", ("comment",)),
                ("# text", ("string.literal",)),
                ("猫🐈", ("string.literal",)),
                ("-", ("punctuation.sequence",)),
                (">+", ("punctuation.block",)),
                ("a", ("string.folded",)),
                ("b", ("string.folded",)),
            ],
        )

    def test_stream_and_explicit_tag_scope(self) -> None:
        source = (
            "%TAG !y! tag:yaml.org,2002:\n--- &a !y!bool true\n...\n"
            '--- [!!str true, ! false, !!float 1, !!int "42"]'
        )
        parts = fragments(source)
        self.assertIn(("%TAG !y! tag:yaml.org,2002:", ("directive",)), parts)
        self.assertEqual(parts.count(("---", ("punctuation.document",))), 2)
        self.assertIn(("...", ("punctuation.document",)), parts)
        self.assertIn(("&a", ("anchor",)), parts)
        self.assertIn(("!y!bool", ("tag",)), parts)
        self.assertIn(("true", ("boolean",)), parts)
        self.assertIn(("true", ("string.plain",)), parts)
        self.assertIn(("false", ("string.plain",)), parts)
        self.assertIn(("1", ("number.float",)), parts)
        self.assertIn(("42", ("string.double", "number.integer")), parts)
        pos = source.index("true")
        self.assertEqual(
            highlight(source, schema="failsafe", start=pos, end=pos + 4),
            (HighlightSpan(pos, pos + 4, ("boolean",)),),
        )

    def test_no_graph_or_value_validation(self) -> None:
        parts = fragments("a: *missing\na: [!custom 42, !!int bad, &self [*self]]")
        self.assertEqual(parts.count(("a", ("mapping.key", "string.plain"))), 2)
        self.assertIn(("*missing", ("alias",)), parts)
        self.assertIn(("*self", ("alias",)), parts)
        self.assertIn(("42", ("string.plain",)), parts)
        self.assertIn(("bad", ("string.plain",)), parts)

    def test_empty_input_and_argument_checks(self) -> None:
        self.assertEqual(highlight(""), ())
        self.assertEqual(highlight(" \r\n"), ())
        self.assertEqual(highlight("[", start=1, end=1), ())
        call: Any = highlight
        with self.assertRaises(TypeError):
            call(b"x")
        for kw in (
            {"start": True},
            {"end": 1.0},
            {"max_depth": False},
            {"schema": None},
        ):
            with self.subTest(kw=kw), self.assertRaises(TypeError):
                call("x", **kw)
        for settings in (
            {"start": -1},
            {"end": 2},
            {"start": 1, "end": 0},
            {"schema": "bad"},
            {"max_depth": -1},
        ):
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                call("x", **settings)

    def test_depth_and_syntax_errors_outside_window(self) -> None:
        with self.assertRaises(YAMLDecodeError) as raised:
            highlight("a: [[1]]", max_depth=2, end=1)
        self.assertEqual(raised.exception.code, "depth_limit")
        with self.assertRaises(YAMLDecodeError) as raised:
            highlight("a: [", end=1)
        self.assertEqual(raised.exception.code, "syntax")
        nested = "[" * 1100 + "]" * 1100
        self.assertEqual(
            highlight(nested, max_depth=None),
            (HighlightSpan(0, len(nested), ("punctuation.bracket",)),),
        )
