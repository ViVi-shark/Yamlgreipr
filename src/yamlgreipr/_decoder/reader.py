"""Look ahead in normalized YAML text while tracking original positions."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol, TypeAlias

from .encoding import decode, detect_encoding, normalize_breaks
from .positions import Mark

Source: TypeAlias = str | bytes | bytearray


class Readable(Protocol):
    """The only stream operation used by the decoder."""

    def read(self) -> Source: ...


def read_method(stream: Readable) -> Callable[[], Source]:
    """Validate a file-like input without performing I/O."""
    read: Callable[[], Source] | None = getattr(stream, "read", None)
    if not callable(read):
        raise TypeError("Expected a readable stream")
    return read


def _allowed(char: str, quoted: bool) -> bool:
    """Check YAML [1], [2] and [27] for a normalized input character."""
    if char in ("\t", "\n") or " " <= char <= "~":
        return True
    if quoted:
        # A Python str may contain lone surrogates, unlike strictly decoded input.
        return char >= " " and not "\ud800" <= char <= "\udfff"
    return (
        char == "\x85"
        or "\xa0" <= char <= "\ud7ff"
        or ("\ue000" <= char <= "\ufffd" and char != "\ufeff")
        or char >= "\U00010000"
    )


class Reader:
    """A forward cursor with constant-time lookahead and immutable marks."""

    def __init__(self, source: Source) -> None:
        self._encoding: str | None
        if isinstance(source, str):
            self._encoding = None
            self._raw = source
        elif isinstance(source, (bytes, bytearray)):
            data = bytes(source)
            self._encoding = detect_encoding(data)
            self._raw = decode(data, self._encoding)
        else:
            raise TypeError("Expected str, bytes or bytearray")

        # Only CRLF advances the original index by more than one code point.
        self._text = normalize_breaks(self._raw)
        self._index = 0
        self._pos = 0
        self._bytepos = 0
        self._line = 1
        self._column = 1
        self.consume_bom()

    @classmethod
    def from_stream(cls, stream: Readable) -> Reader:
        """Read once from the current position without closing or seeking."""
        read = read_method(stream)
        return cls(read())

    @property
    def encoding(self) -> str | None:
        """Return the selected byte codec, or None for decoded text."""
        return self._encoding

    @property
    def mark(self) -> Mark:
        """Locate the next character, or the position just past the input."""
        return Mark(
            self._pos,
            self._line,
            self._column,
            self._bytepos if self._encoding is not None else None,
        )

    @property
    def eof(self) -> bool:
        return self._index == len(self._text)

    def peek(self, offset: int = 0) -> str:
        """Inspect one logical character without choosing its syntax context."""
        if offset < 0:
            raise ValueError("Negative lookahead offset")
        index = self._index + offset
        return self._text[index] if index < len(self._text) else ""

    def prefix(self, length: int) -> str:
        """Return up to length logical characters without consuming them."""
        if length < 0:
            raise ValueError("Negative prefix length")
        return self._text[self._index : self._index + length]

    def resume_line(self, first_line: int) -> bool:
        """Find a fresh physical line after a syntax error in a text buffer."""
        assert self._encoding is None
        # The parser may have read a sibling's indentation in a flow gap,
        # or folded its key into a plain scalar before stopping at the colon.
        width = self._column - 1
        if self._line > first_line and (
            self.peek() == ":"
            or not self._text[self._index - width : self._index].strip(" \t")
        ):
            self._index -= width
            self._pos -= width
            self._column = 1
        else:
            while not self.eof and self.read(quoted=True) != "\n":
                pass
        return not self.eof

    def has_legacy_break(self, start: Mark) -> bool:
        """Check consumed source, excluding any escapes decoded by the scanner."""
        return any(
            self._raw.find(char, start.pos, self._pos) >= 0
            for char in ("\x85", "\u2028", "\u2029")
        )

    def consume_bom(self) -> bool:
        """Consume a document prefix BOM when the caller permits one (§9.1.1)."""
        if self._column != 1 or self.peek() != "\ufeff":
            return False
        self._advance("\ufeff")
        return True

    def read(self, *, quoted: bool = False) -> str:
        """Validate and consume one character, returning an empty string at EOF."""
        char = self.peek()
        if not char:
            return ""
        if not _allowed(char, quoted):
            raise self.mark.error(
                f"Invalid character U+{ord(char):04X}", "invalid_character"
            )
        self._advance(char)
        if char == "\n":
            self._line += 1
            self._column = 1
        else:
            self._column += 1
        return char

    def _advance(self, char: str) -> None:
        """Update offsets only. A prefix BOM occupies no display column."""
        width = 2 if char == "\n" and self._raw.startswith("\r\n", self._pos) else 1
        self._index += 1
        self._pos += width
        if self._encoding is not None:
            # CR and LF have equal encoded widths in all supported encodings.
            self._bytepos += width * len(char.encode(self._encoding))
