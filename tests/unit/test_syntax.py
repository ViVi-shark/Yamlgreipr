"""Immutable lexical and event records."""

import unittest
from dataclasses import FrozenInstanceError

from yamlgreipr._decoder.events import Alias, DocumentStart, Scalar
from yamlgreipr._decoder.positions import Mark, Span
from yamlgreipr._decoder.syntax import Chomping, Context, ScalarStyle
from yamlgreipr._decoder.tokens import Token, TokenKind
from yamlgreipr._model.tags import Tag

SPAN = Span(Mark(0, 1, 1), Mark(3, 1, 4))


class SyntaxTests(unittest.TestCase):
    def test_grammar_parameters(self) -> None:
        self.assertEqual(len(Context), 6)
        self.assertEqual({mode.value for mode in Chomping}, {"", "+", "-"})
        self.assertEqual(len(ScalarStyle), 5)

    def test_token_has_position_and_style(self) -> None:
        token = Token(TokenKind.SCALAR, SPAN, "a", ScalarStyle.SINGLE_QUOTED)
        self.assertEqual(token.span.end.pos, 3)
        self.assertEqual(token.value, "a")
        with self.assertRaises(FrozenInstanceError):
            token.value = "other"  # type: ignore[misc]
        with self.assertRaises(ValueError):
            Token(TokenKind.SCALAR, SPAN)
        with self.assertRaises(ValueError):
            Token(TokenKind.KEY, SPAN, "?", ScalarStyle.PLAIN)

    def test_document_properties_are_per_event(self) -> None:
        event = DocumentStart(SPAN, True, (1, 2), (("!e!", "tag:example.org,2002:"),))
        self.assertEqual(event.version, (1, 2))
        self.assertEqual(event.tag_handles[0][0], "!e!")
        self.assertEqual(DocumentStart(SPAN).tag_handles, ())
        with self.assertRaises(FrozenInstanceError):
            event.explicit = False  # type: ignore[misc]

    def test_scalar_properties_are_distinct_from_aliases(self) -> None:
        plain = Scalar(SPAN, "123", ScalarStyle.PLAIN)
        tagged = Scalar(SPAN, "123", ScalarStyle.PLAIN, anchor="a", tag=Tag("!"))
        self.assertNotEqual(plain, tagged)
        self.assertEqual(tagged.anchor, Alias(SPAN, "a").name)
        self.assertIsNone(plain.tag)
        self.assertEqual(len({plain, tagged}), 2)
