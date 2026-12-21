"""Optional source ranges recorded during one parse, before highlight styling."""

from dataclasses import dataclass
from enum import Enum, auto

from .syntax import ScalarStyle
from .tokens import TokenKind


class Detail(Enum):
    """Syntax that has no dedicated scanner token."""

    COMMENT = auto()
    QUOTE = auto()
    ESCAPE = auto()
    BLOCK_HEADER = auto()
    MAPPING_KEY = auto()


@dataclass(frozen=True, slots=True)
class Capture:
    """Original code point offsets. Nested ranges may overlap."""

    kind: TokenKind | ScalarStyle | Detail
    start: int
    end: int


class Recorder:
    """Keep ranges in recognition order without retaining events or source text."""

    def __init__(self, *, start: int = 0, end: int | None = None) -> None:
        self.captures: list[Capture] = []
        self._start = start
        self._end = end
        self._content_end = 0

    def add(self, kind: TokenKind | ScalarStyle | Detail, start: int, end: int) -> None:
        if start == end:
            return
        # A key can start before the window and end after it. Track the real
        # end even for discarded tokens, and clip only after resolving context.
        if kind is not Detail.COMMENT:
            self._content_end = end
        if end > self._start and (self._end is None or start < self._end):
            self.captures.append(Capture(kind, start, end))

    def restart(self, pos: int) -> None:
        """Drop any provisional tokens on a line that will be parsed again."""
        while self.captures and self.captures[-1].end > pos:
            self.captures.pop()
        self._content_end = pos

    def key(self, start: int) -> None:
        # Block productions may already have consumed trailing gaps and comments.
        if start < self._content_end:
            self.add(Detail.MAPPING_KEY, start, self._content_end)
