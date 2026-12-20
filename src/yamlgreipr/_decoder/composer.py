"""Compose parser events into one identity-preserving graph per document."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TypeAlias

from .._model.nodes import MappingNode, Node, ScalarNode, SequenceNode
from .._model.tags import Tag
from .._schema import Schema
from . import events as ev
from .keys import check_keys
from .parser import parse
from .positions import Span
from .resolver import Resolver
from .syntax import ScalarStyle

TagResolver: TypeAlias = Callable[[ev.NodeStart], Tag]
_Occurrence: TypeAlias = tuple[Node | None, int]
_ROOT: _Occurrence = (None, 0)
_PLAIN = Tag("?")
_NON_PLAIN = Tag("!")


def _unresolved_tag(event: ev.NodeStart) -> Tag:
    """Keep explicit tags and assign only non-specific defaults (§3.3.2)."""
    if event.tag is not None:
        return event.tag
    if isinstance(event, ev.Scalar) and event.style is not ScalarStyle.PLAIN:
        return _NON_PLAIN
    return _PLAIN


@dataclass(frozen=True, slots=True)
class Document:
    """A graph with document boundaries and source ranges for its occurrences."""

    root: Node
    start: ev.DocumentStart
    end: ev.DocumentEnd
    _spans: Mapping[_Occurrence, Span] = field(repr=False)

    def span_for(self, parent: Node | None = None, index: int = 0) -> Span:
        """Look up the root or a child. Mapping pair i uses 2*i and 2*i+1."""
        return self._spans[parent, index]


@dataclass(slots=True)
class _Frame:
    """One open collection, including any key still awaiting its value."""

    node: SequenceNode | MappingNode
    occurrence: _Occurrence
    index: int = 0
    key: Node | None = None

    def add(self, child: Node) -> _Occurrence:
        occurrence = self.node, self.index
        if isinstance(self.node, SequenceNode):
            self.node.append(child)
        elif self.key is None:
            self.key = child
        else:
            self.node.append((self.key, child))
            self.key = None
        self.index += 1
        return occurrence

    def close(self, event: ev.SequenceEnd | ev.MappingEnd) -> None:
        if isinstance(self.node, SequenceNode) != isinstance(event, ev.SequenceEnd):
            raise ValueError("Mismatched collection end")
        if self.key is not None:
            raise ValueError("Missing mapping value event")
        self.node.finish()


def compose(
    source: str | bytes | bytearray,
    *,
    schema: Schema = "core",
    max_depth: int | None = 256,
) -> Iterator[Document]:
    """Parse and compose a stream without constructing Python values."""
    return iter(Composer(parse(source, max_depth=max_depth), resolve=Resolver(schema)))


class Composer:
    """Without a resolver, preserve unresolved graphs for syntax inspection."""

    def __init__(
        self, events: Iterable[ev.Event], *, resolve: TagResolver | None = None
    ) -> None:
        self.events = iter(events)
        self.resolve = resolve

    def __iter__(self) -> Iterator[Document]:
        if not isinstance(next(self.events, None), ev.StreamStart):
            raise ValueError("Expected stream start")
        for event in self.events:
            if isinstance(event, ev.StreamEnd):
                if next(self.events, None) is not None:
                    raise ValueError("Unexpected event after stream end")
                return
            if not isinstance(event, ev.DocumentStart):
                raise ValueError("Expected document start")
            yield self._document(event)
        raise ValueError("Missing stream end")

    def _document(self, start: ev.DocumentStart) -> Document:
        anchors: dict[str, Node] = {}
        spans: dict[_Occurrence, Span] = {}
        mappings: list[MappingNode] = []
        stack: list[_Frame] = []
        root: Node | None = None

        for event in self.events:
            if isinstance(event, ev.DocumentEnd):
                if root is None or stack:
                    raise ValueError("Incomplete document")
                doc = Document(root, start, event, MappingProxyType(spans))
                if self.resolve is not None:
                    check_keys(mappings, doc.span_for)
                return doc

            if isinstance(event, (ev.SequenceEnd, ev.MappingEnd)):
                if not stack:
                    raise ValueError("Unexpected collection end")
                frame = stack.pop()
                frame.close(event)
                if isinstance(frame.node, MappingNode):
                    mappings.append(frame.node)
                key = frame.occurrence
                spans[key] = Span(spans[key].start, event.span.end)
                continue

            if isinstance(event, ev.Alias):
                target = anchors.get(event.name)
                if target is None:
                    raise event.span.start.error("Undefined alias", "undefined_alias")
                node = target
            elif isinstance(event, (ev.Scalar, ev.SequenceStart, ev.MappingStart)):
                node = self._new_node(event)
                # The most recent definition wins, even inside its own children.
                if event.anchor is not None:
                    anchors[event.anchor] = node
            else:
                raise ValueError("Expected node event")

            if stack:
                occurrence = stack[-1].add(node)
            elif root is None:
                root = node
                occurrence = _ROOT
            else:
                raise ValueError("Multiple document roots")
            spans[occurrence] = event.span
            # An alias to an open collection must never open a second frame.
            if not isinstance(event, ev.Alias) and isinstance(
                node, (SequenceNode, MappingNode)
            ):
                stack.append(_Frame(node, occurrence))
        raise ValueError("Missing document end")

    def _new_node(self, event: ev.NodeStart) -> Node:
        tag = _unresolved_tag(event) if self.resolve is None else self.resolve(event)
        if isinstance(event, ev.Scalar):
            return ScalarNode(tag, event.value)
        if isinstance(event, ev.SequenceStart):
            return SequenceNode(tag)
        return MappingNode(tag)
