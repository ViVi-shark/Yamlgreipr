"""Identity-based representation nodes. YAML equality is schema-dependent."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Generic, TypeVar

from .tags import Tag


@dataclass(eq=False, slots=True, frozen=True)
class Node:
    """Use object identity even when two nodes have equal content."""

    tag: Tag


@dataclass(eq=False, slots=True, frozen=True)
class ScalarNode(Node):
    """Keep the decoded spelling until construction."""

    value: str


_Item = TypeVar("_Item")


@dataclass(eq=False, slots=True, frozen=True)
class _CollectionNode(Node, Generic[_Item]):
    """Register by identity before adding children to allow recursive aliases."""

    _items: list[_Item] | tuple[_Item, ...] = field(
        default_factory=list, init=False, repr=False
    )

    def append(self, item: _Item) -> None:
        if isinstance(self._items, tuple):
            raise ValueError("Collection is already complete")
        self._items.append(item)

    def finish(self) -> None:
        """Seal the contents without replacing the node referenced by aliases."""
        object.__setattr__(self, "_items", tuple(self._items))

    @property
    def value(self) -> tuple[_Item, ...]:
        if isinstance(self._items, list):
            raise ValueError("Collection is still under construction")
        return self._items


class SequenceNode(_CollectionNode[Node]):
    """An ordered collection of nodes."""

    __slots__ = ()


class MappingNode(_CollectionNode[tuple[Node, Node]]):
    """Preserve order and duplicate candidates until YAML key validation."""

    __slots__ = ()
