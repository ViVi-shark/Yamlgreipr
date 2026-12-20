"""Targeted YAML 1.2.2 boundaries beyond the pinned fixture inventory."""

import json
import unittest

import yamlgreipr as yaml
from yamlgreipr._decoder.parser import parse


class GrammarBoundaryTests(unittest.TestCase):
    def assert_syntax_error(self, source: str) -> None:
        with self.assertRaises(yaml.YAMLDecodeError) as caught:
            list(parse(source))
        self.assertEqual(caught.exception.code, "syntax")

    def test_flow_values_require_separation_after_yaml_keys(self) -> None:
        # [145-147, 152] The restriction also applies to the empty key.
        for source in (
            "{key:[1]}",
            "[key:{}]",
            "{? key:[]}",
            "{:[1]}",
            "[:{}]",
            "{&a key: 1, *a :value}",
            "{!!str key:{}}",
            "{! :[]}",
        ):
            with self.subTest(source=source):
                self.assert_syntax_error(source)

    def test_adjacent_values_and_omitted_nodes(self) -> None:
        # [148-149, 153, 160] Properties do not change the style of the key.
        for source in (
            '{"key":[1]}',
            "{'key':[1]}",
            '{!!str "key":[1]}',
            "{key: [1]}",
            "{key:\n [1]}",
            "{key:\t[1]}",
        ):
            with self.subTest(source=source):
                self.assertEqual(yaml.loads(source), {"key": [1]})
        self.assertEqual(
            yaml.loads('[&a "k":v, x:, : 1]'), [{"k": "v"}, {"x": None}, {None: 1}]
        )
        self.assertEqual(
            yaml.loads("{a:1, url: https://example.org}"),
            {"a:1": None, "url": "https://example.org"},
        )
        list(parse("{[a]:1, {b: c}:d}"))

    def test_key_limit_counts_properties_quotes_and_spaces(self) -> None:
        # [154-155, 193] Width is in code points, independent of input encoding.
        for prefix, suffix in (("", ": v"), ("[", ": v]")):
            for start, end in (("&a ", ""), ('!!str "', '" '), ("'", "'")):
                key = start + "😀" * (1024 - len(start) - len(end)) + end
                with self.subTest(prefix=prefix, start=start):
                    list(parse((prefix + key + suffix).encode("utf-16")))
                    self.assert_syntax_error(prefix + key + " " + suffix)
        # The lookahead limit is specific to implicit pairs and block keys.
        self.assertEqual(yaml.loads('{"' + "x" * 1025 + '":0}'), {"x" * 1025: 0})

    def test_unicode_escape_boundaries_and_truncation(self) -> None:
        # [1-2, 59-62] Include values outside the BMP and surrogate boundaries.
        for point in (0, 9, 31, 127, 0xD7FF, 0xE000, 0xFEFF, 0xFFFF, 0x10000, 0x10FFFF):
            self.assertEqual(yaml.loads(f'"\\U{point:08X}"'), chr(point))
        for escape in ("x00", "u0041", "U0001F600"):
            for length in range(1, len(escape)):
                self.assert_syntax_error('"\\' + escape[:length] + '"')
        for escape in ("uDFFF", "uD800\\uDBFF", "U0000D800", "U00110000"):
            self.assert_syntax_error('"\\' + escape + '"')

    def test_line_breaks_and_block_headers(self) -> None:
        # [24-30, 162-182] Both orders, all widths and chomping modes.
        for newline in ("\n", "\r", "\r\n"):
            for width in range(1, 10):
                for style in ("|", ">"):
                    for mode, tail in (("-", ""), ("", "\n"), ("+", "\n\n")):
                        for head in {mode + str(width), str(width) + mode}:
                            source = newline.join(
                                ("k: " + style + head, " " * width + "x", "", "")
                            )
                            with self.subTest(source=source):
                                self.assertEqual(yaml.loads(source), {"k": "x" + tail})
        for head in ("|0", ">11", "|++", ">-+", "|1-2", "|#bad"):
            self.assert_syntax_error(head + "\n  x\n")

    def test_block_collection_indentation_and_compact_entries(self) -> None:
        # [183-201] A sequence can be indentless as a mapping value.
        source = "a:\n- - x\n  - y\n- b:\n  - z\n? c\n: - d\n"
        self.assertEqual(
            yaml.loads(source), {"a": [["x", "y"], {"b": ["z"]}], "c": ["d"]}
        )
        for source in ("a: - x", "-\t- x", "a:\n\t- b", "- a\n b: c", "a: b: c"):
            self.assert_syntax_error(source)

    def test_markers_and_prefixes(self) -> None:
        # [202-211] A marker needs a boundary after its third character.
        text = "\ufeff---word\n...\n\ufeff--- ...word\n...\n---\n"
        for codec in ("utf-8", "utf-16-le", "utf-32-be"):
            self.assertEqual(
                list(yaml.loads_all(text.encode(codec))), ["---word", "...word", None]
            )
        self.assert_syntax_error("- x\n\ufeff\n- y")
        self.assert_syntax_error("a\n---\n%YAML 1.2\n--- b")

    def test_json_interoperability(self) -> None:
        values = {
            "quoted": ["a:b", "true", "😀", "\0\t\r\n", "\\", '"', "\ufeff"],
            "nested": {"": [None, True, False, 0, -42, 1.0, -0.0, 1e-12]},
        }
        for ascii_only in (True, False):
            for indent in (None, 2):
                source = json.dumps(
                    values,
                    ensure_ascii=ascii_only,
                    indent=indent,
                    separators=(",", ":"),
                )
                for schema in ("core", "json"):
                    with self.subTest(
                        schema=schema, indent=indent, ascii_only=ascii_only
                    ):
                        self.assertEqual(yaml.loads(source, schema=schema), values)
