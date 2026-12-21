"""Context-sensitive tokenization and bounded lookahead for implicit keys."""

from dataclasses import dataclass

from . import scalars
from .captures import Recorder
from .positions import Mark, Span
from .reader import Reader
from .scalars import FLOW, SEPARATION, SPACE, marker
from .syntax import Context, ScalarStyle
from .tokens import Token, TokenKind

KEY_LIMIT = 1024
_SYMBOLS = {
    "---": TokenKind.DOCUMENT_START,
    "...": TokenKind.DOCUMENT_END,
    "-": TokenKind.BLOCK_ENTRY,
    "?": TokenKind.KEY,
    ":": TokenKind.VALUE,
    "[": TokenKind.FLOW_SEQUENCE_START,
    "]": TokenKind.FLOW_SEQUENCE_END,
    "{": TokenKind.FLOW_MAPPING_START,
    "}": TokenKind.FLOW_MAPPING_END,
    ",": TokenKind.FLOW_ENTRY,
}
_PROPERTIES = {"&": TokenKind.ANCHOR, "*": TokenKind.ALIAS, "!": TokenKind.TAG}


@dataclass(frozen=True, slots=True)
class Gap:
    """Whitespace before the next token, distinguishing indentation from tabs."""

    newline: bool
    spaces: int
    tab: bool


class Scanner:
    """Consume lexical units on demand using the parser's current context."""

    def __init__(self, reader: Reader, *, recorder: Recorder | None = None) -> None:
        self.reader = reader
        self.recorder = recorder

    @property
    def mark(self) -> Mark:
        return self.reader.mark

    @property
    def column(self) -> int:
        return self.mark.colno - 1

    @property
    def boundary(self) -> bool:
        r = self.reader
        return r.eof or (self.column == 0 and (marker(r) or r.peek() == "\ufeff"))

    def indicator(self, symbol: str, *, flow: bool = False) -> bool:
        r = self.reader
        return r.peek() == symbol and (
            r.peek(1) in SEPARATION or flow and r.peek(1) in FLOW
        )

    def symbol(self, spelling: str) -> Token:
        start = self.mark
        if self.reader.prefix(len(spelling)) != spelling:
            raise start.error(f"Expected '{spelling}'", "syntax")
        for _ in spelling:
            self.reader.read()
        token = Token(_SYMBOLS[spelling], Span(start, self.mark), spelling)
        if self.recorder is not None:
            self.recorder.add(token.kind, start.pos, token.span.end.pos)
        return token

    def separate(self, *, inline: bool = False) -> Gap:
        """Skip separation and comment lines [63–81], stopping before content."""
        r = self.reader
        newline = self.column == 0
        while True:
            spaces = 0
            while r.peek() == " ":
                r.read()
                spaces += 1
            tab = r.peek() == "\t"
            while r.peek() in SPACE:
                r.read()
            if inline:
                break
            if r.peek() == "#":
                if not (spaces or tab or newline):
                    raise self.mark.error("Missing space before comment", "syntax")
                scalars.comment(r, self.recorder)
            if r.peek() != "\n":
                break
            r.read()
            newline = True
        return Gap(newline, spaces, tab)

    def directive(self) -> Token:
        r = self.reader
        start = self.mark
        chars: list[str] = []
        while r.peek() not in ("", "\n"):
            if r.peek() == "#" and chars and chars[-1] in SPACE:
                break
            chars.append(r.read())
        value = "".join(chars).rstrip(" \t")
        if self.recorder is not None:
            self.recorder.add(TokenKind.DIRECTIVE, start.pos, start.pos + len(value))
        if r.peek() == "#":
            scalars.comment(r, self.recorder)
        return Token(TokenKind.DIRECTIVE, Span(start, self.mark), value)

    def property_token(self, *, flow: bool) -> Token:
        r = self.reader
        start = self.mark
        sigil = r.read()
        chars = [sigil]
        if sigil == "!" and r.peek() == "<":
            while r.peek() not in SEPARATION and r.peek() != ">":
                chars.append(r.read())
            if r.peek() != ">":
                raise self.mark.error("Unterminated verbatim tag", "syntax")
            chars.append(r.read())
        else:
            while r.peek() not in SEPARATION and r.peek() not in FLOW:
                chars.append(r.read())
        if sigil != "!" and len(chars) == 1:
            raise start.error("Missing anchor name", "syntax")
        if r.peek() not in SEPARATION and not (flow and r.peek() in (",", "]", "}")):
            raise self.mark.error("Expected separation after property", "syntax")
        token = Token(_PROPERTIES[sigil], Span(start, self.mark), "".join(chars))
        if self.recorder is not None:
            self.recorder.add(token.kind, start.pos, token.span.end.pos)
        return token

    def scalar(self, parent: int, context: Context) -> Token:
        r = self.reader
        start = self.mark
        first = r.peek()
        if first in ("'", '"'):
            style = ScalarStyle(first)
            value = scalars.quoted(r, parent + 1, self.recorder)
        elif first in ("|", ">") and context in (Context.BLOCK_IN, Context.BLOCK_OUT):
            style = ScalarStyle(first)
            value = scalars.block(r, parent, self.recorder)
        else:
            style = ScalarStyle.PLAIN
            value = scalars.plain(
                r,
                parent + 1,
                flow=context in (Context.FLOW_IN, Context.FLOW_KEY),
                key=context in (Context.BLOCK_KEY, Context.FLOW_KEY),
                recorder=self.recorder,
            )
        return Token(TokenKind.SCALAR, Span(start, self.mark), value, style)

    def implicit_key(self, *, flow: bool) -> bool:
        """Probe one line only. The parser validates the actual node [154–155]."""
        r = self.reader
        line = r.prefix(KEY_LIMIT + 2).partition("\n")[0]
        i = 0
        while i < len(line) and line[i] in "!&*":
            alias = line[i] == "*"
            i = _property_end(line, i)
            while i < len(line) and line[i] in SPACE:
                i += 1
            if alias:
                break
        if i >= len(line):
            return False
        if line[i] in "'\"[{":
            end = _json_end(line, i)
            if end is None:
                return False
            i = end
            while i < len(line) and line[i] in SPACE:
                i += 1
            return (
                i <= KEY_LIMIT
                and line.startswith(":", i)
                and (flow or r.peek(i + 1) in SEPARATION)
            )
        while i < len(line) and i <= KEY_LIMIT:
            c = line[i]
            if flow and c in FLOW or c == "#" and (i == 0 or line[i - 1] in SPACE):
                break
            if c == ":" and (
                r.peek(i + 1) in SEPARATION or flow and r.peek(i + 1) in FLOW
            ):
                return True
            i += 1
        return False


def _property_end(line: str, start: int) -> int:
    if line.startswith("!<", start):
        end = line.find(">", start + 2)
        return len(line) if end < 0 else end + 1
    i = start + 1
    while i < len(line) and line[i] not in SPACE and line[i] not in FLOW:
        i += 1
    return i


def _json_end(line: str, start: int) -> int | None:
    """Find the end of a JSON-style key without constructing nested nodes."""
    depth = 0
    quote = ""
    plain = False
    i = start
    while i < len(line):
        c = line[i]
        i += 1
        if quote:
            if c == "\\" and quote == '"':
                i += 1
            elif c == quote:
                if quote == "'" and line.startswith("'", i):
                    i += 1
                else:
                    quote = ""
        elif c in "[{":
            depth += 1
            plain = False
        elif c in "]}":
            depth -= 1
            plain = False
        elif c == "," or (c == ":" and (not plain or line[i : i + 1] in SEPARATION)):
            plain = False
        elif not plain and c not in SPACE:
            # A quote inside plain text, e.g. [rock 'n roll], has no special role.
            if c in "\"'":
                quote = c
            elif c in "!&*":
                i = _property_end(line, i - 1)
            elif c != "?" or line[i : i + 1] not in SPACE:
                plain = True
        if not quote and depth == 0:
            return i
    return None
