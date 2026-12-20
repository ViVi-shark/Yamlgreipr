"""Graph construction independent of the public input adapters."""

import math
import sys
import unittest

from yamlgreipr import YAMLDecodeError
from yamlgreipr._decoder.composer import Composer, compose
from yamlgreipr._decoder.constructor import Constructor
from yamlgreipr._decoder.parser import parse


def construct(source: str) -> object:
    (doc,) = compose(source, max_depth=None)
    return Constructor(doc).construct()


class ConstructorTests(unittest.TestCase):
    def test_exact_types_and_base_selection(self) -> None:
        for source, expected in (
            ("~", None),
            ("NULL", None),
            ("false", False),
            ("TRUE", True),
            ("-012", -12),
            ("0o12", 10),
            ("0xB", 11),
            ("+123", 123),
            ("!!float 1", 1.0),
            ("0.", 0.0),
            ("-.5", -0.5),
            ("12E-2", 0.12),
            ("!!int '001'", 1),
            ("!!str true", "true"),
            ("!", ""),
            ("2026-01-01", "2026-01-01"),
            ("yes", "yes"),
            ("'012'", "012"),
        ):
            with self.subTest(source=source):
                result = construct(source)
                self.assertIs(type(result), type(expected))
                self.assertEqual(result, expected)

    def test_special_floats_underflow_and_negative_zero(self) -> None:
        items = construct("[.Inf, +.INF, -.inf, .NaN, -0.0, -1e-9999, !!float -0]")
        assert isinstance(items, list)
        self.assertEqual(items[:3], [math.inf, math.inf, -math.inf])
        self.assertTrue(math.isnan(items[3]))
        for zero in items[4:]:
            self.assertIs(type(zero), float)
            self.assertEqual(zero, 0.0)
            self.assertEqual(math.copysign(1.0, zero), -1.0)

    def test_finite_float_overflow_is_not_infinity(self) -> None:
        for source in ("x: -1e9999", "x: !!float 1e400", "x: 1e9999\nother: bad"):
            with self.subTest(source=source):
                with self.assertRaises(YAMLDecodeError) as exc:
                    construct(source)
                self.assertEqual(exc.exception.code, "numeric_limit")
                self.assertEqual(exc.exception.pos, 3)

    def test_integer_conversion_limit(self) -> None:
        limit = getattr(sys, "get_int_max_str_digits", lambda: 0)()
        if not limit:
            self.skipTest("No integer conversion limit on this interpreter")
        with self.assertRaises(YAMLDecodeError) as exc:
            construct("[" + "9" * (limit + 1) + "]")
        self.assertEqual(exc.exception.code, "numeric_limit")
        self.assertEqual(exc.exception.pos, 1)
        self.assertIsInstance(exc.exception.__cause__, ValueError)

    def test_unresolved_tags_are_an_internal_error(self) -> None:
        (doc,) = Composer(parse("!custom value"))
        with self.assertRaises(ValueError) as exc:
            Constructor(doc).construct()
        self.assertIs(type(exc.exception), ValueError)

    def test_identity_and_mutual_cycles(self) -> None:
        root = construct("&a {self: *a, child: &b [*a, *b], again: *b}")
        assert isinstance(root, dict)
        self.assertIs(root["self"], root)
        child = root["child"]
        self.assertIs(child[0], root)
        self.assertIs(child[1], child)
        self.assertIs(root["again"], child)

    def test_repeated_references_and_redefinition(self) -> None:
        items = construct("[&a {}, *a, &a {}, *a, &n 1.25, *n]")
        assert isinstance(items, list)
        self.assertIs(items[0], items[1])
        self.assertIsNot(items[0], items[2])
        self.assertIs(items[2], items[3])
        self.assertIs(items[4], items[5])

    def test_order_and_no_merge_extension(self) -> None:
        result = construct('base: &b {k: v}\n<<: *b\n"1": one\n1: int\nnull: missing')
        assert isinstance(result, dict)
        self.assertEqual(list(result), ["base", "<<", "1", 1, None])
        self.assertIs(result["<<"], result["base"])
        self.assertNotIn("k", result)

    def test_python_collisions_have_both_positions(self) -> None:
        for a, b in (
            ("true", "1"),
            ("-0.0", "false"),
            ("1", "1.0"),
            ("1.00000000000000001", "1.0"),
            ("1e-9999", "0.0"),
        ):
            with self.subTest(first=a, second=b):
                source = f"{a}: old\r\n{b}: new"
                with self.assertRaises(YAMLDecodeError) as exc:
                    construct(source)
                self.assertEqual(exc.exception.code, "key_collision")
                self.assertEqual(exc.exception.related_pos, 0)
                self.assertEqual(exc.exception.pos, source.index(b, source.index("\n")))
                self.assertEqual((exc.exception.lineno, exc.exception.colno), (2, 1))

    def test_unsupported_collection_keys_and_alias_locations(self) -> None:
        for source, pos in (
            ("{[a]: v}", 1),
            ("{{k: v}: x}", 1),
            ("a: &a []\n*a : v", 9),
        ):
            with self.subTest(source=source):
                with self.assertRaises(YAMLDecodeError) as exc:
                    construct(source)
                self.assertEqual(exc.exception.code, "unsupported_key")
                self.assertEqual(exc.exception.pos, pos)

    def test_deep_graph_does_not_recurse(self) -> None:
        root = construct("&a " + "[{k: " * 600 + "*a" + "}]" * 600)
        item = root
        for _ in range(600):
            assert isinstance(item, list)
            item = item[0]["k"]
        self.assertIs(item, root)

    def test_repeated_aliases_do_not_expand_the_graph(self) -> None:
        entries = ["&n0 []"] + [f"&n{i + 1} [*n{i}, *n{i}]" for i in range(50)]
        result = construct("[" + ", ".join(entries) + "]")
        assert isinstance(result, list)
        for i, node in enumerate(result[1:]):
            self.assertIs(node[0], result[i])
            self.assertIs(node[1], result[i])
