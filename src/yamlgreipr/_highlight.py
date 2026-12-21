"""Editor-neutral highlights in original source coordinates."""

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import Literal

from ._decoder.captures import Capture, Detail, Recorder
from ._decoder.decoder import decode_document, loads
from ._decoder.events import NodeStart, Scalar
from ._decoder.parser import Parser, parse, validate_depth
from ._decoder.reader import Reader
from ._decoder.resolver import Resolver
from ._decoder.scanner import Scanner
from ._decoder.syntax import ScalarStyle
from ._decoder.tokens import TokenKind
from ._model import tags
from ._schema import Schema
from .errors import YAMLDecodeError


@dataclass(frozen=True, slots=True)
class HighlightSpan:
    """A nonempty half-open range with tags ordered from outermost to innermost."""

    start: int
    end: int
    tags: tuple[str, ...]

    def __post_init__(self) -> None:
        if type(self.start) is not int or type(self.end) is not int:
            raise TypeError("Highlight offsets must be integers")
        if not 0 <= self.start < self.end:
            raise ValueError("Highlight offsets must satisfy 0 <= start < end")
        if not isinstance(self.tags, tuple) or not all(
            isinstance(tag, str) for tag in self.tags
        ):
            raise TypeError("Expected a tuple of tag names")
        if not self.tags or "" in self.tags or len(set(self.tags)) != len(self.tags):
            raise ValueError("Expected distinct, nonempty tag names")


@dataclass(frozen=True, slots=True)
class Analysis:
    """The decoded Python value and highlights from the same parse."""

    document: object
    highlights: tuple[HighlightSpan, ...]


_SYNTAX = {
    TokenKind.DIRECTIVE: "directive",
    TokenKind.DOCUMENT_START: "punctuation.document",
    TokenKind.DOCUMENT_END: "punctuation.document",
    TokenKind.BLOCK_ENTRY: "punctuation.sequence",
    TokenKind.KEY: "punctuation.mapping",
    TokenKind.VALUE: "punctuation.mapping",
    TokenKind.FLOW_SEQUENCE_START: "punctuation.bracket",
    TokenKind.FLOW_SEQUENCE_END: "punctuation.bracket",
    TokenKind.FLOW_MAPPING_START: "punctuation.bracket",
    TokenKind.FLOW_MAPPING_END: "punctuation.bracket",
    TokenKind.FLOW_ENTRY: "punctuation.separator",
    TokenKind.ANCHOR: "anchor",
    TokenKind.ALIAS: "alias",
    TokenKind.TAG: "tag",
    Detail.COMMENT: "comment",
    Detail.QUOTE: "punctuation.string",
    Detail.BLOCK_HEADER: "punctuation.block",
    ScalarStyle.PLAIN: "string.plain",
    ScalarStyle.SINGLE_QUOTED: "string.single",
    ScalarStyle.DOUBLE_QUOTED: "string.double",
    ScalarStyle.LITERAL: "string.literal",
    ScalarStyle.FOLDED: "string.folded",
}
_TYPES = {
    tags.INT: "number.integer",
    tags.FLOAT: "number.float",
    tags.BOOL: "boolean",
    tags.NULL: "null",
}


class _HighlightResolver:
    """Share the decoder's tag decisions with the recorded scalar body lines."""

    def __init__(self, schema: Schema, recorder: Recorder) -> None:
        self._resolve = Resolver(schema)
        self._captures = recorder.captures
        self._cursor = 0
        self.types: dict[int, str] = {}

    def __call__(self, event: NodeStart) -> tags.Tag:
        # Advance even if resolution fails in syntax-only mode. No capture
        # from that scalar should be attributed to the next one.
        first = self._cursor
        self._cursor = len(self._captures)
        tag = self._resolve(event)
        if isinstance(event, Scalar) and tag in _TYPES:
            for i in range(first, self._cursor):
                part = self._captures[i]
                if isinstance(part.kind, ScalarStyle):
                    self.types[part.start] = _TYPES[tag]
        return tag

    def restart(self, pos: int) -> None:
        """Forget rolled-back types and close any scalar missing a final event."""
        while self.types and next(reversed(self.types)) >= pos:
            self.types.popitem()
        self._cursor = len(self._captures)

    def classify(self, event: Scalar) -> None:
        """For highlights alone, allow scalar spellings the loader rejects."""
        if self._cursor == len(self._captures):
            return
        try:
            self(event)
        except YAMLDecodeError as error:
            if error.code not in ("unknown_tag", "invalid_tag", "unresolved_tag"):
                raise


def _pieces(
    captures: list[Capture], types: dict[int, str]
) -> Iterator[tuple[int, int, tuple[str, ...]]]:
    """Overlay key context and escapes on the non-overlapping lexical ranges."""
    # Nested keys finish inside out. Their union supplies just one key tag,
    # without coloring whitespace or line breaks between the actual tokens.
    keys = sorted((c.start, c.end) for c in captures if c.kind is Detail.MAPPING_KEY)
    key_index = key_end = 0
    escapes: list[Capture] = []
    for part in captures:
        if part.kind is Detail.MAPPING_KEY:
            continue
        if part.kind is Detail.ESCAPE:
            # An escape is emitted before its enclosing line of quoted text.
            escapes.append(part)
            continue
        left = part.start
        while key_index < len(keys) and keys[key_index][0] <= left:
            key_end = max(key_end, keys[key_index][1])
            key_index += 1
        names: tuple[str, ...] = (
            ("mapping.key",)
            if left < key_end and part.kind is not Detail.COMMENT
            else ()
        )
        scalar_type = types.get(left)
        if scalar_type is None or part.kind is not ScalarStyle.PLAIN:
            names += (_SYNTAX[part.kind],)
        if scalar_type is not None:
            names += (scalar_type,)
        for escape in escapes:
            if left < escape.start:
                yield left, escape.start, names
            yield escape.start, escape.end, (*names, "escape")
            left = escape.end
        escapes.clear()
        if left < part.end:
            yield left, part.end, names


def _window_end(source: str, start: int, end: int | None) -> int:
    if not isinstance(source, str):
        raise TypeError("Expected a YAML string")
    if end is None:
        end = len(source)
    if type(start) is not int or type(end) is not int:
        raise TypeError("Highlight offsets must be integers")
    if not 0 <= start <= end <= len(source):
        raise ValueError(
            "Highlight range must satisfy 0 <= start <= end <= len(source)"
        )
    return end


def _flatten(
    captures: list[Capture], types: dict[int, str], start: int, end: int
) -> tuple[HighlightSpan, ...]:
    spans: list[HighlightSpan] = []
    for left, right, names in _pieces(captures, types):
        if left >= end:
            break
        if right <= start:
            continue
        left, right = max(left, start), min(right, end)
        if spans and spans[-1].end == left and spans[-1].tags == names:
            left = spans.pop().start
        spans.append(HighlightSpan(left, right, names))
    return tuple(spans)


def highlight(
    source: str,
    *,
    schema: Schema = "core",
    max_depth: int | None = 256,
    start: int = 0,
    end: int | None = None,
) -> tuple[HighlightSpan, ...]:
    """Highlight a YAML stream in original code points, clipped to [start, end)."""
    end = _window_end(source, start, end)
    recorder = Recorder(start=start, end=end)
    resolve = _HighlightResolver(schema, recorder)
    if start == end:
        validate_depth(max_depth)
        return ()
    _scan(source, recorder, resolve, max_depth)
    return _flatten(recorder.captures, resolve.types, start, end)


def _scan(
    source: str,
    recorder: Recorder,
    resolve: _HighlightResolver,
    max_depth: int | None,
    *,
    checkpoint: Callable[[int, TokenKind], None] | None = None,
    recover: bool = True,
) -> bool:
    """Classify scalars and report whether the stream needed syntax recovery."""
    recovered = False
    reader = Reader(source)
    scanner = Scanner(reader, recorder=recorder)
    while True:
        first_line = reader.mark.lineno
        try:
            for event in Parser(scanner, max_depth=max_depth, checkpoint=checkpoint):
                if isinstance(event, Scalar):
                    resolve.classify(event)
            break
        except YAMLDecodeError as error:
            if not recover or error.code != "syntax":
                raise
        recovered = True
        checkpoint = None  # A recovered fragment may have lost its parent context.
        # Start a fresh grammar stack on a strictly later line. The shared
        # reader keeps absolute offsets without copying the unparsed suffix.
        if not reader.resume_line(first_line):
            break
        pos = reader.mark.pos
        recorder.restart(pos)
        resolve.restart(pos)
    return recovered


def analyze(
    source: str,
    *,
    schema: Schema = "core",
    max_depth: int | None = 256,
    start: int = 0,
    end: int | None = None,
) -> Analysis:
    """Decode one complete document and clip only the highlights to [start, end)."""
    end = _window_end(source, start, end)
    if start == end:
        return Analysis(loads(source, schema=schema, max_depth=max_depth), ())
    validate_depth(max_depth)
    recorder = Recorder(start=start, end=end)
    resolve = _HighlightResolver(schema, recorder)
    events = parse(source, max_depth=max_depth, recorder=recorder)
    document = decode_document(events, resolve)
    return Analysis(document, _flatten(recorder.captures, resolve.types, start, end))


def convert_offsets(
    source: str,
    spans: Iterable[HighlightSpan],
    *,
    unit: Literal["utf-8", "utf-16"],
) -> tuple[HighlightSpan, ...]:
    """Convert original code points to UTF-8 bytes or UTF-16 code units."""
    if not isinstance(source, str):
        raise TypeError("Expected a YAML string")
    if unit not in ("utf-8", "utf-16"):
        raise ValueError("Expected 'utf-8' or 'utf-16'")
    encoding, width = ("utf-8", 1) if unit == "utf-8" else ("utf-16-le", 2)
    result: list[HighlightSpan] = []
    cursor = offset = 0
    for span in spans:
        if not isinstance(span, HighlightSpan):
            raise TypeError("Expected HighlightSpan items")
        if span.start < cursor or span.end > len(source):
            raise ValueError("Spans must be sorted, disjoint and within the source")
        # Count gaps as well as styled text, encoding each character at most once.
        left = offset + len(source[cursor : span.start].encode(encoding)) // width
        offset = left + len(source[span.start : span.end].encode(encoding)) // width
        result.append(HighlightSpan(left, offset, span.tags))
        cursor = span.end
    return tuple(result)
