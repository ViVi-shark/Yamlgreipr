"""Tag-aware equality and diagnostics on completed document graphs."""

import sys
import unittest

from yamlgreipr import YAMLDecodeError
from yamlgreipr._decoder.composer import compose
from yamlgreipr._model.nodes import MappingNode
from yamlgreipr._schema import Schema


class KeyTests(unittest.TestCase):
    def duplicate(self, source: str, schema: Schema = "core") -> YAMLDecodeError:
        with self.assertRaises(YAMLDecodeError) as exc:
            list(compose(source.encode(), schema=schema))
        self.assertEqual(exc.exception.code, "duplicate_key")
        self.assertIsNotNone(exc.exception.related_pos)
        return exc.exception

    def test_equivalent_scalars(self) -> None:
        for first, second in (
            ("null", "~"),
            ("NULL", "!!null ''"),
            ("true", "True"),
            ("0xB", "11"),
            ("0o13", "+011"),
            ("-0", "+000"),
            ("-12", "!!int '-012'"),
            ("1.", "!!float 1"),
            ("-0.0", "0e9"),
            ("1.2300e2", "123.0"),
            ("-.500", "-50e-2"),
            ("1e99999", "10e99998"),
            (".NaN", ".NAN"),
            (".inf", "+.Inf"),
            ("-.INF", "-.inf"),
            ("hello", "'hello'"),
            ('"\\u0061"', "a"),
            ("! true", '"true"'),
        ):
            with self.subTest(first=first, second=second):
                err = self.duplicate(f"{{{first}: x, {second}: y}}")
                self.assertEqual(err.related_pos, 1)
                self.assertEqual(err.pos, len(first) + 6)

    def test_distinct_keys_remain_distinct_before_python_construction(self) -> None:
        for source in (
            '{true: a, 1: b, 1.0: c, "1": d}',
            '{null: a, "": b, "null": c}',
            "{.inf: a, -.inf: b}",
            "{1.00000000000000001: a, 1.0: b}",
            "{1e-99999: a, 0.0: b}",
            "{-1.5: a, 1.5: b}",
            "{[1, 2]: a, [2, 1]: b}",
            "{{a: b}: 1, {b: a}: 2}",
            "{[1]: a, ['1']: b}",
            "{[]: a, {}: b}",
        ):
            with self.subTest(source=source):
                (doc,) = compose(source)
                assert isinstance(doc.root, MappingNode)
                self.assertGreaterEqual(len(doc.root.value), 2)

    def test_keys_use_the_selected_schema(self) -> None:
        list(compose("{0xB: a, 11: b}", schema="failsafe"))
        self.duplicate("{!!int 0xB: a, !!int 11: b}", "failsafe")
        self.duplicate("{1.2: 0, 12e-1: 1}", "json")
        self.duplicate("{true: a, 'true': b}", "failsafe")
        self.duplicate(": a\nnull: b\n")

    def test_complex_keys_use_sequence_order_and_unordered_mapping_pairs(self) -> None:
        self.duplicate("{[0xB, a]: x, [11, 'a']: y}")
        self.duplicate("{{x: [1, 2], y: ~}: a, {y: null, x: [1, 0o2]}: b}")
        self.duplicate("{[&a [x], *a]: first, [[x], [x]]: second}")
        self.duplicate("{&a [x]: 1, *a : 2}")

    def test_alias_error_positions_are_occurrences_not_definitions(self) -> None:
        source = "定義: &a key\r\n*a : 1\r\n*a : 2"
        err = self.duplicate(source)
        self.assertEqual(err.related_pos, source.index("*"))
        self.assertEqual(err.pos, source.rindex("*"))
        self.assertEqual(err.bytepos, source.encode().rindex(b"*"))
        self.assertEqual((err.lineno, err.colno), (3, 1))

    def test_each_mapping_and_document_has_its_own_keys(self) -> None:
        docs = compose("--- [{x: a}, {x: b}]\n--- {x: a}\n--- {y: {x: a, x: b}}\n")
        next(docs)
        next(docs)
        with self.assertRaises(YAMLDecodeError) as exc:
            next(docs)
        self.assertEqual(exc.exception.code, "duplicate_key")
        self.assertEqual(exc.exception.lineno, 3)

    def test_cycles_are_rejected_only_inside_keys(self) -> None:
        list(compose("&a {self: *a, nested: [*a]}"))
        for source, pos in (
            ("{&a [*a]: v}", 1),
            ("&m {*m : v}", 4),
            ("a: &a {b: *a}\n*a : v", 14),
        ):
            with self.subTest(source=source):
                with self.assertRaises(YAMLDecodeError) as exc:
                    list(compose(source))
                self.assertEqual(exc.exception.code, "unsupported_key")
                self.assertIsNone(exc.exception.related_pos)
                self.assertEqual(exc.exception.pos, pos)

    def test_deep_keys_use_an_explicit_stack(self) -> None:
        key = "[" * 1100 + "x" + "]" * 1100
        with self.assertRaises(YAMLDecodeError) as exc:
            list(compose(f"? {key}\n: a\n? {key}\n: b", max_depth=None))
        self.assertEqual(exc.exception.code, "duplicate_key")

    def test_shared_subgraphs_do_not_expand_exponentially(self) -> None:
        entries = ["n0: &a0 [x]"]
        entries.extend(f"n{i + 1}: &a{i + 1} [*a{i}, *a{i}]" for i in range(50))
        entries.extend(("*a50 : first", "[*a49, *a49]: second"))
        self.duplicate("\n".join(entries))

    def test_integer_conversion_limit_is_reported_with_a_position(self) -> None:
        limit = getattr(sys, "get_int_max_str_digits", lambda: 0)()
        if not limit:
            self.skipTest("No integer conversion limit on this interpreter")
        with self.assertRaises(YAMLDecodeError) as exc:
            list(compose("? " + "9" * (limit + 1) + "\n: v\n"))
        self.assertEqual(exc.exception.code, "numeric_limit")
        self.assertEqual(exc.exception.pos, 2)
        self.assertIsInstance(exc.exception.__cause__, ValueError)
