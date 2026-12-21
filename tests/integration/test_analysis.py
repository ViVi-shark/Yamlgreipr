"""Public single-pass analysis, highlight JSON and editor offset conversions."""

import json
import unittest
from dataclasses import FrozenInstanceError
from typing import Any
from unittest.mock import patch

from yamlgreipr import (
    Analysis,
    HighlightSpan,
    YAMLDecodeError,
    analyze,
    convert_offsets,
    highlight,
    highlight_json,
    loads,
)
from yamlgreipr._decoder.parser import Parser
from yamlgreipr._decoder.resolver import Resolver


class AnalysisTests(unittest.TestCase):
    def test_single_parse_and_shared_resolution(self) -> None:
        source = 'a: &ref [!!float 1, "猫🐈", true]\nb: *ref'
        with (
            patch.object(
                Parser, "__iter__", autospec=True, side_effect=Parser.__iter__
            ) as parse,
            patch.object(
                Resolver, "__call__", autospec=True, side_effect=Resolver.__call__
            ) as resolve,
        ):
            result = analyze(source)
        parse.assert_called_once()
        # Root, two keys, sequence and three scalars. The alias reuses its target.
        self.assertEqual(resolve.call_count, 7)
        self.assertEqual(result, Analysis(loads(source), highlight(source)))
        assert isinstance(result.document, dict)
        self.assertIs(result.document["a"], result.document["b"])
        self.assertIsInstance(result.document["a"][0], float)
        frozen: Any = result
        with self.assertRaises(FrozenInstanceError):
            frozen.document = None

    def test_recursive_value_and_empty_document(self) -> None:
        result = analyze("&r [*r]")
        assert isinstance(result.document, list)
        self.assertIs(result.document[0], result.document)
        self.assertEqual(result.highlights, highlight("&r [*r]"))
        self.assertEqual(analyze("---"), Analysis(None, highlight("---")))

    def test_window_limits_only_highlights(self) -> None:
        source = "a: true\nb: 012"
        for start, end in [(4, 6), (4, 4), (0, 0), (0, None), (10, 14)]:
            with self.subTest(start=start, end=end):
                result = analyze(source, schema="failsafe", start=start, end=end)
                self.assertEqual(result.document, {"a": "true", "b": "012"})
                self.assertEqual(
                    result.highlights,
                    highlight(source, schema="failsafe", start=start, end=end),
                )
        self.assertEqual(analyze("[true, 12]", schema="json").document, [True, 12])

    def test_load_errors_even_outside_window(self) -> None:
        for source in (
            "",
            "# nothing",
            "--- a\n--- [",
            "a: 1\na: 2",
            "*missing",
            "!local 1",
            "!!int bad",
            "{[1]: true}",
            "{1: 1, true: 2}",
        ):
            with self.subTest(source=source):
                with self.assertRaises(YAMLDecodeError) as expected:
                    loads(source)
                for end in (None, 0):
                    with self.assertRaises(YAMLDecodeError) as actual:
                        analyze(source, end=end)
                    self.assertEqual(actual.exception.args, expected.exception.args)
        for func in (analyze, highlight_json):
            with self.assertRaises(YAMLDecodeError) as raised:
                func("[[]]", max_depth=1)
            self.assertEqual(raised.exception.code, "depth_limit")
            with self.assertRaises(ValueError):
                func("x", start=2)
            call: Any = func
            with self.assertRaises(TypeError):
                call(b"x")


class HighlightJsonTests(unittest.TestCase):
    def test_compact_and_indented_wire_format(self) -> None:
        text = highlight_json("a: true")
        self.assertEqual(
            text,
            '{"version":1,"spec":"core","offset_unit":"codepoint","spans":['
            '{"start":0,"end":1,"tags":["mapping.key","string.plain"]},'
            '{"start":1,"end":2,"tags":["punctuation.mapping"]},'
            '{"start":3,"end":7,"tags":["boolean"]}]}',
        )
        for indent in (0, 2):
            self.assertEqual(
                highlight_json("a: true", indent=indent),
                json.dumps(json.loads(text), indent=indent),
            )

    def test_stream_clipping_and_unresolved_value(self) -> None:
        source = "--- 猫🐈\r\n--- true"
        text = highlight_json(source, schema="failsafe", start=13, end=15)
        self.assertEqual(
            json.loads(text),
            {
                "version": 1,
                "spec": "failsafe",
                "offset_unit": "codepoint",
                "spans": [{"start": 13, "end": 15, "tags": ["string.plain"]}],
            },
        )
        self.assertEqual(json.loads(highlight_json("", schema="json"))["spans"], [])
        self.assertEqual(
            json.loads(highlight_json("*missing"))["spans"][0]["tags"], ["alias"]
        )
        self.assertEqual(
            json.loads(highlight_json("[!bad 1, 2]"))["spans"][2]["tags"],
            ["string.plain"],
        )

    def test_indent_checks(self) -> None:
        call: Any = highlight_json
        for indent in (False, 1.5, "  "):
            with self.subTest(indent=indent), self.assertRaises(TypeError):
                call("x", indent=indent)
        with self.assertRaises(ValueError):
            highlight_json("x", indent=-1)


class OffsetTests(unittest.TestCase):
    def test_encoding_of_gaps_and_one_shot_spans(self) -> None:
        source = "\ufeff猫🐈: x\r\n🌊: e\u0301"
        spans = highlight(source, start=2)
        for converted, codec, width in (
            (convert_offsets(source, iter(spans), unit="utf-8"), "utf-8", 1),
            (convert_offsets(source, iter(spans), unit="utf-16"), "utf-16-le", 2),
        ):
            expected = tuple(
                HighlightSpan(
                    len(source[: s.start].encode(codec)) // width,
                    len(source[: s.end].encode(codec)) // width,
                    s.tags,
                )
                for s in spans
            )
            self.assertEqual(converted, expected)
        self.assertEqual(convert_offsets("", [], unit="utf-8"), ())

    def test_invalid_spans_and_units(self) -> None:
        first = HighlightSpan(0, 2, ("a",))
        last = HighlightSpan(2, 3, ("b",))
        for spans in ((last, first), (first, first), (HighlightSpan(0, 4, ("x",)),)):
            with self.subTest(spans=spans), self.assertRaises(ValueError):
                convert_offsets("abc", spans, unit="utf-16")
        call: Any = convert_offsets
        with self.assertRaises(TypeError):
            call(b"abc", [], unit="utf-8")
        with self.assertRaises(TypeError):
            call("abc", [1], unit="utf-8")
        with self.assertRaises(ValueError):
            call("abc", [], unit="utf-32")
