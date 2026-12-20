"""Reader behavior at encoding, character and source-position boundaries."""

import io
import unittest
from typing import Any

from yamlgreipr import YAMLDecodeError
from yamlgreipr._decoder.positions import Mark, Span
from yamlgreipr._decoder.reader import Reader

ENCODINGS = ("utf-8", "utf-16-le", "utf-16-be", "utf-32-le", "utf-32-be")


def drain(reader: Reader) -> str:
    return "".join(iter(reader.read, ""))


class InputTests(unittest.TestCase):
    def test_empty_streams(self) -> None:
        for source in ("", b"", bytearray()):
            reader = Reader(source)
            self.assertTrue(reader.eof)
            self.assertEqual(reader.peek(), "")
            self.assertEqual(reader.read(), "")
            self.assertEqual(reader.mark, Mark(0, 1, 1, None if source == "" else 0))

    def test_bytearray_is_snapshotted(self) -> None:
        data = bytearray(b"key")
        reader = Reader(data)
        data[:] = b"other"
        self.assertEqual(drain(reader), "key")

    def test_text_and_binary_streams_start_at_current_position(self) -> None:
        for stream in (io.StringIO("skip日\r\n"), io.BytesIO("skip日\r\n".encode())):
            stream.seek(4)
            reader = Reader.from_stream(stream)
            self.assertEqual(drain(reader), "日\n")
            self.assertEqual(reader.mark.pos, 3)
            self.assertFalse(stream.closed)
            self.assertFalse(stream.read())

    def test_read_is_called_once_without_arguments(self) -> None:
        class Source:
            calls = 0

            def read(self) -> str:
                self.calls += 1
                return "hello"

        stream: Any = Source()
        self.assertEqual(drain(Reader.from_stream(stream)), "hello")
        self.assertEqual(stream.calls, 1)

    def test_bad_inputs_are_type_errors(self) -> None:
        bad: Any = 12
        with self.assertRaises(TypeError):
            Reader(bad)
        with self.assertRaises(TypeError):
            Reader.from_stream(bad)

        class BadStream:
            def read(self) -> int:
                return 42

        bad = BadStream()
        with self.assertRaises(TypeError):
            Reader.from_stream(bad)

    def test_stream_failures_propagate(self) -> None:
        class Broken:
            def read(self) -> str:
                raise OSError("Read failed")

        stream: Any = Broken()
        with self.assertRaisesRegex(OSError, "Read failed"):
            Reader.from_stream(stream)


class EncodingTests(unittest.TestCase):
    def test_implicit_encoding_and_short_inputs(self) -> None:
        for codec in ENCODINGS:
            for text in ("a", "a日", "a: 😀\n"):
                with self.subTest(codec=codec, text=text):
                    data = text.encode(codec)
                    reader = Reader(data)
                    self.assertEqual(reader.encoding, codec)
                    self.assertEqual(drain(reader), text)
                    self.assertEqual(reader.mark.bytepos, len(data))

    def test_bom_and_non_ascii_first_character(self) -> None:
        for codec in ENCODINGS:
            for text in ("", "日本語", "😀"):
                with self.subTest(codec=codec, text=text):
                    data = ("\ufeff" + text).encode(codec)
                    reader = Reader(data)
                    self.assertEqual(reader.encoding, codec)
                    self.assertEqual(
                        reader.mark, Mark(1, 1, 1, len("\ufeff".encode(codec)))
                    )
                    self.assertEqual(drain(reader), text)
                    self.assertEqual(reader.mark.bytepos, len(data))

    def test_utf32_little_endian_signature_precedes_utf16(self) -> None:
        self.assertEqual(Reader(b"\xff\xfe\x00\x00").encoding, "utf-32-le")
        self.assertEqual(Reader(b"\xff\xfe").encoding, "utf-16-le")

    def test_utf8_fallback_and_crlf(self) -> None:
        reader = Reader("あ\r\nx".encode())
        self.assertEqual(reader.encoding, "utf-8")
        self.assertEqual(reader.read(), "あ")
        self.assertEqual(reader.read(), "\n")
        self.assertEqual(reader.mark, Mark(3, 2, 1, 5))
        self.assertEqual(reader.peek(), "x")

    def test_malformed_encoding_preserves_cause_and_position(self) -> None:
        with self.assertRaises(YAMLDecodeError) as caught:
            Reader(b"a: \xff")
        error = caught.exception
        self.assertEqual(error.code, "invalid_encoding")
        self.assertEqual((error.pos, error.bytepos), (3, 3))
        self.assertEqual((error.lineno, error.colno), (1, 4))
        self.assertIsInstance(error.__cause__, UnicodeDecodeError)

    def test_truncated_units_after_valid_prefix(self) -> None:
        for codec in ENCODINGS:
            for prefix in ("\ufeff日", "\ufeff日\r\n😀", "x\ry", "x\n"):
                with self.subTest(codec=codec, prefix=prefix):
                    data = prefix.encode(codec)
                    with self.assertRaises(YAMLDecodeError) as caught:
                        Reader(data + "😀".encode(codec)[:-1])
                    error = caught.exception
                    expected = Reader(data)
                    drain(expected)
                    self.assertEqual(error.pos, len(prefix))
                    self.assertEqual(error.bytepos, len(data))
                    self.assertEqual(error.lineno, expected.mark.lineno)
                    self.assertEqual(error.colno, expected.mark.colno)

    def test_invalid_unicode_in_encoded_data(self) -> None:
        for data in (
            b"\xed\xa0\x80",
            b"\xfe\xff\xdc\x00",
            b"\xff\xfe\x00\xd8",
            b"\x00\x00\xfe\xff\x00\x11\x00\x00",
        ):
            with self.subTest(data=data), self.assertRaises(YAMLDecodeError) as caught:
                Reader(data)
            self.assertEqual(caught.exception.code, "invalid_encoding")


class CursorTests(unittest.TestCase):
    def test_lookahead_does_not_consume_or_validate(self) -> None:
        reader = Reader("a\r\nb\x00")
        self.assertEqual(reader.prefix(20), "a\nb\x00")
        self.assertEqual(reader.prefix(0), "")
        self.assertEqual(reader.peek(1), "\n")
        self.assertEqual(reader.peek(2), "b")
        self.assertEqual(reader.peek(4), "")
        self.assertEqual(reader.mark, Mark(0, 1, 1))
        with self.assertRaises(ValueError):
            reader.peek(-1)
        with self.assertRaises(ValueError):
            reader.prefix(-1)

    def test_positions_with_mixed_breaks_and_unicode(self) -> None:
        chunks = ["a", "\t", "日", "😀", "\r\n", "\r", "\r\n", "\n", "x"]
        for codec in (*ENCODINGS, None):
            text = "".join(chunks)
            reader = Reader(text if codec is None else text.encode(codec))
            prefix = ""
            line = column = 1
            for raw in chunks:
                with self.subTest(codec=codec, raw=raw, prefix=prefix):
                    start = reader.mark
                    normalized = "\n" if raw.startswith("\r") else raw
                    self.assertEqual(reader.peek(), normalized)
                    self.assertEqual(reader.read(), normalized)
                    prefix += raw
                    if normalized == "\n":
                        line, column = line + 1, 1
                    else:
                        column += 1
                    bytepos = None if codec is None else len(prefix.encode(codec))
                    self.assertEqual(
                        reader.mark, Mark(len(prefix), line, column, bytepos)
                    )
                    self.assertEqual(
                        Span(start, reader.mark).end.pos - start.pos, len(raw)
                    )
            end = reader.mark
            self.assertTrue(reader.eof)
            self.assertEqual(reader.read(), "")
            self.assertEqual(reader.mark, end)

    def test_document_prefix_bom_is_explicit_after_start(self) -> None:
        reader = Reader("\ufeffa\n\ufeffb".encode())
        self.assertEqual(reader.mark, Mark(1, 1, 1, 3))
        self.assertFalse(reader.consume_bom())
        reader.read()
        reader.read()
        self.assertEqual(reader.peek(), "\ufeff")
        self.assertTrue(reader.consume_bom())
        self.assertEqual(reader.mark, Mark(4, 2, 1, 8))
        self.assertEqual(reader.read(), "b")

    def test_content_bom_cannot_be_stripped_as_a_prefix(self) -> None:
        reader = Reader('"\ufeff"')
        reader.read()
        self.assertFalse(reader.consume_bom())
        self.assertEqual(reader.read(quoted=True), "\ufeff")
        self.assertEqual(reader.mark, Mark(2, 1, 3))

    def test_encoding_is_fixed_for_the_whole_stream(self) -> None:
        data = "\ufeffa\n".encode("utf-16-le") + "\ufeffb".encode("utf-16-be")
        reader = Reader(data)
        reader.read()
        reader.read()
        self.assertFalse(reader.consume_bom())
        with self.assertRaises(YAMLDecodeError):
            reader.read()


class CharacterTests(unittest.TestCase):
    def test_printable_boundaries_and_non_ascii_separators(self) -> None:
        text = "\t ~\x85\xa0\u2028\u2029\ud7ff\ue000\ufffd\U00010000\U0010ffff"
        reader = Reader(text)
        self.assertIsNone(reader.encoding)
        self.assertEqual(drain(reader), text)
        self.assertEqual(reader.mark, Mark(len(text), 1, len(text) + 1))

    def test_unquoted_exclusions(self) -> None:
        for char in "\x7f\x80\x84\x86\x9f\ufeff\ufffe\uffff":
            with self.subTest(char=char):
                reader = Reader("z" + char)
                reader.read()
                with self.assertRaises(YAMLDecodeError) as caught:
                    reader.read()
                self.assertEqual(caught.exception.code, "invalid_character")
                self.assertEqual(reader.mark, Mark(1, 1, 2))
                self.assertEqual(reader.read(quoted=True), char)

    def test_forbidden_controls_and_unpaired_surrogates(self) -> None:
        for code in [*range(32), 0xD800, 0xDFFF]:
            if code in (9, 10, 13):
                continue
            for quoted in (False, True):
                reader = Reader("日\r\n" + chr(code))
                reader.read()
                reader.read()
                with (
                    self.subTest(code=code, quoted=quoted),
                    self.assertRaises(YAMLDecodeError) as caught,
                ):
                    reader.read(quoted=quoted)
                self.assertEqual(caught.exception.code, "invalid_character")
                self.assertEqual(reader.mark, Mark(3, 2, 1))

    def test_invalid_character_reports_original_byte_offset(self) -> None:
        for codec in ENCODINGS:
            prefix = "x😀\r\n"
            reader = Reader((prefix + "\x01").encode(codec))
            with self.assertRaises(YAMLDecodeError) as caught:
                drain(reader)
            error = caught.exception
            self.assertEqual((error.pos, error.bytepos), (4, len(prefix.encode(codec))))
            self.assertEqual((error.lineno, error.colno), (2, 1))
