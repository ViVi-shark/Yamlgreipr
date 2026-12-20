"""Public entry points for single-document and multi-document YAML input."""

from collections.abc import Callable, Iterator
from typing import BinaryIO, TextIO, TypeAlias

from .._schema import Schema
from . import events as ev
from .composer import Composer
from .constructor import Constructor
from .parser import parse, validate_depth
from .reader import read_method
from .resolver import Resolver

_Source: TypeAlias = str | bytes | bytearray
_Stream: TypeAlias = TextIO | BinaryIO


def _single_document(events: Iterator[ev.Event]) -> Iterator[ev.Event]:
    """Reject a second document before inspecting any of its contents."""
    found = False
    for event in events:
        if isinstance(event, ev.DocumentStart):
            if found:
                raise event.span.start.error(
                    "Unexpected second document", "document_count"
                )
            found = True
        elif isinstance(event, ev.StreamEnd) and not found:
            raise event.span.start.error("Expected a document", "document_count")
        yield event


class YAMLDecoder:
    """Reuse schema and depth settings across independent decoding calls."""

    def __init__(self, *, schema: Schema = "core", max_depth: int | None = 256) -> None:
        validate_depth(max_depth)
        self._max_depth = max_depth
        self._resolver = Resolver(schema)

    def decode(self, s: _Source) -> object:
        """Decode exactly one document, checking the entire stream."""
        events = parse(s, max_depth=self._max_depth)
        (doc,) = Composer(_single_document(events), resolve=self._resolver)
        return Constructor(doc).construct()

    def decode_all(self, s: _Source) -> Iterator[object]:
        """Snapshot mutable input now and defer decoding until iteration."""
        if isinstance(s, bytearray):
            s = bytes(s)
        if not isinstance(s, (str, bytes)):
            raise TypeError("Expected str, bytes or bytearray")
        return self._values(s)

    def _values(self, source: str | bytes) -> Iterator[object]:
        events = parse(source, max_depth=self._max_depth)
        for doc in Composer(events, resolve=self._resolver):
            yield Constructor(doc).construct()


def loads(
    s: _Source, *, schema: Schema = "core", max_depth: int | None = 256
) -> object:
    """Decode exactly one YAML document from text or bytes."""
    return YAMLDecoder(schema=schema, max_depth=max_depth).decode(s)


def loads_all(
    s: _Source, *, schema: Schema = "core", max_depth: int | None = 256
) -> Iterator[object]:
    """Iterate over all YAML documents in text or bytes."""
    return YAMLDecoder(schema=schema, max_depth=max_depth).decode_all(s)


def load(
    fp: _Stream, *, schema: Schema = "core", max_depth: int | None = 256
) -> object:
    """Read exactly one YAML document from an open text or binary stream."""
    decoder = YAMLDecoder(schema=schema, max_depth=max_depth)
    read = read_method(fp)
    return decoder.decode(read())


def load_all(
    fp: _Stream, *, schema: Schema = "core", max_depth: int | None = 256
) -> Iterator[object]:
    """Read the stream once on first iteration, leaving it open."""
    decoder = YAMLDecoder(schema=schema, max_depth=max_depth)
    return _read_all(decoder, read_method(fp))


def _read_all(decoder: YAMLDecoder, read: Callable[[], _Source]) -> Iterator[object]:
    yield from decoder.decode_all(read())
