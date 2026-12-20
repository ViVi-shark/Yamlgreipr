"""YAML key uniqueness on completed graphs, before Python construction."""

from collections.abc import Callable, Hashable, Iterable, Iterator

from .._model.nodes import MappingNode, Node, ScalarNode, SequenceNode
from .._model.tags import Tag
from .._schema.canonical import scalar_key
from .positions import Mark, Span


def check_keys(
    mappings: Iterable[MappingNode], span_for: Callable[[Node, int], Span]
) -> None:
    """Check each mapping separately, sharing equivalence classes per document."""
    index = _KeyIndex()
    for mapping in mappings:
        seen: dict[int, Mark] = {}
        for i, (key, _) in enumerate(mapping.value):
            mark = span_for(mapping, 2 * i).start
            identity = index.identify(key, mark)
            if identity in seen:
                raise mark.error(
                    "Duplicate mapping key", "duplicate_key", related=seen[identity]
                )
            seen[identity] = mark


class _KeyIndex:
    """Intern shallow signatures so aliases never expand into repeated subtrees."""

    def __init__(self) -> None:
        self._ids: dict[Node, int] = {}
        self._classes: dict[tuple[Tag, Hashable], int] = {}

    def identify(self, root: Node, mark: Mark) -> int:
        """Assign child IDs before parent IDs without using the Python call stack."""
        active: set[Node] = set()
        stack = [(root, False)]
        while stack:
            node, exiting = stack.pop()
            if node in self._ids:
                continue
            if exiting:
                active.remove(node)
            elif node in active:
                raise mark.error("Cyclic mapping key", "unsupported_key")
            elif not isinstance(node, ScalarNode):
                active.add(node)
                stack.append((node, True))
                stack.extend((child, False) for child in _children(node))
                continue
            signature = node.tag, self._content(node, mark)
            self._ids[node] = self._classes.setdefault(signature, len(self._classes))
        return self._ids[root]

    def _content(self, node: Node, mark: Mark) -> Hashable:
        if isinstance(node, ScalarNode):
            try:
                return scalar_key(node)
            except ValueError as exc:
                raise mark.error(
                    "Numeric key exceeds conversion limit", "numeric_limit"
                ) from exc
        if isinstance(node, SequenceNode):
            return tuple(self._ids[item] for item in node.value)
        assert isinstance(node, MappingNode)
        return frozenset((self._ids[k], self._ids[v]) for k, v in node.value)


def _children(node: Node) -> Iterator[Node]:
    if isinstance(node, SequenceNode):
        yield from node.value
    else:
        assert isinstance(node, MappingNode)
        for key, value in node.value:
            yield key
            yield value
