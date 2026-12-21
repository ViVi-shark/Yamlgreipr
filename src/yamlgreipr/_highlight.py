"""Editor-neutral highlights in original source coordinates."""

from dataclasses import dataclass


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
