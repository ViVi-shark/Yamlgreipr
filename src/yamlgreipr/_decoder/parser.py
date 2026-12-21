"""Pull-based YAML parser. Nested productions run on an explicit stack."""

from __future__ import annotations

import warnings
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import TypeAlias, Union

from .._model.tags import Tag
from . import events as ev
from .captures import Recorder
from .directives import Directives
from .positions import Mark, Span
from .reader import Reader
from .scalars import SEPARATION
from .scanner import KEY_LIMIT, Gap, Scanner
from .syntax import CollectionStyle, Context, ScalarStyle
from .tokens import TokenKind

_Rule: TypeAlias = Iterator[Union[ev.Event, "_Rule"]]


@dataclass
class _Properties:
    start: Mark
    anchor: str | None = None
    tag: Tag | None = None
    tag_start: Mark | None = None

    @property
    def present(self) -> bool:
        return self.anchor is not None or self.tag is not None


def validate_depth(max_depth: int | None) -> None:
    if max_depth is not None:
        if not isinstance(max_depth, int) or isinstance(max_depth, bool):
            raise TypeError("Expected integer depth or None")
        if max_depth < 0:
            raise ValueError("Negative depth limit")


def parse(
    source: str | bytes | bytearray,
    *,
    max_depth: int | None = 256,
    recorder: Recorder | None = None,
) -> Iterator[ev.Event]:
    """Parse a stream into events without resolving scalar types or aliases."""
    return iter(Parser(Scanner(Reader(source), recorder=recorder), max_depth=max_depth))


class Parser:
    """Drive one scanner and yield events as productions finish."""

    def __init__(
        self,
        scanner: Scanner,
        *,
        max_depth: int | None = 256,
        checkpoint: Callable[[int, TokenKind], None] | None = None,
    ) -> None:
        self._checkpoint = checkpoint
        validate_depth(max_depth)
        self.scanner = scanner
        self.reader = scanner.reader
        self.max_depth = max_depth
        self.directives = Directives()
        self.gap = Gap(False, 0, False)

    def __iter__(self) -> Iterator[ev.Event]:
        # A production yields another iterator to invoke a child without recursion.
        stack = [self._stream()]
        self._depth = 0
        while stack:
            step = next(stack[-1], None)
            if step is None:
                stack.pop()
            elif isinstance(step, ev.Event):
                if isinstance(step, (ev.SequenceStart, ev.MappingStart)):
                    self._depth += 1
                    if self.max_depth is not None and self._depth > self.max_depth:
                        raise step.span.start.error(
                            "Maximum depth exceeded", "depth_limit"
                        )
                elif isinstance(step, (ev.SequenceEnd, ev.MappingEnd)):
                    self._depth -= 1
                yield step
            else:
                stack.append(step)

    def _point(self) -> Span:
        mark = self.scanner.mark
        return Span(mark, mark)

    def _empty(self, props: _Properties | None = None) -> ev.Scalar:
        props = props or _Properties(self.scanner.mark)
        return ev.Scalar(
            Span(props.start, self.scanner.mark),
            "",
            ScalarStyle.PLAIN,
            anchor=props.anchor,
            tag=props.tag,
            tag_start=props.tag_start,
        )

    def _stream(self) -> _Rule:
        """Document prefixes, markers, suffixes and stream boundaries [202–211]."""
        s, r = self.scanner, self.reader
        yield ev.StreamStart(self._point())
        self.gap = s.separate()
        bare = True
        while not r.eof:
            if r.consume_bom():
                self.gap = s.separate()
                continue
            if s.boundary and r.peek() == ".":
                s.symbol("...")
                self._finish_line()
                bare = True
                continue
            self.directives = Directives()
            start = s.mark
            directed = False
            while s.column == 0 and r.peek() == "%":
                if not bare:
                    raise s.mark.error(
                        "Directive requires a document boundary", "syntax"
                    )
                self.directives.add(s.directive())
                directed = True
                self.gap = s.separate()
            explicit = s.boundary and r.peek() == "-"
            if explicit:
                if self._checkpoint is not None:
                    self._checkpoint(s.mark.pos, TokenKind.DOCUMENT_START)
                s.symbol("---")
            elif directed or not bare:
                raise s.mark.error("Expected document start marker", "syntax")
            yield ev.DocumentStart(
                Span(start, s.mark),
                explicit,
                self.directives.version,
                tuple(self.directives.handles.items()),
            )
            if explicit:
                self.gap = s.separate()
            yield self._block(-1)
            if self.directives.version == (1, 1) and r.has_legacy_break(start):
                warnings.warn(
                    "Treating non-ASCII line breaks as text under YAML 1.2",
                    stacklevel=2,
                )
            if not s.boundary:
                raise s.mark.error("Unexpected content after document", "syntax")
            if r.peek() == ".":
                suffix = s.symbol("...")
                self._finish_line()
                yield ev.DocumentEnd(suffix.span, True)
                bare = True
            else:
                yield ev.DocumentEnd(self._point())
                bare = False
        yield ev.StreamEnd(self._point())

    def _finish_line(self) -> None:
        self.gap = self.scanner.separate()
        if not self.gap.newline and not self.reader.eof:
            raise self.scanner.mark.error("Unexpected trailing content", "syntax")

    def _property(self, props: _Properties, flow: bool) -> None:
        token = self.scanner.property_token(flow=flow)
        if token.kind is TokenKind.ANCHOR:
            if props.anchor is not None:
                raise token.span.start.error("Duplicate anchor property", "syntax")
            props.anchor = token.value[1:]
        else:
            if props.tag is not None:
                raise token.span.start.error("Duplicate tag property", "syntax")
            props.tag = self.directives.expand(token)
            props.tag_start = token.span.start

    def _block(
        self, parent: int, *, compact: bool = False, indentless: bool = False
    ) -> _Rule:
        """Parse a block node or an omitted child, leaving the next line ready."""
        s, r = self.scanner, self.reader
        props = _Properties(s.mark)
        while True:
            sequence = s.indicator("-")
            if s.boundary or (
                self.gap.newline
                and s.column <= parent
                and not (indentless and sequence and s.column == parent)
            ):
                yield self._empty(props)
                return
            if self.gap.newline and self.gap.spaces <= parent and self.gap.tab:
                raise s.mark.error("Tab in indentation", "syntax")
            if (
                sequence
                or s.indicator("?")
                or (r.peek() not in ("|", ">") and s.implicit_key(flow=False))
            ):
                if self.gap.tab or not (self.gap.newline or compact):
                    raise s.mark.error("Invalid block collection position", "syntax")
                if sequence:
                    yield self._sequence(s.column, props)
                else:
                    yield self._mapping(s.column, props)
                return
            if r.peek() not in ("!", "&"):
                break
            self._property(props, False)
            self.gap = s.separate()
            compact = False
        yield self._atom(parent, Context.BLOCK_OUT, props)
        self._finish_line()

    def _sequence(self, indent: int, props: _Properties) -> _Rule:
        s = self.scanner
        yield ev.SequenceStart(
            Span(props.start, s.mark),
            CollectionStyle.BLOCK,
            anchor=props.anchor,
            tag=props.tag,
            tag_start=props.tag_start,
        )
        while not s.boundary and s.column == indent and s.indicator("-"):
            if self.gap.tab:
                raise s.mark.error("Tab before sequence entry", "syntax")
            if self._checkpoint is not None and self._depth == 1 and indent == 0:
                self._checkpoint(s.mark.pos, TokenKind.BLOCK_SEQUENCE_START)
            s.symbol("-")
            self.gap = s.separate()
            yield self._block(indent, compact=True)
        yield ev.SequenceEnd(self._point())

    def _mapping(self, indent: int, props: _Properties) -> _Rule:
        """Handle both explicit and implicit entries, including compact keys."""
        s = self.scanner
        yield ev.MappingStart(
            Span(props.start, s.mark),
            CollectionStyle.BLOCK,
            anchor=props.anchor,
            tag=props.tag,
            tag_start=props.tag_start,
        )
        while not s.boundary and s.column == indent and not s.indicator("-"):
            if self.gap.tab:
                raise s.mark.error("Tab before mapping entry", "syntax")
            if self._checkpoint is not None and self._depth == 1 and indent == 0:
                self._checkpoint(s.mark.pos, TokenKind.BLOCK_MAPPING_START)
            explicit = s.indicator("?")
            if explicit:
                s.symbol("?")
                self.gap = s.separate()
                recorder = s.recorder
                if recorder is not None:
                    key_start = s.mark.pos
                yield self._block(indent, compact=True, indentless=True)
                if recorder is not None:
                    recorder.key(key_start)
                if s.column != indent or not s.indicator(":"):
                    yield self._empty()
                    continue
                if self.gap.tab:
                    raise s.mark.error("Tab before explicit value", "syntax")
            elif s.indicator(":"):
                yield self._empty()
            else:
                start = s.mark
                yield self._inline(indent, Context.BLOCK_KEY)
                s.separate(inline=True)
                if (
                    s.mark.lineno != start.lineno
                    or s.mark.pos - start.pos > KEY_LIMIT
                    or not s.indicator(":")
                ):
                    raise s.mark.error("Expected ':' after implicit key", "syntax")
                if s.recorder is not None:
                    s.recorder.key(start.pos)
            s.symbol(":")
            self.gap = s.separate()
            yield self._block(indent, compact=explicit, indentless=True)
        yield ev.MappingEnd(self._point())

    def _inline_properties(self, parent: int, context: Context) -> _Properties:
        """Stop before the content so flow pairs can identify JSON-style keys."""
        s, r = self.scanner, self.reader
        props = _Properties(s.mark)
        flow = context is not Context.BLOCK_KEY
        while r.peek() in ("!", "&"):
            self._property(props, flow)
            if flow:
                self._flow_gap(parent)
            else:
                s.separate(inline=True)
        return props

    def _inline(
        self, parent: int, context: Context, props: _Properties | None = None
    ) -> _Rule:
        s, r = self.scanner, self.reader
        if props is None:
            props = self._inline_properties(parent, context)
        if props.present and (
            s.indicator(":", flow=context is not Context.BLOCK_KEY)
            or r.peek() in (",", "]", "}")
        ):
            yield self._empty(props)
            return
        yield self._atom(parent, context, props)

    def _atom(self, parent: int, context: Context, props: _Properties) -> _Rule:
        s, r = self.scanner, self.reader
        if r.peek() == "*":
            if props.present:
                raise s.mark.error("Alias cannot have properties", "syntax")
            token = s.property_token(
                flow=context in (Context.FLOW_IN, Context.FLOW_KEY)
            )
            yield ev.Alias(token.span, token.value[1:])
        elif r.peek() in ("[", "{"):
            yield self._flow(parent, props)
        else:
            token = s.scalar(parent, context)
            assert token.style is not None
            yield ev.Scalar(
                Span(props.start, token.span.end),
                token.value,
                token.style,
                anchor=props.anchor,
                tag=props.tag,
                tag_start=props.tag_start,
            )

    def _flow_gap(self, parent: int) -> None:
        gap = self.scanner.separate()
        if self.scanner.boundary or (gap.newline and gap.spaces <= parent):
            raise self.scanner.mark.error("Invalid flow continuation", "syntax")

    def _flow(self, parent: int, props: _Properties) -> _Rule:
        """Flow collections and the single-pair mapping shorthand [136–155]."""
        s, r = self.scanner, self.reader
        mapping = r.peek() == "{"
        closing = "}" if mapping else "]"
        s.symbol(r.peek())
        start = ev.MappingStart if mapping else ev.SequenceStart
        yield start(
            Span(props.start, s.mark),
            CollectionStyle.FLOW,
            anchor=props.anchor,
            tag=props.tag,
            tag_start=props.tag_start,
        )
        self._flow_gap(parent)
        while r.peek() != closing:
            if r.peek() in (",", "]", "}"):
                raise s.mark.error("Expected a flow entry", "syntax")
            explicit = s.indicator("?")
            if mapping:
                yield self._pair(parent, explicit)
            elif explicit or s.implicit_key(flow=True):
                yield ev.MappingStart(self._point(), CollectionStyle.FLOW)
                yield self._pair(parent, explicit, short=True)
                yield ev.MappingEnd(self._point())
            else:
                yield self._inline(parent, Context.FLOW_IN)
            self._flow_gap(parent)
            if r.peek() == closing:
                break
            s.symbol(",")
            self._flow_gap(parent)
        end = ev.MappingEnd if mapping else ev.SequenceEnd
        yield end(s.symbol(closing).span)

    def _pair(self, parent: int, explicit: bool, *, short: bool = False) -> _Rule:
        s, r = self.scanner, self.reader
        if explicit:
            s.symbol("?")
            self._flow_gap(parent)
        start = s.mark
        adjacent = False
        if s.indicator(":", flow=True) or r.peek() in (",", "]", "}"):
            yield self._empty()
        else:
            context = Context.FLOW_KEY if short and not explicit else Context.FLOW_IN
            props = self._inline_properties(parent, context)
            adjacent = r.peek() in ('"', "'", "[", "{")
            yield self._inline(parent, context, props)
            if s.recorder is not None:
                s.recorder.key(start.pos)
            self._flow_gap(parent)
        if r.peek() != ":":
            if short and not explicit:
                raise s.mark.error("Expected ':' in flow pair", "syntax")
            yield self._empty()
            return
        if (
            short
            and not explicit
            and (s.mark.lineno != start.lineno or s.mark.pos - start.pos > KEY_LIMIT)
        ):
            raise s.mark.error("Invalid implicit flow key", "syntax")
        s.symbol(":")
        # Only JSON-style keys allow an adjacent non-empty value [147, 149].
        if (
            not adjacent
            and r.peek() not in SEPARATION
            and r.peek() not in (",", "]", "}")
        ):
            raise s.mark.error("Expected separation after ':'", "syntax")
        self._flow_gap(parent)
        if r.peek() in (",", "]", "}"):
            yield self._empty()
        else:
            yield self._inline(parent, Context.FLOW_IN)
