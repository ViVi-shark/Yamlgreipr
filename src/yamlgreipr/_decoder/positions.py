"""Coordinates in the original input, before line break normalization."""

from dataclasses import dataclass

from ..errors import YAMLDecodeError


@dataclass(frozen=True, slots=True)
class Mark:
    """A zero-based offset and one-based line and column."""

    pos: int
    lineno: int
    colno: int
    bytepos: int | None = None

    def __post_init__(self) -> None:
        if self.pos < 0 or self.lineno < 1 or self.colno < 1:
            raise ValueError("Invalid source position")
        if self.bytepos is not None and self.bytepos < 0:
            raise ValueError("Negative byte offset")

    def error(
        self, msg: str, code: str, *, related: "Mark | None" = None
    ) -> YAMLDecodeError:
        """Translate an internal location into a public diagnostic."""
        return YAMLDecodeError(
            msg,
            code,
            self.pos,
            self.lineno,
            self.colno,
            self.bytepos,
            related.pos if related is not None else None,
        )


@dataclass(frozen=True, slots=True)
class Span:
    """A half-open range, possibly empty for implicit nodes."""

    start: Mark
    end: Mark

    def __post_init__(self) -> None:
        a, b = self.start, self.end
        if (a.bytepos is None) != (b.bytepos is None):
            raise ValueError("Inconsistent byte offsets")
        if a.pos > b.pos or (a.lineno, a.colno) > (b.lineno, b.colno):
            raise ValueError("Reversed source range")
        if a.bytepos is not None and b.bytepos is not None and a.bytepos > b.bytepos:
            raise ValueError("Reversed byte range")
