"""Public exceptions shared by the package entry points."""


class YAMLError(Exception):
    """Base class for YAML processing errors."""


class YAMLDecodeError(YAMLError, ValueError):
    """A decoding failure with source coordinates but no copy of the input."""

    def __init__(
        self,
        msg: str,
        code: str,
        pos: int,
        lineno: int,
        colno: int,
        bytepos: int | None = None,
        related_pos: int | None = None,
    ) -> None:
        super().__init__(msg, code, pos, lineno, colno, bytepos, related_pos)
        self.msg = msg
        self.code = code
        self.pos = pos
        self.lineno = lineno
        self.colno = colno
        self.bytepos = bytepos
        self.related_pos = related_pos

    def __str__(self) -> str:
        return f"{self.msg}: line {self.lineno} column {self.colno} (char {self.pos})"
