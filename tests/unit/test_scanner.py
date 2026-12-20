"""Token spans, key lookahead, character escapes, and line handling."""

import unittest

from yamlgreipr import YAMLDecodeError
from yamlgreipr._decoder.positions import Mark, Span
from yamlgreipr._decoder.reader import Reader
from yamlgreipr._decoder.scanner import Scanner
from yamlgreipr._decoder.syntax import Context, ScalarStyle
from yamlgreipr._decoder.tokens import TokenKind


def scalar(source: str, parent: int = -1) -> str:
    return Scanner(Reader(source)).scalar(parent, Context.BLOCK_OUT).value


class ScannerTests(unittest.TestCase):
    def test_positions_are_in_the_original_input(self) -> None:
        scanner = Scanner(Reader("日: # note\r\n  'x'".encode()))
        key = scanner.scalar(0, Context.BLOCK_KEY)
        self.assertEqual(key.kind, TokenKind.SCALAR)
        self.assertEqual(key.span, Span(Mark(0, 1, 1, 0), Mark(1, 1, 2, 3)))
        self.assertEqual(scanner.symbol(":").kind, TokenKind.VALUE)
        gap = scanner.separate()
        self.assertTrue(gap.newline)
        self.assertEqual(gap.spaces, 2)
        value = scanner.scalar(0, Context.BLOCK_OUT)
        self.assertEqual(value.span.start, Mark(13, 2, 3, 15))
        self.assertEqual(value.style, ScalarStyle.SINGLE_QUOTED)
        self.assertEqual(value.value, "x")

    def test_document_and_property_tokens(self) -> None:
        scanner = Scanner(Reader("%YAML 1.2 # note\n--- &a !tag *a"))
        directive = scanner.directive()
        self.assertEqual(
            (directive.kind, directive.value), (TokenKind.DIRECTIVE, "%YAML 1.2")
        )
        scanner.separate()
        self.assertTrue(scanner.boundary)
        self.assertEqual(scanner.symbol("---").kind, TokenKind.DOCUMENT_START)
        for kind in (TokenKind.ANCHOR, TokenKind.TAG, TokenKind.ALIAS):
            scanner.separate()
            self.assertEqual(scanner.property_token(flow=False).kind, kind)

    def test_implicit_key_probe_does_not_consume(self) -> None:
        for source, flow, expected in [
            ("http://example.org/", False, False),
            ("x # : no", False, False),
            ("[rock 'n roll]: song", False, True),
            ('["]"]: 1', False, True),
            ("!<tag:a,b> &key 'a'':b': 2", False, True),
            ("*alias:", False, False),
            ("*alias : value", False, True),
            ("word, key: v", True, False),
            ('"abc":123', True, True),
            ('"abc":123', False, False),
            ("あ" * 1024 + ": v", False, True),
            ("あ" * 1025 + ": v", False, False),
        ]:
            with self.subTest(source=source):
                scanner = Scanner(Reader(source))
                self.assertEqual(scanner.implicit_key(flow=flow), expected)
                self.assertEqual(scanner.mark.pos, 0)

    def test_plain_folding_and_safe_characters(self) -> None:
        self.assertEqual(scalar("a#b \t# comment"), "a#b")
        self.assertEqual(scalar("foo \n  bar\n\n  end\n"), "foo bar\nend")
        self.assertEqual(scalar("http://host:123/a:b"), "http://host:123/a:b")
        self.assertEqual(scalar("a\n---\nb"), "a")

    def test_quoted_folding_and_escaping(self) -> None:
        self.assertEqual(scalar("'can''t\n  stop'"), "can't stop")
        self.assertEqual(scalar('"a  \n   b\n\n  c"'), "a b\nc")
        self.assertEqual(scalar('"a \\\n b"'), "a b")
        self.assertEqual(scalar('"a\\\n\n b"'), "a\nb")
        self.assertEqual(scalar('"a\\t  \n  b"'), "a\t b")
        self.assertEqual(scalar('"\x7f\n\ufeff"'), "\x7f \ufeff")

    def test_all_escape_families(self) -> None:
        self.assertEqual(
            scalar(r'"\0\a\b\t\n\v\f\r\e\ \"\/\\\N\_\L\P"'),
            '\0\a\b\t\n\v\f\r\x1b "/\\\x85\xa0\u2028\u2029',
        )
        self.assertEqual(scalar(r'"\x41\u3042\U0001F600"'), "Aあ😀")
        self.assertEqual(scalar(r'"\uD83D\uDE00"'), "😀")

    def test_invalid_escapes(self) -> None:
        for escape in (
            r"\y",
            r"\x0",
            r"\xQQ",
            r"\uD800",
            r"\uD800\u0041",
            r"\uDC00",
            r"\uD800\u12",
            r"\U00110000",
            "\\",
        ):
            with self.subTest(escape=escape), self.assertRaises(YAMLDecodeError):
                scalar('"' + escape + '"')

    def test_chomping_with_and_without_final_break(self) -> None:
        for style in ("|", ">"):
            for indicator, expected in (("-", "a"), ("", "a\n"), ("+", "a\n\n")):
                with self.subTest(style=style, indicator=indicator):
                    self.assertEqual(scalar(style + indicator + "\n  a\n\n"), expected)
                    self.assertEqual(scalar(style + indicator + "\n  a"), "a")
            self.assertEqual(scalar(style + "\n\n"), "")
            self.assertEqual(scalar(style + "+\n\n"), "\n")

    def test_spaces_at_eof_do_not_supply_a_line_break(self) -> None:
        # yaml/yaml-test-suite#118: indentation alone vs. a space in the value.
        for style in ("|", ">"):
            for mode in ("-", "", "+"):
                with self.subTest(style=style, mode=mode):
                    head = style + mode + "\n"
                    kept = "\n" if mode == "+" else ""
                    clipped = "" if mode == "-" else "\n"
                    self.assertEqual(scalar(head + "   "), "")
                    self.assertEqual(scalar(head + "   \n"), kept)
                    self.assertEqual(scalar(head + "  x\n  "), "x" + clipped)
                    self.assertEqual(scalar(head + "  x\n  \n"), "x" + clipped + kept)
                    self.assertEqual(scalar(head + "  x\n   "), "x\n ")
                    self.assertEqual(scalar(head + "  x\n   \n"), "x\n " + clipped)
                    self.assertEqual(scalar(style + "2" + mode + "\n   ", 0), " ")

    def test_block_indentation_and_folding(self) -> None:
        self.assertEqual(scalar(">\n  a\n  b\n\n  c\n    d\n  e\n"), "a b\nc\n  d\ne\n")
        self.assertEqual(scalar("|2-\n   x\n", 0), " x")
        self.assertEqual(scalar("|-2\n   x\n", 0), " x")
        self.assertEqual(scalar("|9\n         x\n", 0), "x\n")
        self.assertEqual(scalar("|\n \tx\n", 0), "\tx\n")
        for bad in ("|0\n", "|--\n", "|1+\n\tx", "|\n\t\n", "|\n   \n  x", "|#note\n"):
            with self.subTest(source=bad), self.assertRaises(YAMLDecodeError):
                scalar(bad, 0)
