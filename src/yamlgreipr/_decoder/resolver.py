"""Resolve and validate one node definition before composing its children."""

from .._model import tags
from .._model.tags import Tag
from .._schema import Schema, core, scalar_rule
from . import events as ev
from .syntax import ScalarStyle

_SUPPORTED = frozenset(
    (tags.NULL, tags.BOOL, tags.INT, tags.FLOAT, tags.STR, tags.SEQ, tags.MAP)
)


class Resolver:
    """Select a plain-scalar rule once for the whole stream."""

    def __init__(self, schema: Schema = "core") -> None:
        self._plain = scalar_rule(schema)

    def __call__(self, event: ev.NodeStart) -> Tag:
        tag = event.tag
        if tag is not None and tag.value != "!":
            mark = event.tag_start or event.span.start
            if tag not in _SUPPORTED:
                raise mark.error("Unsupported tag", "unknown_tag")
            if not _accepts(event, tag):
                raise mark.error("Invalid node for tag", "invalid_tag")
            return tag

        if isinstance(event, ev.SequenceStart):
            return tags.SEQ
        if isinstance(event, ev.MappingStart):
            return tags.MAP
        if tag is not None or event.style is not ScalarStyle.PLAIN:
            return tags.STR
        resolved = self._plain(event.value)
        if resolved is None:
            raise event.span.start.error(
                "Cannot resolve plain scalar", "unresolved_tag"
            )
        return resolved


def _accepts(event: ev.NodeStart, tag: Tag) -> bool:
    if isinstance(event, ev.Scalar):
        return core.accepts(tag, event.value)
    if isinstance(event, ev.SequenceStart):
        return tag == tags.SEQ
    return tag == tags.MAP
