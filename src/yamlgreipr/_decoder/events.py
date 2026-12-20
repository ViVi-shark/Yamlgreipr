"""Immutable parser events, before tag resolution and alias composition."""

from dataclasses import dataclass

from .._model.tags import Tag
from .positions import Mark, Span
from .syntax import CollectionStyle, ScalarStyle


@dataclass(frozen=True, slots=True)
class Event:
    span: Span


@dataclass(frozen=True, slots=True)
class StreamStart(Event):
    pass


@dataclass(frozen=True, slots=True)
class StreamEnd(Event):
    pass


@dataclass(frozen=True, slots=True)
class DocumentStart(Event):
    explicit: bool = False
    version: tuple[int, int] | None = None
    tag_handles: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class DocumentEnd(Event):
    explicit: bool = False


@dataclass(frozen=True, slots=True)
class Alias(Event):
    name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class NodeEvent(Event):
    """An omitted tag is None. An explicit non-specific tag is Tag('!')."""

    anchor: str | None = None
    tag: Tag | None = None
    tag_start: Mark | None = None


@dataclass(frozen=True, slots=True)
class Scalar(NodeEvent):
    value: str
    style: ScalarStyle


@dataclass(frozen=True, slots=True)
class SequenceStart(NodeEvent):
    style: CollectionStyle


@dataclass(frozen=True, slots=True)
class SequenceEnd(Event):
    pass


@dataclass(frozen=True, slots=True)
class MappingStart(NodeEvent):
    style: CollectionStyle


@dataclass(frozen=True, slots=True)
class MappingEnd(Event):
    pass


NodeStart = Scalar | SequenceStart | MappingStart
