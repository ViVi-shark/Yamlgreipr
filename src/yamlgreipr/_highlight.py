"""Editor-neutral highlights in original source coordinates."""

from collections.abc import Iterator
from dataclasses import dataclass

from ._decoder.captures import Capture, Detail, Recorder
from ._decoder.events import Scalar
from ._decoder.parser import parse, validate_depth
from ._decoder.resolver import Resolver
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


def _scalar_type(event: Scalar, resolve: Resolver) -> str | None:
    """Keep the original spelling when a scalar cannot be constructed."""
    try:
        return _TYPES.get(resolve(event))
    except YAMLDecodeError as error:
        if error.code not in ("unknown_tag", "invalid_tag", "unresolved_tag"):
            raise
        return None


def _collect(
    source: str, schema: Schema, max_depth: int | None, start: int, end: int
) -> tuple[list[Capture], dict[int, str]]:
    resolve = Resolver(schema)
    if start == end:
        validate_depth(max_depth)
        return [], {}
    recorder = Recorder(start=start, end=end)
    types: dict[int, str] = {}
    cursor = 0
    for event in parse(source, max_depth=max_depth, recorder=recorder):
        # The scanner has just finished this scalar. Its event can also span
        # properties, comments and quotes, so annotate only its body lines.
        if isinstance(event, Scalar) and cursor < len(recorder.captures):
            name = _scalar_type(event, resolve)
            if name is not None:
                for part in recorder.captures[cursor:]:
                    if isinstance(part.kind, ScalarStyle):
                        types[part.start] = name
        cursor = len(recorder.captures)
    return recorder.captures, types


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


def highlight(
    source: str,
    *,
    schema: Schema = "core",
    max_depth: int | None = 256,
    start: int = 0,
    end: int | None = None,
) -> tuple[HighlightSpan, ...]:
    """Highlight a YAML stream in original code points, clipped to [start, end)."""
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
    captures, types = _collect(source, schema, max_depth, start, end)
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
