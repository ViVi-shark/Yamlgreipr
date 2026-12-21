"""Reuse syntax highlights at parser-confirmed boundaries in one editor buffer."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from operator import attrgetter

from ._decoder.captures import Recorder
from ._decoder.parser import validate_depth
from ._decoder.tokens import TokenKind
from ._highlight import (
    HighlightSpan,
    _flatten,
    _HighlightResolver,
    _scan,
    _window_end,
    highlight,
)
from ._schema import Schema, scalar_rule
from .errors import YAMLDecodeError


@dataclass(frozen=True, slots=True)
class _Revision:
    source: str
    spans: tuple[HighlightSpan, ...]
    points: dict[int, TokenKind]


class _ReuseTail(Exception):
    """Stop the parser before consuming the first unchanged sibling."""


def _bounds(old: _Revision, source: str) -> tuple[int, int]:
    """Restart one entry before the edit. Its value may grow onto the next line."""
    before = old.source.splitlines(keepends=True)
    after = source.splitlines(keepends=True)
    prefix = 0
    for a, b in zip(before, after, strict=False):
        if a != b:
            break
        prefix += len(a)
    # splitlines also splits on characters that YAML 1.2 treats as content.
    prefix = max(source.rfind("\r", 0, prefix), source.rfind("\n", 0, prefix)) + 1
    left = next((p for p in reversed(old.points) if p < prefix), 0)
    right = len(source)
    for a, b in zip(reversed(before), reversed(after), strict=False):
        if a != b or right - len(b) < prefix:
            break
        right -= len(b)
    return left, right


def _shift(spans: tuple[HighlightSpan, ...], delta: int) -> tuple[HighlightSpan, ...]:
    if not delta:
        return spans
    return tuple(HighlightSpan(s.start + delta, s.end + delta, s.tags) for s in spans)


def _clip(
    spans: tuple[HighlightSpan, ...], start: int, end: int
) -> tuple[HighlightSpan, ...]:
    first = bisect_right(spans, start, key=attrgetter("end"))
    stop = bisect_left(spans, end, key=attrgetter("start"))
    window = spans[first:stop]
    if window and (window[0].start < start or window[-1].end > end):
        return tuple(
            HighlightSpan(max(start, s.start), min(end, s.end), s.tags)
            if s.start < start or s.end > end
            else s
            for s in window
        )
    return window


class HighlightSession:
    """Keep one buffer's most recent highlights across edits and view changes."""

    def __init__(self, *, schema: Schema = "core", max_depth: int | None = 256) -> None:
        scalar_rule(schema)
        validate_depth(max_depth)
        self._schema = schema
        self._max_depth = max_depth
        self._previous: _Revision | None = None

    def clear(self) -> None:
        """Release the cached source, spans and parser checkpoints."""
        self._previous = None

    def highlight(
        self, source: str, *, start: int = 0, end: int | None = None
    ) -> tuple[HighlightSpan, ...]:
        """Highlight the latest text, returning absolute offsets in [start, end)."""
        end = _window_end(source, start, end)
        if start == end:
            self.clear()
            return ()
        previous = self._previous
        if previous is not None and previous.source == source:
            return _clip(previous.spans, start, end)
        # Directives can change tag handles and emit warnings on every call.
        # A noninitial BOM can also introduce a new directive context.
        if (
            source.find("\ufeff", 1) >= 0
            or source.startswith(("%", "\ufeff%"))
            or "\n%" in source
            or "\r%" in source
        ):
            spans = highlight(
                source,
                start=start,
                end=end,
                schema=self._schema,
                max_depth=self._max_depth,
            )
            self.clear()
            return spans
        revision = self._update(source, previous)
        self._previous = revision
        return _clip(revision.spans, start, end)

    def _update(self, source: str, old: _Revision | None) -> _Revision:
        left, right = _bounds(old, source) if old and old.points else (0, len(source))
        delta = len(source) - len(old.source) if old else 0
        stop = len(source)
        points: dict[int, TokenKind] = {}

        def checkpoint(offset: int, kind: TokenKind) -> None:
            nonlocal stop
            pos = left + offset
            if pos >= right and old is not None and old.points.get(pos - delta) is kind:
                stop = pos
                raise _ReuseTail
            points[pos] = kind

        recorder = Recorder()
        resolve = _HighlightResolver(self._schema, recorder)
        try:
            recovered = _scan(
                source[left:],
                recorder,
                resolve,
                self._max_depth,
                checkpoint=checkpoint,
                recover=not left,
            )
        except _ReuseTail:
            recovered = False
        except YAMLDecodeError:
            if not left:
                raise
            recovered = True
        if left and old and (recovered or points.get(left) is not old.points[left]):
            # Recovery and fatal errors need the original stream's line positions.
            spans = highlight(source, schema=self._schema, max_depth=self._max_depth)
            return _Revision(source, spans, {})
        middle = _flatten(recorder.captures, resolve.types, 0, stop - left)
        if recovered:
            return _Revision(source, middle, {})
        if old is None or not old.points:
            return _Revision(source, middle, points)

        # No span crosses these line starts. Only the untouched suffix moves
        # by the total change in source length.
        first = bisect_left(old.spans, left, key=attrgetter("start"))
        last = bisect_left(old.spans, stop - delta, key=attrgetter("start"))
        spans = (
            old.spans[:first] + _shift(middle, left) + _shift(old.spans[last:], delta)
        )
        merged = {p: k for p, k in old.points.items() if p < left}
        merged.update(points)
        merged.update(
            (p + delta, k) for p, k in old.points.items() if p >= stop - delta
        )
        return _Revision(source, spans, merged)
