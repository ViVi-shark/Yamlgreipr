"""Grammar and event contracts independent of schema resolution."""

import unittest
import warnings
from typing import Any

from yamlgreipr import YAMLDecodeError
from yamlgreipr._decoder import events as ev
from yamlgreipr._decoder.parser import parse
from yamlgreipr._decoder.syntax import CollectionStyle, ScalarStyle
from yamlgreipr._model.tags import Tag


def scalars(source: str) -> list[ev.Scalar]:
    return [event for event in parse(source) if isinstance(event, ev.Scalar)]


class ParserTests(unittest.TestCase):
    def assert_invalid(self, *sources: str) -> None:
        for source in sources:
            with self.subTest(source=source), self.assertRaises(YAMLDecodeError) as exc:
                list(parse(source))
            self.assertEqual(exc.exception.code, "syntax")

    def test_zero_documents_and_empty_document(self) -> None:
        for text in ("", "# note\n", "...\n...\n"):
            self.assertEqual(
                [type(e) for e in parse(text)], [ev.StreamStart, ev.StreamEnd]
            )
        items = scalars("---\n...\n--- ''\n")
        self.assertEqual(
            [v.style for v in items], [ScalarStyle.PLAIN, ScalarStyle.SINGLE_QUOTED]
        )
        self.assertEqual(items[0].span.start, items[0].span.end)

    def test_document_boundaries_and_bom(self) -> None:
        source = "\ufeffone\r\n...\r\n\ufeff--- two\n---word\n"
        events = list(parse(source.encode("utf-16")))
        self.assertEqual(
            [e.value for e in events if isinstance(e, ev.Scalar)],
            ["one", "two ---word"],
        )
        self.assertEqual(
            [e.explicit for e in events if isinstance(e, ev.DocumentStart)],
            [False, True],
        )
        self.assertEqual(
            [e.explicit for e in events if isinstance(e, ev.DocumentEnd)], [True, False]
        )
        self.assertEqual(events[-1].span.end.bytepos, len(source.encode("utf-16")))

    def test_stream_yields_the_first_document_before_later_failure(self) -> None:
        events = parse("--- ok\n--- [")
        self.assertEqual(
            [type(next(events)) for _ in range(4)],
            [ev.StreamStart, ev.DocumentStart, ev.Scalar, ev.DocumentEnd],
        )
        with self.assertRaises(YAMLDecodeError):
            list(events)

    def test_no_resolution_or_alias_lookup(self) -> None:
        events = list(parse("a: &a [*a, *missing, true]\na: 012\n"))
        self.assertEqual(
            [e.name for e in events if isinstance(e, ev.Alias)], ["a", "missing"]
        )
        self.assertEqual(
            [e.value for e in events if isinstance(e, ev.Scalar)],
            ["a", "true", "a", "012"],
        )
        self.assertEqual(
            [e.anchor for e in events if isinstance(e, ev.SequenceStart)], ["a"]
        )

    def test_block_collections_and_omitted_children(self) -> None:
        source = "a:\n- k: v\n  next:\n-\nb: c\n"
        self.assertEqual(
            [type(e) for e in parse(source)][2:-2],
            [
                ev.MappingStart,
                ev.Scalar,
                ev.SequenceStart,
                ev.MappingStart,
                ev.Scalar,
                ev.Scalar,
                ev.Scalar,
                ev.Scalar,
                ev.MappingEnd,
                ev.Scalar,
                ev.SequenceEnd,
                ev.Scalar,
                ev.Scalar,
                ev.MappingEnd,
            ],
        )
        self.assertEqual(
            [e.value for e in scalars(source)],
            ["a", "k", "v", "next", "", "", "b", "c"],
        )

    def test_flow_pairs_and_complex_keys(self) -> None:
        source = '[a: b, {"a":true, x: :x}, [x, y]:z, ? : v, ]'
        events = list(parse(source))
        maps = [e for e in events if isinstance(e, ev.MappingStart)]
        self.assertEqual(len(maps), 4)
        self.assertTrue(all(e.style == CollectionStyle.FLOW for e in maps))
        self.assertEqual(
            [e.value for e in scalars(source)],
            ["a", "b", "a", "true", "x", ":x", "x", "y", "z", "", "v"],
        )
        self.assertEqual(
            [e.value for e in scalars("? [a,\n  b]\n: - v\n")], ["a", "b", "v"]
        )

    def test_implicit_key_limits_count_unicode_code_points(self) -> None:
        for prefix, suffix in (("", ": v"), ("[", ": v]")):
            data = prefix + "日" * 1024 + suffix
            self.assertEqual(len(scalars(data)[0].value), 1024)
            self.assert_invalid(prefix + "日" * 1025 + suffix)
        self.assert_invalid("a: 1\n" + "k" * 1025 + ": 2", "a\n b: c", "[x\n : y]")
        self.assertEqual(len(scalars("? " + "a" * 1025 + "\n: x")[0].value), 1025)

    def test_indentation_and_delimiter_errors(self) -> None:
        self.assert_invalid(
            "k: - v",
            "a: b: c",
            "x:\n\tkey: val",
            "- a\n - b: 1",
            "'foo'junk",
            "[a,,b]",
            "[x}",
            "{k: v",
            "x: [\ny]",
            "> # header\n text\n--- - x",
            '"a\n---\nb"',
            "@foo",
            "[?]",
        )
        self.assert_invalid("a: x\nwrong", "--- foo: x", "... trailing", "{}#bad")

    def test_error_position_in_bytes(self) -> None:
        with self.assertRaises(YAMLDecodeError) as caught:
            list(parse("日: yes\r\nbad: [1,,]".encode()))
        error = caught.exception
        self.assertEqual((error.lineno, error.colno), (2, 9))
        self.assertEqual((error.pos, error.bytepos), (16, 18))

    def test_node_properties_and_handles(self) -> None:
        source = (
            "%TAG !e! tag:example.com,2026:\n--- !e!n%21 &x v\n...\n--- !!str abc\n"
        )
        docs = [e for e in parse(source) if isinstance(e, ev.DocumentStart)]
        self.assertEqual(docs[0].tag_handles, (("!e!", "tag:example.com,2026:"),))
        self.assertEqual(docs[1].tag_handles, ())
        first, second = scalars(source)
        self.assertEqual(first.tag, Tag("tag:example.com,2026:n%21"))
        self.assertEqual(first.anchor, "x")
        self.assertEqual(second.tag, Tag("tag:yaml.org,2002:str"))
        self.assertEqual(scalars("! a")[0].tag, Tag("!"))
        self.assertEqual(scalars("!<!local> a")[0].tag, Tag("!local"))

    def test_invalid_properties_and_directives(self) -> None:
        self.assert_invalid(
            "!<!> foo",
            "!<$:?> bar",
            "!<abc",
            "!<not-a-uri> foo",
            "!name%4Z a",
            "!e!foo a",
            "!! a",
            "!a !b x",
            "&a &b v",
            "&a *a",
            "&",
            "*",
            "[!tag[x]]",
            "%TAG !e! !foo\n--- !e!a x\n--- !e!a y",
            "%TAG !e! !a\n%TAG !e! !b\n--- a",
            "%TAG bad !\n---",
            "%TAG !p! !p\n--- !p! value",
            "%YAML 1.0\n---",
            "%YAML 2.0\n---",
            "%YAML 1.2.2\n---",
            "%YAML 1.2\n%YAML 1.2\n---",
            "%YAML 1.2\n",
            "%\n---",
        )

    def test_directive_warnings(self) -> None:
        for source in (
            "%YAML 1.3\n--- x",
            "%OTHER foo\n--- x",
            "%YAML 1.1\n--- a\x85b",
        ):
            with self.subTest(source=source), self.assertWarns(UserWarning):
                list(parse(source))
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            list(parse('%YAML 1.1\n--- "\\N"\n--- a\x85b'))

    def test_invalid_sibling_indentation_and_boundaries(self) -> None:
        self.assert_invalid(
            " - first\n\t- second",
            " a: 1\n\tb: 2",
            " ? k\n\t: v",
            "%TAG !p! invalid\n--- !p!tag value",
            "a\n\ufeff%YAML 1.2\n--- b",
        )

    def test_depth_limit(self) -> None:
        list(parse("scalar", max_depth=0))
        list(parse("[{}]", max_depth=2))
        for text, limit in [("[]", 0), ("[{}]", 1), ("a:\n- b", 1), ("[a: b]", 1)]:
            with (
                self.subTest(source=text),
                self.assertRaises(YAMLDecodeError) as caught,
            ):
                list(parse(text, max_depth=limit))
            self.assertEqual(caught.exception.code, "depth_limit")
        with self.assertRaises(ValueError):
            parse("a", max_depth=-1)
        bad: Any = True
        with self.assertRaises(TypeError):
            parse("a", max_depth=bad)

    def test_explicit_stack_beyond_python_recursion_limit(self) -> None:
        depth = 1100
        for source in ("[" * depth + "x" + "]" * depth, "- " * depth + "x"):
            self.assertEqual(
                sum(
                    isinstance(e, ev.SequenceStart)
                    for e in parse(source, max_depth=None)
                ),
                depth,
            )
