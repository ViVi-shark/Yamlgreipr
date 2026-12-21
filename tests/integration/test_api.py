"""Exercise public decoding, input ownership, and error timing."""

import io
import unittest
from collections.abc import Iterator
from inspect import Parameter, signature
from typing import Any
from unittest.mock import Mock

import yamlgreipr as yaml


class DecoderTests(unittest.TestCase):
    def test_public_exports_and_keyword_arguments(self) -> None:
        self.assertEqual(
            set(yaml.__all__),
            {
                "load",
                "loads",
                "load_all",
                "loads_all",
                "highlight",
                "HighlightSpan",
                "HighlightSession",
                "analyze",
                "Analysis",
                "highlight_json",
                "convert_offsets",
                "YAMLDecoder",
                "YAMLDecodeError",
                "YAMLError",
            },
        )
        self.assertTrue(issubclass(yaml.YAMLDecodeError, yaml.YAMLError))
        self.assertTrue(issubclass(yaml.YAMLDecodeError, ValueError))
        for func in (yaml.loads, yaml.loads_all, yaml.load, yaml.load_all):
            call: Any = func
            with self.assertRaises(TypeError):
                call("x", "json")
            with self.assertRaises(TypeError):
                call("x", parse_int=int)

    def test_public_signatures(self) -> None:
        settings = [
            Parameter("schema", Parameter.KEYWORD_ONLY, default="core"),
            Parameter("max_depth", Parameter.KEYWORD_ONLY, default=256),
        ]
        fp = Parameter("fp", Parameter.POSITIONAL_OR_KEYWORD)
        source = Parameter("s", Parameter.POSITIONAL_OR_KEYWORD)
        decoder = yaml.YAMLDecoder()
        for func, expected, result in (
            (yaml.load, [fp, *settings], object),
            (yaml.load_all, [fp, *settings], Iterator[object]),
            (yaml.loads, [source, *settings], object),
            (yaml.loads_all, [source, *settings], Iterator[object]),
            (yaml.YAMLDecoder, settings, None),
            (decoder.decode, [source], object),
            (decoder.decode_all, [source], Iterator[object]),
        ):
            with self.subTest(func=func):
                sig = signature(func)
                actual = [
                    p.replace(annotation=Parameter.empty)
                    for p in sig.parameters.values()
                ]
                self.assertEqual(actual, expected)
                self.assertEqual(sig.return_annotation, result)

    def test_memory_and_stream_inputs_agree(self) -> None:
        text = 'items: [日本語, 012, true, null, "false"]\r\n'
        expected = {"items": ["日本語", 12, True, None, "false"]}
        self.assertEqual(yaml.loads(text), expected)
        self.assertEqual(yaml.load(io.StringIO(text)), expected)
        self.assertEqual(list(yaml.load_all(io.StringIO(text))), [expected])
        for codec in (
            "utf-8",
            "utf-8-sig",
            "utf-16",
            "utf-16-le",
            "utf-16-be",
            "utf-32",
            "utf-32-le",
            "utf-32-be",
        ):
            with self.subTest(codec=codec):
                data = text.encode(codec)
                self.assertEqual(yaml.loads(data), expected)
                self.assertEqual(yaml.loads(bytearray(data)), expected)
                self.assertEqual(list(yaml.loads_all(data)), [expected])
                self.assertEqual(yaml.load(io.BytesIO(data)), expected)
                self.assertEqual(list(yaml.load_all(io.BytesIO(data))), [expected])

    def test_empty_stream_and_empty_document_are_distinct(self) -> None:
        for text in ("", "  # comment\n", "...\n"):
            with self.subTest(text=text):
                self.assertEqual(list(yaml.loads_all(text)), [])
                with self.assertRaises(yaml.YAMLDecodeError) as exc:
                    yaml.loads(text.encode())
                self.assertEqual(exc.exception.code, "document_count")
                self.assertEqual(exc.exception.pos, len(text))
                self.assertEqual(exc.exception.bytepos, len(text.encode()))
        self.assertIsNone(yaml.loads("---\n..."))
        self.assertEqual(yaml.loads("---", schema="failsafe"), "")
        self.assertEqual(
            list(yaml.loads_all("---\n--- ''\n--- null")), [None, "", None]
        )

    def test_single_document_rejects_second_start_before_its_content(self) -> None:
        for tail in ("--- 2", "--- [", "--- *missing", "--- !foo x", "---"):
            with self.subTest(tail=tail):
                prefix = "あ\r\n...\r\n"
                with self.assertRaises(yaml.YAMLDecodeError) as exc:
                    yaml.load(io.BytesIO((prefix + tail).encode()))
                err = exc.exception
                self.assertEqual(err.code, "document_count")
                self.assertEqual(
                    (err.pos, err.bytepos), (len(prefix), len(prefix.encode()))
                )
                self.assertEqual((err.lineno, err.colno), (3, 1))

    def test_later_document_failure_leaves_previous_result_untouched(self) -> None:
        for tail, code in (
            ("[", "syntax"),
            ("*a", "undefined_alias"),
            ("!!int bad", "invalid_tag"),
            ("{x: 1, x: 2}", "duplicate_key"),
            ("{true: a, 1: b}", "key_collision"),
            ("{[x]: y}", "unsupported_key"),
            ("1e999", "numeric_limit"),
        ):
            with self.subTest(code=code):
                docs = yaml.loads_all("--- &a [*a]\n--- " + tail)
                first = next(docs)
                with self.assertRaises(yaml.YAMLDecodeError) as exc:
                    next(docs)
                self.assertEqual(exc.exception.code, code)
                self.assertEqual(exc.exception.lineno, 2)
                assert isinstance(first, list)
                self.assertIs(first[0], first)
                with self.assertRaises(StopIteration):
                    next(docs)

    def test_decoder_reuse_and_interleaving(self) -> None:
        decoder = yaml.YAMLDecoder(schema="failsafe", max_depth=1)
        left = decoder.decode_all("--- [&a 1, *a]\n--- 2")
        right = decoder.decode_all("--- [&a true, *a]\n--- *a")
        self.assertEqual(next(left), ["1", "1"])
        self.assertEqual(next(right), ["true", "true"])
        with self.assertRaises(yaml.YAMLDecodeError):
            next(right)
        self.assertEqual(next(left), "2")
        with self.assertRaises(yaml.YAMLDecodeError):
            decoder.decode("[[]]")
        self.assertEqual(decoder.decode("null"), "null")
        self.assertEqual(decoder.decode("!!int 0xB"), 11)

    def test_schema_applies_to_keys_and_all_documents(self) -> None:
        self.assertEqual(yaml.loads('{"x": 0.}', schema="json"), {"x": 0.0})
        with self.assertRaises(yaml.YAMLDecodeError) as exc:
            yaml.loads("{x: 0}", schema="json")
        self.assertEqual(exc.exception.code, "unresolved_tag")
        source = "--- true\n--- 012"
        self.assertEqual(list(yaml.loads_all(source)), [True, 12])
        self.assertEqual(
            list(yaml.load_all(io.StringIO(source), schema="failsafe")), ["true", "012"]
        )
        self.assertEqual(yaml.load(io.StringIO("0o12"), schema="failsafe"), "0o12")

    def test_depth_boundaries(self) -> None:
        self.assertEqual(yaml.loads("1", max_depth=0), 1)
        self.assertEqual(yaml.loads("[{}]", max_depth=2), [{}])
        self.assertEqual(yaml.loads("[{}]", max_depth=None), [{}])
        with self.assertRaises(yaml.YAMLDecodeError) as exc:
            next(yaml.load_all(io.StringIO("[{}]"), max_depth=1))
        self.assertEqual((exc.exception.code, exc.exception.pos), ("depth_limit", 1))
        with self.assertRaises(yaml.YAMLDecodeError):
            yaml.loads("[" * 257 + "]" * 257)

    def test_argument_checks_do_not_wait_for_iteration(self) -> None:
        invalid: Any
        for invalid in (None, 1, io.StringIO("x"), memoryview(b"x")):
            with self.assertRaises(TypeError):
                yaml.loads_all(invalid)
            with self.assertRaises(TypeError):
                yaml.loads(invalid)
        for invalid in ("file.yaml", None, Mock(read=1)):
            with self.assertRaises(TypeError):
                yaml.load_all(invalid)
            with self.assertRaises(TypeError):
                yaml.load(invalid)
        stream = Mock()
        for invalid in (False, True, "2", 1.0):
            with self.assertRaises(TypeError):
                yaml.load_all(stream, max_depth=invalid)
        with self.assertRaises(ValueError):
            yaml.load(stream, max_depth=-1)
        invalid = "Core"
        with self.assertRaises(ValueError):
            yaml.loads_all("", schema=invalid)
        invalid = None
        with self.assertRaises(TypeError):
            yaml.load_all(stream, schema=invalid)
        stream.read.assert_not_called()

    def test_bytearray_snapshot_and_deferred_decoding(self) -> None:
        data = bytearray(b"--- 1\n--- 2")
        docs = yaml.loads_all(data)
        data[:] = b"other"
        self.assertEqual(list(docs), [1, 2])
        docs = yaml.loads_all(b"--- 1\n--- \xff")
        with self.assertRaises(yaml.YAMLDecodeError) as exc:
            next(docs)
        self.assertEqual(exc.exception.code, "invalid_encoding")
        self.assertIsInstance(exc.exception.__cause__, UnicodeDecodeError)

    def test_warnings_are_emitted_on_iteration(self) -> None:
        docs = yaml.loads_all("%YAML 1.3\n--- true")
        with self.assertWarns(UserWarning):
            self.assertIs(next(docs), True)


class StreamTests(unittest.TestCase):
    def test_read_once_from_current_position_without_closing(self) -> None:
        stream = io.StringIO("skip\n--- 1\n--- 2")
        docs = yaml.load_all(stream)
        self.assertEqual(stream.tell(), 0)
        stream.seek(5)
        self.assertEqual(next(docs), 1)
        self.assertEqual(stream.tell(), len(stream.getvalue()))
        self.assertEqual(next(docs), 2)
        self.assertFalse(stream.closed)
        binary = io.BytesIO(b"skip\ntrue")
        binary.seek(5)
        self.assertIs(yaml.load(binary), True)
        self.assertFalse(binary.closed)

    def test_read_is_the_only_required_stream_method(self) -> None:
        class Source:
            def read(self) -> bytearray:
                return bytearray(b"--- true")

        self.assertIs(yaml.load(fp=Source()), True)
        self.assertEqual(list(yaml.load_all(fp=Source())), [True])

    def test_duck_typed_reader_and_early_stop(self) -> None:
        stream = Mock()
        stream.read.return_value = bytearray(b"--- 1\n--- [")
        docs = yaml.load_all(stream)
        stream.read.assert_not_called()
        self.assertEqual(next(docs), 1)
        del docs
        stream.read.assert_called_once_with()
        stream.close.assert_not_called()

    def test_read_errors_propagate_unchanged(self) -> None:
        stream = Mock()
        error = OSError("read failed")
        stream.read.side_effect = error
        docs = yaml.load_all(stream)
        with self.assertRaises(OSError) as exc:
            next(docs)
        self.assertIs(exc.exception, error)
        with self.assertRaises(OSError) as exc:
            yaml.load(stream)
        self.assertIs(exc.exception, error)
        stream.close.assert_not_called()

    def test_invalid_read_result_fails_after_read(self) -> None:
        stream = Mock()
        stream.read.return_value = None
        docs = yaml.load_all(stream)
        with self.assertRaises(TypeError):
            next(docs)
        with self.assertRaises(TypeError):
            yaml.load(stream)
        stream.close.assert_not_called()
