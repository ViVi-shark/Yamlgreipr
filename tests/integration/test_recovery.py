"""Partial source highlighting while a YAML buffer is being edited."""

import json
import unittest

from yamlgreipr import (
    HighlightSpan,
    YAMLDecodeError,
    analyze,
    highlight,
    highlight_json,
    loads,
)


def fragments(source: str) -> list[tuple[str, tuple[str, ...]]]:
    return [(source[s.start : s.end], s.tags) for s in highlight(source)]


class RecoveryTests(unittest.TestCase):
    def test_incomplete_flow_keeps_prior_tokens_and_next_sibling(self) -> None:
        source = "\ufeffconfig:\r\n  ports: [80, 443,\r\n  enabled: true\r\nid: 2"
        self.assertEqual(
            fragments(source),
            [
                ("config", ("mapping.key", "string.plain")),
                (":", ("punctuation.mapping",)),
                ("ports", ("mapping.key", "string.plain")),
                (":", ("punctuation.mapping",)),
                ("[", ("punctuation.bracket",)),
                ("80", ("number.integer",)),
                (",", ("punctuation.separator",)),
                ("443", ("number.integer",)),
                (",", ("punctuation.separator",)),
                ("enabled", ("mapping.key", "string.plain")),
                (":", ("punctuation.mapping",)),
                ("true", ("boolean",)),
                ("id", ("mapping.key", "string.plain")),
                (":", ("punctuation.mapping",)),
                ("2", ("number.integer",)),
            ],
        )
        self.assertEqual(
            fragments("x: {a: 1,")[-2:],
            [("1", ("number.integer",)), (",", ("punctuation.separator",))],
        )
        self.assertEqual(
            highlight("a: [", end=1),
            (HighlightSpan(0, 1, ("mapping.key", "string.plain")),),
        )

    def test_unfinished_quotes_preserve_body_and_escapes(self) -> None:
        self.assertEqual(
            fragments('title: "猫🐈\\ntext')[-3:],
            [
                ("猫🐈", ("string.double",)),
                (r"\n", ("string.double", "escape")),
                ("text", ("string.double",)),
            ],
        )
        self.assertEqual(
            fragments("x: 'it''s")[-3:],
            [
                ("it", ("string.single",)),
                ("''", ("string.single", "escape")),
                ("s", ("string.single",)),
            ],
        )
        for end in ("", "\\", r"\u12", r"\q"):
            source = 'x: "text\\n' + end + "\r\n42"
            with self.subTest(end=end):
                self.assertIn(("text", ("string.double",)), fragments(source))
                # The line-continuation backslash merges with the preceding escape.
                spelling = r"\n" + (end if end == "\\" else "")
                self.assertIn(
                    (spelling, ("string.double", "escape")), fragments(source)
                )
                self.assertEqual(fragments(source)[-1], ("42", ("number.integer",)))

    def test_multiple_errors_and_directive_reset(self) -> None:
        source = (
            "%TAG !t! tag:yaml.org,2002:\n---\na: [1,\n# note\nb: &\r"
            "c: 'unfinished\rnext: !t!int 99\n---\nlast: !!int 42"
        )
        parts = fragments(source)
        self.assertIn(("# note", ("comment",)), parts)
        self.assertIn(("unfinished", ("string.single",)), parts)
        self.assertIn(("next", ("mapping.key", "string.plain")), parts)
        self.assertNotIn(("99", ("number.integer",)), parts)
        self.assertEqual(parts[-1], ("42", ("number.integer",)))
        self.assertEqual(parts.count(("---", ("punctuation.document",))), 2)

    def test_failed_continuation_reclassifies_key_at_original_offset(self) -> None:
        source = "missing colon\r\n猫🐈: true"
        start = source.index("猫")
        self.assertEqual(
            highlight(source, start=start),
            (
                HighlightSpan(start, start + 2, ("mapping.key", "string.plain")),
                HighlightSpan(start + 2, start + 3, ("punctuation.mapping",)),
                HighlightSpan(start + 4, len(source), ("boolean",)),
            ),
        )
        self.assertEqual(
            highlight(source, start=start + 1, end=start + 2),
            (HighlightSpan(start + 1, start + 2, ("mapping.key", "string.plain")),),
        )

    def test_valid_multiline_content_is_not_reparsed_as_yaml(self) -> None:
        source = 'a: "first\n  b: true"\nc: |\n  x: [\n  # literal\n'
        self.assertEqual(highlight(source), analyze(source).highlights)
        self.assertIn(("b: true", ("string.double",)), fragments(source))
        self.assertIn(("x: [", ("string.literal",)), fragments(source))
        self.assertIn(("# literal", ("string.literal",)), fragments(source))

    def test_json_and_strict_decoding(self) -> None:
        source = "bad: [\nkey: true"
        start = source.index("true")
        payload = json.loads(highlight_json(source, schema="failsafe", start=start))
        self.assertEqual(
            payload["spans"],
            [{"start": start, "end": len(source), "tags": ["string.plain"]}],
        )
        for func in (analyze, loads):
            with self.assertRaises(YAMLDecodeError) as raised:
                func(source)
            self.assertEqual(raised.exception.code, "syntax")

    def test_every_prefix_of_an_editor_buffer(self) -> None:
        source = (
            '\ufefftitle: "猫🐈\\n\\u3042"\r\n'
            "items: [true, {id: 12}, 'it''s']\r\n"
            "text: |-\r\n  # literal\r\n---\r\nend: null"
        )
        for length in range(len(source) + 1):
            with self.subTest(length=length):
                current = source[:length]
                spans = highlight(current)
                start = max(0, length - 7)
                self.assertEqual(
                    highlight(current, start=start),
                    tuple(
                        HighlightSpan(max(span.start, start), span.end, span.tags)
                        for span in spans
                        if span.end > start
                    ),
                )
                previous = 0
                for span in spans:
                    self.assertTrue(previous <= span.start < span.end <= length)
                    self.assertNotRegex(current[span.start : span.end], r"[\r\n]")
                    previous = span.end

    def test_resource_and_character_checks_still_apply(self) -> None:
        for func in (highlight, highlight_json):
            for source, code in (
                ("bad: [\nx: [[[]]]", "depth_limit"),
                ("bad: [\nx: \x00", "invalid_character"),
            ):
                with (
                    self.subTest(func=func, code=code),
                    self.assertRaises(YAMLDecodeError) as raised,
                ):
                    func(source, max_depth=2, end=1)
                self.assertEqual(raised.exception.code, code)
