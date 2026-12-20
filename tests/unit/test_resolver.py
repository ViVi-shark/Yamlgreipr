"""Schema boundaries, explicit tag validation, and document-local diagnostics."""

import unittest
from typing import Any

from yamlgreipr import YAMLDecodeError
from yamlgreipr._decoder.composer import compose
from yamlgreipr._model import tags
from yamlgreipr._model.nodes import MappingNode, ScalarNode, SequenceNode
from yamlgreipr._model.tags import Tag
from yamlgreipr._schema import Schema

SCHEMAS: tuple[Schema, ...] = ("core", "json", "failsafe")


class ResolverTests(unittest.TestCase):
    def check_tags(self, schema: Schema, expected: Tag, *sources: str) -> None:
        for source in sources:
            with self.subTest(source=source, schema=schema):
                (doc,) = compose(source, schema=schema)
                self.assertEqual(doc.root.tag, expected)

    def check_error(self, source: str, code: str, schema: Schema = "core") -> None:
        with self.subTest(source=source, schema=schema):
            with self.assertRaises(YAMLDecodeError) as exc:
                list(compose(source, schema=schema))
            self.assertEqual(exc.exception.code, code)
            self.assertIsNone(exc.exception.related_pos)

    def test_core_literals(self) -> None:
        self.check_tags("core", tags.NULL, "---", "~", "null", "Null", "NULL")
        self.check_tags(
            "core", tags.BOOL, "true", "True", "TRUE", "false", "False", "FALSE"
        )
        self.check_tags("core", tags.INT, "0", "-0", "+012", "-012", "0o17", "0xFa")
        self.check_tags("core", tags.FLOAT, ".5", "-.0", "0.", "+1.e3", "12E-3", "00.1")
        self.check_tags(
            "core", tags.FLOAT, ".inf", "-.Inf", "+.INF", ".nan", ".NaN", ".NAN"
        )

    def test_core_fallback_is_a_string(self) -> None:
        self.check_tags(
            "core",
            tags.STR,
            "nUll",
            "tRue",
            "Off",
            "yes",
            "2026-01-01",
            "12:34",
            "0b101",
            "0o8",
            "+0o1",
            "-0xA",
            "0Xff",
            "1_000",
            "１２",
            "1e",
            "1.2a",
            ".",
            ".InF",
            "+.nan",
            "-.NaN",
            "1e２",
            "<<",
        )

    def test_json_matches_whole_plain_scalars_in_order(self) -> None:
        self.check_tags("json", tags.NULL, "null")
        self.check_tags("json", tags.BOOL, "true", "false")
        self.check_tags("json", tags.INT, "0", "-0", "19", "-29")
        self.check_tags("json", tags.FLOAT, "0.", "-0.0", "12e03", "-2E+05", "1.e1")
        for source in (
            "---",
            "Null",
            "TRUE",
            "~",
            "plain",
            "+1",
            "012",
            "-00.1",
            "0o7",
            "0xA",
            ".5",
            ".inf",
            ".nan",
            "0e",
            "１",
            "{key: 1}",
            '{"x": }',
        ):
            self.check_error(source, "unresolved_tag", "json")
        self.check_tags("json", tags.MAP, '{"key": 1, true: null}')

    def test_failsafe_keeps_plain_and_empty_scalars_as_strings(self) -> None:
        self.check_tags(
            "failsafe", tags.STR, "---", "null", "~", "true", "012", "0x1", ".NaN"
        )

    def test_styles_and_non_specific_tags_override_inference(self) -> None:
        for schema in SCHEMAS:
            self.check_tags(
                schema,
                tags.STR,
                '"null"',
                "''",
                "'true'",
                "|-\n  12\n",
                ">\n  false\n",
                "! 012",
                "!",
            )
            self.check_tags(schema, tags.SEQ, "[]", "! [true]", "!!seq []")
            self.check_tags(schema, tags.MAP, "{}", "! {}", "!!map {}")

    def test_explicit_tags_use_core_forms_in_each_schema(self) -> None:
        for schema in SCHEMAS:
            self.check_tags(
                schema, tags.INT, "!!int '0xB'", "!!int 012", "!!int |-\n  +12\n"
            )
            self.check_tags(schema, tags.FLOAT, "!!float 1", '!!float ".NaN"')
            self.check_tags(schema, tags.BOOL, "!!bool 'TRUE'")
            self.check_tags(schema, tags.NULL, "!!null", "!!null '~'")
            self.check_tags(
                schema, tags.STR, "!!str 1", "!<tag:yaml.org,2002:str> null"
            )
            for node in (
                "!!int abc",
                "!!float 0xB",
                "!!null ' '",
                "!!bool yes",
                "!!int |\n  1\n",
                "!!seq {}",
                "!!map []",
                "!!str []",
                "!!int {}",
                "!!map scalar",
            ):
                self.check_error(node, "invalid_tag", schema)
            for node in (
                "!private test",
                "!!timestamp 2000-01-01",
                "!foo []",
                "!!set {}",
            ):
                self.check_error(node, "unknown_tag", schema)

    def test_expansion_and_aliases_keep_type_and_spelling(self) -> None:
        (doc,) = compose(
            "%TAG !y! tag:yaml.org,2002:\n--- [&a !y!int '012', *a]\n", schema="json"
        )
        assert isinstance(doc.root, SequenceNode)
        item, reference = doc.root.value
        self.assertIs(item, reference)
        assert isinstance(item, ScalarNode)
        self.assertEqual((item.tag, item.value), (tags.INT, "012"))

    def test_tag_errors_point_to_the_tag_even_after_an_anchor(self) -> None:
        for token, code in (("!!int", "invalid_tag"), ("!secret", "unknown_tag")):
            text = "あ: 1\r\nx: &a " + token + " bad"
            with self.assertRaises(YAMLDecodeError) as exc:
                list(compose(text.encode()))
            error = exc.exception
            self.assertEqual(error.code, code)
            self.assertEqual((error.lineno, error.colno), (2, 7))
            self.assertEqual(error.pos, text.index("!"))
            self.assertEqual(error.bytepos, text.encode().index(b"!"))
            self.assertNotIn(token, str(error))

    def test_later_document_failure_is_lazy(self) -> None:
        docs = compose('--- {"key": 1}\n--- {key: 1}', schema="json")
        self.assertIsInstance(next(docs).root, MappingNode)
        with self.assertRaises(YAMLDecodeError) as exc:
            next(docs)
        self.assertEqual(exc.exception.code, "unresolved_tag")
        self.assertEqual((exc.exception.lineno, exc.exception.colno), (2, 6))

    def test_schema_is_validated_before_iteration(self) -> None:
        bad: Any = "Core"
        with self.assertRaises(ValueError):
            compose("", schema=bad)
        bad = []
        with self.assertRaises(TypeError):
            compose("", schema=bad)
