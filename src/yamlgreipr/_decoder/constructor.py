"""Construct Python values from one validated YAML representation graph."""

import math
from collections.abc import Iterator

from .._model import tags
from .._model.nodes import MappingNode, Node, ScalarNode, SequenceNode
from .._schema.canonical import integer
from .composer import Document
from .positions import Mark


def _scalar(node: ScalarNode, mark: Mark) -> object:
    """Convert only the scalar forms already checked by the resolver."""
    text = node.value
    if node.tag == tags.STR:
        return text
    if node.tag == tags.NULL:
        return None
    if node.tag == tags.BOOL:
        return text.lower() == "true"
    if node.tag == tags.INT:
        try:
            return integer(text)
        except ValueError as exc:
            raise mark.error(
                "Integer exceeds conversion limit", "numeric_limit"
            ) from exc
    if node.tag != tags.FLOAT:
        raise ValueError("Expected a resolved scalar tag")
    special = text.lower()
    if special == ".nan":
        return math.nan
    if special in (".inf", "+.inf", "-.inf"):
        return -math.inf if text.startswith("-") else math.inf
    number = float(text)
    if not math.isfinite(number):
        raise mark.error("Float exceeds conversion limit", "numeric_limit")
    return number


class Constructor:
    """Memoize containers before visiting children, including recursive aliases."""

    def __init__(self, document: Document) -> None:
        self._doc = document
        self._values: dict[Node, object] = {}
        self._stack: list[Iterator[None]] = []

    def construct(self) -> object:
        """Finish each new child before resuming its parent, without recursion."""
        root = self._value(self._doc.root, self._doc.span_for().start)
        while self._stack:
            try:
                next(self._stack[-1])
            except StopIteration:
                self._stack.pop()
        return root

    def _value(self, node: Node, mark: Mark) -> object:
        if node in self._values:
            return self._values[node]
        if isinstance(node, ScalarNode):
            self._values[node] = _scalar(node, mark)
        elif isinstance(node, SequenceNode):
            items: list[object] = []
            self._values[node] = items
            self._stack.append(self._sequence(node, items))
        else:
            assert isinstance(node, MappingNode)
            pairs: dict[object, object] = {}
            self._values[node] = pairs
            self._stack.append(self._mapping(node, pairs))
        return self._values[node]

    def _sequence(self, node: SequenceNode, items: list[object]) -> Iterator[None]:
        for i, child in enumerate(node.value):
            items.append(self._value(child, self._doc.span_for(node, i).start))
            yield

    def _mapping(
        self, node: MappingNode, pairs: dict[object, object]
    ) -> Iterator[None]:
        origins: dict[object, Mark] = {}
        for i, (key, value) in enumerate(node.value):
            mark = self._doc.span_for(node, 2 * i).start
            if not isinstance(key, ScalarNode):
                raise mark.error("Unhashable mapping key", "unsupported_key")
            name = self._value(key, mark)
            # Distinct YAML keys may compare equal in Python (e.g. true and 1).
            if name in origins:
                raise mark.error(
                    "Mapping keys collide in Python",
                    "key_collision",
                    related=origins[name],
                )
            origins[name] = mark
            pairs[name] = self._value(value, self._doc.span_for(node, 2 * i + 1).start)
            yield
